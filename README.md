# gtav-asset-repair

> **A note from the author:** I put this together in a week, building one feature a day. I'm stopping
> feature development for now, unless a breaking issue comes up.
>
> If this tool helped you out, a link back to
> <https://github.com/wokken198/gtav-asset-repair> would be much appreciated. The license requires you
> retain the copyright notice; linking back or crediting wokken198 is just a kind gesture, not required.

[![tests](https://github.com/wokken198/gtav-asset-repair/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/wokken198/gtav-asset-repair/actions/workflows/tests.yml)
[![release](https://img.shields.io/github/v/release/wokken198/gtav-asset-repair?label=release&color=2ea44f)](https://github.com/wokken198/gtav-asset-repair/releases/latest)
[![license](https://img.shields.io/badge/license-MIT-2ea44f)](LICENSE)
![platform](https://img.shields.io/badge/platform-Windows-0078d4?logo=windows)
![python](https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white)
![lang](https://img.shields.io/badge/lang-English-1f6feb)

**Enhanced & Legacy** workbench for GTA V. Seven pages, all running on bundled readers: convert Legacy
`.ytd` / `.ydd` / `.yft` into the gen9 layout, generate badge normal maps, shrink texture dictionaries,
fill short mip chains, audit `.ymt` ↔ `.ydd` pairs, and defrag `.rpf` archives. Desktop app, CLI, and a
DeepSeek Harness bundle. No CodeWalker, no external converter, no external texture tool.

**[Download the portable build](https://github.com/wokken198/gtav-asset-repair/releases/latest)** — unzip,
run `gtav-asset-repair.exe`. No Python needed, `texconv.exe` is bundled.

Jump to: [Convert Gen8→9](#1-convert-gen89) ·
[Normal maps](#2-normal-maps-dds) · [Texture compression](#3-texture-compression-ytd) ·
[Mip check](#4-mip-check-ytd) · [Ped repair](#5-ped-repair-ymt) · [Defrag](#6-defrag-rpf) ·
[RPF diagnosis](#7-rpf-diagnosis) ·
[Install](#install) · [Quick start](#quick-start) · [CLI](#cli) · [Safety](#safety-rules) ·
[Limits](#known-limits) · [中文](#中文简介)

## What it does

| page | job |
|---|---|
| **Convert Gen8→9** | rebuild Legacy `.ytd` / `.ydd` / `.yft` in the gen9 layout, copy `.ymt` / `.yld` unchanged, raise `.yed` to the gen9 vtables |
| **Normal maps (DDS)** | badge diffuse → tangent-space normal map, with strength / blur / alpha weight |
| **Textures (YTD)** | shrink the textures inside a `.ytd`, keep the source |
| **Mip check (YTD)** | one row per `.ytd`: count short mip chains, then fill the dictionary by the in-game rule |
| **Ped repair (YMT)** | check `.ymt` against its `.ydd`, correct the drift; select a ped for its details and shoe hash |
| **Defrag (RPF)** | rewrite an `.rpf` so its payload is contiguous again, reclaiming the space left by replaced files |
| **RPF diagnosis** | read-only crash scan of `.rpf` archives: wrong/missing RSC7 headers, broken streams, oversize entries, deep YED tables and YFT collision octants (WARN) |
| **RPF files (AES / NG)** | list, extract or replace one entry in a plain or table-encrypted archive; a replacement keeps the archive encryption and the entry's stored form (CLI) |

### 1. Convert Gen8→9

Rebuild Legacy `.ytd` / `.ydd` / `.yft` in the gen9 layout; copy `.ymt` / `.yld` unchanged; raise `.yed` expression dictionaries to the gen9 vtables.

![the Gen8 to Gen9 page after a 69-file run: 15 converted, 7 copied, 47 already gen9](docs/images/app-convert.png)

Point it at a folder and press Convert. Every archive comes out at its own new version (13 → 5 for
textures, 165 → 159 for drawables, 162 → 171 for fragments), with a report line per file and a total at
the end. Already-gen9 files are skipped, so re-running is safe. A 13 MB body file takes about eight
seconds; one car — body, `_hi` and paint — about fifteen.

**Why it rewrites instead of patching.** CodeWalker's Asset Converter and Cfx's Alchemist patch bytes in
place: fast, and fine for what they preserve. This tool decodes every field, rebuilds it in the gen9
layout and compares the result against its source, which catches three things a patcher cannot:

| | CodeWalker | Alchemist | this tool |
|---|---|---|---|
| `script_rt_*` render-target flag | lost (`0`) | rewritten (`0x40010`) | kept as authored (`0x1010000`) |
| fragment runtime class VFTs | left on the legacy table | left as authored | switched to gen9 |
| gen9 material defaults | zeroed | partial | filled from the gen9 definitions |

The first row is not cosmetic. A `.ytd` that carries a dashboard render target and loses its flag
crashes the game the instant the car spawns — no texture shows, no error logged, the pack simply does
not load. It took a day of bisecting to find, and the fix is one line once you know the field is
load-bearing. A patcher reading that file as bytes has no reason to look at it.

Rewriting costs speed and buys two things: **every output field can be compared against its source**
(`gen8to9 --json` reports per-file results, and the test suite pins whole-file comparisons against
retail gen9 samples), and **nothing is written that the target format does not define** — unknown legacy
material parameters are dropped at write time instead of being carried into a format that ignores them.
When a non-default legacy value is discarded, the conversion note names its shader, parameter and value.

If you only ever touch vanilla-shaped assets and want the fastest possible conversion, a patcher will
do. If a pack comes from a third-party tool and misbehaves after conversion, the rewrite path tells you
*which* field was wrong instead of handing you a black box.

**Both generations, one batch.** Every archive is read and written at its own RSC7 version (5 =
Enhanced, 13 = Legacy), so a mixed pack stays mixed: no silent upgrade, no re-save into the wrong
generation. `gen8to9` is the explicit step that upgrades one, and anything it cannot decode is reported
as a skip with the original error text rather than written half-converted.

**Expression dictionaries (`.yed`).** A gen8 `.yed` shares its data layout with gen9; the only
incompatible parts are the two vtable pointers the engine loads (gen8 `0x40573560` / `0x405A3558`,
gen9 `0x40700198` / `0x4074F320`). A gen9 engine dereferences the gen8 ones and crashes, so the
converter raises them and rebuilds the RSC7 container around the untouched data page; files that
already carry the gen9 addresses are copied through. A four-expression dictionary converts in well
under a second. Files the converter accepts: `.ytd`, `.ydd`, `.yft`, `.ymt`, `.yld` and `.yed`.

### 2. Normal maps (DDS)

Badge diffuse map → tangent-space normal map, with strength / blur / alpha weight.

![the normal map page: badge diffuses, the generated normal map, and a lit preview](docs/images/app-normals.png)

Drop in a `.dds`, press Generate, and an `_n.dds` appears beside it with a lit preview of the result.
Height comes from luminance, so engraved lettering keeps its shape, and the atlas margin is forced flat
so no rectangle shows up around the text. **Strength defaults to 2.0**, which matches vanilla badge
intensity; raise it only if your result reads flat in game.

Made for people building their own real badges: a flat logo is a decal, a logo with a normal map catches
the light like the original. Parameter maths and the G-channel trap: [docs/pitfalls.md](docs/pitfalls.md).

### 3. Texture compression (YTD)

Shrink the textures inside a `.ytd`, keeping the source.

![the texture page after compressing seven dictionaries](docs/images/app-compress.png)

`Analyze` reads only the RSC7 headers and tells you what you would reclaim before anything is written;
`Compress` rewrites the `.ytd` in place and keeps the original as `.bak`. On the CLI, `lite` writes
`<name>_lite.ytd` beside the source unless you pass `--inplace`. Three modes: cap anything over the
limit, snap to the nearest 1024/1536/2048 tier, or cap + reformat by the in-game rule: opaque → BC1,
alpha → BC3, normal → BC5 (a normal with alpha keeps
its format). Grey colour maps are not single-channel and never go to BC4. Compressed textures are
not re-encoded (only an opaque BC3 becomes BC1); `script_rt`, skip-process and render-target-flagged
textures keep their format, and only textures over 1024 px are resized.

| pass | before | after | delta |
|---|---|---|---|
| 10 ped/vehicle `.ytd` (3 Legacy + 7 Enhanced), capped to 1024, file size | 155.2 MB | 70.4 MB | **−55%** |
| gen8 ped `.ytd`, 2048² textures capped to 1024 | 21.4 MB | 6.8 MB | **−68%** |
| 16-texture 2048² ped `.ytd`, rescaled to 1536 | 16.6 MB | 10.6 MB | **−36%** |
| 386 vehicles / 796 badge textures, rebuilt at 256 DXT5 with full mips | 65.4 MB | 44.1 MB | **−33%** |

> **VRAM vs disk.** The VRAM numbers are yours the moment a file is rewritten. The *disk* numbers only
> become real after the archive holding those files is repacked — an `.rpf` keeps the old bytes as empty
> space until it is defragmented. That is what page 6 does.

### 4. Mip check (YTD)

Fill short mip chains in `.ytd` dictionaries by the in-game rule.

![the mip page: 632 textures scanned across seven dictionaries, 486 chains short](docs/images/app-mips.png)

A texture whose chain stops early shimmers and moirés as soon as the camera moves — it is the single
most common reason a modded car looks noisy at distance while vanilla cars nearby look calm. `Check`
lists one row per dictionary with its short-chain count; select a file and `Fill selected` rebuilds it
by the measured rule — the chain stops when the short side reaches 4 (1024² → 9 levels, 256×128 → 6,
4×4 → 1). 1-mip badges/dials and `script_rt_*` render targets are left alone; a `.bak` is kept.

### 5. Ped repair (YMT)

Check `.ymt` against its `.ydd` and correct the drift.

![the ped page: two of five peds had a .ymt that disagreed with its .ydd, both repaired](docs/images/app-ped.png)

A ped's `.ymt` declares how many drawables and textures each component has. When those numbers drift
away from what the `.ydd` actually ships — which is what happens when someone edits a component in
Blender and forgets the variation file — the game shows misplaced parts, broken LODs, or crashes on
spawn. `Check` compares the two, `Fix selected` trims the `.ymt` to what the `.ydd` really has and
re-reads the result to prove it parses back. The rules are in [docs/ped-ymt-rules.md](docs/ped-ymt-rules.md).

### 6. Defrag (RPF)

Rewrite an `.rpf` so its payload is contiguous again, reclaiming the space left by replaced files.

![the defrag page: a 446.8 MB archive compacted to 250.9 MB, 46% smaller](docs/images/app-rpf.png)

Compression only frees memory; the archive on disk keeps its old size until it is defragged, because
replaced files leave holes behind. This page reads the archive, lays the payload out contiguously,
rewrites the directory table and gives the space back.

Child archives are handled only when they can be read through the current writer. In a plain (OPEN)
outer archive the plain writer rebuilds a readable plain child, and only keeps it when the rebuild
is smaller; unreadable children and NG / AES children are copied untouched and counted as locked.
In an encrypted (AES / NG) outer archive, AES / NG children are compacted recursively by the
encrypted writer and readable plain children go through the plain writer. Deflated or
entry-encrypted child entries stay as they are and are counted as locked. `rpf defrag --dry-run`
on the CLI tells you what it would reclaim without writing anything.

Encrypted archives (AES / NG directory tables) are defragged through the vendored fivefury backend:
the archive-level encryption id stays the same, stored payload bytes are copied verbatim (so the
entry-level encryption flags and stored forms are unchanged), and the result is read back — encryption,
entry flags, stored-byte hashes — before it replaces the target. An encrypted child is compacted
recursively only inside an encrypted outer archive; deflated / entry-encrypted child entries are
left untouched and counted as locked. The encrypted writer rounds the file end up to 2,048 bytes, so
a tail gap smaller than that (the retail NG archives checked are 0.00%) shows 0.0% reclaimed; a real
8 KB hole was reclaimed in full (101,441,536 → 101,433,344 bytes, still NG, OpenRAGE verify 0 errors).

### 7. RPF diagnosis

Read-only scan of `.rpf` archives for the byte patterns a crash leaves behind.

![the RPF diagnosis page after a deep scan: four YFT-OCTANT-EMPTY warnings in the report](docs/images/app-rpfdiag.png)

This page reads the archive directory and reports, per entry, what the bytes prove: a resource
entry without an RSC7 header (the signature of a CodeWalker write), a compression stream that
does not decompress, or an entry whose payload runs past the archive. AES/NG tables are decrypted
through the vendored fivefury backend and every entry is checked by
the same rules; nested child `.rpf` archives (plain or encrypted) are walked recursively. Each
archive — the outer one and every child — also gets a `GAP RPF-GAP` line with the unused space in
bytes and percent. It also compares an `RSC7` header's word3/word4 (sysf/gfxf) with the RPF TOC of
resource entries that carry a standalone header (`RES-FLAGS-MISMATCH`; a stale TOC value makes the
engine decompress with the wrong segment sizes: ERR_GEN_ZLIB_1 / crash). With `Deep scan` on, it
also reads the YED expression tables and the YFT collision octants. INFO notices stay in the
JSON output only; the text report and the page show errors, warnings and the gap lines.

A YFT physics bound whose octant map has an empty octant, or an item outside the vertex array,
gets a `YFT-OCTANT-EMPTY` / `YFT-OCTANT-BADIDX` WARN that names the physics children and counts
and states the possible consequence: a collision query landing in an empty octant can read past
the item array and crash (0xC0000005), yet it is trigger-dependent, not a guaranteed crash.
`octants is None` (no map) is legal and stays silent. The report and the summary follow the UI
language and switch in place without a rescan. Archives with nothing wrong print a single `OK`
line; nothing is written.

### 8. RPF files (AES / NG)

`rpf defrag` handles plain and AES / NG archives (its encryption is kept as it was). `rpf check`
reads encrypted directory tables through the vendored fivefury backend, and three CLI commands work
on plain, AES and NG archives alike:

```bash
gtav-asset-repair rpf ls update.rpf                          # entries; --json PATH|- for the machine form
gtav-asset-repair rpf extract update.rpf out/                # resources become standalone RSC7 files
gtav-asset-repair rpf replace update.rpf common/data/action/branches.meta edited.xml
```

`rpf replace` writes in place and leaves `update.rpf.bak` (`--output` writes a new archive, `--no-bak`
skips the backup). Binary entries take the file's logical content; resource entries take a standalone
RSC7 container. The archive-level encryption (OPEN / AES / NG) is never changed, and the replaced entry
keeps its compression form and encrypted flag. The new archive is written under its final file name,
read back and compared byte for byte, and only then replaces the target. NG/AES table keys depend on
the file name: a `.bak` has to be renamed back before it can be opened, and a file meant to stand in
for `update.rpf` must keep that name. Policy and measurements: [docs/rpf-check.md](docs/rpf-check.md).

## Install

**Windows, no Python:** download the `gtav-asset-repair-*.zip` from the
[latest release](https://github.com/wokken198/gtav-asset-repair/releases/latest), unzip the **whole
folder** (the exe needs `_internal/` next to it) and run `gtav-asset-repair.exe`. If Windows SmartScreen
blocks it (a fresh build has no signature), run `Run.bat` instead — a batch file is not blocked.

**Where to write:** point the output folder somewhere inside your user profile (e.g. `Documents\gtav`),
not at the Desktop root or a drive root. Windows folder protection sometimes lets Explorer create folders
there but refuses the same call from an unsigned app, and the tool reports it as `WinError 5`.

**From source:**

```bash
pip install -e .
```

Python 3.11+, `numpy`, `Pillow`, `pycryptodome` (all installed by `pip`). One optional extra:

- **texconv.exe** (DirectXTex) — only `normals` and `scale` use it; on `PATH`, next to the exe, or pass
  `--texconv`. The portable build already ships it.

## Quick start

1. `Add folder` — point it at a folder of `.ytd` (or `.dds` for normal maps).
2. Pick the long-edge limit (`1024` is the usual sweet spot for vehicles).
3. `Analyze` → see VRAM and file savings before anything is written.
4. `Compress` → each dictionary is rewritten in place and the original is kept as `.bak`. The CLI
   `lite` command writes `<name>_lite.ytd` beside the source unless `--inplace` is passed.
5. Launch the game and check the result. Anything that looks wrong: rename the `.bak` back (for a CLI
   `_lite.ytd`, just delete it — the source was never touched).

The footer link and the note in the corner are there because step 5 is not optional for aggressive runs.

## CLI

Eleven subcommands. Seven of them accept `--json` — `audit`, `ytd list`, `lite`, `mips check`,
`ped check`, `gen8to9` and `rpf check` (`--json` alone prints to stdout, `--json path` writes a
file; `ped check` and `ped shoes` take a path only). `--work` and the exit-code convention are the same
everywhere:

| command | what it does |
|---|---|
| `gtav-asset-repair normals` | badge diffuse map → tangent-space normal map (DDS) + contact sheet |
| `gtav-asset-repair audit` | CPedVariationInfo (`.ymt`) check against vanilla's rules |
| `gtav-asset-repair scale` | DDS rescaling that keeps pixel format and mip depth |
| `gtav-asset-repair pack` | build a `.ytd` from a CodeWalker-style XML + a folder of DDS, restoring gen9 header bits from `--original` |
| `gtav-asset-repair ytd list` | read-only dump: name, size, format, mips per texture |
| `gtav-asset-repair mips check\|fix` | flag short mip chains, or fill them by the in-game rule |
| `gtav-asset-repair lite` | shrink the textures inside `.ytd` files (cap / tier / agg) |
| `gtav-asset-repair ped check\|fix` | audit or repair `.ymt` ↔ `.ydd` pairs, keeping a `.bak` |
| `gtav-asset-repair rpf defrag` | rebuild an `.rpf` contiguously; `--dry-run` reports what it would reclaim |
| `gtav-asset-repair rpf check` | read-only crash scan of `.rpf` archives (`--deep` reads the YED tables and YFT collision octants) |
| `gtav-asset-repair rpf ls` | list entries of a plain or AES/NG-encrypted archive (`--json PATH\|-`) |
| `gtav-asset-repair rpf extract` | extract a plain or AES/NG-encrypted archive; resources are written as standalone RSC7 files |
| `gtav-asset-repair rpf replace` | replace one entry, keeping the archive encryption and the entry's stored form; keeps `<archive>.bak` |
| `gtav-asset-repair ped shoes` | audit or set the shoe (footstep) hash in ped `.ymt` files |
| `gtav-asset-repair gen8to9` | upgrade a Legacy folder to Enhanced: `.ytd` re-headered, `.ydd` and `.yft` rebuilt for gen9, `.ymt`/`.yld` copied, `.yed` vtables raised |
| `gtav-asset-repair yed check\|fix` | print a `.yed`'s version/VFTs, or raise its gen8 vtables to the gen9 pair |

```bash
# normal map next to the source (strength defaults to 2.0)
gtav-asset-repair normals badge.dds --strength 3.0 --fmt DXT5

# what is inside an archive, and which chains are short
gtav-asset-repair ytd list car.ytd
gtav-asset-repair mips check car.ytd

# shrink a folder in place, originals kept as .bak
gtav-asset-repair lite "D:\mods\cars" --mode cap --cap 1024 --inplace

# ped audit, then repair (dry run first)
gtav-asset-repair ped check "D:\mods\peds"
gtav-asset-repair ped fix "D:\mods\peds" --apply
```

`--work DIR` anchors every default output below one folder; explicit `--out` still wins.
`mips check`, `mips fix` and `ped check` exit `2` when they find problems, so they can gate a build.

### Per-command notes

- **normals** — one diffuse map in, one `_n.dds` beside it. The defaults match vanilla badge intensity;
  raise `--strength` only if the result reads flat.
- **scale** — same format, same mip depth, just smaller. It never upscales.
- **pack** — rebuild a `.ytd` from XML + DDS. Pass `--original` with a reference archive so the gen9
  render-target bits survive; without them dashboard dials and similar scripted targets crash when drawn.
- **lite** — `cap` cuts anything longer than the limit, `tier` snaps to 1024/1536/2048, `agg` also swaps
  formats. `script_rt_*`, render-target-flagged textures, normal and spec maps keep their format,
  and nothing under 1024 px is touched.
- **ped check|fix** — `fix` is a dry run unless `--apply`, and it re-reads what it wrote.
- **gen8to9** — Legacy folder in, Enhanced folder out. `.ytd` gets a new header and the same pixels,
  and render-target textures (`script_rt_*`, dashboard dials) keep their flags; `.ydd` is rebuilt at
  version 159 while every mesh, channel and index stays identical to the source; `.yft` is rebuilt at
  version 171 against the gen9 runtime class tables, keeping every mesh channel, material, physics LOD,
  bound and glass pane; `.ymt`/`.yld` are copied byte for byte.
  `--dry-run` prints the plan, the optional `dst` argument defaults to `<work>/gen9`, and every
  converted archive is read back and compared texture by texture (`.ytd`), mesh by mesh (`.ydd`) or
  fragment by fragment (`.yft`).
  Seven of the 18 vanilla vehicle dictionaries come out byte-identical to CodeWalker's own converter;
  the other eleven match semantically. All 41 vanilla ped `.ydd` files come out channel-for-channel
  identical to the gen8 source and to CodeWalker's gen9 output. The 24 vanilla vehicle `.yft` files
  match the shipped gen9 fragments on all six runtime class VFTs and on the gen9 material defaults.
  Collision bounds are int16 quantised in gen9, so their coordinates move by at most one step.

## Safety rules

- **Keep your own copy.** The `<name>.bak` this tool leaves behind is a last resort for a bad write, not
  a substitute for your own backup. If you overwrite or delete the source outside the tool, nothing here
  can bring it back.
- **Backups** — anything written in place leaves `<name>.bak`, and an older `.bak` is replaced only after
  the new file has been read back and checked.
- **Dry run by default** — `ped fix` prints what it would change; nothing is written without `--apply`.
- **No silent format changes** — shrinking only touches dimensions. Format swaps happen only in `agg`
  mode, and never on `script_rt_*`, normal maps or spec-type textures where alpha carries shader data.
- **Wrong input fails loudly** — a gen9 archive read as legacy returns zeroed sizes, so the header is
  checked and a mismatch stops with an error instead of printing plausible nonsense.

## Performance

- Parsing a `.ytd` costs ~0.2 s in pure Python and four are read at once, so a 41-archive scan lands under
  a second; the GUI still runs it on worker threads to stay responsive.
- Shrinking is dominated by texture count and size: a 76-archive car pack takes a few minutes because
  every texture is decoded and re-encoded.
- Two numbers are reported — **VRAM** (decoded footprint, what matters in game) and **file size** (what
  is read from disk). gen9 archives are zlib-compressed, so file size is much smaller than VRAM.

## Development

```bash
python -m unittest discover -s tests -v     # 209 tests
powershell -ExecutionPolicy Bypass -File packaging/build_win.ps1   # exe + portable zip
```

```
src/gtav_asset_repair/   cli.py, dds.py, normals.py, ymt.py, ped.py, ytd.py, ytd_write.py, lite.py,
                        rpf.py, rpf7.py, settings.py, gui.py, gui_pages.py, gui_convert.py,
                        gen8to9.py, vendor/ (fivefury, trimesh)
tests/                   test_core.py, test_lite.py, test_ped.py, test_gui.py, test_gui_convert.py, test_gen8to9.py
packaging/               PyInstaller entry point, build script, portable README
dsh-plugin/              DeepSeek Harness bundle (the same operations as DSH tools)
market/                  DSH market index entry
docs/                    reference notes (index in docs/README.md) and images/
```

Archives are read and written by a **vendored fivefury** build (Unlicense) plus a self-contained RPF7
reader, so every page is pure Python and none of them need CodeWalker, OpenIV or .NET.

## Optional: DeepSeek Harness bundle

`dsh-plugin/` exposes the same operations as DSH tools (`gta_badge_normal`, `gta_ytd_lite`,
`gta_ped_check`, `gta_ped_fix`, …). The Python package is vendored inside, so nothing needs to be
pip-installed. Details: [dsh-plugin/docs/DETAIL.md](dsh-plugin/docs/DETAIL.md).

## Known limits

**What it covers**

- ✅ **Vehicle and ped assets.** `.ytd`, `.ydd`, `.yft`, `.ymt`, `.yld` and `.yed` expression dictionaries for car packs and ped models.
- ✅ **Legacy → Enhanced.** gen8 → gen9 for `.ytd` / `.ydd` / `.yft`. `.ymt` and `.yld` exist in both
  generations and are copied through unchanged — but a copied file is not a native-gen9 rebuild:
  the native gen9 samples differ from gen8 (a different leading VFT in `.ymt`; 509 of 24,576
  payload bytes in `.yld`).
- ✅ **Same work on gen8 and gen9 files.** Texture compression, mip chains, `.ymt` ↔ `.ydd` audits and
  `.rpf` defrag — none of these care which generation the file came from.

**What it does not do**

- ❌ **No world assets.** Buildings, interiors, MLO portals, standalone static YDR props and animation
  data have no path here. Pointing it at those ends in a skipped file, not a conversion.
- ❌ **No gen9 → gen8.** The newer layouts carry information the older engine cannot express.
- ❌ **No model editing.** Bad UVs, bad bones and broken shader logic stay bad — if the source mesh is
  wrong, the output is wrong.
- ❌ **No FiveM escrow.** Those assets are encrypted and nothing here decrypts them.
- ❌ **No `.ymt` / `.yld` rewrite.** Both files are copied byte for byte; the native gen9 layouts
  (see above) are not rebuilt.

**Deliberate behaviour, not gaps**

- **Write styles.** The GUI's texture compression, mip repair, ped repair and RPF defrag rewrite the
  original and keep a `.bak`; the CLI `lite` command writes `<name>_lite.ytd` unless `--inplace` is given.
- **Encrypted children and locked entries.** Children are only rewritten when they can be read: a
  readable plain child is rebuilt and kept only when smaller. AES / NG children are compacted
  recursively only inside an encrypted outer archive; inside a plain (OPEN) archive they stay
  untouched and are counted as locked. Unreadable plain subtrees and deflated or entry-encrypted
  child entries are locked as well. The outer `.rpf` is always re-laid out; the report states what
  was kept.

## Reporting bugs

Include:

1. the file that broke, or a smaller sample that still reproduces it,
2. the report line from the GUI, or the full CLI output including the `[exit code: N]` line,
3. your version — the GUI footer shows it,
4. whether the unpacked folder still has `_internal/` next to the exe.

"It crashed" alone cannot be diagnosed: nearly every failure here is one specific byte in one specific
archive.

## Building on this

Putting a UI, a wrapper or a fork on top is welcome — MIT, keep the notice:

> Badge normal mapping and YTD tooling by wokken198, MIT licensed — https://github.com/wokken198/gtav-asset-repair

What is not fine: shipping this code without the notice, or redistributing game assets (`.dds`, `.ytd`,
`.ydd`, `.ymt`, brand art) as if they were yours — none of those are in this repository to begin with.

## License

MIT for the code. Game-derived assets are not covered and are not shipped here.

<br>
<br>

![lang](https://img.shields.io/badge/lang-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-e04a4a)
## 中文简介

**gtav-asset-repair** 是一个面向 **GTA V（增强版 gen9 / 旧版 gen8）** 的资源处理台，七个页面全部
自带读取器：**把旧版 `.ytd` / `.ydd` / `.yft` 转成 gen9 布局**、生成 Badge 法线、压缩贴图字典、
补齐 MIP 链、校验 `.ymt` 与 `.ydd`、整理 RPF、只读诊断 RPF 崩溃。桌面版和命令行都有，不依赖
CodeWalker、不依赖任何外部转换工具。

| 页面 | 干什么 |
|---|---|
| **Gen8→Gen9 转换** | 旧版 `.ytd` / `.ydd` / `.yft` 按 gen9 结构重建，`.ymt` / `.yld` 原样复制，`.yed` 换成 gen9 虚表 |
| **法线生成（DDS）** | Badge 漫反射图生成切空间法线图，强度 / 模糊 / alpha 权重可调 |
| **纹理压缩（YTD）** | 缩小 `.ytd` 里的贴图，原文件保留 |
| **MIP 检查（YTD）** | 每个 `.ytd` 一行：数出缺级贴图，按游戏规律补齐整条链 |
| **Ped 修复（YMT）** | 核对 `.ymt` 与 `.ydd`，修掉参数漂移；点选看详情、写鞋声 |
| **Defrag（RPF）** | 重排 `.rpf`，把替换文件留下的空洞还回来 |
| **RPF 诊断** | 只读扫描 `.rpf`：缺/错 RSC7 头、坏压缩流、越界条目，深度查 YED 表与 YFT 碰撞八分位（WARN） |
| **RPF 读写（AES / NG）** | 列出 / 解包 / 替换明文或加密目录表的归档条目；写回保持档案加密与条目形态（CLI） |

### 1. Gen8→Gen9 转换

选文件夹、按「转换」即可。每个归档换成自己的新版本号（贴图 13 → 5、drawable 165 → 159、
fragment 162 → 171），逐文件一行报告，末尾给总计。已经是 gen9 的文件会被跳过，重复跑是安全的。
13 MB 的 body 文件约 8 秒，一个 Vehicle（body、`_hi`、贴图）约 15 秒。

**为什么走重建而不是改字节。** CodeWalker 的 Asset Converter 和 Cfx 的 Alchemist 都是就地改字节：
快，但只保住它们认得的东西。这个工具把每个字段解码、按 gen9 布局重建、再和源文件逐值比对，
因此多出三件修补器做不到的事：

| | CodeWalker | Alchemist | 本工具 |
|---|---|---|---|
| `script_rt_*` 渲染目标标志 | 丢失（`0`） | 改写（`0x40010`） | 按原值保留（`0x1010000`） |
| fragment 运行时类 VFT | 保留 legacy 表 | 原样不动 | 切到 gen9 |
| gen9 材质默认值 | 清零 | 部分补齐 | 按 gen9 定义补齐 |

第一行不是细节：带 `script_rt_*` 渲染目标的 `.ytd` 丢了标志，Vehicle 一刷出 GTAV 就崩，不报错、贴图不显示，
包直接加载失败。这个坑查了一整天，知道字段是关键之后修起来只有一行。修补器把它当字节读，
没有理由去看它。

代价是速度，换来的是**每个输出字段都能和源文件对照**（`gen8to9 --json` 逐文件报告，测试里用
GTAV 自带 gen9 样本做整文件比对），以及**不写目标格式没定义的东西**（旧版独有的材质参数在写出时
丢弃，而不是带进一个会忽略它们的格式）。被丢弃的非默认旧值会在转换备注里写明 shader、参数和原值。
源文件从不修改。

**两个世代一批处理。** 每个归档按自己的 RSC7 版本读写（5 = 增强版，13 = 旧版），混装的一批
出来还是混装的：不会静默升级，也不会把旧文件写进错误的世代。转换是显式的一步；解不出来的文件
记为跳过并附原始报错，不会写出半成品。

**表情字典（`.yed`）。** gen8 与 gen9 的 `.yed` 数据布局相同，唯一不兼容的是引擎加载的两个虚表
地址（gen8 是 `0x40573560` / `0x405A3558`，gen9 是 `0x40700198` / `0x4074F320`）。gen9 引擎会
解引用 gen8 的地址并崩溃，所以转换把它们改成 gen9 值、围绕未改动的数据页重建 RSC7 容器；已经带
gen9 地址的文件原样复制。一本 4 个表达式的字典不到一秒就能转完。支持的文件：`.ytd`、`.ydd`、
`.yft`、`.ymt`、`.yld`、`.yed`。

### 2. 法线生成（DDS）

拖进一张 `.dds`，按「生成」，旁边出现 `_n.dds` 和一张打光预览。高度取自亮度，所以刻字保持原形；
图集边缘强制留平，文字四周不会出现矩形边框。**强度默认 2.0**，与 GTAV vanilla Badge 一致，觉得平再往上调。

给自制真 Badge 的人用：一张平面 logo 是贴纸，带法线的 logo 才会像原版那样吃光。

### 3. 纹理压缩（YTD）

`分析` 只读 RSC7 头，先告诉你大概能省多少；`压缩` 原地重写 `.ytd` 并保留原文件为 `.bak`。
命令行 `lite` 默认另存 `<name>_lite.ytd`，加 `--inplace` 才原地重写并留 `.bak`。
三种模式：超限就缩、就近档位、或按游戏规律「封顶 + 转格式」：
不透明 → BC1，带 alpha → BC3，法线 → BC5（带 alpha 的法线保持原格式）；灰度颜色图不转 BC4。
已压缩的不重压（仅不透明 BC3 → BC1）；`script_rt`、带 render-target 标志（gen9 描述符位）的贴图与标为跳过处理的贴图保持原格式；1024 以下不缩放（方式 3 仍可转格式）。

实测：10 个贴图字典按 1024 封顶，文件 155.2 MB → 70.4 MB（−55%）；
16 张 2048² 的 ped 字典缩到 1536，文件 −36%；386 个 Vehicle 的 796 张 Badge 重建为 256 DXT5 全链，−33%。

> **显存与硬盘。** 显存数字在文件写回的瞬间就生效；硬盘数字要等归档重打包才真的还回来——
> 替换掉的字节在被 defrag 之前一直占着空位。那是第 6 页做的事。

### 4. MIP 检查（YTD）

只处理 .ytd 字典：按游戏规律补齐过短的 mip 链——链在短边到达 4 时停止（1024²→9 级、256×128→6 级、4×4→1 级）；
1 mip 的徽标/仪表等专用图与 script_rt_* 不动。表格每行一个 YTD，显示贴图数与缺 mip 数；勾选后「补齐选定」
整档补齐并留 `.bak`。

### 5. Ped 修复（YMT）

Ped 的 `.ymt` 声明每个组件有几个 drawable、几张贴图。当这些数字和 `.ydd` 实际不符——多半是有人在
Blender 里改了组件却忘了变化文件——GTAV 就会出现部件错位、LOD 异常、出生崩溃。`检查` 比对两边，
`修复所选` 把 `.ymt` 修剪到 `.ydd` 的实际内容，并重新读一遍证明还能解析。规则见
[docs/ped-ymt-rules.md](docs/ped-ymt-rules.md)。

### 6. Defrag（RPF）

压缩只释放内存；硬盘上的归档在被整理之前大小不变，因为替换掉的文件留下了空洞。这一页把内容
重新连续排列、重写目录表，把空间还回来。子归档只有能读出时才会重写：明文外层（OPEN）里的明文
子档走明文写入器，重建后更小才替换；读不全的子档与 NG/AES 子档原样保留，计入 locked。

加密档案（AES / NG 目录表）也支持 defrag：走 vendored fivefury，档案级 encryption 保持不变，存储
载荷原样拷贝（条目级加密标志与存储形态不变），结果经读回校验（加密、条目标志、存储字节哈希）后
才替换目标。加密外层（AES/NG）里，AES/NG 加密子档递归整理，可读的明文子档走明文写入器（仅在
更小时替换）；deflate 或条目级加密的子档条目保持原样并计入 locked。
加密写入器把文件末尾补齐到 2,048 字节，因此小于该值的尾部空隙（实测官方 NG 包都是 0.00%）回收
为 0.0%；真实 8 KB 的洞会被完整回收（101,441,536 → 101,433,344 B，仍 NG，OpenRAGE verify 0 errors）。

### 7. RPF 诊断

只读扫描 `.rpf`，找出会让游戏崩溃的字节形态。

![RPF 诊断页：一次深扫后报出四条 YFT-OCTANT-EMPTY WARN](docs/images/app-rpfdiag.png)

这页读取归档目录，逐条报告从字节里能证明的问题：资源条目缺 RSC7 头（CodeWalker 写入的签名）、
压缩流解不开、条目载荷越过归档末尾、加密目录表。AES/NG 加密表经 vendored fivefury 解密后照常
逐条检查，嵌套子 `.rpf`（明文或加密）递归穿透；每个档案（母档与每个子档）另给一行 `GAP RPF-GAP`
空隙报告（字节与占比）。默认扫描还会对带独立 RSC7 头的 resource 条目比较头的 word3/word4
（sysf/gfxf）与 RPF TOC：不一致报 `RES-FLAGS-MISMATCH`（引擎按 TOC 段大小解压，旧值会
ERR_GEN_ZLIB_1 / 崩溃）；勾上「深度扫描」后，还会读 YED 表达式表与 YFT 碰撞八分位。INFO 提示只留在
JSON 里，文本报告与页面只显示错误、警告与空隙行。

YFT 物理 bound 的 octant 表有空项、或条目索引越过顶点数组时，报 `YFT-OCTANT-EMPTY` /
`YFT-OCTANT-BADIDX` 的 WARN，写明受影响的 physics child、计数与可能的后果（碰撞查询落入空
octant 可能越界读取并崩溃 0xC0000005；取决于查询落点，不是必崩）。`octants is None`（无表）
合法、不报。报告与摘要跟随界面语言，切换即时重绘、不用重扫。没有问题的包只打一行 `OK`，
全程只读。

### 8. RPF 文件读写（AES / NG）

`rpf defrag` 支持明文与 AES / NG 加密档案（保持原加密）。`rpf check` 能识别加密目录表并经
fivefury 读取。CLI 还有三个命令对明文、AES、NG 归档通用：

```bash
gtav-asset-repair rpf ls update.rpf                          # 条目列表；--json PATH|- 机器可读
gtav-asset-repair rpf extract update.rpf out/                # resource 导出为 standalone RSC7 文件
gtav-asset-repair rpf replace update.rpf common/data/action/branches.meta edited.xml
```

`rpf replace` 原地写回并保留 `update.rpf.bak`（`--output` 另存新档、`--no-bak` 不留备份）；binary
条目传逻辑内容，resource 条目传带 RSC7 头的 standalone 容器。档案级 encryption（OPEN / AES / NG）
不变，替换的条目保持原压缩形态和加密标志。新档案以最终文件名写出、读回逐字节校验通过后才替换
目标。NG/AES 表密钥依赖文件名：`.bak` 要先改回原名才能打开；要顶替 `update.rpf` 的文件名必须
仍是 `update.rpf`。策略与实测见 [docs/rpf-check.md](docs/rpf-check.md)。

## 安装

**Windows，无需 Python：** 从 [最新发布](https://github.com/wokken198/gtav-asset-repair/releases/latest)
下载 `gtav-asset-repair-*.zip`，**整包**解压（exe 需要旁边的 `_internal/`），运行
`gtav-asset-repair.exe`。若被 SmartScreen 拦下（新构建没有签名），改双击 `Run.bat`——批处理不会被拦。

**输出放哪：** 选用户目录里的位置（如 `文档\gtav`），不要放在桌面根目录或盘根。Windows 的文件夹
保护有时允许资源管理器在那里建目录，却拒绝没有签名的程序做同样的事，报 `WinError 5`。

**从源码：** `pip install -e .`，需要 Python 3.11+、`numpy`、`Pillow`、`pycryptodome`（由 pip
自动安装）；`texconv.exe` 只有 `normals` 与 `scale` 用得到（便携版已内置）。

## 快速上手

1. `添加文件夹`，选一个 `.ytd` 目录（法线页选 `.dds`）。
2. 选长边上限（Vehicle 一般 1024）。
3. `分析`：先看显存和体积能省多少。
4. `压缩`：原地重写 `.ytd`，原文件保留为 `.bak`（命令行 `lite` 默认另存 `<name>_lite.ytd`，加
   `--inplace` 才原地重写）。
5. 进 GTAV 看效果。不对就把 `.bak` 改回来（命令行另存的 `_lite.ytd` 直接删掉，源文件没被碰过）。

## 命令行

十一个顶层子命令（`normals`、`audit`、`scale`、`pack`、`ytd list`、`mips`、`lite`、`ped`、`rpf`、
`gen8to9`、`yed`）覆盖上面全部能力。其中七个支持 `--json`（`audit`、`ytd list`、`lite`、`mips check`、
`ped check`、`gen8to9`、`rpf check`），适合脚本批量跑。`rpf` 子命令另含 `ls`、`extract`、`replace`
（明文 / AES / NG 通用；`rpf ls --json` 同样可用）；`ped shoes --json PATH` 也可输出 JSON。
完整参数表见[英文的 CLI 一节](#cli)。

## 安全规则

- **自己也要留一份。** 工具留的 `<name>.bak` 是写坏时的最后一道保险，不是你自己备份的替代品；
  在工具之外覆盖或删掉源文件，这里救不回来。
- **留备份：** 任何原地写入都会留下 `<name>.bak`，且只有新文件被读回校验通过后才替换旧的 `.bak`。
- **默认只演练：** `ped fix` 不加 `--apply` 只打印会改什么。
- **不偷偷改格式：** 缩放只动尺寸；换格式只在「激进」模式，且跳过 `script_rt_*`、带
  render-target 标志的贴图、法线、spec 类（那些贴图的 alpha 存着 shader 数据）。
- **错误的输入会明确失败：** 把 gen9 当旧版读会得到全零尺寸，所以版本头会被校验，对不上就报错，
  而不是打印一堆看起来合理的垃圾。

## 已知限制

**能做什么**

- ✅ **只处理 Vehicle 与 Ped 资源**，相关 `.ytd`、`.ydd`、`.yft`、`.ymt`、`.yld`、`.yed`（表情字典）。
- ✅ **Legacy → Enhanced。** `.ytd` / `.ydd` / `.yft` 从 gen8 转 gen9。`.ymt` 和 `.yld` 两代都有，转换器原样复制
  ——但复制品不是原生 gen9 重建：原生 gen9 样本与 gen8 不同（`.ymt` 开头 VFT 不同；`.yld` 的 payload
  24,576 字节里差 509 字节）。
- ✅ **两代通用的整理工作。** 贴图压缩、MIP 链、`.ymt` ↔ `.ydd` 校验、`.rpf` 碎片整理——
  这四样不分世代，gen8 的文件也能直接用。

**做不到什么**

- ❌ **不碰世界资源。** 建筑、内饰、MLO 传送门、独立静态 YDR 道具、动画数据都没有路径；
  指向那些文件只会被记为跳过，不会产出结果。
- ❌ **没有 gen9 → gen8。** 新布局里有些信息旧引擎表达不了。
- ❌ **不编辑模型本体。** UV、骨骼、shader 逻辑坏了它不管——源网格是坏的，输出就是坏的。
- ❌ **读不了 FiveM escrow。** 那是加密的，这里没有解密能力。
- ❌ **不重建 `.ymt` / `.yld`。** 这两种文件逐字节复制；原生 gen9 的布局（见上）不重写。

**以下是有意为之，不是缺陷**

- **写盘方式。** GUI 的贴图压缩、MIP 修复、Ped 修复与 RPF 整理都是原地重写并保留 `.bak`；命令行
  `lite` 默认另存 `<name>_lite.ytd`，加 `--inplace` 才原地写。
- **加密子档与锁定条目。** 子档只在能读出时才重写：可读的明文子档重建后更小才替换。AES/NG
  加密子档只在加密外层里递归整理；明文（OPEN）外层的加密子档原样保留、计入 locked。读不全的
  明文子树、deflate 或条目级加密的子档条目同样锁定。最外层总会重新排布，整理报告会写明保留了
  什么。

## 报告问题

请附上：出问题的文件（或能复现的更小样本）；GUI 里的报告行，或命令行完整输出（含
`[exit code: N]` 那行）；版本号（GUI 左下角有）；exe 旁边是否还留着 `_internal/`。

只说「崩了」没法查：这里的失败几乎都是某个归档里的某一个字节。

## 许可

MIT。可以自由使用、修改、再分发，包括商用；唯一的义务是保留 `LICENSE` 里的版权与许可声明。
附上仓库链接或 crediting wokken198 只是友好的请求，不是条款。
