"""Tests for rpf7.replace_bytes - swapping one entry without defragging the rest."""

import struct
import unittest

from gtav_asset_repair import rpf7

BLOCK = 512


def _rpf(entries, payloads):
    """Build a minimal unencrypted RPF7 in the same layout rebuild_bytes emits."""
    names = b""
    offsets = {}
    for entry in entries:
        offsets[entry["name"]] = len(names)
        names += entry["name"].encode("latin-1") + b"\0"
    header_len = 16 + len(entries) * 16 + len(names)
    first_block = (header_len + BLOCK - 1) // BLOCK
    cursor = first_block * BLOCK
    toc = bytearray()
    body = bytearray()
    for entry in entries:
        name_off = offsets[entry["name"]]
        if entry["kind"] == "dir":
            toc += struct.pack("<HHIII", name_off, 0, rpf7.DIR_MARK,
                               entry["index"], entry["count"])
            continue
        payload = payloads[entry["name"]]
        pad = (-cursor) % BLOCK
        if pad:
            body += b"\0" * pad
            cursor += pad
        block = cursor // BLOCK
        body += payload
        cursor += len(payload)
        if entry["kind"] == "file":
            toc += struct.pack("<QII", name_off | (block << 40), len(payload), 0)
        else:
            size24 = 0xFFFFFF if len(payload) >= 0xFFFFFF else len(payload)
            toc += struct.pack("<H", name_off) + size24.to_bytes(3, "little")
            toc += bytes((block & 0xFF, (block >> 8) & 0xFF,
                          ((block >> 16) & 0x7F) | 0x80))
            toc += struct.pack("<II", 0, 0)
    out = bytearray(struct.pack("<IIII", rpf7.MAGIC, len(entries), len(names), 0))
    out += toc + names
    out += b"\0" * (first_block * BLOCK - len(out))
    out += body
    return bytes(out)


def _entries():
    return [{"kind": "dir", "name": "root", "index": 1, "count": 4},
            {"kind": "file", "name": "a.bin"},
            {"kind": "res", "name": "r.res"},
            {"kind": "file", "name": "sub.rpf"},
            {"kind": "file", "name": "c.bin"}]


def _payloads():
    inner = _rpf([{"kind": "dir", "name": "sub", "index": 1, "count": 1},
                  {"kind": "file", "name": "x.bin"}],
                 {"x.bin": b"inner-old"})
    return {"a.bin": b"aaa", "r.res": b"RSC7" + b"r" * 10,
            "sub.rpf": inner, "c.bin": b"ccc"}


class ReplaceBytesTests(unittest.TestCase):
    def setUp(self):
        self.data = _rpf(_entries(), _payloads())

    def test_replaces_file_entry(self):
        out, _ = rpf7.replace_bytes(self.data, "a.bin", b"replacement-value")
        _, entries = rpf7.parse(out)
        walked = dict(rpf7.walk(entries))
        self.assertIn("a.bin", walked)
        self.assertEqual(rpf7.payload_bytes(out, walked["a.bin"]), b"replacement-value")
        self.assertEqual(rpf7.payload_bytes(out, walked["c.bin"]), b"ccc")
        self.assertEqual(rpf7.payload_bytes(out, walked["r.res"]),
                         _payloads()["r.res"])
        self.assertEqual(rpf7.verify(self.data, out), [])

    def test_replaces_res_entry(self):
        new_res = b"RSC7" + b"s" * 40
        out, _ = rpf7.replace_bytes(self.data, "r.res", new_res)
        _, entries = rpf7.parse(out)
        walked = dict(rpf7.walk(entries))
        self.assertEqual(rpf7.payload_bytes(out, walked["r.res"]), new_res)
        self.assertEqual(rpf7.payload_bytes(out, walked["a.bin"]), b"aaa")

    def test_replaces_entry_inside_nested_archive(self):
        out, _ = rpf7.replace_bytes(self.data, "sub.rpf/x.bin", b"inner-new")
        _, entries = rpf7.parse(out)
        walked = dict(rpf7.walk(entries))
        inner = rpf7.payload_bytes(out, walked["sub.rpf"])
        _, inner_entries = rpf7.parse(inner)
        inner_walked = dict(rpf7.walk(inner_entries))
        self.assertEqual(rpf7.payload_bytes(inner, inner_walked["x.bin"]), b"inner-new")
        # unrelated siblings keep their bytes
        self.assertEqual(rpf7.payload_bytes(out, walked["c.bin"]), b"ccc")

    def test_unknown_path_raises(self):
        with self.assertRaises(rpf7.Rpf7Error):
            rpf7.replace_bytes(self.data, "nope.bin", b"x")

    def test_directory_path_raises(self):
        with self.assertRaises(rpf7.Rpf7Error):
            rpf7.replace_bytes(self.data, "root", b"x")


if __name__ == "__main__":
    unittest.main()
