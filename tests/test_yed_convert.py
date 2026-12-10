"""Gen8 -> Gen9 expression dictionaries (.yed).

Ground truth: the shipped gen9 expressions.rpf stores the gen9 vtable addresses
(dictionary 0x40700198, expressions 0x4074F320); a gen8 .yed stores the gen8
ones (0x40573560 / 0x405A3558) and crashes the gen9 engine.  The upgrade only
rewrites those two pointers around the unchanged data layout.
"""
import contextlib
import importlib
import io
import os
import struct
import tempfile
import unittest

from gtav_asset_repair import gen8to9

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN9_SAMPLE = os.path.normpath(
    os.path.join(ROOT, "..", "素材不要动", "yed_ingane_gen9", "ambient.yed"))


def _reader():
    gen8to9._ytdmod._load_reader()          # puts vendor/ on sys.path
    return (importlib.import_module("fivefury.yed"),
            importlib.import_module("fivefury.resource"))


class ConvertYedTests(unittest.TestCase):
    def setUp(self):
        if not os.path.exists(GEN9_SAMPLE):
            self.skipTest("sample yed missing: " + GEN9_SAMPLE)
        with open(GEN9_SAMPLE, "rb") as handle:
            self.raw = handle.read()

    def test_convert_file_leaves_gen9_untouched(self):
        dst = os.path.join(ROOT, "tests", "_yed_probe_ambient.yed")
        try:
            result = gen8to9.convert_file(GEN9_SAMPLE, dst)
            self.assertEqual(result.action, "copied")
            with open(dst, "rb") as handle:
                self.assertEqual(handle.read(), self.raw)
        finally:
            if os.path.exists(dst):
                os.remove(dst)

    def test_gen8_vtables_are_raised_to_gen9(self):
        yed, resource = _reader()
        doc = yed.read_yed(self.raw)
        system = bytearray(doc.system_data)
        struct.pack_into("<I", system, 0, 0x40573560)
        for expression in doc.dictionary.expressions:
            struct.pack_into("<I", system, expression.offset, 0x405A3558)
        gen8 = resource.build_rsc7(bytes(system), version=doc.version,
                                   graphics_data=doc.graphics_data,
                                   system_flags=doc.system_flags,
                                   graphics_flags=doc.graphics_flags)
        out, action, _note = gen8to9.convert_bytes(gen8, "ambient.yed")
        self.assertEqual(action, "converted")
        back = yed.read_yed(out)
        vfts = {back.dictionary.file_vft} | {e.vft for e in back.dictionary.expressions}
        self.assertTrue({0x40700198, 0x4074F320}.issuperset(vfts))
        self.assertEqual(gen8to9.readback_yed_problems(gen8, out), [])

    def test_foreign_data_is_rejected(self):
        with self.assertRaises(gen8to9.UnsupportedResource):
            gen8to9.convert_bytes(b"not a resource", "x.yed")

    def test_single_file_cli_accepts_a_yed(self):
        """gen8to9 <file>.yed <out> used to be rejected as 'not a GTA resource'."""
        from gtav_asset_repair import cli
        dst = os.path.join(ROOT, "tests", "_yed_cli_single.yed")
        try:
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                code = cli.main(["gen8to9", GEN9_SAMPLE, dst])
            self.assertEqual(code, 0, buf.getvalue())
            self.assertTrue(os.path.isfile(dst))
            with open(dst, "rb") as handle:
                self.assertEqual(handle.read(), self.raw)
        finally:
            if os.path.exists(dst):
                os.remove(dst)


if __name__ == "__main__":
    unittest.main()
