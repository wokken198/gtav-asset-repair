# Copyright (c) 2026 wokken198
# MIT licensed: see LICENSE.

"""One-ped detail for the GUI's ``*.ymt`` page.

The page needs three things per ped without touching the file: the pair files,
the check result against the ``.ydd``, and the shoe-audio channel the engine
would read. Nothing here writes; the caller decides.
"""
from __future__ import annotations

import os

from . import ped
from . import shoe_audio


def _version(path: str) -> str:
    try:
        from .ytd import rsc7_version

        ver = rsc7_version(path)
    except Exception:
        return "?"
    return "gen8" if ver == 165 else ("gen9" if ver else "?")


def shoe_channels(rows: list[shoe_audio.ShoeRow]) -> dict:
    """The slot the engine reads for footsteps, plus the rows on it.

    Measured rule: ``lowr`` (4) wins when present, otherwise the engine falls
    back to ``uppr`` (3), and ``feet`` (6) only when nothing above exists.
    ``uppr`` is a real fallback only while the ped has no ``lowr`` row.
    """
    lowr = [r for r in rows if r.slot == 4]
    uppr = [r for r in rows if r.slot == 3]
    feet = [r for r in rows if r.slot == 6]
    if lowr:
        channel, use = "lowr", lowr
    elif uppr:
        channel, use = "uppr", uppr
    elif feet:
        channel, use = "feet", feet
    else:
        channel, use = "", []
    return {"channel": channel, "rows": use, "lowr": lowr, "uppr": uppr, "feet": feet}


def _row_dict(row: shoe_audio.ShoeRow) -> dict:
    data = row.to_dict()
    data["slot_name"] = row.slot_name
    return data


def detail(stem: str, ydd: str, ymt: str) -> dict:
    """Everything the detail card shows for one pair; read-only."""
    ymt_ok = os.path.exists(ymt)
    ydd_ok = os.path.exists(ydd)
    rows: list[shoe_audio.ShoeRow] = []
    shoe_error = ""
    if ymt_ok:
        try:
            rows = shoe_audio.read_shoe_rows(ymt)
        except Exception as exc:  # noqa: BLE001 - shown in the card, not swallowed
            shoe_error = str(exc)
    ch = shoe_channels(rows)
    info = {
        "stem": stem,
        "ymt": os.path.basename(ymt), "ymt_size": os.path.getsize(ymt) if ymt_ok else 0,
        "ydd": os.path.basename(ydd), "ydd_size": os.path.getsize(ydd) if ydd_ok else 0,
        "ymt_ver": _version(ymt) if ymt_ok else "?",
        "ydd_ver": _version(ydd) if ydd_ok else "?",
        "ymt_ok": ymt_ok, "ydd_ok": ydd_ok,
        "shoe_error": shoe_error,
        "channel": ch["channel"],
        "channel_rows": [_row_dict(r) for r in ch["rows"]],
        "shoe_rows": [_row_dict(r) for r in rows],
        "problems": [], "notes": [], "advice": "",
    }
    if ymt_ok and ydd_ok:
        try:
            rep = ped.check_pair(stem, ydd, ymt)
            info["problems"] = list(rep.problems)
            info["notes"] = list(rep.notes)
            structural = any(("drawable" in p) or ("compInfos" in p) for p in rep.problems)
            info["advice"] = "align" if structural else ("fix" if rep.problems else "ok")
        except Exception as exc:  # noqa: BLE001 - surface it in the card
            info["problems"] = ["check failed: %s" % exc]
            info["advice"] = "error"
    else:
        info["problems"] = ["missing file: " + (ymt if not ymt_ok else ydd)]
        info["advice"] = "error"
    return info
