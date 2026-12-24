# Copyright (c) 2026 wokken198
# MIT licensed: see LICENSE.

"""Read and replace entries in RPF7 archives (plain, AES or NG table encryption).

``rpf7.py`` is the pure-Python reader/writer for plain archives (defrag needs the
decoded table).  AES/NG archives are opened through the vendored fivefury backend
instead, which ships its own key data (``fivefury/data/magic.dat`` and
``ng_encrypt.dat``) and decrypts the table without OpenRAGE or a game install.

The NG/AES table key is derived from the archive file name and the archive size.
That is why a written archive must be read back under the same name it was
encrypted with (``from_path`` uses the file name; ``from_bytes`` defaults to
``archive.rpf``).  ``replace_entry`` always writes to a temporary file carrying
the target's final name, verifies it there, and only then replaces the target.
"""
import hashlib
import os
import shutil
import struct
import sys
import tempfile
import time
import uuid

from . import rpf7

_VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)


def _backend():
    from fivefury.rpf import RpfArchive, RpfDirectoryEntry, RpfEncryption
    return RpfArchive, RpfDirectoryEntry, RpfEncryption


def header_encryption(data):
    """The encryption word of an RPF7 header, or None when it is not RPF7."""
    if len(data) < 16:
        return None
    magic, _count, _names_len, encryption = struct.unpack_from("<IIII", data, 0)
    return encryption if magic == rpf7.MAGIC else None


def encryption_name(archive):
    name = getattr(archive.encryption, "name", None)
    if name:
        return name
    return str(archive.encryption)


def is_encrypted_file(path):
    with open(path, "rb") as fh:
        return header_encryption(fh.read(16)) in (rpf7.ENCRYPTED_AES, rpf7.ENCRYPTED_NG)


def list_entries(path):
    """List entries of an archive (plain or encrypted) as dictionaries."""
    RpfArchive, RpfDirectoryEntry, _ = _backend()
    archive = RpfArchive.from_path(str(path))
    try:
        out = []
        for entry in archive.iter_entries(include_directories=True, include_root=False):
            is_dir = isinstance(entry, RpfDirectoryEntry)
            out.append({
                "path": str(entry.full_path).replace("\\", "/"),
                "kind": "dir" if is_dir else "file",
                # Stored (uncompressed) binary entries report file_size == 0; their
                # real size lives in file_uncompressed_size, which get_file_size()
                # returns.  Using the raw attribute printed 0 bytes for every child
                # .rpf and every stored file in `rpf ls`.
                "size": 0 if is_dir else int(entry.get_file_size()),
            })
        return out
    finally:
        archive.close()


def read_entry(path, member):
    """Read one file entry (logical bytes) from a plain or encrypted archive."""
    RpfArchive, RpfDirectoryEntry, _ = _backend()
    archive = RpfArchive.from_path(str(path))
    try:
        entry = archive.find_entry(member)
        if entry is None:
            raise KeyError("no entry %r in %s" % (member, path))
        if isinstance(entry, RpfDirectoryEntry):
            raise ValueError("%r is a directory" % member)
        return archive.read_entry_bytes(entry)
    finally:
        archive.close()


def extract(path, output_dir):
    """Extract an archive (plain or encrypted); returns written paths."""
    RpfArchive, _, _ = _backend()
    archive = RpfArchive.from_path(str(path))
    try:
        return [str(p) for p in archive.extract(output_dir)]
    finally:
        archive.close()


def _check_written_archive(verify_path, target_name, member, orig_encryption,
                           is_resource, compressed, entry_encrypted, data):
    """Re-open the freshly written archive and compare it with what was asked."""
    RpfArchive, RpfDirectoryEntry, _ = _backend()
    from fivefury.rpf import RpfBinaryFileEntry, RpfResourceFileEntry

    with RpfArchive.from_path(verify_path) as check:
        if str(check.name) != target_name:
            raise RuntimeError(
                "readback used name %r but the archive was written as %r"
                % (check.name, target_name))
        if check.encryption != orig_encryption:
            raise RuntimeError(
                "archive encryption changed: %s -> %s"
                % (orig_encryption.name, check.encryption.name))
        entry = check.find_entry(member)
        if entry is None or isinstance(entry, RpfDirectoryEntry):
            raise RuntimeError("replaced entry %r is missing after write" % (member,))
        if isinstance(entry, RpfResourceFileEntry) != is_resource:
            raise RuntimeError(
                "entry kind changed for %r: expected %s, got %s"
                % (member, "resource" if is_resource else "binary",
                   type(entry).__name__))
        if is_resource:
            got = check.read_entry_standalone(entry)
            stored_after = int(entry.file_size)
            entry_encrypted_after = bool(entry.is_encrypted)
        else:
            if not isinstance(entry, RpfBinaryFileEntry):
                raise RuntimeError("unexpected entry type %s" % type(entry).__name__)
            if bool(entry.is_encrypted) != bool(entry_encrypted):
                raise RuntimeError(
                    "entry encryption flag changed for %r: %s -> %s"
                    % (member, bool(entry_encrypted), bool(entry.is_encrypted)))
            if (entry.file_size > 0) != compressed:
                raise RuntimeError(
                    "entry compression form changed for %r: compressed=%s got file_size=%s"
                    % (member, compressed, entry.file_size))
            got = check.read_entry_bytes(entry)
            stored_after = int(entry.file_size) if entry.file_size else int(entry.file_uncompressed_size)
            entry_encrypted_after = bool(entry.is_encrypted)
        if got != data:
            raise RuntimeError(
                "readback payload mismatch for %r: wrote %d bytes, read %d"
                % (member, len(data), len(got)))
        return {
            "encryption_after": encryption_name(check),
            "stored_bytes_after": stored_after,
            "entry_encrypted_after": entry_encrypted_after,
        }


def replace_entry(path, member, data, output=None, keep_bak=True):
    """Replace one file entry of an RPF7 archive, keeping its encryption form.

    ``data`` is the logical content for a binary entry (for example the file
    ``rpf extract`` wrote) or the standalone RSC7 container for a resource entry.
    The archive-level encryption id (NG/AES/OPEN) is never changed, and the new
    entry keeps the old entry's compression form and encrypted flag.  Returns a
    dictionary describing old and new sizes plus the backup path (if any).
    """
    RpfArchive, RpfDirectoryEntry, _ = _backend()
    from fivefury.rpf import RpfBinaryFileEntry, RpfEncryption, RpfResourceFileEntry

    data = bytes(data)
    src = os.path.abspath(os.fspath(path))
    target = os.path.abspath(os.fspath(output)) if output else src
    if not os.path.isfile(src):
        raise FileNotFoundError("no such archive: %s" % src)

    archive = RpfArchive.from_path(src)
    verify_dir = None
    try:
        orig_encryption = archive.encryption
        before_name = encryption_name(archive)
        entry = archive.find_entry(member)
        if entry is None:
            raise KeyError("no entry %r in %s" % (member, src))
        if isinstance(entry, RpfDirectoryEntry):
            raise ValueError("%r is a directory, not a file entry" % (member,))
        if isinstance(entry, RpfResourceFileEntry):
            is_resource = True
            if data[:4] != b"RSC7":
                raise ValueError(
                    "entry %r is a resource: the replacement must be a standalone RSC7 "
                    "container (files written by `rpf extract` are)" % (member,))
            compressed = False
            old_encrypted = bool(entry.is_encrypted)
            if old_encrypted:
                raise ValueError(
                    "resource entry %r is marked encrypted; encrypted resource entries "
                    "are not write-supported" % (member,))
            stored_before = int(entry.file_size)
            archive.file(member, data)
        elif isinstance(entry, RpfBinaryFileEntry):
            is_resource = False
            compressed = entry.file_size > 0
            old_encrypted = bool(entry.is_encrypted)
            if old_encrypted and archive.encryption in (RpfEncryption.NONE, RpfEncryption.OPEN):
                # Measured on a real half-encrypted child: fivefury re-saves an
                # OPEN archive without the flag, so the readback caught the
                # change ("entry encryption flag changed True -> False").  Stop
                # before writing anything and say what is actually wrong.
                raise ValueError(
                    "entry %r is marked encrypted inside a plain (OPEN) archive; this "
                    "half-encrypted form is not write-supported (extract the archive "
                    "and repair it first)" % (member,))
            stored_before = (int(entry.file_size) if entry.file_size
                             else int(entry.file_uncompressed_size))
            archive.file(member, data, compress_binary=compressed)
        else:
            raise TypeError("unsupported entry type %s" % type(entry).__name__)
        new_entry = archive.find_entry(member)
        if new_entry is None:
            raise RuntimeError("entry %r vanished after replace" % (member,))
        new_entry.is_encrypted = old_encrypted
        archive_after_name = encryption_name(archive)

        target_name = os.path.basename(target)
        if archive.name != target_name:
            # The NG/AES table key is derived from the archive name, so the
            # table has to be encrypted under the name the target file will
            # have.  Reading the output back with any other name fails.
            archive.name = target_name

        target_dir = os.path.dirname(target) or "."
        os.makedirs(target_dir, exist_ok=True)
        verify_dir = os.path.join(target_dir, ".rpf-ng-verify-" + uuid.uuid4().hex[:12])
        os.makedirs(verify_dir)
        verify_path = os.path.join(verify_dir, target_name)
        archive.save(verify_path)
        checked = _check_written_archive(
            verify_path, target_name, member, orig_encryption,
            is_resource, compressed, old_encrypted, data)

        in_place = os.path.normcase(target) == os.path.normcase(src)
        backup = ""
        backup_preexisting = False
        # Windows cannot replace a file while the source read handle is open.
        archive.close()
        if in_place and keep_bak:
            backup = src + ".bak"
            if os.path.exists(backup):
                backup_preexisting = True
            else:
                shutil.copy2(src, backup)
        os.replace(verify_path, target)

        return {
            "archive": src,
            "output": target,
            "member": member,
            "archive_encryption": before_name,
            "archive_encryption_after": archive_after_name,
            "readback_encryption": checked["encryption_after"],
            "entry_kind": "resource" if is_resource else "binary",
            "compressed": compressed,
            "entry_encrypted_before": old_encrypted,
            "entry_encrypted_after": checked["entry_encrypted_after"],
            "stored_bytes_before": stored_before,
            "stored_bytes_after": checked["stored_bytes_after"],
            "logical_bytes": len(data),
            "backup": backup,
            "backup_preexisting": backup_preexisting,
        }
    finally:
        archive.close()
        if verify_dir is not None:
            shutil.rmtree(verify_dir, ignore_errors=True)


def _compact_from_lengths(header_len, lens):
    cursor = ((int(header_len) + 511) // 512) * 512
    for n in lens:
        cursor = ((cursor + 511) // 512) * 512 + int(n)
    return cursor


def _encrypted_gap(archive):
    """Approximate reclaimable bytes of an encrypted archive from its metadata."""
    from fivefury.rpf import RpfDirectoryEntry

    head = archive._source_read(0, 16)
    prefix = getattr(archive.platform, "struct_prefix", "<")
    _magic, count, names_len, _enc = struct.unpack(prefix + "4I", head)
    names_len &= 0x0FFFFFFF
    lens = [int(e.get_file_size()) for e in archive._collect_entries()
            if not isinstance(e, RpfDirectoryEntry)]
    compact = _compact_from_lengths(16 + count * 16 + names_len, lens)
    return max(0, int(archive._archive_size()) - compact)


def _copy_stream(src, dst, n, chunk=4 * 1024 * 1024):
    left = int(n)
    while left:
        b = src.read(min(chunk, left))
        if not b:
            raise RuntimeError("unexpected EOF while copying a stored payload")
        dst.write(b)
        left -= len(b)


def _write_compact(archive, crypto, out_path, replacements):
    """Write ``archive`` compactly, keeping its encryption and raw stored payloads.

    Unchanged entries copy their stored bytes verbatim (ciphertext stays as it is),
    so entry-level encryption is preserved by construction; only offsets and the
    directory/name tables change.  ``replacements`` maps an entry full path to
    ``(temp_file, length)`` for rewritten child archives (stored binary form).
    """
    from fivefury.rpf import (
        RpfBinaryFileEntry, RpfDirectoryEntry, RpfEncryption, RpfResourceFileEntry,
    )
    from fivefury.resource import ResourceHeader

    entries = archive._collect_entries()
    names, _ = archive._build_names(entries)
    header_len = 16 + len(entries) * 16 + len(names)
    cursor = ((header_len + 511) // 512) * 512
    plan = []
    for e in entries:
        if isinstance(e, RpfDirectoryEntry):
            continue
        cursor = ((cursor + 511) // 512) * 512
        block = cursor // 512
        key = e.full_path
        if replacements and key in replacements:
            rpath, rlen = replacements[key]
            rlen = int(rlen)
            # Replaced child archives are stored, uncompressed, not entry-encrypted.
            e.file_size = 0
            e.file_uncompressed_size = rlen
            e.is_encrypted = False
            plan.append((e, block, rlen, None, rpath))
            cursor += rlen
        else:
            stored_len = int(e.get_file_size())
            plan.append((e, block, stored_len, int(e.file_offset) * 512, None))
            cursor += stored_len
    total = ((cursor + 2047) // 2048) * 2048
    size_by_id = {id(e): n for e, _b, n, _s, _r in plan}
    block_by_id = {id(e): b for e, b, _n, _s, _r in plan}

    toc = bytearray()
    for e in entries:
        if isinstance(e, RpfDirectoryEntry):
            toc += struct.pack("<IIII", int(e.name_offset), 0x7FFFFF00,
                               int(e.entries_index), int(e.entries_count))
        elif isinstance(e, RpfBinaryFileEntry):
            toc += archive._encode_binary_entry_header(e, size_by_id[id(e)], block_by_id[id(e)])
        elif isinstance(e, RpfResourceFileEntry):
            hdr = ResourceHeader(version=0, system_flags=e.system_flags.value,
                                 graphics_flags=e.graphics_flags.value)
            toc += archive._encode_resource_entry_header(e, size_by_id[id(e)], block_by_id[id(e)], hdr)
        else:  # pragma: no cover
            raise TypeError("unsupported RPF entry type %s" % type(e).__name__)
    if len(toc) != len(entries) * 16:
        raise RuntimeError("entry table size mismatch: %d vs %d" % (len(toc), len(entries) * 16))

    entries_out = bytes(toc)
    names_out = names
    if archive.encryption not in (RpfEncryption.NONE, RpfEncryption.OPEN):
        if archive.crypto is None:
            raise RuntimeError("encrypted archive has no crypto context")
        entries_out = crypto.encrypt_archive_table(
            entries_out, archive.encryption, archive_name=archive.name, archive_size=total)
        names_out = crypto.encrypt_archive_table(
            names, archive.encryption, archive_name=archive.name, archive_size=total)
        if len(entries_out) != len(toc) or len(names_out) != len(names):
            raise RuntimeError("table encryption changed the table length")
    data_start = ((16 + len(entries_out) + len(names_out) + 511) // 512) * 512

    source_path = archive._source_file
    if source_path is None:
        raise RuntimeError("archive has no source file for payload copying")
    with open(source_path, "rb") as src_fh, open(out_path, "wb") as out:
        out.write(b"\0" * data_start)
        for _e, block, n, src_off, repl in plan:
            if not n:
                continue
            out.seek(block * 512)
            if repl is not None:
                with open(repl, "rb") as rf:
                    _copy_stream(rf, out, n)
            else:
                src_fh.seek(src_off)
                _copy_stream(src_fh, out, n)
        out.seek(total - 1)
        out.write(b"\0")
        out.seek(0)
        encoded_names = (len(names_out)
                         | ((archive.name_shift & 7) << 28)
                         | (0x80000000 if archive.xcompressed else 0))
        out.write(struct.pack("<IIII", rpf7.MAGIC, len(entries), encoded_names,
                              int(archive.encryption)))
        out.write(entries_out)
        out.write(names_out)
        out.flush()


def _verify_rewritten(old_archive, new_path, crypto, replacements):
    """Compare a rewritten archive with its source: same entries, flags, stored bytes."""
    RpfArchive, RpfDirectoryEntry, _ = _backend()
    from fivefury.rpf import RpfBinaryFileEntry, RpfResourceFileEntry

    problems = []
    with RpfArchive.from_path(new_path, crypto=crypto) as new:
        if new.encryption != old_archive.encryption:
            problems.append("encryption changed %s -> %s"
                            % (old_archive.encryption.name, new.encryption.name))
        old_map = {e.full_path: e for e in old_archive._collect_entries()
                   if not isinstance(e, RpfDirectoryEntry)}
        new_map = {e.full_path: e for e in new._collect_entries()
                   if not isinstance(e, RpfDirectoryEntry)}
        if set(old_map) != set(new_map):
            problems.append("entry paths differ (%d -> %d)" % (len(old_map), len(new_map)))
        for path, e in old_map.items():
            f = new_map.get(path)
            if f is None:
                continue
            if type(e) is not type(f):
                problems.append("entry kind changed at %r" % path)
                continue
            if isinstance(e, RpfBinaryFileEntry):
                if e.is_encrypted != f.is_encrypted:
                    problems.append("entry encryption flag changed at %r" % path)
                if (e.file_size > 0) != (f.file_size > 0):
                    problems.append("entry compression form changed at %r" % path)
            elif isinstance(e, RpfResourceFileEntry):
                if (e.system_flags.value, e.graphics_flags.value) != (
                        f.system_flags.value, f.graphics_flags.value):
                    problems.append("resource flags changed at %r" % path)
                if e.is_encrypted != f.is_encrypted:
                    problems.append("entry encryption flag changed at %r" % path)
            h_new = hashlib.sha256(new.read_entry_raw(f)).hexdigest()
            if replacements and path in replacements:
                with open(replacements[path][0], "rb") as rf:
                    h_exp = hashlib.sha256(rf.read()).hexdigest()
                if h_new != h_exp:
                    problems.append("replacement payload differs at %r" % path)
            else:
                h_old = hashlib.sha256(old_archive.read_entry_raw(e)).hexdigest()
                if h_old != h_new:
                    problems.append("stored payload differs at %r" % path)
    return problems


def _rewrite_encrypted(src_path, name, recursive, crypto, work, depth):
    """Rewrite one encrypted archive compactly; returns (out_path, info)."""
    RpfArchive, RpfDirectoryEntry, _ = _backend()
    from fivefury.rpf import RpfBinaryFileEntry

    archive = RpfArchive.from_path(src_path, crypto=crypto)
    try:
        if archive.name != name:
            # The NG/AES table key is derived from the final file name.
            archive.name = name
        replacements = {}
        rebuilt = 0
        locked = 0
        if recursive and depth < 16:
            child_no = 0
            for e in list(archive.iter_entries()):
                if not (e.name_lower.endswith(".rpf") and isinstance(e, RpfBinaryFileEntry)):
                    continue
                if e.is_encrypted or e.file_size > 0:
                    # Deflated / entry-encrypted nested archives: leave untouched.
                    locked += 1
                    continue
                child_no += 1
                try:
                    child_bytes = archive.read_entry_bytes(e)
                    if len(child_bytes) < 16:
                        locked += 1
                        continue
                    child_enc = header_encryption(child_bytes[:16])
                    new_bytes = None
                    if child_enc in (rpf7.ENCRYPTED_AES, rpf7.ENCRYPTED_NG):
                        cwork = os.path.join(work, "d%d-c%d" % (depth, child_no))
                        os.makedirs(cwork, exist_ok=True)
                        cin = os.path.join(cwork, e.name)
                        with open(cin, "wb") as fh:
                            fh.write(child_bytes)
                        cout, cinfo = _rewrite_encrypted(cin, e.name, recursive, crypto, cwork, depth + 1)
                        if cinfo["after"] < len(child_bytes):
                            with open(cout, "rb") as fh:
                                new_bytes = fh.read()
                    else:
                        try:
                            nb, _st = rpf7.rebuild_bytes(child_bytes, recursive=recursive)
                        except Exception:                     # noqa: BLE001
                            nb = None
                        if nb is not None and len(nb) < len(child_bytes):
                            new_bytes = nb
                    if new_bytes is not None:
                        rep = os.path.join(work, "repl-d%d-%d.bin" % (depth, child_no))
                        with open(rep, "wb") as fh:
                            fh.write(new_bytes)
                        replacements[e.full_path] = (rep, len(new_bytes))
                        rebuilt += 1
                except Exception:                             # noqa: BLE001
                    locked += 1
                    continue
        outdir = os.path.join(work, "out-d%d" % depth)
        os.makedirs(outdir, exist_ok=True)
        out_path = os.path.join(outdir, name)
        _write_compact(archive, crypto, out_path, replacements)
        problems = _verify_rewritten(archive, out_path, crypto, replacements)
        if problems:
            raise RuntimeError("the rebuilt archive does not match the source: "
                               + "; ".join(problems[:6]))
        entries = archive._collect_entries()
        files = sum(1 for x in entries if not isinstance(x, RpfDirectoryEntry))
        info = {"after": os.path.getsize(out_path), "before": os.path.getsize(src_path),
                "entries": len(entries), "files": files, "children": rebuilt,
                "locked": locked, "depth": depth}
        return out_path, info
    finally:
        archive.close()


def defrag_file(path, out="", recursive=True, dry_run=False):
    """Defrag an encrypted (AES / NG) RPF7 archive, keeping its encryption.

    The archive-level encryption id is unchanged; entry-level encryption flags and
    the stored payload bytes are copied verbatim (only offsets/layout change).
    Nested plain or encrypted child archives are compacted recursively when
    ``recursive`` (deflated / entry-encrypted child entries are left untouched).
    The result is written under the target's final file name (the table key),
    verified by re-reading it (encryption, entry flags, stored-byte hashes) and
    only then replaces the target.  The source is not touched on any failure.
    """
    RpfArchive, RpfDirectoryEntry, _ = _backend()
    from fivefury.crypto import ensure_game_crypto

    crypto = ensure_game_crypto()
    src = os.path.abspath(os.fspath(path))
    target = os.path.abspath(os.fspath(out)) if out else src
    target_name = os.path.basename(target)
    before = os.path.getsize(src)
    archive = RpfArchive.from_path(src, crypto=crypto)
    try:
        entries = archive._collect_entries()
        files = sum(1 for e in entries if not isinstance(e, RpfDirectoryEntry))
        enc_name = encryption_name(archive)
        if dry_run:
            gap = _encrypted_gap(archive)
            return {"name": os.path.basename(src), "before": before,
                    "after": max(0, before - gap), "entries": len(entries),
                    "files": files, "children": 0, "locked": 0, "ms": 0,
                    "encryption": enc_name, "dry_run": True, "gap": gap,
                    "recursive": recursive}
    finally:
        archive.close()
    workdir = os.path.join(os.path.dirname(target) or ".", ".rpf-defrag-" + uuid.uuid4().hex[:12])
    os.makedirs(workdir)
    start = time.time()
    try:
        out_path, info = _rewrite_encrypted(src, target_name, recursive, crypto, workdir, 0)
        os.replace(out_path, target)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    info.update({"name": os.path.basename(src), "before": before,
                 "ms": int((time.time() - start) * 1000), "encryption": enc_name,
                 "dry_run": False, "recursive": recursive})
    return info
