"""Tests for rpf_audit - crash-signature checks that never write anything."""

import struct
import unittest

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


if __name__ == "__main__":
    unittest.main()
