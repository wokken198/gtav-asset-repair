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
    return issues
