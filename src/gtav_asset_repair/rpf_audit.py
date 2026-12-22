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


def audit_bytes(data, label="", deep=False):
    """Audit archive bytes; returns a list of Issue, never raises on bad entries."""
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
    for path, entry in rpf7.walk(entries):
        if entry["kind"] == "dir":
            continue
        if entry["name"].lower().endswith(".rpf"):
            try:
                inner = rpf7.payload_bytes(data, entry)
                rpf7.parse(inner)
            except rpf7.EncryptedEntry:
                continue
            except rpf7.Rpf7Error as exc:
                issues.append(Issue("WARN", "NESTED-RPF-UNREADABLE", path,
                                    "nested archive does not parse", str(exc)[:160]))
                continue
            issues.extend(audit_bytes(inner, label=path, deep=deep))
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
            issues.extend(_deep_checks(path, _suffix(entry["name"]), raw))
    return issues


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
