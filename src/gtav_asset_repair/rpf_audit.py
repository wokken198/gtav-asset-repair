"""Read-only audit of RPF7 archives for entry damage the game reports as a crash.

The rules come from ``docs/rpf-error-signatures.md`` (section C).  The audit never
modifies the archive and never needs CodeWalker, OpenIV or the game: it only reads
bytes and reports what it can prove from them.

Levels: ERROR means "this arch/shape is a known crash signature"; WARN is a
suspicious state that the game often survives; INFO means "checked, but skipped".
"""

import os
import struct
import sys
from dataclasses import dataclass

from . import rpf7

RSC7_MAGIC = b"RSC7"  # the literal header the game writes (0x52534337 as a big-endian word)
RESOURCE_SUFFIXES = {
    ".yed", ".ydr", ".yft", ".ytd", ".ydd", ".ybn", ".ymap", ".ytyp", ".ycd",
    ".ymt", ".ypt", ".yld", ".yvr",
}
# meta files that legally ship as plain, non-RSC7 payloads in Enhanced archives
LENIENT_SUFFIXES = {".ymt", ".ymap", ".ytyp"}


def _plain_payload(raw):
    """Binary/text meta payloads that are legal without an RSC7 header."""
    return (raw[:4] in (b"PSIN", b"RBF0") or raw[:5] == b"<?xml"
            or raw[:6] == b"\xef\xbb\xbf<")


@dataclass
class Issue:
    level: str
    rule: str
    path: str
    detail: str
    evidence: str = ""
    detail_zh: str = ""

    def render(self):
        line = "%-5s %-24s %s: %s" % (self.level, self.rule, self.path, self.detail)
        if self.evidence:
            line += "  [%s]" % self.evidence
        return line


def _suffix(name):
    dot = name.rfind(".")
    return name[dot:].lower() if dot >= 0 else ""


def _rsc7_header(raw):
    """True when the bytes start with a standalone RSC7 header."""
    return len(raw) >= 16 and raw[:4] == RSC7_MAGIC


def audit_bytes(data, label="", deep=False, gaps=False):
    """Audit archive bytes; returns a list of Issue, never raises on bad entries.

    ``gaps=True`` adds one INFO ``RPF-GAP`` line per archive that was traversed;
    the check is still read-only.  Plain nested archives are recursed into, and
    encrypted nested archives are audited through fivefury (see audit_path for
    the top-level encrypted case).
    """
    issues = []
    try:
        _encryption, entries = rpf7.parse(data)
    except rpf7.EncryptedEntry as exc:
        issues.append(Issue("INFO", "RPF-ENCRYPTED", label,
                            "directory table is encrypted; entry checks skipped", str(exc)))
        return issues
    except rpf7.Rpf7Error as exc:
        issues.append(Issue("ERROR", "RPF-UNREADABLE", label, str(exc)))
        return issues
    if gaps:
        issues.extend(_gap_plain(data, entries, label))
    for path, entry in rpf7.walk(entries):
        if entry["kind"] == "dir":
            continue
        if entry["name"].lower().endswith(".rpf"):
            try:
                inner = rpf7.payload_bytes(data, entry)
            except rpf7.EncryptedEntry:
                continue
            except rpf7.Rpf7Error as exc:
                issues.append(Issue("WARN", "NESTED-RPF-UNREADABLE", path,
                                    "nested archive does not parse", str(exc)[:160]))
                continue
            try:
                rpf7.parse(inner)
            except rpf7.EncryptedEntry:
                issues.extend(_audit_encrypted_bytes(inner, path, entry["name"], deep, gaps))
                continue
            except rpf7.Rpf7Error as exc:
                issues.append(Issue("WARN", "NESTED-RPF-UNREADABLE", path,
                                    "nested archive does not parse", str(exc)[:160]))
                continue
            issues.extend(audit_bytes(inner, label=path, deep=deep, gaps=gaps))
            continue
        if _suffix(entry["name"]) not in RESOURCE_SUFFIXES:
            continue
        if entry["kind"] == "file":
            try:
                raw = rpf7.payload_bytes(data, entry)
            except rpf7.EncryptedEntry as exc:
                issues.append(Issue("INFO", "ENTRY-ENCRYPTED", path,
                                    "entry is encrypted; cannot verify its content", str(exc)))
                continue
            except rpf7.Rpf7Error as exc:
                issues.append(Issue("ERROR", "ENTRY-CORRUPT", path,
                                    "payload failed to decompress", str(exc)[:160]))
                continue
        else:
            try:
                raw = rpf7.stored_bytes(data, entry)
            except rpf7.Rpf7Error as exc:
                issues.append(Issue("ERROR", "ENTRY-OVERSIZE", path,
                                    "payload runs past the end of the archive", str(exc)[:160]))
                continue
        if not raw:
            issues.append(Issue("ERROR", "ENTRY-EMPTY", path,
                                "resource entry has no payload"))
            continue
        if not _rsc7_header(raw):
            if _suffix(entry["name"]) in LENIENT_SUFFIXES and _plain_payload(raw):
                continue
            # Plain storage is legal: file entries stored raw are loaded fine by
            # the game (verified in a mixed package - RSC7 plus plain yeds - that
            # ran an hour in-game without a crash).  Informational only; kept
            # out of the default text output so it does not drown the real errors.
            issues.append(Issue(
                "INFO", "PLAIN-STORAGE", path,
                "stored as plain data without an RSC7 header (starts with %s)" % raw[:4].hex(),
                "legal in file entries; check only if the game misbehaves"))
            continue
        if deep:
            if entry["kind"] == "res":
                flag_issue = _toc_flags_issue(path, raw, entry.get("sysf", 0),
                                              entry.get("gfxf", 0))
                if flag_issue is not None:
                    issues.append(flag_issue)
            issues.extend(_deep_checks(path, _suffix(entry["name"]), raw))
    return issues


def _toc_flags_issue(path, raw, sysf, gfxf):
    """ERROR when a standalone RSC7 payload's header flags disagree with its RPF TOC entry.

    Only payloads that really start with an RSC7 header are compared: normal
    GTA V resource storage is a compressed payload without the standalone
    header, where the TOC flags are the only, authoritative size description.
    A stale TOC (system/graphics flags copied from an older blob) makes the
    engine cut the deflate stream at the old segment size: ERR_GEN_ZLIB_1 and a
    BREAKPOINT crash.  Deep scan only.
    """
    if len(raw) < 16 or raw[:4] != RSC7_MAGIC:
        return None
    head_sys, head_gfx = struct.unpack_from("<II", raw, 8)
    if (head_sys, head_gfx) == (int(sysf), int(gfxf)):
        return None
    return Issue(
        "ERROR", "RES-FLAGS-MISMATCH", path,
        "RSC7 header word3/word4 (system 0x%08X, graphics 0x%08X) differ from the RPF TOC "
        "entry (system 0x%08X, graphics 0x%08X): the engine sizes the resource from the TOC, "
        "so a stale value can fail zlib decode (ERR_GEN_ZLIB_1) or crash "
        "(copy the TOC sysf/gfxf from the blob header words at offsets 8/12)"
        % (head_sys, head_gfx, int(sysf), int(gfxf)),
        detail_zh="RSC7 头第 3/4 字（system 0x%08X, graphics 0x%08X）与 RPF TOC 条目的 "
                  "sysf/gfxf（0x%08X / 0x%08X）不一致：引擎按 TOC 给出的段大小解压，"
                  "旧值会导致 zlib 失败（ERR_GEN_ZLIB_1）乃至崩溃（把 TOC 的 sysf/gfxf "
                  "改成 blob 头偏移 8/12 的 word3/word4）"
                  % (head_sys, head_gfx, int(sysf), int(gfxf)))


def _gap_issue(label, file_size, compact_size):
    gap = max(0, int(file_size) - int(compact_size))
    pct = (gap * 100.0 / file_size) if file_size else 0.0
    return Issue(
        "GAP", "RPF-GAP", label,
        "gaps %s of %s bytes (%.2f%%); compact layout would be %s bytes"
        % (format(gap, ","), format(int(file_size), ","), pct,
           format(int(compact_size), ",")),
        detail_zh="空隙 %s 字节 / 共 %s 字节（%.2f%%）；压紧后约 %s 字节"
        % (format(gap, ","), format(int(file_size), ","), pct,
           format(int(compact_size), ",")))


def _compact_size(header_and_names, payload_lengths):
    """Block-aligned size a compact rewrite (rpf7.rebuild_bytes order) would take."""
    cursor = ((int(header_and_names) + 511) // 512) * 512
    for length in payload_lengths:
        cursor = ((cursor + 511) // 512) * 512
        cursor += int(length)
    return cursor


def _rpf7_stored_len(data, entry):
    if entry["kind"] == "file":
        return int(entry.get("stored") or entry.get("size") or 0)
    if entry.get("stored_raw") == 0xFFFFFF:
        base = entry["block"] * rpf7.BLOCK
        head = data[base:base + 16]
        if len(head) == 16:
            return head[7] | (head[14] << 8) | (head[5] << 16) | (head[2] << 24)
    return int(entry.get("stored") or 0)


def _gap_plain(data, entries, label):
    """One RPF-GAP Issue for a plain archive; the TOC order is kept."""
    names_len = struct.unpack_from("<I", data, 8)[0] & 0x0FFFFFFF
    lens = [_rpf7_stored_len(data, e) for e in entries if e["kind"] != "dir"]
    compact = _compact_size(16 + len(entries) * 16 + names_len, lens)
    return [_gap_issue(label, len(data), compact)]


def _gap_fivefury(archive, label):
    """One RPF-GAP Issue for an archive parsed by fivefury (plain or encrypted)."""
    from fivefury.rpf import RpfDirectoryEntry

    head = archive._source_read(0, 16)
    prefix = getattr(archive.platform, "struct_prefix", "<")
    _magic, count, names_len, _enc = struct.unpack("%s4I" % prefix, head)
    names_len &= 0x0FFFFFFF
    lens = []
    for entry in archive._collect_entries():
        if isinstance(entry, RpfDirectoryEntry):
            continue
        lens.append(int(entry.get_file_size()))
    compact = _compact_size(16 + count * 16 + names_len, lens)
    return [_gap_issue(label, int(archive._archive_size()), compact)]


def _audit_encrypted_bytes(data, label, name, deep=False, gaps=False):
    """Audit one encrypted archive from bytes (used for encrypted nested children)."""
    from . import rpf_ng

    try:
        from fivefury.crypto import ensure_game_crypto
        RpfArchive, _, _ = rpf_ng._backend()
        archive = RpfArchive.from_bytes(bytes(data), name=name, crypto=ensure_game_crypto())
    except Exception as exc:                              # noqa: BLE001
        return [Issue("ERROR", "RPF-UNREADABLE", label,
                      "encrypted archive could not be read: %s" % str(exc)[:160])]
    try:
        return _audit_fivefury(archive, label, deep, gaps)
    finally:
        archive.close()


def _audit_fivefury(archive, label, deep=False, gaps=False):
    """Audit a fivefury archive with its entries already decrypted (AES / NG table)."""
    from fivefury.rpf import RpfResourceFileEntry

    issues = []
    enc_name = getattr(archive.encryption, "name", str(archive.encryption))
    issues.append(Issue(
        "INFO", "RPF-ENCRYPTED", label,
        "directory table is %s-encrypted; entries were decrypted and checked" % enc_name,
        detail_zh="目录表为 %s 加密；已解密并照常检查条目" % enc_name))
    if gaps:
        try:
            issues.extend(_gap_fivefury(archive, label))
        except Exception as exc:                          # noqa: BLE001
            issues.append(Issue("INFO", "RPF-GAP-UNAVAILABLE", label,
                                "gap report unavailable: %s" % str(exc)[:120]))
    for entry in archive.iter_entries():
        path = entry.path
        if entry.name_lower.endswith(".rpf"):
            try:
                inner = archive.read_entry_bytes(entry)
            except Exception as exc:                      # noqa: BLE001
                issues.append(Issue("WARN", "NESTED-RPF-UNREADABLE", path,
                                    "nested archive could not be read", str(exc)[:160]))
                continue
            from . import rpf_ng
            sub_enc = rpf_ng.header_encryption(inner[:16]) if len(inner) >= 16 else None
            if sub_enc in (rpf7.ENCRYPTED_AES, rpf7.ENCRYPTED_NG):
                issues.extend(_audit_encrypted_bytes(inner, path, entry.name, deep, gaps))
            elif len(inner) >= 16 and inner[:4] == b"7FPR":
                issues.extend(audit_bytes(inner, label=path, deep=deep, gaps=gaps))
            else:
                issues.append(Issue("WARN", "NESTED-RPF-UNREADABLE", path,
                                    "nested archive does not parse",
                                    "not an RPF7 header"))
            continue
        suffix = _suffix(entry.name)
        if suffix not in RESOURCE_SUFFIXES:
            continue
        try:
            if isinstance(entry, RpfResourceFileEntry):
                # Normal GTA V resource storage is a compressed payload without the
                # standalone header.  fivefury rebuilds the RSC7 container from the
                # TOC flags (read_entry_standalone); that is the form deep readers
                # expect.  The raw bytes are kept for the TOC-flag comparison.
                raw = archive._decrypt_entry_raw(entry, archive.read_entry_raw(entry))
                if not raw:
                    issues.append(Issue("ERROR", "ENTRY-EMPTY", path,
                                        "resource entry has no payload"))
                    continue
                try:
                    standalone = archive.read_entry_standalone(entry)
                except Exception as exc:                  # noqa: BLE001
                    issues.append(Issue("ERROR", "ENTRY-CORRUPT", path,
                                        "resource payload failed to decode", str(exc)[:160]))
                    continue
                if deep:
                    flag_issue = _toc_flags_issue(path, raw, entry.system_flags.value,
                                                  entry.graphics_flags.value)
                    if flag_issue is not None:
                        issues.append(flag_issue)
                    issues.extend(_deep_checks(path, suffix, standalone))
            else:
                raw = archive.read_entry_bytes(entry)
                if not raw:
                    issues.append(Issue("ERROR", "ENTRY-EMPTY", path,
                                        "resource entry has no payload"))
                    continue
                if not _rsc7_header(raw):
                    if suffix in LENIENT_SUFFIXES and _plain_payload(raw):
                        continue
                    issues.append(Issue(
                        "INFO", "PLAIN-STORAGE", path,
                        "stored as plain data without an RSC7 header (starts with %s)" % raw[:4].hex(),
                        "legal in file entries; check only if the game misbehaves"))
                    continue
                if deep:
                    issues.extend(_deep_checks(path, suffix, raw))
        except Exception as exc:                          # noqa: BLE001
            issues.append(Issue("ERROR", "ENTRY-CORRUPT", path,
                                "payload failed to read/decompress", str(exc)[:160]))
            continue
    return issues


def audit_path(path, label=None, deep=False):
    """Read-only audit of a plain or encrypted RPF archive file.

    Encrypted directory tables (AES / NG) are opened through the vendored
    fivefury backend, every entry is decrypted and checked with the same rules
    as a plain archive, and nested archives (encrypted or plain) are traversed
    recursively.  Each archive (mother and children) gets an ``RPF-GAP`` line
    with bytes / percentage of unused space that a compact rewrite would reclaim.
    """
    import mmap

    from . import rpf_ng

    path = os.fspath(path)
    if label is None:
        label = path
    size = os.path.getsize(path)
    if size == 0:
        return audit_bytes(b"", label=label, deep=deep, gaps=True)
    with open(path, "rb") as fh:
        head = fh.read(16)
    enc = rpf_ng.header_encryption(head)
    if enc in (rpf7.ENCRYPTED_AES, rpf7.ENCRYPTED_NG):
        try:
            from fivefury.crypto import ensure_game_crypto
            RpfArchive, _, _ = rpf_ng._backend()
            archive = RpfArchive.from_path(path, crypto=ensure_game_crypto())
        except Exception as exc:                          # noqa: BLE001
            return [Issue("ERROR", "RPF-UNREADABLE", label,
                          "encrypted archive could not be read: %s" % str(exc)[:160])]
        try:
            return _audit_fivefury(archive, label, deep, True)
        finally:
            archive.close()
    with open(path, "rb") as fh:
        data = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            return audit_bytes(data, label=label, deep=deep, gaps=True)
        finally:
            data.close()


def archive_file_count(path):
    """Number of file entries of a plain or encrypted archive (0 on a bad file)."""
    import mmap

    from . import rpf_ng

    with open(path, "rb") as fh:
        head = fh.read(16)
    enc = rpf_ng.header_encryption(head)
    if enc in (rpf7.ENCRYPTED_AES, rpf7.ENCRYPTED_NG):
        from fivefury.crypto import ensure_game_crypto
        RpfArchive, _, _ = rpf_ng._backend()
        archive = RpfArchive.from_path(path, crypto=ensure_game_crypto())
        try:
            return sum(1 for _ in archive.iter_entries())
        finally:
            archive.close()
    if os.path.getsize(path) == 0:
        return 0
    with open(path, "rb") as fh:
        data = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            _enc, entries = rpf7.parse(data)
            return sum(1 for _p, e in rpf7.walk(entries) if e["kind"] != "dir")
        finally:
            data.close()


def _yed_reader():
    """Return read_yed from the bundled fivefury, or None when it cannot load."""
    try:
        from fivefury.yed import read_yed
        return read_yed
    except ImportError:
        pass
    vendor = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    try:
        from fivefury.yed import read_yed
        return read_yed
    except ImportError:
        return None


def _deep_checks(path, suffix, raw):
    issues = []
    if suffix == ".yed":
        read_yed = _yed_reader()
        if read_yed is None:
            issues.append(Issue("INFO", "YED-NO-READER", path,
                                "bundled fivefury reader unavailable; yed checks skipped"))
            return issues
        try:
            doc = read_yed(raw, path=path)
        except Exception as exc:                            # noqa: BLE001
            issues.append(Issue("ERROR", "YED-BROKEN", path,
                                "RSC7 header is present but the yed body does not parse",
                                str(exc)[:160]))
            return issues
        dictionary = doc.dictionary
        if dictionary.file_vft <= 0x10000:
            issues.append(Issue(
                "ERROR", "VFT-EMPTY", path,
                "dictionary vft is 0x%08X (null or gen8-era); a gen9 engine "
                "dereferences it on load" % dictionary.file_vft,
                "expected 0x40700198 (measured in GTA5 Enhanced 1.0.1158.13)"))
        if not dictionary.expressions:
            issues.append(Issue("WARN", "YED-NO-EXPRESSIONS", path,
                                "yed dictionary has no expressions"))
    elif suffix == ".yft":
        issues.extend(_yft_octant_checks(path, raw))
    return issues


def _yft_reader():
    """Return read_yft from the bundled fivefury, or None when it cannot load."""
    try:
        from fivefury import read_yft
        return read_yft
    except ImportError:
        pass
    vendor = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    try:
        from fivefury import read_yft
        return read_yft
    except ImportError:
        return None


def _octant_counts_text(counts):
    return "(" + ", ".join(str(count) for count in counts) + ")"


def _yft_octant_checks(path, raw):
    """WARN on YFT physics bounds whose octant map has an empty entry or bad index.

    Only the deep pass calls this.  ``octants is None`` is a legitimate state
    (many retail and Sollumz bounds have no octant map) and is skipped silently.
    The level is WARN, not ERROR: the same shape is widespread in mod YFTs and the
    engine only faults when a collision query actually lands in an empty octant.
    """
    issues = []
    read_yft = _yft_reader()
    if read_yft is None:
        issues.append(Issue("INFO", "YFT-NO-READER", path,
                            "bundled fivefury reader unavailable; yft octant checks skipped"))
        return issues
    try:
        yft = read_yft(raw)
    except Exception as exc:                            # noqa: BLE001
        issues.append(Issue("INFO", "YFT-UNREADABLE", path,
                            "yft body does not parse; octant checks skipped",
                            str(exc)[:160]))
        return issues
    try:
        children = yft.physics_children()
    except Exception as exc:                            # noqa: BLE001
        issues.append(Issue("INFO", "YFT-UNREADABLE", path,
                            "physics children could not be read; octant checks skipped",
                            str(exc)[:160]))
        return issues

    empty = []
    bad = []
    unreadable = 0
    for child_index, child in enumerate(children):
        for kind in ("undamaged_bound", "damaged_bound"):
            try:
                bound = getattr(child, kind)
                if bound is None or not hasattr(bound, "octants"):
                    continue
                octants = bound.octants
                if octants is None:
                    continue
                counts = [len(items) for items in octants.items]
                vertex_count = bound.vertex_count
                if any(count == 0 for count in counts):
                    empty.append((child_index, kind, counts))
                out_of_range = [index for items in octants.items for index in items
                                if index < 0 or index >= vertex_count]
                if out_of_range:
                    bad.append((child_index, kind, out_of_range[0], vertex_count))
            except Exception:                           # noqa: BLE001
                # Malformed octant data must not abort the archive scan.
                unreadable += 1
                continue

    def kind_text(kind, zh=False):
        if kind == "undamaged_bound":
            return "未损坏" if zh else "undamaged"
        return "损坏" if zh else "damaged"

    if empty:
        listed = "; ".join(
            "child %d %s: octants %s" % (
                ci, kind_text(kind),
                ",".join(str(i) for i, count in enumerate(counts) if count == 0))
            for ci, kind, counts in empty[:12])
        if len(empty) > 12:
            listed += "; ... (+%d more)" % (len(empty) - 12)
        listed_zh = "；".join(
            "子项 %d（%s）：octant %s" % (
                ci, kind_text(kind, zh=True),
                "、".join(str(i) for i, count in enumerate(counts) if count == 0))
            for ci, kind, counts in empty[:12])
        if len(empty) > 12:
            listed_zh += "；……（另 %d 个）" % (len(empty) - 12)
        ci, kind, counts = empty[0]
        detail = (
            "phenomenon: %d physics bound(s) carry an octant map with empty octant "
            "entries (%s). Example: child %d %s counts %s. possible consequence: a collision "
            "query that lands in an empty octant can read past the item array and "
            "crash (0xC0000005); it depends on the query point and does not crash "
            "every time. WARN: latent risk, not a confirmed crash."
            % (len(empty), listed, ci, kind_text(kind),
               _octant_counts_text(counts)))
        detail_zh = (
            "现象：%d 个物理碰撞体的 octant 表有空项（%s）。例：子项 %d（%s）的计数 %s。"
            "可能的后果：碰撞查询落入空 octant 时可能越界读取并崩溃（0xC0000005）；"
            "这取决于碰撞查询落点，不是每次必现。属潜在风险（WARN），不代表一定会崩。"
            % (len(empty), listed_zh, ci, kind_text(kind, zh=True),
               _octant_counts_text(counts)))
        issues.append(Issue("WARN", "YFT-OCTANT-EMPTY", path, detail,
                            detail_zh=detail_zh))

    if bad:
        listed = "; ".join("child %d %s: index %d (vertex_count %d)" % (
            ci, kind_text(kind), index, vertex_count)
            for ci, kind, index, vertex_count in bad[:12])
        if len(bad) > 12:
            listed += "; ... (+%d more)" % (len(bad) - 12)
        listed_zh = "；".join("子项 %d（%s）：索引 %d（顶点数 %d）" % (
            ci, kind_text(kind, zh=True), index, vertex_count)
            for ci, kind, index, vertex_count in bad[:12])
        if len(bad) > 12:
            listed_zh += "；……（另 %d 个）" % (len(bad) - 12)
        detail = (
            "phenomenon: octant items reference a vertex index outside the vertex "
            "array (%s). possible consequence: the engine reads a vertex outside "
            "the array and may crash (0xC0000005). WARN: latent risk, not a "
            "confirmed crash." % listed)
        detail_zh = (
            "现象：octant 条目引用的顶点索引越界（%s）。可能的后果：引擎会读到顶点数组"
            "之外，可能崩溃（0xC0000005）。属潜在风险（WARN），不代表一定会崩。" % listed_zh)
        issues.append(Issue("WARN", "YFT-OCTANT-BADIDX", path, detail,
                            detail_zh=detail_zh))

    if unreadable:
        issues.append(Issue(
            "INFO", "YFT-UNREADABLE", path,
            "%d physics bound(s) have malformed octant data; skipped" % unreadable))

    return issues
