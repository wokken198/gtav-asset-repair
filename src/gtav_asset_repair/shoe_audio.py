# Copyright (c) 2026 wokken198
# MIT licensed: see LICENSE.

"""Shoe (footstep) audio in a ped ``.ymt``: audit and repair.

Where the value lives
---------------------
``CPedVariationInfo.compInfos`` rows carry two audio hashes.  Measured on the 41
vanilla ``a_f_y_*`` peds (gen9) and on the addon peds in ``addonped ymt``:

* ``0xFC507D28`` (``pedXml_audioID2``) is the *shoe* hash.  Vanilla writes a
  ``shoe_*`` value on its ``lowr`` rows (and on ``feet`` rows for a few peds)
  and ``0x1D632BA1`` everywhere else.  Example: ``a_f_y_business_01.lowr`` =
  ``shoe_heels``; ``a_f_y_genhot_01.lowr#1`` = ``shoe_rubber_boots``.
* ``0x2FD08CEF`` (``pedXml_audioID``) is the *cloth* hash (``cloth_*``), e.g.
  ``2b`` lowr#0 = ``cloth_lower_pants_denim`` while its shoe hash is
  ``shoe_heavy_boots``.  It is reported for context and never written here.

``0x1D632BA1`` is the "no audio" value vanilla uses on every non-shoe row; a
zero would not be a valid enum, so an audit treats zero as unknown too.

The enum values come from CodeWalker's ``MetaNames.cs`` (the ``ped.ymt's
hashes`` block credited to Siprus).  ``joaat`` reproduces all of them, which is
what ``test_shoe_audio`` checks.
"""
from __future__ import annotations

import copy
import os
import shutil
from dataclasses import dataclass, field

from . import ped as pedmod
from . import settings

# compInfos row fields. The binary reader exposes the schema hashes verbatim.
SHOE_FIELD = "0xFC507D28"      # pedXml_audioID2
CLOTH_FIELD = "0x2FD08CEF"     # pedXml_audioID
AUDIO_NONE = 0x1D632BA1        # vanilla's "no audio" value; 0 is treated as unknown
SHOE_SLOTS = (4, 6)            # lowr, feet -- where vanilla stores the shoe hash

# CodeWalker MetaNames.cs "more ped.ymt's hashes from Siprus".
SHOE_TYPES: dict[str, int] = {
    "shoe_barefoot": 0x571BA0CC,
    "shoe_cowboy_boots": 0xA945901C,
    "shoe_dress_shoes": 0xBEBB4F46,
    "shoe_flip_flops": 0x7ACB75CC,
    "shoe_golf_shoes": 0xA945BA50,
    "shoe_heavy_boots": 0x3D857DBD,
    "shoe_heels": 0x7735E17F,
    "shoe_high_heels": 0xEA2B54C0,
    "shoe_normal_heels": 0xEAAC369D,
    "shoe_rubber": 0xDEC15E40,
    "shoe_rubber_boots": 0xBE6F6E26,
    "shoe_scuba_flippers": 0x16943A58,
    "shoe_trainers": 0xC6396A50,
}
_SHOE_NAMES = {value: name for name, value in SHOE_TYPES.items()}


def shoe_name(value: int) -> str:
    """Enum name for a shoe hash, ``none`` for 0x1D632BA1, hex otherwise."""
    if value == AUDIO_NONE:
        return "none"
    return _SHOE_NAMES.get(value, "0x%08X" % value)


_CLOTH_NAMES = {
    1069599825: "cloth_backpack", 4078855526: "cloth_ballistic", 4133108633: "cloth_cop_belt",
    4065623745: "cloth_gas_mask", 4153104635: "cloth_heavy_bag",
    1980356687: "cloth_lower_ballistic", 1628659471: "cloth_lower_bare",
    1540859016: "cloth_lower_cop", 1141160746: "cloth_lower_cotton",
    4088613522: "cloth_lower_extreme", 1406591853: "cloth_lower_fireman",
    3327176319: "cloth_lower_leather", 4176749571: "cloth_lower_pants_denim",
    529572143: "cloth_lower_pants_leather", 3685853881: "cloth_lower_pants_suit",
    879250969: "cloth_lower_pants_tight", 3301429444: "cloth_lower_shorts",
    421389060: "cloth_lower_skirt_long", 710005800: "cloth_lower_skirt_short",
    291450192: "cloth_lower_swat", 1695056885: "cloth_lower_waterproof",
    3513212182: "cloth_rappel_parachute", 861851786: "cloth_scuba",
    2531067209: "cloth_tool_belt", 2291900169: "cloth_upper_alien",
    3295203851: "cloth_upper_ballistic", 1870774092: "cloth_upper_bare",
    3629254153: "cloth_upper_bikini_top", 1946563223: "cloth_upper_coat_scientist",
    2483445690: "cloth_upper_cop", 1515519271: "cloth_upper_cop_vest",
    830866350: "cloth_upper_cotton", 669860574: "cloth_upper_fireman",
    4008082313: "cloth_upper_jacket_cotton", 1106508751: "cloth_upper_jacket_leather",
    2884411436: "cloth_upper_jacket_puffy", 979848852: "cloth_upper_jacket_suit",
    401172640: "cloth_upper_leather", 3934084272: "cloth_upper_shirt_cotton_heavy",
    176526946: "cloth_upper_shirt_cotton_lite", 67091042: "cloth_upper_shirt_leather",
    1237088534: "cloth_upper_shirt_tee", 1018641360: "cloth_upper_spacesuit",
    2783390651: "cloth_upper_swat", 3189514483: "cloth_upper_sweater",
    3748562816: "cloth_upper_waterproof",
}


def cloth_name(value: int) -> str:
    """Enum name for a cloth hash when known, ``none``/hex otherwise."""
    if value == AUDIO_NONE:
        return "none"
    return _CLOTH_NAMES.get(value, "0x%08X" % value)


def parse_shoe(text: str) -> int:
    """Parse ``shoe_heels`` / ``0x7735E17F`` / ``2000019839`` into a hash."""
    raw = (text or "").strip().lower()
    if not raw:
        raise ValueError("empty shoe type")
    if raw in SHOE_TYPES:
        return SHOE_TYPES[raw]
    if raw in ("none", "no_shoe"):
        return AUDIO_NONE
    if raw.startswith("0x"):
        return int(raw, 16)
    if raw.isdigit():
        return int(raw)
    # allow a missing "shoe_" prefix, e.g. "heels"
    if "shoe_" + raw in SHOE_TYPES:
        return SHOE_TYPES["shoe_" + raw]
    raise ValueError("unknown shoe type %r (known: %s)"
                     % (text, ", ".join(SHOE_TYPES)))


@dataclass
class ShoeRow:
    """One compInfos row plus the audio hashes it carries."""

    comp: int
    drawbl: int
    slot: int
    shoe: int = AUDIO_NONE
    cloth: int = AUDIO_NONE

    @property
    def slot_name(self) -> str:
        return pedmod.SLOTS.get(self.slot, "slot%d" % self.slot)

    @property
    def shoe_name(self) -> str:
        return shoe_name(self.shoe)

    @property
    def cloth_name(self) -> str:
        return cloth_name(self.cloth)

    @property
    def is_shoe_slot(self) -> bool:
        return self.slot in SHOE_SLOTS

    def to_dict(self) -> dict:
        return {"comp": self.comp, "drawbl": self.drawbl, "slot": self.slot,
                "slot_name": self.slot_name, "shoe": self.shoe,
                "shoe_name": self.shoe_name, "cloth": self.cloth,
                "cloth_name": cloth_name(self.cloth),
                "is_shoe_slot": self.is_shoe_slot}


@dataclass
class ShoeAudit:
    ymt: str
    rows: list[ShoeRow] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def shoe_rows(self) -> list[ShoeRow]:
        """Rows on lowr/feet that already carry a real shoe hash."""
        return [r for r in self.rows if r.is_shoe_slot and r.shoe not in (0, AUDIO_NONE)]

    @property
    def shoe_slot_rows(self) -> list[ShoeRow]:
        return [r for r in self.rows if r.is_shoe_slot]

    def to_dict(self) -> dict:
        return {"ymt": self.ymt, "rows": [r.to_dict() for r in self.rows],
                "problems": list(self.problems), "notes": list(self.notes),
                "shoe_rows": [r.to_dict() for r in self.shoe_rows],
                "shoe_slot_rows": [r.to_dict() for r in self.shoe_slot_rows]}


def read_shoe_rows(ymt_path: str) -> list[ShoeRow]:
    """Every compInfos row of a binary ``.ymt`` with its shoe/cloth hashes.

    ``ShoeRow.comp`` is the row's ``pedXml_compIdx``, which every vanilla sample
    stores as the slot index (so ``slot`` and ``comp`` agree); ``drawbl`` is the
    per-slot drawable index. Both together identify the row for a rewrite.
    """
    archive = pedmod._reader()[1](ymt_path)  # noqa: SLF001 - shared vendored reader
    out: list[ShoeRow] = []
    for row in archive.content.get("compInfos") or []:
        shoe = int(row.get(SHOE_FIELD) or 0)
        cloth = int(row.get(CLOTH_FIELD) or 0)
        comp = int(row.get(pedmod._CI_COMP) or 0)  # noqa: SLF001
        draw = int(row.get(pedmod._CI_DRAWBL) or 0)  # noqa: SLF001
        out.append(ShoeRow(comp, draw, comp, shoe, cloth))
    return out


def audit_shoe(ymt_path: str) -> ShoeAudit:
    """Flag rows that look wrong against the vanilla layout.

    Vanilla rules (measured on 41 ``a_f_y_*`` peds):
    1. a ``shoe_*`` hash only ever appears on ``lowr`` (slot 4) or ``feet`` (6);
    2. a ped with actual shoes has at least one such row;
    3. a hash outside the known enum means a hand-edited or unknown file.
    """
    rows = read_shoe_rows(ymt_path)
    report = ShoeAudit(ymt_path, rows)
    for row in rows:
        if row.shoe not in (0, AUDIO_NONE) and not row.is_shoe_slot:
            report.problems.append(
                "%s#%d carries %s outside lowr/feet" % (row.slot_name, row.drawbl, row.shoe_name))
        if row.shoe not in (0, AUDIO_NONE) and row.shoe not in _SHOE_NAMES:
            report.problems.append(
                "%s#%d has unknown shoe hash 0x%08X" % (row.slot_name, row.drawbl, row.shoe))
    if not report.shoe_rows:
        report.notes.append("no lowr/feet row carries a shoe hash (footsteps fall back to the "
                            "base ped); set one on the row whose drawable contains the feet")
    return report


# ------------------------------------------------------- feet in the drawables

def _slot_of_texture(texture: str) -> int | None:
    low = (texture or "").lower()
    for index, name in pedmod.SLOTS.items():
        if low.startswith(name + "_") or low.startswith(name):
            return index
    return None


def foot_drawables(ydd_path: str) -> dict[int, float]:
    """``{drawable index: foot weight ratio}`` for drawables that carry feet.

    Uses the same measurement as the probe: the share of the skinned weight that
    lands on ``Foot``/``Toe`` bones. Head/hair drawables of some addon peds ship
    the whole body, so a texture name alone cannot tell which drawable has the
    shoes.
    """
    import numpy as np

    archive = pedmod._reader()[0](ydd_path)  # noqa: SLF001
    skeleton = None
    for entry in archive.drawables:
        skeleton = getattr(entry.drawable, "skeleton", None)
        if skeleton is not None:
            break
    if skeleton is None:
        raise ValueError("%s has no skeleton (LOD or placeholder dictionary)" % ydd_path)
    bones = [b.name for b in skeleton.bones]
    out: dict[int, float] = {}
    for index, entry in enumerate(archive.drawables):
        foot = total = 0.0
        for mesh in entry.drawable.meshes:
            bone_ids = np.asarray(mesh.bone_ids, dtype=np.int64)
            blend = np.asarray(mesh.blend_indices, dtype=np.int64)
            weights = np.asarray(mesh.blend_weights, dtype=np.float64)
            if bone_ids.size == 0 or blend.size == 0:
                continue
            is_foot = np.zeros(bone_ids.size, dtype=bool)  # indexed by blend_ids
            for local, global_id in enumerate(bone_ids):
                if global_id < len(bones):
                    name = bones[global_id]
                    if "Foot" in name or "Toe" in name:
                        is_foot[local] = True
            foot += float((is_foot[blend] * weights).sum())
            total += float(weights.sum())
        if total and foot / total > 0.005:
            out[index] = round(foot / total, 4)
    return out


def map_foot_drawables(ymt_path: str, ydd_path: str) -> list[tuple[ShoeRow, float, str]]:
    """Pair each feet-carrying drawable with its ymt row.

    The ymt groups drawables by slot; the ydd is grouped by the texture-name
    prefix and keeps file order, so the n-th ``head_*`` drawable maps to
    ``head`` drawable n. Measured on ``ada`` and ``ped_alin``. A drawable whose
    texture prefix is not a slot name (``buffclass22s1tr``) maps to no row and is
    reported with an empty slot name.
    """
    rows = read_shoe_rows(ymt_path)
    by_slot: dict[int, list[ShoeRow]] = {}
    for row in rows:
        by_slot.setdefault(row.slot, []).append(row)
    archive = pedmod._reader()[0](ydd_path)  # noqa: SLF001
    feet = foot_drawables(ydd_path)
    order: dict[int, int] = {}
    out: list[tuple[ShoeRow, float, str]] = []
    for index, entry in enumerate(archive.drawables):
        names = getattr(entry.drawable, "texture_names", None) or ()
        texture = names[0] if names else ""
        slot = _slot_of_texture(texture or entry.name or "")
        rank = order.get(slot, 0) if slot is not None else None
        if slot is not None:
            order[slot] = rank + 1
        if index not in feet:
            continue
        row = None
        if slot is not None:
            group = by_slot.get(slot) or []
            if rank is not None and rank < len(group):
                row = group[rank]
        if row is None:
            out.append((ShoeRow(-1, index, -1, 0, 0), feet[index], texture))
        else:
            out.append((row, feet[index], texture))
    return out


# ------------------------------------------------------------------- writing

def plan_set_shoe(ymt_path: str, shoe: int, targets: list[tuple[int, int]] | None = None) -> list[ShoeRow]:
    """Rows that ``apply_set_shoe`` would rewrite.

    ``targets`` is a list of ``(comp, drawbl)`` from an audit. ``None`` means
    every lowr/feet row (the standard repair). Rows already holding ``shoe`` are
    skipped.
    """
    rows = read_shoe_rows(ymt_path)
    wanted = set(targets) if targets is not None else None
    out = []
    for row in rows:
        if wanted is None and not row.is_shoe_slot:
            continue
        if wanted is not None and (row.comp, row.drawbl) not in wanted:
            continue
        if row.shoe == shoe:
            continue
        out.append(row)
    return out


def apply_set_shoe(ymt_path: str, shoe: int, targets: list[tuple[int, int]] | None = None,
                   backup: bool = True) -> list[str]:
    """Set the shoe hash on the selected rows, verify the write, keep a ``.bak``.

    Returns human-readable change lines; an empty list means nothing needed
    changing. The rewritten file is read back before it replaces the original, so
    a failed serialisation never leaves a half-written ``.ymt`` behind.
    """
    rows = plan_set_shoe(ymt_path, shoe, targets)
    if not rows:
        return []
    want = {(row.comp, row.drawbl) for row in rows}
    archive = pedmod._reader()[1](ymt_path)  # noqa: SLF001
    before = copy.deepcopy(archive.content)
    original = {}
    content = archive.content
    kept = 0
    for row in content.get("compInfos") or []:
        key = (int(row.get(pedmod._CI_COMP) or 0), int(row.get(pedmod._CI_DRAWBL) or 0))  # noqa: SLF001
        if key not in want:
            continue
        original[key] = int(row.get(SHOE_FIELD) or 0)
        row[SHOE_FIELD] = shoe
        kept += 1
    if kept != len(rows):
        raise RuntimeError("only %d of %d rows matched in %s; nothing was written"
                           % (kept, len(rows), os.path.basename(ymt_path)))

    # Compare everything except the shoe field to prove nothing else moved.
    def digest(tree):
        clone = copy.deepcopy(tree)
        for row in clone.get("compInfos") or []:
            row.pop(SHOE_FIELD, None)
        import json

        return json.dumps(clone, sort_keys=True, default=str)

    packed = ymt_path + ".new"
    try:
        archive.meta.root_value = content
        pedmod._reader()[2](archive, packed)  # noqa: SLF001 - save_ymt
        reread = read_shoe_rows(packed)
        got = {(r.comp, r.drawbl): r.shoe for r in reread}
        for key in want:
            if got.get(key) != shoe:
                raise RuntimeError("readback of %s shows 0x%08X instead of 0x%08X"
                                   % (os.path.basename(ymt_path), got.get(key, 0), shoe))
        check = pedmod._reader()[1](packed)  # noqa: SLF001
        if digest(check.content) != digest(before):
            raise RuntimeError("%s changed outside the shoe field; nothing was written"
                               % os.path.basename(ymt_path))
        if backup and settings.keep_bak() and not os.path.exists(ymt_path + ".bak"):
            shutil.copy2(ymt_path, ymt_path + ".bak")
        os.replace(packed, ymt_path)
    finally:
        if os.path.exists(packed):
            os.remove(packed)
    return ["%s#%d: %s -> %s" % (r.slot_name, r.drawbl, shoe_name(original[(r.comp, r.drawbl)]),
                                 shoe_name(shoe)) for r in rows]
