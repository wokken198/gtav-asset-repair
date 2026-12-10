# Copyright (c) 2026 wokken198
# MIT licensed: see LICENSE.

import os
import tempfile
import unittest

from gtav_asset_repair.ped_detail import detail, shoe_channels
from gtav_asset_repair.shoe_audio import ShoeRow


class ShoeChannelRules(unittest.TestCase):
    """lowr wins; uppr is the fallback only without lowr; feet last."""

    def test_lowr_wins(self):
        rows = [ShoeRow(3, 0, 3), ShoeRow(4, 0, 4), ShoeRow(6, 0, 6)]
        ch = shoe_channels(rows)
        self.assertEqual(ch["channel"], "lowr")
        self.assertEqual([r.slot for r in ch["rows"]], [4])

    def test_uppr_fallback_without_lowr(self):
        rows = [ShoeRow(3, 0, 3), ShoeRow(6, 0, 6)]
        ch = shoe_channels(rows)
        self.assertEqual(ch["channel"], "uppr")
        self.assertEqual([r.slot for r in ch["rows"]], [3])

    def test_feet_last(self):
        ch = shoe_channels([ShoeRow(6, 0, 6)])
        self.assertEqual(ch["channel"], "feet")

    def test_no_channel(self):
        self.assertEqual(shoe_channels([])["channel"], "")


class DetailReadsPair(unittest.TestCase):
    def test_missing_files_reported(self):
        d = detail("x", os.path.join(tempfile.gettempdir(), "no.ydd"),
                   os.path.join(tempfile.gettempdir(), "no.ymt"))
        self.assertEqual(d["advice"], "error")
        self.assertTrue(d["problems"])

    def test_advice_values_sane(self):
        d = detail("x", os.path.join(tempfile.gettempdir(), "no.ydd"),
                   os.path.join(tempfile.gettempdir(), "no.ymt"))
        self.assertIn(d["advice"], ("ok", "fix", "align", "error"))


if __name__ == "__main__":
    unittest.main()
