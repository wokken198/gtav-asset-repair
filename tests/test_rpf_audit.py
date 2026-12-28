"""Tests for rpf_audit - crash-signature checks that never write anything."""

import struct
import unittest
from unittest import mock

from gtav_asset_repair import rpf_audit

from tests.test_rpf7_replace import _rpf

# minimal standalone RSC7 header (magic + version + two flag words)
RSC7 = b"RSC7" + struct.pack("<III", 25, 0, 0)


def _entries(names):
    return [{"kind": "dir", "name": "root", "index": 1, "count": len(names)}] + [
        {"kind": kind, "name": name} for kind, name in names]


class AuditTests(unittest.TestCase):
    def test_healthy_archive_has_no_errors(self):
        data = _rpf(_entries([("res", "r.yed"), ("file", "a.ytd")]),
                    {"r.yed": RSC7, "a.ytd": RSC7})
        issues = rpf_audit.audit_bytes(data, "t.rpf")
        self.assertEqual([i for i in issues if i.level == "ERROR"], [])

    def test_marks_entry_without_rsc7_header_as_plain_storage(self):
        data = _rpf(_entries([("res", "cw.yed")]),
                    {"cw.yed": b"XX\x00\x00" + b"\x00" * 20})
        issues = rpf_audit.audit_bytes(data, "t.rpf")
        rules = [i.rule for i in issues if i.level == "INFO"]
        self.assertIn("PLAIN-STORAGE", rules)

    def test_marks_oversized_payload(self):
        data = bytearray(_rpf(_entries([("file", "huge.ytd")]), {"huge.ytd": RSC7}))
        # entry 1 is the file: claim 999 stored bytes while the payload is 16
        packed = struct.unpack_from("<Q", data, 16 + 16)[0]
        name_off = packed & 0xFFFF
        block = (packed >> 40) & 0xFFFFFF
        struct.pack_into("<Q", data, 16 + 16,
                         name_off | (999 << 16) | (block << 40))
        issues = rpf_audit.audit_bytes(bytes(data), "t.rpf")
        rules = [i.rule for i in issues if i.level == "ERROR"]
        self.assertIn("ENTRY-CORRUPT", rules)

    def test_reports_encrypted_archive_as_info(self):
        data = _rpf(_entries([("file", "a.bin")]), {"a.bin": b"abc"})
        data = data[:12] + struct.pack("<I", 0x0FFFFFF9) + data[16:]
        issues = rpf_audit.audit_bytes(data, "t.rpf")
        self.assertEqual([(i.level, i.rule) for i in issues],
                         [("INFO", "RPF-ENCRYPTED")])

    def test_deep_reports_unparsable_yed(self):
        data = _rpf(_entries([("res", "bad.yed")]), {"bad.yed": RSC7 + b"garbage"})
        issues = rpf_audit.audit_bytes(data, "t.rpf", deep=True)
        rules = [i.rule for i in issues if i.level == "ERROR"]
        self.assertIn("YED-BROKEN", rules)

    def test_deep_skips_healthy_non_yed_resources(self):
        data = _rpf(_entries([("res", "a.ytd")]), {"a.ytd": RSC7})
        issues = rpf_audit.audit_bytes(data, "t.rpf", deep=True)
        self.assertEqual([i for i in issues if i.level == "ERROR"], [])

    def _yft_issues(self, fake_yft, deep=True):
        data = _rpf(_entries([("res", "car.yft")]), {"car.yft": RSC7})
        with mock.patch.object(rpf_audit, "_yft_reader", lambda: lambda raw: fake_yft):
            return rpf_audit.audit_bytes(data, "t.rpf", deep=deep)

    def test_deep_yft_empty_octant_is_warning_with_consequence(self):
        fake = _FakeYft([_FakeChild(_FakeBound([0, 2, 2, 2, 2, 2, 2, 2], 2))])
        issues = self._yft_issues(fake)
        hits = [i for i in issues if i.rule == "YFT-OCTANT-EMPTY"]
        self.assertEqual([i.level for i in hits], ["WARN"])
        self.assertIn("possible consequence", hits[0].detail)
        self.assertIn("0xC0000005", hits[0].detail)
        self.assertIn("可能的后果", hits[0].detail_zh)
        self.assertIn("0xC0000005", hits[0].detail_zh)
        self.assertIn("子项 0", hits[0].detail_zh)
        for word in ("child", "undamaged", "octants", "possible consequence",
                     "phenomenon"):
            self.assertNotIn(word, hits[0].detail_zh)

    def test_deep_yft_without_octant_map_is_silent(self):
        issues = self._yft_issues(_FakeYft([_FakeChild(_NoMapBound())]))
        self.assertEqual(issues, [])

    def test_deep_yft_flags_out_of_range_octant_index(self):
        fake = _FakeYft([_FakeChild(_FakeBound([2, 2, 2, 2, 2, 2, 2, 2], 1))])
        issues = self._yft_issues(fake)
        hits = [i for i in issues if i.rule == "YFT-OCTANT-BADIDX"]
        self.assertEqual([i.level for i in hits], ["WARN"])
        self.assertIn("vertex_count 1", hits[0].detail)

    def test_deep_yft_without_physics_children_is_clean(self):
        self.assertEqual(self._yft_issues(_FakeYft([])), [])

    def test_malformed_octant_item_is_reported_not_raised(self):
        bound = _RawBound([["x"], [1], [1], [1], [1], [1], [1], [1]], 5)
        issues = self._yft_issues(_FakeYft([_FakeChild(bound)]))
        self.assertEqual([i.rule for i in issues if i.level == "WARN"], [])
        self.assertIn(("INFO", "YFT-UNREADABLE"),
                      [(i.level, i.rule) for i in issues])

    def test_none_vertex_count_is_reported_not_raised(self):
        issues = self._yft_issues(_FakeYft([_FakeChild(_FakeBound([1] * 8, None))]))
        self.assertEqual([i.rule for i in issues if i.level == "WARN"], [])
        self.assertIn(("INFO", "YFT-UNREADABLE"),
                      [(i.level, i.rule) for i in issues])

    def test_deep_yft_without_reader_is_info(self):
        data = _rpf(_entries([("res", "car.yft")]), {"car.yft": RSC7})
        with mock.patch.object(rpf_audit, "_yft_reader", lambda: None):
            issues = rpf_audit.audit_bytes(data, "t.rpf", deep=True)
        self.assertIn(("INFO", "YFT-NO-READER"), [(i.level, i.rule) for i in issues])

    def test_shallow_scan_does_not_parse_yft(self):
        data = _rpf(_entries([("res", "car.yft")]), {"car.yft": RSC7})
        with mock.patch.object(rpf_audit, "_yft_reader") as reader:
            issues = rpf_audit.audit_bytes(data, "t.rpf")
        reader.assert_not_called()
        self.assertEqual(issues, [])


class _FakeOctants:
    def __init__(self, counts):
        self.items = [list(range(count)) for count in counts]


class _FakeBound:
    def __init__(self, counts, vertex_count):
        self.octants = _FakeOctants(counts)
        self.vertex_count = vertex_count


class _FakeChild:
    def __init__(self, undamaged_bound=None, damaged_bound=None):
        self.undamaged_bound = undamaged_bound
        self.damaged_bound = damaged_bound


class _FakeYft:
    def __init__(self, children):
        self._children = children

    def physics_children(self):
        return list(self._children)


class _NoMapBound:
    octants = None
    vertex_count = 8


class _RawOctants:
    def __init__(self, items):
        self.items = items


class _RawBound:
    def __init__(self, items, vertex_count):
        self.octants = _RawOctants(items)
        self.vertex_count = vertex_count


class AuditPathTests(unittest.TestCase):
    """Encrypted archives are decrypted for diagnosis; gaps are reported per archive."""

    def setUp(self):
        import os
        import shutil
        import uuid

        base = os.path.join(os.path.dirname(__file__), "_tmp")
        os.makedirs(base, exist_ok=True)
        self.base = os.path.join(base, "rpf_audit_" + uuid.uuid4().hex[:8])
        os.makedirs(self.base)
        self.addCleanup(shutil.rmtree, self.base, True)

    def _archive(self, name, files, encryption=None):
        from gtav_asset_repair import rpf_ng  # noqa: F401 - adds the vendored fivefury path
        from fivefury.crypto import ensure_game_crypto
        from fivefury.rpf import RpfArchive, RpfEncryption

        kw = {"crypto": ensure_game_crypto()}
        if encryption is not None:
            kw["encryption"] = encryption
        a = RpfArchive.empty(name, **kw)
        for path, data in files.items():
            a.file(path, data)
        return a.to_bytes()

    def _ng(self, name, files):
        from gtav_asset_repair import rpf_ng  # noqa: F401 - adds the vendored fivefury path
        from fivefury.rpf import RpfEncryption
        return self._archive(name, files, RpfEncryption.NG)

    def _open(self, name, files):
        return self._archive(name, files)

    def _write(self, name, data):
        import os
        path = os.path.join(self.base, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_ng_archive_is_decrypted_and_audited(self):
        data = self._ng("ng.rpf", {"bad.yed": RSC7 + b"garbage"})
        path = self._write("ng.rpf", data)
        issues = rpf_audit.audit_path(path, deep=True)
        rules = [i.rule for i in issues]
        self.assertIn("YED-BROKEN", rules)
        self.assertIn("RPF-ENCRYPTED", rules)
        gaps = [i for i in issues if i.rule == "RPF-GAP"]
        self.assertEqual(len(gaps), 1)
        self.assertTrue(gaps[0].detail.startswith("gaps "), gaps[0].detail)
        self.assertEqual(rpf_audit.archive_file_count(path), 1)

    def test_nested_ng_child_is_pierced_from_ng_and_from_open_parent(self):
        child = self._ng("child.rpf", {"bad.yed": RSC7 + b"garbage"})
        ng_parent = self._ng("ngparent.rpf", {"sub/child.rpf": child})
        open_parent = self._open("openparent.rpf", {"sub/child.rpf": child})
        for fname, data in (("ngparent.rpf", ng_parent),
                            ("openparent.rpf", open_parent)):
            path = self._write(fname, data)
            issues = rpf_audit.audit_path(path, deep=True)
            rules = [i.rule for i in issues]
            self.assertIn("YED-BROKEN", rules, fname)
            self.assertIn("RPF-ENCRYPTED", rules, fname)
            gaps = [i for i in issues if i.rule == "RPF-GAP"]
            self.assertEqual(len(gaps), 2, (fname, [g.path for g in gaps]))
            self.assertIn("sub/child.rpf", [g.path for g in gaps], fname)
            self.assertEqual(rpf_audit.archive_file_count(path), 1)

    def test_default_scan_detects_toc_flags_mismatch_on_standalone_yft(self):
        import struct as _struct
        from gtav_asset_repair import rpf7

        data = bytearray(self._open("flags.rpf", {"car.yft": RSC7}))
        _enc, entries = rpf7.parse(bytes(data))
        idx = next(i for i, e in enumerate(entries) if e.get("name") == "car.yft")
        at = 16 + idx * 16
        old = _struct.unpack_from("<I", data, at + 8)[0]
        _struct.pack_into("<I", data, at + 8, old ^ 0x100)
        path = self._write("flags.rpf", bytes(data))
        for deep in (False, True):
            hits = [i for i in rpf_audit.audit_path(path, deep=deep)
                    if i.rule == "RES-FLAGS-MISMATCH"]
            self.assertEqual(len(hits), 1, deep)
            self.assertEqual(hits[0].level, "ERROR")
            self.assertIn("ERR_GEN_ZLIB_1", hits[0].detail)
        # The decrypted fivefury path (encrypted archives) uses the same rule.
        from types import SimpleNamespace
        from fivefury.rpf import RpfResourceFileEntry, RpfResourcePageFlags
        raw = b"RSC7" + _struct.pack("<III", 25, 0x100, 0)
        entry = RpfResourceFileEntry(
            name="car.yft", path="car.yft", file_size=len(raw),
            system_flags=RpfResourcePageFlags(0), graphics_flags=RpfResourcePageFlags(0))

        class _EncryptedArchiveStub:
            encryption = SimpleNamespace(name="NG")

            def iter_entries(self):
                return [entry]

            def read_entry_raw(self, item):
                return raw

            def _decrypt_entry_raw(self, item, data):
                return data

            def read_entry_standalone(self, item):
                return raw

        issues = rpf_audit._audit_fivefury(
            _EncryptedArchiveStub(), "car.yft", deep=False, gaps=False)
        self.assertEqual([i.rule for i in issues if i.rule == "RES-FLAGS-MISMATCH"],
                         ["RES-FLAGS-MISMATCH"])

    def test_plain_gap_report_counts_appended_holes(self):
        import re

        data = self._open("gap.rpf", {"a.txt": b"hello"})
        path = self._write("gap.rpf", data)
        base_gap = [i for i in rpf_audit.audit_path(path) if i.rule == "RPF-GAP"][0]
        n0 = int(re.search(r"gaps ([\d,]+) of", base_gap.detail).group(1).replace(",", ""))
        with open(path, "ab") as fh:
            fh.write(b"\0" * 4096)
        gap = [i for i in rpf_audit.audit_path(path) if i.rule == "RPF-GAP"][0]
        n1 = int(re.search(r"gaps ([\d,]+) of", gap.detail).group(1).replace(",", ""))
        self.assertEqual(n1 - n0, 4096)
        self.assertIn("%", gap.detail)
        self.assertIn("空隙", gap.detail_zh)
        self.assertIn("%", gap.detail_zh)


if __name__ == "__main__":
    unittest.main()
