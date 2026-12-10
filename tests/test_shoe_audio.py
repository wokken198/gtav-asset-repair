"""Shoe (footstep) hashes in ``ped.ymt``: enum identity, audit rules, safe writes.

The values live in ``compInfos`` rows (``0xFC507D28``). Vanilla writes them on
``lowr``/``feet`` rows only -- see ``shoe_audio.py`` for where that was measured.
No binary fixture is needed: the reader is stubbed with the same shape fivefury
returns (a ``content`` dict holding a ``compInfos`` list).
"""

import copy
import os
import shutil
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from gtav_asset_repair import ped, settings, shoe_audio  # noqa: E402

COMP = ped._CI_COMP
DRAWBL = ped._CI_DRAWBL
TMP = os.path.join(HERE, "_tmp")


def _joaat(text: str) -> int:
    """GTA's lowercase joaat (seed 0), the one that names these enums."""
    h = 0
    for ch in text.lower().encode("ascii"):
        h = (h + ch) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h + (h << 15)) & 0xFFFFFFFF
    return h


def _row(comp, drawbl, shoe=shoe_audio.AUDIO_NONE, cloth=shoe_audio.AUDIO_NONE):
    return {COMP: comp, DRAWBL: drawbl, shoe_audio.SHOE_FIELD: shoe,
            shoe_audio.CLOTH_FIELD: cloth}


class FakePedReader:
    """Stand-in for ``ped._reader()`` that keeps the ymt tree in memory."""

    def __init__(self, content, save_hook=None):
        self.content = copy.deepcopy(content)
        self.saved = {}
        self.save_hook = save_hook

    def read_yd(self, path):
        raise AssertionError("read_yd is not used by shoe_audio")

    def read_ymt(self, path):
        tree = self.saved.get(path, self.content)
        return SimpleNamespace(content=copy.deepcopy(tree), meta=SimpleNamespace(root_value=None))

    def save_ymt(self, archive, path):
        tree = copy.deepcopy(archive.content)
        if self.save_hook is not None:
            self.save_hook(tree)
        self.saved[path] = tree
        if path.endswith(".new"):  # apply_set_shoe renames this file into place
            self.saved[path[:-4]] = copy.deepcopy(tree)
        with open(path, "wb") as fh:
            fh.write(b"fake-ymt")


def _reader_patch(fake):
    return mock.patch.object(ped, "_reader", return_value=(fake.read_yd, fake.read_ymt,
                                                           fake.save_ymt))


class EnumTests(unittest.TestCase):
    def test_every_shoe_enum_is_its_joaat(self):
        for name, value in shoe_audio.SHOE_TYPES.items():
            self.assertEqual(_joaat(name), value, name)

    def test_cloth_names_are_joaats_too(self):
        for value, name in shoe_audio._CLOTH_NAMES.items():
            self.assertEqual(_joaat(name), value, name)

    def test_parse_shoe_forms(self):
        self.assertEqual(shoe_audio.parse_shoe("shoe_heels"), 0x7735E17F)
        self.assertEqual(shoe_audio.parse_shoe("heels"), 0x7735E17F)
        self.assertEqual(shoe_audio.parse_shoe("0x7735E17F"), 0x7735E17F)
        self.assertEqual(shoe_audio.parse_shoe("2000019839"), 0x7735E17F)
        self.assertEqual(shoe_audio.parse_shoe("none"), shoe_audio.AUDIO_NONE)
        with self.assertRaises(ValueError):
            shoe_audio.parse_shoe("shoe_rocket")

    def test_names(self):
        self.assertEqual(shoe_audio.shoe_name(0x3D857DBD), "shoe_heavy_boots")
        self.assertEqual(shoe_audio.shoe_name(shoe_audio.AUDIO_NONE), "none")
        self.assertEqual(shoe_audio.shoe_name(0x12345678), "0x12345678")
        self.assertEqual(shoe_audio.cloth_name(4176749571), "cloth_lower_pants_denim")


class AuditTests(unittest.TestCase):
    def test_rows_are_read_verbatim(self):
        fake = FakePedReader({"compInfos": [
            _row(4, 0, 0x7735E17F, 4176749571),
            _row(6, 1),
        ]})
        with _reader_patch(fake):
            rows = shoe_audio.read_shoe_rows("x.ymt")
        self.assertEqual([(r.comp, r.drawbl, r.slot) for r in rows], [(4, 0, 4), (6, 1, 6)])
        self.assertEqual(rows[0].shoe_name, "shoe_heels")
        self.assertEqual(rows[0].cloth_name, "cloth_lower_pants_denim")
        self.assertTrue(rows[0].is_shoe_slot)

    def test_shoe_hash_outside_lowr_feet_is_a_problem(self):
        fake = FakePedReader({"compInfos": [_row(3, 0, 0xC6396A50)]})
        with _reader_patch(fake):
            report = shoe_audio.audit_shoe("x.ymt")
        self.assertTrue(any("outside lowr/feet" in p for p in report.problems))
        self.assertTrue(report.notes)  # and none on a lowr/feet row

    def test_unknown_hash_is_a_problem(self):
        fake = FakePedReader({"compInfos": [_row(4, 0, 0x12345678)]})
        with _reader_patch(fake):
            report = shoe_audio.audit_shoe("x.ymt")
        self.assertTrue(any("unknown shoe hash" in p for p in report.problems))

    def test_healthy_ped_has_no_problems(self):
        fake = FakePedReader({"compInfos": [_row(4, 0, 0x7735E17F), _row(6, 0)]})
        with _reader_patch(fake):
            report = shoe_audio.audit_shoe("x.ymt")
        self.assertEqual(report.problems, [])
        self.assertEqual(report.notes, [])
        self.assertEqual([r.slot_name for r in report.shoe_rows], ["lowr"])


class PlanApplyTests(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.join(TMP, "shoe_audio")
        os.makedirs(self.dir, exist_ok=True)
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "ped.ymt")
        with open(self.path, "wb") as fh:
            fh.write(b"\x00")  # the fake reader ignores the bytes

    def _run(self, fake, shoe, targets=None, backup=True):
        with _reader_patch(fake):
            return shoe_audio.apply_set_shoe(self.path, shoe, targets, backup=backup)

    def test_plan_skips_rows_already_correct(self):
        fake = FakePedReader({"compInfos": [_row(4, 0, 0x7735E17F), _row(6, 0)]})
        with _reader_patch(fake):
            plan = shoe_audio.plan_set_shoe(self.path, 0x7735E17F)
        self.assertEqual([(r.comp, r.drawbl) for r in plan], [(6, 0)])

    def test_apply_writes_only_the_target_row(self):
        fake = FakePedReader({"compInfos": [_row(4, 0), _row(4, 1), _row(6, 0)]})
        changes = self._run(fake, 0x7735E17F, targets=[(4, 1)])
        self.assertEqual(len(changes), 1)
        self.assertIn("shoe_heels", changes[0])
        tree = fake.saved[self.path]["compInfos"]
        self.assertEqual([r[shoe_audio.SHOE_FIELD] for r in tree],
                         [shoe_audio.AUDIO_NONE, 0x7735E17F, shoe_audio.AUDIO_NONE])
        self.assertTrue(os.path.exists(self.path + ".bak"))

    def test_apply_without_targets_touches_every_lowr_feet_row(self):
        fake = FakePedReader({"compInfos": [_row(3, 0), _row(4, 0), _row(6, 0)]})
        changes = self._run(fake, 0x7735E17F)
        self.assertEqual(len(changes), 2)
        tree = fake.saved[self.path]["compInfos"]
        self.assertEqual(tree[0][shoe_audio.SHOE_FIELD], shoe_audio.AUDIO_NONE)
        self.assertEqual(tree[1][shoe_audio.SHOE_FIELD], 0x7735E17F)
        self.assertEqual(tree[2][shoe_audio.SHOE_FIELD], 0x7735E17F)

    def test_nothing_to_do_writes_nothing(self):
        fake = FakePedReader({"compInfos": [_row(4, 0, 0x7735E17F)]})
        changes = self._run(fake, 0x7735E17F)
        self.assertEqual(changes, [])
        self.assertEqual(fake.saved, {})
        self.assertFalse(os.path.exists(self.path + ".bak"))

    def test_failed_readback_keeps_the_original(self):
        def sabotage(tree):
            tree["compInfos"][0][shoe_audio.SHOE_FIELD] = shoe_audio.AUDIO_NONE

        fake = FakePedReader({"compInfos": [_row(4, 0)]}, save_hook=sabotage)
        with self.assertRaises(RuntimeError):
            self._run(fake, 0x7735E17F)
        self.assertFalse(os.path.exists(self.path + ".new"))
        self.assertFalse(os.path.exists(self.path + ".bak"))

    def test_side_change_is_rejected(self):
        def bump_cloth(tree):
            tree["compInfos"][0][shoe_audio.CLOTH_FIELD] = 12345

        fake = FakePedReader({"compInfos": [_row(4, 0)]}, save_hook=bump_cloth)
        with self.assertRaises(RuntimeError):
            self._run(fake, 0x7735E17F)
        self.assertFalse(os.path.exists(self.path + ".bak"))

    def test_backup_is_not_overwritten(self):
        fake = FakePedReader({"compInfos": [_row(4, 0)]})
        with open(self.path + ".bak", "wb") as fh:
            fh.write(b"old-bak")
        with mock.patch.object(settings, "keep_bak", return_value=True):
            self._run(fake, 0x7735E17F)
        with open(self.path + ".bak", "rb") as fh:
            self.assertEqual(fh.read(), b"old-bak")


if __name__ == "__main__":
    unittest.main()
