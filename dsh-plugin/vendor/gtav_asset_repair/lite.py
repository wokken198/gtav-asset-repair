# Copyright (c) 2026 wokken198
# MIT licensed: see LICENSE.

"""Build a `lite.ytd`: re-encode the textures of an existing dictionary at a smaller size.

The pipeline is export -> resize (texconv) -> pack.  gen9 dictionaries are read and
written through the vendored fivefury backend, which keeps every header field; gen8
dictionaries round-trip through the same backend (ytd_write keeps the four legacy
header fields fivefury drops), so no external tool is involved.  Every texture is
decided before anything is written, so the plan can be inspected without touching
the archive.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from typing import Iterable

from . import dds, settings, ytd as ytdmod, ytd_write

MODE_CAP = "cap"
MODE_TIER = "tier"
MODE_AGGRESSIVE = "agg"
MODES = (MODE_CAP, MODE_TIER, MODE_AGGRESSIVE)

TIERS = (1024, 1536, 2048)
MIN_SIDE = 1024



# Normal-map name hints are matched as tokens, never as bare substrings: the old
# `"_n" in name` check matched "leather_new_001" (the _n of "new") and sent
# diffuse/spec colour maps to BC5 in the 2026-12-22 dlcpacks audit.  `bump` is
# included because e.g. "mirror_bump" is referenced by BumpSampler but was not
# caught by the old hints.
NORMAL_TOKENS = ("n", "normal", "normalmap", "nrm", "nrml", "bump", "bumpmap")
_NORMAL_NAME_RE = re.compile(r"(?:^|_)(?:%s)(?:_|$)" % "|".join(NORMAL_TOKENS))
# 2026-12-27: a modded dashboard texture ("2016-Cadillac-ATS-V-instrument-cluster",
# 657x184, 1 mip, A8R8G8B8 -> BC1) hit 0x80000003 at GTA5_Enhanced.exe+0x1E8368A.
# The trigger was the gen9 render-target descriptor bit (0x20 -> G9_Flags
# 0x260228): with the identical 657x184 1-mip BC1 payload, clearing only that
# bit stopped the crash (R0 vs R7), while keeping the bit with the original A8
# stayed safe (S0).  The engine path behind the assertion only accepts
# uncompressed formats.  Detection uses the descriptor flag, not the name.
# `script_rt` stays as the legacy/name fallback when no gen9 flag is available.
KEEP_FORMAT_HINTS = ("script_rt",)

# Already-compressed formats are never re-encoded; only opaque DXT5 -> DXT1.
COMPRESSED_FORMATS = ("DXT1", "DXT2", "DXT3", "DXT4", "DXT5", "ATI1", "ATI2",
                      "BC1", "BC2", "BC3", "BC4", "BC5", "BC6H", "BC7")
# 32-bit uncompressed formats the in-game rule converts by content.
UNCOMPRESSED_FORMATS = ("A8R8G8B8", "A8B8G8R8", "B8G8R8A8", "R8G8B8A8",
                        "X8R8G8B8", "B8G8R8X8")

if sys.platform == "win32":
    _NO_WINDOW = subprocess.CREATE_NO_WINDOW
    _HIDDEN = subprocess.STARTUPINFO()
    _HIDDEN.dwFlags |= subprocess.STARTF_USESHOWWINDOW
else:
    _NO_WINDOW = 0
    _HIDDEN = None


@dataclass
class Entry:
    name: str
    file: str
    width: int
    height: int
    mips: int
    format: str
    usage: str = ""
    # gen9 extra descriptor bit: script render target; its format must not be
    # converted (the engine path for it only accepts uncompressed formats).
    render_target: bool = False


@dataclass
class Step:
    entry: Entry
    new_width: int = 0
    new_height: int = 0
    new_mips: int = 0
    new_format: str = ""
    resize: bool = False
    reformat: bool = False
    skip: bool = False
    reason: str = ""

    @property
    def changed(self) -> bool:
        return (self.resize or self.reformat) and not self.skip


def _mips_for(width: int, height: int) -> int:
    """In-game mip count: the chain stops when the shorter side reaches 4.

    Measured on the retail 2015 / 2026 vehicle and ped archives
    (docs/ingame-texture-format-rules.md section 11-12): 1024x1024 -> 9 levels,
    512x512 -> 8, 256x128 -> 6, 4x4 -> 1. It is NOT a chain down to 1x1.
    """
    return max(1, min(int(width), int(height)).bit_length() - 2)


target_mips = _mips_for


def needs_mips(width: int, height: int, have: int, name: str = "") -> bool:
    """True when a texture has a partial chain that the game convention says to fill.

    Only 2+ level chains that stop before the short side reaches 4 are flagged.
    A 1-level texture is intentional game content (badges, dials, mugshots,
    tattoos ...), script_rt render targets are written at runtime, and chains
    longer than the convention are left alone.
    """
    if have <= 1:
        return False
    if str(name).lower().startswith("script_rt"):
        return False
    return have < _mips_for(width, height)


def _round4(value: int) -> int:
    return max(4, (value + 2) & ~3)


def target_size(width: int, height: int, mode: str, cap: int) -> tuple[int, int] | None:
    """Return the new size for one texture, or None when it should keep its size."""
    long_side = max(width, height)
    if long_side <= MIN_SIDE:
        return None
    if mode in (MODE_CAP, MODE_AGGRESSIVE):
        if long_side <= cap:
            return None
        target = cap
    else:
        target = None
        for tier in TIERS:
            if long_side >= tier:
                target = tier
        if target is None or target == long_side:
            return None
    scale = target / float(long_side)
    return _round4(int(round(width * scale))), _round4(int(round(height * scale)))


def _is_normal(entry: Entry) -> bool:
    name = entry.name.lower()
    if entry.usage.upper() == "NORMAL":
        return True
    if entry.format.upper() in ("D3DFMT_ATI2", "ATI2", "BC5U", "D3DFMT_BC5"):
        return True
    return bool(_NORMAL_NAME_RE.search(name))


def _keep_format(entry: Entry) -> bool:
    """Runtime-rendered / explicitly "do not process" textures are left alone.

    The in-game data marks script_rt_* dials as SKIPPROCESSING and the
    uncompressed plate-font as SKIPPROCESSING too; SCRIPT is the script-written
    usage.  Using the usage field avoids depending on modder-chosen names.  The
    gen9 render-target bit is read from the texture descriptor, not its name.
    """
    if entry.render_target:
        return True
    name = entry.name.lower()
    if any(hint in name for hint in KEEP_FORMAT_HINTS):
        return True
    return entry.usage.upper() in ("SKIPPROCESSING", "DONOTOPTIMIZE", "SCRIPT")


def _format_for(entry: Entry, alpha_used: bool) -> str:
    """Option 3: pick the in-game format for this texture.

    The format may only drop channels the texture can afford to lose.  BC4 is
    one channel and BC5 is two: sending a colour (diffuse/spec) map to either
    turns a neutral grey into a pure red or yellow because G/B are gone.  So a
    texture is NEVER declared "single channel" from how its pixels look: neutral
    grey colour maps went to BC4 and rendered red (lc500, adder `7`).

    Measured convention (docs section 5/7): opaque -> BC1 (DXT1), alpha -> BC3
    (DXT5), true normal without alpha -> BC5 (ATI2).  A normal map that carries
    an alpha channel keeps its original format (BC5 would drop the alpha).
    Already compressed textures are not re-encoded (only opaque DXT5 drops to
    DXT1); script_rt render targets are never touched.
    """
    if _keep_format(entry):
        return entry.format
    fmt = str(entry.format).upper().replace("D3DFMT_", "")
    if fmt in COMPRESSED_FORMATS:
        if fmt == "DXT5" and not alpha_used and not _is_normal(entry):
            return "D3DFMT_DXT1"
        return entry.format
    if fmt in UNCOMPRESSED_FORMATS:
        if _is_normal(entry):
            if alpha_used:
                return entry.format
            return "D3DFMT_ATI2"
        if alpha_used:
            return "D3DFMT_DXT5"
        return "D3DFMT_DXT1"
    return entry.format


def plan(entries: Iterable[Entry], mode: str, cap: int = 2048,
         pixels: dict[str, tuple[bool, bool]] | None = None) -> list[Step]:
    """Decide what to do with every texture. `pixels` maps name -> (alpha_used, grayscale).

    `grayscale` is accepted for caller compatibility but is no longer a format
    selector: neutral grey pixels do not mean the shader reads one channel.
    """
    steps: list[Step] = []
    for entry in entries:
        step = Step(entry=entry, new_width=entry.width, new_height=entry.height,
                    new_mips=entry.mips, new_format=entry.format)
        long_side = max(entry.width, entry.height)
        if mode != MODE_AGGRESSIVE and long_side < MIN_SIDE:
            step.skip = True
            step.reason = "below %d px" % MIN_SIDE
            steps.append(step)
            continue
        size = target_size(entry.width, entry.height, mode, cap)
        if size is not None:
            step.new_width, step.new_height = size
            step.resize = True
            need = _mips_for(step.new_width, step.new_height)
            step.new_mips = min(need, entry.mips) if entry.mips > 1 else 1
        if mode == MODE_AGGRESSIVE:
            alpha_used, grayscale = (pixels or {}).get(entry.name, (True, False))
            fmt = _format_for(entry, alpha_used)
            if fmt != entry.format:
                step.new_format = fmt
                step.reformat = True
        if not (step.resize or step.reformat):
            step.skip = True
            step.reason = "no change"
        steps.append(step)
    return steps


# Block-compressed formats: bytes per 4x4 block.
BLOCK_BYTES = {"BC1": 8, "BC2": 16, "BC3": 16, "BC4": 8, "BC5": 16, "BC6H": 16, "BC7": 16}
# Uncompressed formats: bytes per pixel.
PIXEL_BYTES = {
    "A8R8G8B8": 4, "A8B8G8R8": 4, "B8G8R8A8": 4, "B8G8R8X8": 4, "R8G8B8A8": 4, "X8R8G8B8": 4,
    "R10G10B10A2": 4, "B5G6R5": 2, "B5G5R5A1": 2, "A1R5G5B5": 2, "R5G6B5": 2,
    "R8": 1, "L8": 1, "A8": 1, "R8G8": 2, "R16_FLOAT": 2, "R16G16_FLOAT": 4,
    "R16G16B16A16_FLOAT": 8, "R32_FLOAT": 4, "R32G32B32A32_FLOAT": 16,
}
# GTA / D3D9 and texconv spell the same format several ways.
FORMAT_ALIASES = {
    "DXT1": "BC1", "DXT2": "BC2", "DXT3": "BC2", "DXT4": "BC3", "DXT5": "BC3",
    "ATI1": "BC4", "ATI2": "BC5", "BC4U": "BC4", "BC5U": "BC5", "BC6H_UF16": "BC6H",
}


def _fmt_name(fmt) -> str:
    name = (fmt.upper() if isinstance(fmt, str) else str(fmt)).replace("D3DFMT_", "")
    name = FORMAT_ALIASES.get(name, name)
    for suffix in ("_UNORM", "_SRGB", "_TYPELESS"):
        if name.endswith(suffix):
            name = name[:-len(suffix)]
            break
    return name


def tex_bytes(width: int, height: int, fmt: str, mips: int) -> int:
    """Texture payload in bytes, mips included (the VRAM footprint).

    Block formats are counted per 4x4 block (rounded up, as fivefury and the GPU
    do it); plain formats are counted per pixel.  Getting this wrong is not a
    rounding issue: an A8R8G8B8 surface pushed through the block formula reads
    16x smaller than it is, and a BC7 texture whose name misses the table used
    to fall through to 4 bytes per pixel.  Either mistake flips the direction
    of the "after" total.
    """
    name = _fmt_name(fmt)
    block = BLOCK_BYTES.get(name)
    pixel = PIXEL_BYTES.get(name, 4)
    w, h, total = max(1, width), max(1, height), 0
    for _ in range(max(1, mips)):
        if block:
            total += max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block
        else:
            total += w * h * pixel
        w, h = max(1, w // 2), max(1, h // 2)
    return total


def step_bytes(step: "Step", after: bool = False) -> int:
    if after:
        width = step.new_width or step.entry.width
        height = step.new_height or step.entry.height
        mips = step.new_mips or step.entry.mips
        fmt = step.new_format or step.entry.format
    else:
        width, height = step.entry.width, step.entry.height
        mips, fmt = step.entry.mips, step.entry.format
    return tex_bytes(width, height, fmt, mips)


def totals(steps: list["Step"]) -> tuple[int, int]:
    """(before, after) payload bytes for a plan."""
    before = sum(step_bytes(step, False) for step in steps)
    after = sum(step_bytes(step, True) for step in steps)
    return before, after


def plan_text(steps: list[Step]) -> str:
    lines = []
    for step in steps:
        e = step.entry
        before = "%dx%d %s %d mips" % (e.width, e.height, e.format, e.mips)
        if step.skip:
            lines.append("%-32s %-34s skipped (%s)" % (e.name, before, step.reason))
            continue
        after = "%dx%d %s %d mips" % (step.new_width, step.new_height, step.new_format, step.new_mips)
        tags = []
        if step.resize:
            tags.append("resize")
        if step.reformat:
            tags.append("format")
        lines.append("%-32s %-34s -> %-34s %s" % (e.name, before, after, "+".join(tags)))
    return "\n".join(lines)


# ---------------------------------------------------------------- reading xml

_ITEM_RE = re.compile(r"<Item>(.*?)</Item>", re.S)


def _tag(block: str, name: str) -> str:
    """Read `<Name>text</Name>`, `<Width value="256" />` and `<Format>X</Format>` alike."""
    empty = re.search(r"<%s\b([^>]*?)/>" % name, block)
    if empty:
        value = re.search(r'value="([^"]*)"', empty.group(1))
        return value.group(1).strip() if value else ""
    full = re.search(r"<%s\b([^>]*)>(.*?)</%s>" % (name, name), block, re.S)
    if not full:
        return ""
    value = re.search(r'value="([^"]*)"', full.group(1))
    if value:
        return value.group(1).strip()
    return full.group(2).strip()


def read_entries(xml_path: str) -> list[Entry]:
    with open(xml_path, encoding="utf-8") as fh:
        text = fh.read()
    entries = []
    for block in _ITEM_RE.findall(text):
        entries.append(Entry(
            name=_tag(block, "Name"),
            file=_tag(block, "FileName"),
            width=int(_tag(block, "Width") or 0),
            height=int(_tag(block, "Height") or 0),
            mips=int(_tag(block, "MipLevels") or 0),
            format=_tag(block, "Format"),
            usage=_tag(block, "Usage"),
        ))
    return entries




# --------------------------------------------------------------- pixel probing

def probe_pixels(dds_path: str, png_dir: str, texconv: str, samples: int = 4096) -> tuple[bool, bool]:
    """Return (alpha_used, grayscale) from the FULL-RESOLUTION decoded image.

    Alpha used to be decided from a 128x128 thumbnail and a 1-in-N sample of
    it.  A thumbnail averages a tiny transparent detail into the surrounding
    opaque pixels: a 1024x1024 light texture with 3162 pixels of alpha 225-249
    (0.3%) showed min alpha 253 after the thumbnail and was rewritten to BC1,
    dropping its alpha.  Any alpha value other than 255 now counts as used
    (the same rule as the format docs).

    Grayscale is still reported for callers but is NOT a format selector any
    more: a neutral grey colour map still needs its G and B channels.
    """
    from PIL import Image
    import numpy as np

    dds.decode(png_dir, [dds_path], texconv)
    base = os.path.splitext(os.path.basename(dds_path))[0]
    png = os.path.join(png_dir, base + ".png")
    if not os.path.exists(png):
        for f in os.listdir(png_dir):
            if f.lower() == base.lower() + ".png":
                png = os.path.join(png_dir, f)
                break
    im = Image.open(png).convert("RGBA")
    arr = np.asarray(im)
    alpha_used = bool((arr[..., 3] < 255).any())
    rgb = arr[..., :3].astype(np.int16)
    dev = np.maximum(np.maximum(np.abs(rgb[..., 0] - rgb[..., 1]),
                                np.abs(rgb[..., 1] - rgb[..., 2])),
                     np.abs(rgb[..., 0] - rgb[..., 2]))
    grayscale = bool(int(dev.max()) <= 6)
    return alpha_used, grayscale


# ------------------------------------------------------------------- pipeline



def _decode(raw: bytes) -> str:
    """Decode PowerShell output written in the console's ANSI code page.

    GBK must be tried first: on a Chinese Windows the bytes are GBK, and a GBK
    sequence is usually *also* valid UTF-8, so decoding UTF-8 first returns
    mojibake without raising (e.g. "使用" -> "ʹ\ufffd"). Real UTF-8 fails the GBK
    decode and falls through.
    """
    if not raw:
        return ""
    for encoding in ("gbk", "utf-8"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")




_TEXCONV_FMT = {
    "D3DFMT_A8R8G8B8": "B8G8R8A8_UNORM",
    "A8R8G8B8": "B8G8R8A8_UNORM",
    "D3DFMT_A8B8G8R8": "R8G8B8A8_UNORM",
    "B8G8R8A8": "B8G8R8A8_UNORM",
    "D3DFMT_DXT1": "BC1_UNORM",
    "D3DFMT_DXT2": "BC2_UNORM",
    "D3DFMT_DXT3": "BC2_UNORM",
    "D3DFMT_DXT4": "BC3_UNORM",
    "D3DFMT_DXT5": "BC3_UNORM",
    "D3DFMT_ATI2": "BC5_UNORM",
    "ATI2": "BC5_UNORM",
    "D3DFMT_BC7": "BC7_UNORM",
    "D3DFMT_L8": "R8_UNORM",
    "D3DFMT_A8": "A8_UNORM",
}








_D3DFMT = {
    "BC1": "D3DFMT_DXT1",
    "BC2": "D3DFMT_DXT3",
    "BC3": "D3DFMT_DXT5",
    "BC4": "D3DFMT_ATI1",
    "BC5": "D3DFMT_ATI2",
    "BC6H": "D3DFMT_BC6H",
    "BC7": "D3DFMT_BC7",
    "A8R8G8B8": "D3DFMT_A8R8G8B8",
    "R8G8B8A8": "D3DFMT_A8B8G8R8",
    "B5G6R5": "D3DFMT_R5G6B5",
    "B5G5R5A1": "D3DFMT_A1R5G5B5",
    "R8": "D3DFMT_L8",
    "A8": "D3DFMT_A8",
}


def _d3dfmt(texture) -> str:
    return _D3DFMT.get(texture.format.name, "D3DFMT_" + texture.format.name)


def export_native(ytd_path: str, folder: str):
    """Write every texture as DDS and describe it; returns (dictionary, raw, entries).

    `dictionary` is the fivefury archive the DDS files were cut from -- pass it
    back to `pack_native` so edits are merged into the same object.
    """
    with open(ytd_path, "rb") as fh:
        raw = fh.read()
    y = ytd_write._y()
    dictionary = y.read_ytd(raw)
    flags = ytd_write.dump_headers(raw) if ytd_write.is_gen9(raw) else {}
    entries = []
    for texture in dictionary.textures:
        name = texture.name + ".dds"
        texture.save_dds(os.path.join(folder, name))
        entries.append(Entry(name=texture.name, file=name, width=texture.width,
                             height=texture.height, mips=texture.mip_count,
                             format=_d3dfmt(texture), usage=texture.usage.name,
                             render_target=bool(flags.get(texture.name, {}).get(
                                 "dflags", 0) & ytd_write.GEN9_RENDER_TARGET_BIT)))
    return dictionary, raw, entries


def pack_native(dictionary, raw: bytes, folder: str, out_path: str, names) -> str:
    """Re-read the named DDS files into `dictionary` and write the archive.

    Only textures listed in `names` are re-read.  fivefury exports formats our DDS
    reader cannot map back (a stock normal map can be `R16G16B16A16_UNORM`, DXGI 65),
    and a texture texconv never touched has nothing to re-read anyway.
    """
    changed = set(names)
    for index, texture in enumerate(dictionary.textures):
        if texture.name not in changed:
            continue
        path = os.path.join(folder, texture.name + ".dds")
        if not os.path.exists(path):
            raise FileNotFoundError("missing texture file: %s" % os.path.basename(path))
        dictionary.textures[index] = ytd_write.texture_from_dds(texture.name, path, like=texture)
    return ytd_write.save(dictionary, out_path, source=raw,
                          keep_size_flags=not ytd_write.is_gen9(raw))


def _apply_one(step: Step, folder: str, texconv: str, work_dir: str) -> None:
    src = os.path.join(folder, step.entry.file)
    if not os.path.exists(src):
        raise FileNotFoundError("missing exported texture: %s" % src)
    cmd = [dds.resolve_texconv(texconv), "-y", "-o", folder]
    if step.resize:
        cmd += ["-w", str(step.new_width), "-h", str(step.new_height)]
    cmd += ["-m", str(step.new_mips)]
    if step.reformat:
        target = {"D3DFMT_DXT1": "BC1_UNORM", "D3DFMT_DXT5": "BC3_UNORM",
                  "D3DFMT_ATI2": "BC5_UNORM", "D3DFMT_ATI1": "BC4_UNORM"}.get(step.new_format, "")
        if not target:
            raise ValueError("no texconv mapping for %s" % step.new_format)
        cmd += ["-f", target]
    cmd.append(src)
    dds._run_hidden(cmd)
    if not os.path.exists(src):
        raise RuntimeError("texconv removed the texture without writing a replacement")


def report_header(steps: list[Step], source: str, output: str, before_file: int | None = None) -> str:
    """Three lines: texture memory, file size, and the saving that matters to the user.

    `before_file` must be sampled before the write when source and output are
    the same path (in-place): by the time the report is built that path holds
    the new archive, so `getsize(source)` would just repeat the new size.
    """
    before_mem, after_mem = totals(steps)
    try:
        if before_file is None:
            before_file = os.path.getsize(source)
        after_file = os.path.getsize(output)
    except OSError:
        before_file = after_file = 0
    def pct(before, after):
        if not before:
            return "0%"
        return "%d%%" % round((after - before) * 100.0 / before)
    return "\n".join([
        "memory   %8.1f MB -> %8.1f MB  (%s)" % (before_mem / 1048576.0, after_mem / 1048576.0, pct(before_mem, after_mem)),
        "file     %8.1f MB -> %8.1f MB  (%s)" % (before_file / 1048576.0, after_file / 1048576.0, pct(before_file, after_file)),
    ])


def _publish(final: str, built: str) -> str:
    """Move a freshly built archive onto *final*, keeping the old copy as .bak."""
    if os.path.abspath(final) == os.path.abspath(built):
        return ""
    backup = ""
    if settings.keep_bak():
        bak = final + ".bak"
        if os.path.exists(bak):
            try:
                os.remove(bak)
            except OSError:
                pass
        if os.path.exists(final):
            try:
                os.replace(final, bak)
                backup = bak
            except OSError:
                pass
    os.replace(built, final)
    return backup


def _readonly(path: str) -> bool:
    """True when the file exists and carries the read-only attribute."""
    try:
        return not (os.stat(path).st_mode & 0o200)
    except OSError:
        return False


def _refuse_readonly(path: str, flag: str) -> None:
    if _readonly(path):
        raise RuntimeError("%s is read-only; clear the attribute or drop %s"
                           % (os.path.basename(path), flag))


def make_lite(ytd_path: str, out_path: str = "", mode: str = MODE_CAP, cap: int = 2048,
              core_dir: str = "", texconv: str = "",
              progress=None, inplace: bool = False) -> tuple[str, str]:
    """Compress one dictionary; return (output path, report text)."""
    if mode not in MODES:
        raise ValueError("unknown mode: %s" % mode)
    ytd_path = os.path.abspath(ytd_path)
    source_size = os.path.getsize(ytd_path)
    if inplace:
        _refuse_readonly(ytd_path, "--inplace")
    version = ytdmod.rsc7_version(ytd_path)
    if version is None:
        raise ValueError("%s is not an RSC7 archive (bad or missing header)" % os.path.basename(ytd_path))
    if version not in (ytdmod.YTD_VERSION_GEN9, ytdmod.YTD_VERSION_LEGACY):
        raise ValueError("%s has RSC7 version %s - not a texture dictionary" % (os.path.basename(ytd_path), version))
    # gen8 dictionaries now round-trip through fivefury as well (patch #2 in
    # ytd_write.py keeps the four legacy header fields fivefury drops), so the
    # external export/pack path was removed on 2026-11-25 and the legacy flag is
    # kept only as a guard: any caller that sets it gets a clear error below.
    legacy = False  # the external write path was removed (2026-11-25)

    if out_path:
        final = os.path.abspath(out_path)
    elif inplace:
        final = ytd_path
    else:
        stem = os.path.splitext(os.path.basename(ytd_path))[0]
        final = os.path.join(os.path.dirname(ytd_path), "%s_lite.ytd" % stem)

    scratch = os.path.join(_temp_root(), "lite-" + uuid.uuid4().hex[:8])
    folder = os.path.join(scratch, "tex")
    png_dir = os.path.join(scratch, "png")
    os.makedirs(folder, exist_ok=True)
    os.makedirs(png_dir, exist_ok=True)
    try:
        if legacy:
            raise RuntimeError("the external export path was removed; legacy archives are read natively")
            entries = read_entries(xml)
            dictionary = raw = None
        else:
            dictionary, raw, entries = export_native(ytd_path, folder)
            xml = None
        pixels = {}
        for entry in entries:
            if mode != MODE_AGGRESSIVE:
                continue
            try:
                pixels[entry.name] = probe_pixels(os.path.join(folder, entry.file), png_dir, texconv)
            except Exception:
                pixels[entry.name] = (True, False)
        steps = plan(entries, mode, cap, pixels)
        changed = [step for step in steps if step.changed]
        if not changed:
            return "", "nothing to compress: every texture is under the limit or already small"
        total = max(1, len(changed))
        if progress:
            progress(0, total, "resizing %d texture(s)" % total)
        for index, step in enumerate(changed, start=1):
            _apply_one(step, folder, texconv, scratch)
            if progress:
                progress(index, total, step.entry.name)
        built = os.path.join(scratch, "out.ytd")
        if progress:
            progress(total, total, "writing %s" % os.path.basename(final))
        if legacy:
            write_entries(xml, steps)
            raise RuntimeError("the external pack path was removed; legacy archives are written by ytd_write")
        else:
            pack_native(dictionary, raw, folder, built, [step.entry.name for step in changed])
        check = ytdmod.inspect([built], legacy=legacy)
        if check and check[0].error:
            raise RuntimeError("written archive cannot be read back: %s" % check[0].error)
        if check and len(check[0].textures) != len(entries):
            raise RuntimeError("texture count changed: %d -> %d" % (len(entries), len(check[0].textures)))
        backup = _publish(final, built)
        report = report_header(steps, ytd_path, final, before_file=source_size) + "\n" + plan_text(steps)
        if backup:
            report += "\nprevious file kept as %s" % os.path.basename(backup)
        return final, report
    finally:
        import shutil
        shutil.rmtree(scratch, ignore_errors=True)


def fix_mips(ytd_path: str, out_path: str = "", core_dir: str = "", texconv: str = "",
             progress=None, only: set | None = None,
             inplace: bool = False) -> tuple[str, str]:
    """Rebuild one dictionary with full mip chains; returns (output path, report text)."""
    ytd_path = os.path.abspath(ytd_path)
    if inplace:
        _refuse_readonly(ytd_path, "--inplace")
    version = ytdmod.rsc7_version(ytd_path)
    if version is None:
        raise ValueError("%s is not an RSC7 archive (bad or missing header)" % os.path.basename(ytd_path))
    if version not in (ytdmod.YTD_VERSION_GEN9, ytdmod.YTD_VERSION_LEGACY):
        raise ValueError("%s has RSC7 version %s - not a texture dictionary" % (os.path.basename(ytd_path), version))
    # gen8 dictionaries now round-trip through fivefury as well (patch #2 in
    # ytd_write.py keeps the four legacy header fields fivefury drops), so the
    # external export/pack path was removed on 2026-11-25 and the legacy flag is
    # kept only as a guard: any caller that sets it gets a clear error below.
    legacy = False  # the external write path was removed (2026-11-25)

    if out_path:
        final = os.path.abspath(out_path)
    elif inplace:
        final = ytd_path
    else:
        stem = os.path.splitext(os.path.basename(ytd_path))[0]
        final = os.path.join(os.path.dirname(ytd_path), "%s_mips.ytd" % stem)

    scratch = os.path.join(_temp_root(), "mips-" + uuid.uuid4().hex[:8])
    folder = os.path.join(scratch, "tex")
    os.makedirs(folder, exist_ok=True)
    try:
        if legacy:
            raise RuntimeError("the external export path was removed; legacy archives are read natively")
            entries = read_entries(xml)
            dictionary = raw = None
        else:
            dictionary, raw, entries = export_native(ytd_path, folder)
            xml = None
        pending = []
        for entry in entries:
            if only is not None and entry.name not in only:
                continue
            if needs_mips(entry.width, entry.height, entry.mips, entry.name):
                pending.append((entry, _mips_for(entry.width, entry.height)))
        if not pending:
            return "", "nothing to fix: every texture already has a full mip chain"

        total = len(pending)
        if progress:
            progress(0, total, "adding mips to %d texture(s)" % total)
        fixed = []
        for index, (entry, need) in enumerate(pending, start=1):
            src = os.path.join(folder, entry.file)
            if os.path.exists(src):
                dds._run_hidden([dds.resolve_texconv(texconv), "-y", "-o", folder,
                                 "-m", str(need), src])
                fixed.append((entry, need))
            if progress:
                progress(index, total, entry.name)

        if legacy:
            by_name = {entry.name: need for entry, need in fixed}
            with open(xml, encoding="utf-8") as fh:
                text = fh.read()

            def repl(match):
                block = match.group(0)
                name = _tag(block, "Name")
                need = by_name.get(name)
                if need is None:
                    return block
                return re.sub(r"<MipLevels value=\"\d+\" />",
                              '<MipLevels value="%d" />' % need, block)

            text = _ITEM_RE.sub(repl, text)
            with open(xml, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)

        built = os.path.join(scratch, "out.ytd")
        if progress:
            progress(total, total, "writing %s" % os.path.basename(final))
        if legacy:
            raise RuntimeError("the external pack path was removed; legacy archives are written by ytd_write")
        else:
            pack_native(dictionary, raw, folder, built, [entry.name for entry, _need in fixed])
        check = ytdmod.inspect([built], legacy=legacy)
        if check and check[0].error:
            raise RuntimeError("written archive cannot be read back: %s" % check[0].error)
        _publish(final, built)

        lines = ["%s %dx%d %s  %d -> %d mips" % (entry.name, entry.width, entry.height,
                                                entry.format, entry.mips, need)
                 for entry, need in fixed]
        report = "\n".join(lines)
        return final, report
    finally:
        import shutil
        shutil.rmtree(scratch, ignore_errors=True)


def _temp_root() -> str:
    """A writable scratch root: %TEMP%, else LOCALAPPDATA, else the home directory."""
    candidates = []
    for env in ("TEMP", "TMP"):
        value = os.environ.get(env)
        if value:
            candidates.append(os.path.join(value, "gtav_asset_repair"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(os.path.join(local, "gtav_asset_repair", "_tmp"))
    # The packaged build has no %TEMP% on locked-down machines, and the user
    # profile root can be protected too; the folder holding the exe is the one
    # place we know we are allowed to write.
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "_tmp"))
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        candidates.append(os.path.join(os.path.dirname(here), "_tmp"))
    candidates.append(os.path.join(os.path.expanduser("~"), "gtav_asset_repair-output"))
    for path in candidates:
        try:
            os.makedirs(path, exist_ok=True)
            probe = os.path.join(path, ".probe")
            with open(probe, "w") as fh:
                fh.write("x")
            os.remove(probe)
            return path
        except OSError:
            continue
    raise RuntimeError("no writable scratch directory")
