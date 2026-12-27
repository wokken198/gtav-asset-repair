import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from gtav_asset_repair import lite, ytd, ytd_write  # noqa: E402


def entry(name="tex", width=2048, height=2048, mips=12, fmt="D3DFMT_DXT5", usage="",
          render_target=False):
    return lite.Entry(name=name, file=name + ".dds", width=width, height=height, mips=mips,
                      format=fmt, usage=usage, render_target=render_target)


class TargetSizeTest(unittest.TestCase):
    def test_under_min_side_is_untouched(self):
        for mode in lite.MODES:
            self.assertIsNone(lite.target_size(512, 512, mode, 1024))

    def test_exactly_min_side_is_eligible_for_cap(self):
        self.assertIsNone(lite.target_size(1024, 1024, "cap", 1024))
        self.assertEqual(lite.target_size(2048, 2048, "cap", 1024), (1024, 1024))

    def test_cap_only_shrinks_above_limit(self):
        self.assertIsNone(lite.target_size(2048, 1024, "cap", 2048))
        self.assertEqual(lite.target_size(4096, 2048, "cap", 2048), (2048, 1024))
        self.assertEqual(lite.target_size(3000, 1500, "cap", 2048), (2048, 1024))

    def test_tier_falls_to_the_next_lower_tier(self):
        self.assertEqual(lite.target_size(2000, 1000, "tier", 2048), (1536, 768))
        self.assertEqual(lite.target_size(3000, 1500, "tier", 2048), (2048, 1024))
        self.assertEqual(lite.target_size(1200, 600, "tier", 2048), (1024, 512))

    def test_tier_keeps_exact_tiers_and_only_rounds_down(self):
        self.assertIsNone(lite.target_size(1536, 768, "tier", 2048))
        self.assertIsNone(lite.target_size(2048, 1024, "tier", 2048))
        self.assertIsNone(lite.target_size(1024, 512, "tier", 2048))
        self.assertEqual(lite.target_size(1025, 512, "tier", 2048), (1024, 512))
        self.assertEqual(lite.target_size(1537, 768, "tier", 2048), (1536, 768))
        self.assertEqual(lite.target_size(2049, 1024, "tier", 2048), (2048, 1024))

    def test_sizes_stay_multiple_of_four(self):
        for width, height in ((4093, 2047), (1537, 777), (2049, 1023)):
            got = lite.target_size(width, height, "cap", 1024)
            self.assertEqual(got[0] % 4, 0)
            self.assertEqual(got[1] % 4, 0)


class PlanTest(unittest.TestCase):
    def test_small_textures_are_not_resized_but_agg_can_reformat(self):
        steps = lite.plan([entry(width=512, height=512)], "cap", 1024)
        self.assertTrue(steps[0].skip)
        self.assertIn("below", steps[0].reason)
        steps = lite.plan([entry(width=512, height=512, fmt="D3DFMT_DXT5", mips=10)], "agg", 1024,
                          pixels={"tex": (False, False)})
        self.assertFalse(steps[0].resize)
        self.assertTrue(steps[0].reformat)
        self.assertEqual(steps[0].new_format, "D3DFMT_DXT1")

    def test_resize_rebuilds_the_mip_chain(self):
        steps = lite.plan([entry(width=2048, height=2048, mips=12)], "cap", 1024)
        step = steps[0]
        self.assertEqual((step.new_width, step.new_height, step.new_mips), (1024, 1024, 9))

    def test_single_mip_stays_single(self):
        steps = lite.plan([entry(width=2048, height=2048, mips=1)], "cap", 1024)
        self.assertEqual(steps[0].new_mips, 1)

    def test_aggressive_uses_cap_rule(self):
        steps = lite.plan([entry(width=2048, height=2048, mips=12)], "agg", 2048)
        self.assertTrue(steps[0].skip)

    def test_normal_maps_keep_their_format(self):
        steps = lite.plan([entry(name="body_n", fmt="D3DFMT_DXT5")], "agg", 1024,
                          pixels={"body_n": (False, True)})
        self.assertFalse(steps[0].reformat)

    def test_uncompressed_becomes_dxt5(self):
        steps = lite.plan([entry(name="body", fmt="D3DFMT_A8R8G8B8")], "agg", 1024,
                          pixels={"body": (True, False)})
        self.assertEqual(steps[0].new_format, "D3DFMT_DXT5")

    def test_opaque_dxt5_becomes_dxt1(self):
        steps = lite.plan([entry(name="body", fmt="D3DFMT_DXT5")], "agg", 1024,
                          pixels={"body": (False, False)})
        self.assertEqual(steps[0].new_format, "D3DFMT_DXT1")

    def test_alpha_blocks_the_dxt1_swap(self):
        steps = lite.plan([entry(name="body", fmt="D3DFMT_DXT5")], "agg", 1024,
                          pixels={"body": (True, False)})
        self.assertFalse(steps[0].reformat)

    def test_spec_like_names_are_not_exempt(self):
        steps = lite.plan([entry(name="body_spec", fmt="D3DFMT_DXT5")], "agg", 1024,
                          pixels={"body_spec": (False, False)})
        self.assertTrue(steps[0].reformat)
        self.assertEqual(steps[0].new_format, "D3DFMT_DXT1")

    def test_uncompressed_opaque_becomes_bc1(self):
        steps = lite.plan([entry(name="body", fmt="D3DFMT_A8R8G8B8")], "agg", 1024,
                          pixels={"body": (False, False)})
        self.assertEqual(steps[0].new_format, "D3DFMT_DXT1")

    def test_uncompressed_normal_becomes_bc5(self):
        steps = lite.plan([entry(name="body_any", fmt="D3DFMT_A8R8G8B8", usage="NORMAL")],
                          "agg", 1024, pixels={"body_any": (False, False)})
        self.assertEqual(steps[0].new_format, "D3DFMT_ATI2")

    def test_uncompressed_grey_stays_three_channel(self):
        # Neutral grey colour maps still need G and B: BC4 turned lc500 and the
        # adder interior pure red.  A grey opaque map is BC1, never BC4.
        steps = lite.plan([entry(name="mask_any", fmt="D3DFMT_A8R8G8B8")], "agg", 1024,
                          pixels={"mask_any": (False, True)})
        self.assertEqual(steps[0].new_format, "D3DFMT_DXT1")

    def test_new_in_a_name_is_not_a_normal_map(self):
        # "leather_new_001" contains "_n" (the n of "new") and was sent to BC5
        # by the old substring hints although it is a DiffuseSampler map.
        steps = lite.plan([entry(name="leather_new_001", fmt="D3DFMT_A8R8G8B8")], "agg", 1024,
                          pixels={"leather_new_001": (False, False)})
        self.assertEqual(steps[0].new_format, "D3DFMT_DXT1")
        self.assertFalse(lite._is_normal(entry(name="leather_new_001", fmt="D3DFMT_A8R8G8B8")))

    def test_normal_name_is_matched_by_token_not_substring(self):
        for nm in ("body_n", "body_n_001", "uppr_normal_001_mb1", "tire_nrml",
                   "mirror_bump", "normal_bump"):
            self.assertTrue(lite._is_normal(entry(name=nm, fmt="D3DFMT_A8R8G8B8")), nm)
        for nm in ("body", "leather_new_001", "carpet_new_001w", "new_spec"):
            self.assertFalse(lite._is_normal(entry(name=nm, fmt="D3DFMT_A8R8G8B8")), nm)

    def test_normal_with_alpha_keeps_its_format(self):
        # BC5 has no alpha channel: a normal map that carries alpha must not be
        # converted (6 lexlfa10 normal maps had real alpha in the baseline).
        steps = lite.plan([entry(name="body_n", fmt="D3DFMT_A8R8G8B8")], "agg", 1024,
                          pixels={"body_n": (True, False)})
        self.assertFalse(steps[0].reformat)

    def test_script_rt_is_never_reformatted(self):
        steps = lite.plan([entry(name="script_rt_dials_x", width=1024, height=512,
                                 fmt="D3DFMT_A8R8G8B8")], "agg", 1024,
                          pixels={"script_rt_dials_x": (True, False)})
        self.assertFalse(steps[0].reformat)

    def test_render_target_flag_keeps_its_format(self):
        # 2026-12-27 root cause: the gen9 render-target descriptor bit (0x20).
        # The same 657x184 1-mip BC1 payload crashed with the bit and did not
        # crash with only that bit cleared (R0 vs R7); the name is irrelevant.
        name = "123 456"  # an arbitrary modder-chosen name
        steps = lite.plan([entry(name=name, width=657, height=184, mips=1,
                                 fmt="D3DFMT_A8R8G8B8", render_target=True)],
                          "agg", 1024, pixels={name: (False, False)})
        self.assertTrue(steps[0].skip)
        self.assertFalse(steps[0].reformat)
        self.assertEqual(steps[0].new_format, "D3DFMT_A8R8G8B8")

    def test_instrument_cluster_name_without_the_flag_is_converted(self):
        # Detection uses the descriptor flag; the texture name is irrelevant.
        name = "2016-Cadillac-ATS-V-instrument-cluster"
        steps = lite.plan([entry(name=name, width=657, height=184, mips=1,
                                 fmt="D3DFMT_A8R8G8B8")], "agg", 1024,
                          pixels={name: (False, False)})
        self.assertFalse(steps[0].skip)
        self.assertTrue(steps[0].reformat)
        self.assertEqual(steps[0].new_format, "D3DFMT_DXT1")

    def test_cap_mode_resizes_render_targets_and_keeps_their_format(self):
        steps = lite.plan([entry(name="123 456", width=2048, height=2048,
                                 fmt="D3DFMT_A8R8G8B8", render_target=True)],
                          "cap", 1024)
        self.assertFalse(steps[0].skip)
        self.assertTrue(steps[0].resize)
        self.assertEqual(steps[0].new_width, 1024)
        self.assertFalse(steps[0].reformat)

    def test_already_compressed_stays(self):
        for fmt in ("D3DFMT_BC7", "D3DFMT_ATI2", "D3DFMT_ATI1"):
            steps = lite.plan([entry(name="body", fmt=fmt)], "agg", 1024,
                              pixels={"body": (True, False)})
            self.assertFalse(steps[0].reformat)


class TexBytesTest(unittest.TestCase):
    def test_uncompressed_counts_bytes_per_pixel(self):
        # 1024x1024 A8R8G8B8 with the full 11 levels: 4 bytes per pixel.  The old
        # block formula returned 16x less, which made every conversion look like
        # growth in the Analyze report.
        self.assertEqual(lite.tex_bytes(1024, 1024, "D3DFMT_A8R8G8B8", 11), 5592404)
        self.assertEqual(lite.tex_bytes(1024, 1024, "A8R8G8B8", 11), 5592404)
        self.assertEqual(lite.tex_bytes(32, 32, "A8", 1), 1024)

    def test_block_formats_use_their_block_size(self):
        self.assertEqual(lite.tex_bytes(1024, 1024, "BC7", 11), 1398128)
        self.assertEqual(lite.tex_bytes(1024, 1024, "D3DFMT_BC7", 11), 1398128)
        self.assertEqual(lite.tex_bytes(512, 512, "D3DFMT_DXT5", 10), 349552)
        self.assertEqual(lite.tex_bytes(512, 512, "BC4", 10), 174776)

    def test_format_name_aliases_agree(self):
        for names in (("D3DFMT_DXT1", "BC1", "BC1_UNORM", "DXT1"),
                      ("D3DFMT_ATI2", "BC5", "BC5U", "ATI2"),
                      ("D3DFMT_ATI1", "BC4", "BC4U", "ATI1")):
            values = {lite.tex_bytes(256, 128, name, 9) for name in names}
            self.assertEqual(len(values), 1, names)

    def test_block_rows_round_up_like_the_gpu(self):
        self.assertEqual(lite.tex_bytes(4, 4, "DXT5", 1), 16)
        self.assertEqual(lite.tex_bytes(5, 5, "DXT5", 1), 64)

    def test_uncompressed_to_bc3_shrinks_the_total(self):
        steps = lite.plan([entry(name="body", fmt="D3DFMT_A8R8G8B8", width=1024, height=1024,
                                  mips=11)], "agg", 1024, pixels={"body": (True, False)})
        before, after = lite.totals(steps)
        self.assertLess(after, before)


def _dds_header(fourcc):
    header = bytearray(128)
    header[0:4] = b"DDS "
    struct.pack_into("<I", header, 4, 124)
    struct.pack_into("<I", header, 12, 8)      # height
    struct.pack_into("<I", header, 16, 8)      # width
    struct.pack_into("<I", header, 28, 1)      # mip count
    struct.pack_into("<I", header, 80, 0x4)    # DDPF_FOURCC
    header[84:88] = fourcc
    return bytes(header)


class ReadDdsFourCCTest(unittest.TestCase):
    def test_texconv_bc4u_bc5u_aliases(self):
        from gtav_asset_repair import ytd_write
        for fourcc, expected in ((b"BC4U", "BC4"), (b"BC5U", "BC5"), (b"ATI1", "BC4"),
                                 (b"ATI2", "BC5")):
            fh = tempfile.NamedTemporaryFile(suffix=".dds", delete=False)
            fh.write(_dds_header(fourcc) + b"\0" * 64)
            fh.close()
            self.addCleanup(os.unlink, fh.name)
            width, height, mips, fmt, payload = ytd_write.read_dds(fh.name)
            self.assertEqual((width, height, mips), (8, 8, 1))
            self.assertEqual(fmt.name, expected, fourcc)
            self.assertEqual(len(payload), 64)


class ReportHeaderTest(unittest.TestCase):
    def test_inplace_report_uses_the_size_sampled_before_the_write(self):
        steps = lite.plan([entry(name="body", fmt="D3DFMT_A8R8G8B8", width=1024, height=1024,
                                  mips=11)], "agg", 1024, pixels={"body": (True, False)})
        fh = tempfile.NamedTemporaryFile(suffix=".ytd", delete=False)
        fh.write(b"\0" * 1048576)
        fh.close()
        self.addCleanup(os.unlink, fh.name)
        text = lite.report_header(steps, fh.name, fh.name, before_file=2097152)
        line = next(l for l in text.splitlines() if l.startswith("file"))
        self.assertIn("2.0 MB", line)
        self.assertIn("1.0 MB", line)
        self.assertIn("-50%", line)


class RenderTargetFlagFileTest(unittest.TestCase):
    """The gen9 0x20 descriptor bit is read from the file and survives a save."""

    def _flagged_ytd(self, folder):
        y = ytd_write._y()
        texture = y.Texture.from_raw(bytes(4 * 4 * 4), 4, 4,
                                     y.TextureFormat.A8R8G8B8, 1, name="123 456")
        base = os.path.join(folder, "base.ytd")
        ytd_write.save(y.Ytd(textures=[texture], game="gta5_enhanced"), base)
        with open(base, "rb") as fh:
            raw = fh.read()
        original = ytd_write.dump_headers

        def flagged_headers(data):
            hints = original(data)
            hints["123 456"]["dflags"] |= 0x20
            return hints

        ytd_write.dump_headers = flagged_headers
        try:
            out = os.path.join(folder, "flagged.ytd")
            ytd_write.save(y.read_ytd(raw), out, source=raw)
        finally:
            ytd_write.dump_headers = original
        return out

    def test_inspect_and_export_read_the_flag_and_save_keeps_it(self):
        # A directory under tests/_tmp; a freshly mkdtemp'd folder under the
        # DSH TEMP can stall fivefury's NamedTemporaryFile on this host.
        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp", "flagtest")
        os.makedirs(folder, exist_ok=True)
        self.addCleanup(shutil.rmtree, folder, True)
        path = self._flagged_ytd(folder)
        info = ytd.inspect([path])[0]
        self.assertTrue(info.textures[0].render_target)
        self.assertTrue(info.textures[0].mips_ok)

        tex_dir = os.path.join(folder, "tex")
        os.makedirs(tex_dir)
        dictionary, raw, entries = lite.export_native(path, tex_dir)
        self.assertTrue(entries[0].render_target)
        steps = lite.plan(entries, "agg", 1024, pixels={"123 456": (True, False)})
        self.assertTrue(steps[0].skip)
        self.assertFalse(steps[0].reformat)

        out = os.path.join(folder, "resaved.ytd")
        lite.pack_native(dictionary, raw, tex_dir, out, [])
        self.assertTrue(ytd.inspect([out])[0].textures[0].render_target)


class ProbePixelsTest(unittest.TestCase):
    """probe_pixels must read alpha at full resolution (no 128 px thumbnail)."""

    def _probe(self, im):
        # mkstemp creates the file itself; a freshly mkdtemp()'d subdirectory is
        # not writable under some sandboxes.
        fd, png = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        self.addCleanup(os.unlink, png)
        im.save(png)
        dds = png[:-4] + ".dds"

        def fake_decode(png_dir, files, texconv):
            return None

        with mock.patch.object(lite.dds, "decode", fake_decode):
            return lite.probe_pixels(dds, os.path.dirname(png), "")

    def test_a_single_alpha_254_pixel_is_seen(self):
        from PIL import Image
        im = Image.new("RGBA", (256, 256), (40, 40, 40, 255))
        im.putpixel((0, 0), (40, 40, 40, 254))
        alpha_used, gray = self._probe(im)
        self.assertTrue(alpha_used)
        self.assertTrue(gray)

    def test_opaque_is_not_alpha_used(self):
        from PIL import Image
        im = Image.new("RGBA", (64, 64), (40, 40, 40, 255))
        alpha_used, gray = self._probe(im)
        self.assertFalse(alpha_used)
        self.assertTrue(gray)


if __name__ == "__main__":
    unittest.main()
