# fivefury evaluation — can it replace CodeWalker.Core?

Why this document exists: the toolkit originally shelled out to CodeWalker's
`CodeWalker.Core.dll` through PowerShell for every `.ytd`, `.ydd`, `.ymt` and
`.yft` read or write. That dependency has no licence (so the DLL cannot be
redistributed) and its `dev48` build corrupts ymt writes. fivefury is a
permissively licensed pure-Python/native wheel that claims the same formats.
This document records what was measured, what still needs a patch, and what the
move cost.

Evaluated 2026-11: `Hancapo/fivefury` 0.5.1 (`fivefury-0.5.1-cp311-abi3-win_amd64.whl`,
3,943,728 B, sha256 `529142f9ffa08443…`, **Unlicense**). Samples: gen8 and gen9
ped and vehicle sets kept outside the repository (read-only). Every claim below
is labelled **measured**, **documented** or **inferred** the same way the rest of
the codebase is.

## Verdict

fivefury replaces CodeWalker for the whole toolkit, with three patches that live
in our tree (so the vendored copy stays byte-identical to upstream 0.5.1 and can
be replaced wholesale on upgrade).

| area | result |
| --- | --- |
| `.ytd` read | **measured OK** — 95 of 95 archives agree with CodeWalker field for field |
| `.ytd` write, gen9 | **measured OK** after patch #1 (`ytd_write.py`): 0-field header diff, identical pixels |
| `.ytd` write, legacy | **measured OK** after patches #1/#2 plus 4 KB payload alignment and source-size padding; confirmed in game |
| `.ytt`/descriptor bits | preserved by the same patch #1; `script_rt_*` render-target bit survives |
| `.ymt` read / write | **measured OK** on both generations — 41/41 vanilla round-trip, repairs land on the intended component |
| `.ydd` read, gen9 | **measured OK** — drawable counts match the ymt on all samples |
| `.ydd` read, gen8 | **measured OK** after patch #3: legacy streams carry a trailing adler32 |

The only gap left is legacy `stride` handling on **scaled** textures (see
*Known limits*), and four archives whose texture names are outside ASCII, which
the writer now refuses instead of renaming.

What it does **not** provide: a CodeWalker-compatible XML layer. Our
`export → scale → pack` pipeline used `.ytd.xml` / `.ydd.xml` / `.ymt.xml` as the
intermediate format; with fivefury the intermediate is live objects, so
`ytd.py`, `ped.py` and `ymt.py` changed shape. See *Migration*.

## Why fivefury, and not one of the alternatives

Screened 2026-11 via api.github.com, filtering on licence first (a binary we
cannot redistribute is not a candidate):

| repo | licence | one-line judgement |
| --- | --- | --- |
| **Hancapo/fivefury** | **Unlicense** | full YTD/YMT/YDD read+write, both generations, prebuilt abi3 wheel — **the only viable replacement** |
| Sollumz/szio | szio MIT; pymateria 0.2.1 **proprietary** (CfX licence agreement, wheel metadata `LicenseRef-Proprietary`) | szio covers YFT/YDD/YTD/YBN/YMAP/YTYp but not YMT/YED; binary I/O needs the pymateria wheel (Windows-only, per-CPython-version) → **cannot embed** in the MIT build |
| Hancapo/texfury | none (`license: null`) | image↔DDS helper; no licence file = all rights reserved → **cannot embed** |
| VIRUXE/rage-formats | Unlicense | Rust; RSC7/drawable/meta parsing, no writer pipeline → FFI cost, narrow scope |
| RatPrez/ragekit | NOASSERTION | C++20, reads+writes the right formats, licence unverified |
| Ryanathlawi/wun-studio | MIT | `core/ytd_writer.py` emits **legacy only** (`YTD_VERSION = 13`), no gen9, no YMT → reference only |
| dexyfex/CodeWalker | none | what we shipped against; no licence file → cannot redistribute the DLL |

Licence note (2026-12-16): the Sollumz row used to say GPL-3.0 for the binary backend. The
binary backend is the separate `pymateria` wheel; its 0.2.1 metadata declares
`License-Expression: LicenseRef-Proprietary` and a CfX licence agreement (PDF linked from
Sollumz's `dependencies.py`), while `szio` itself is MIT. Either way the binary path is not
redistributable in this MIT build, and szio has no YMT/YED reader, so fivefury stays for the
toolkit. Blender-side vehicle geometry work uses Sollumz + pymateria and is independent of
this toolkit.

No MIT/Unlicense fork of CodeWalker exists (`CODEWALKER-IMPROVED` and
`red40_clothing_packer` are `null`/`NOASSERTION`; `6to5m` and `ClothingStudio`
are GPL-3.0). PyPI has no `gta`-format package. So the choice was fivefury or
keep writing our own serialisers — an estimated 2–3 days for YMT alone,
before the already-working YDD path.

## Results

### 1. `.ytd` read — parity with CodeWalker

The old bridge (`ytd_inspect.ps1` → `YtdFile.Load`) and the vendored fivefury
were run on the same archives and diffed:

| archive | generation | textures | lines compared | result |
| --- | --- | --- | --- | --- |
| `gen9/HarleySS.ytd` | gen9 (v5) | 32 | 34 | identical |
| `gen8/Mai.ytd` | legacy (v13) | 32 | 34 | identical |
| `gen9/cavalcade3.ytd` | gen9 (v5) | 20 | 22 | identical |

Name, width, height, format and mip count all agree; the only mapping needed is
`BC1/BC2/BC3` → the D3D names CodeWalker printed (`DXT1/DXT3/DXT5`).

Full sweep over every archive in the sample tree: **95 of 95 archives that hold
textures read back correctly**, in 405 s including the write pass.

### 2. `.ytd` write, gen9 — header fields are not preserved by default (patch #1)

`save_ytd()` rebuilds the dictionary from scratch and takes six gen9 runtime
header fields from a hardcoded profile:

```
fivefury/ytd/model.py:23            class Texture   — no field for vft/descriptor/image flags
fivefury/ytd/catalog.py:28-40       TextureDescriptor — drops the header even earlier
fivefury/ytd/__init__.py:294-315    writes:
  :294 vft              <- profile.texture_vft        (0x1406B7940)
  :296 descriptor_flags <- profile.descriptor_flags   (0x00260208)
  :300 tile_mode        <- profile.tile_mode          (0xFF)
  :302 image_flags      <- profile.image_flags        (0x0)
  :312 usage_class      <- profile.usage_class        (0x2)
  :314 srv_vft / :315 srv_dimension
```

A plain round-trip therefore leaks and zeroes fields:

| file | textures | plain round-trip field diff |
| --- | --- | --- |
| `gen9/buffalo.ytd` | 46 | `vft` 46 → `0x1406B7940`, `image_flags` 46 → `0`, `descriptor_flags` 1 (`script_rt_dials_digital` `0x260228` → `0x260208`) |
| `gen9/HarleySS.ytd` | 32 | `vft` 32, `image_flags` 32 |
| `gen8/Mai.ytd` (legacy) | 32 | bytes `0x00-0x03` (vft) and `0x04` zeroed, `0x32` `0x80` → `0`, `0x56/0x57` stride rewritten |

The fix is `src/gtav_asset_repair/ytd_write.py`, not a fork:
`dump_headers(raw)` harvests the fifteen fields per texture from the source
archive, `_make_prepare(hint)` returns a replacement `_prepare_gen9_ytd`, and
`save(dictionary, path, source=raw)` swaps it in for one `save_ytd` call and
restores it in a `finally`. After it, the same files round-trip with
`fielddiff = {}` — 46/46 and 32/32 textures, pixels identical, RSC7 version
still 5. A `save()` without `source` falls back to the profile, which is only
correct for a dictionary built from nothing.

This is the same class of bug as `pack_ytd.ps1 -Original` re-stamping
`G9_UsageData / G9_Flags`, and it has the same purpose: the runtime addresses
and descriptor bits are not derivable from texture data.

### 3. `.ytd` write, legacy — three separate rules (patch #2)

`_prepare_legacy_ytd` (`fivefury/ytd/__init__.py:165-232`) never writes `0x00`
(vft), `0x04` or `0x32`, and computes stride itself (`:220 _row_pitch`). A
legacy round-trip with fivefury alone produces `0x00: 0xB6F0EE97 → 0`,
`0x32: 0x80 → 0`, and a re-laid container that **crashes the game on load**.
Three rules fix it, all in `ytd_write.py` as post-passes over the produced
section:

**Rule 1 — every texture starts on a 0x1000 boundary.** fivefury concatenates
payloads back to back; stock archives align every texture to 4 KB and the engine
relies on it. Measured on `gen8/Mai.ytd`: 30 of 32 textures misaligned, the
smallest offset `% 0x1000 = 2720`. In game the largest texture (head normal map)
showed black speckles across the face while everything else looked fine.
`_align_textures()` re-lays the payload in source order and rewrites each
`data_ptr`; the check then reports 0 misaligned for both `Mai.ytd` (32) and
`gtr.ytd` (65).

**Rule 2 — container flags and section sizes stay the source's.**

| | system_flags | graphics_flags | sections |
| --- | --- | --- | --- |
| source | 131072 | 3724804108 | 8192 / 81,788,928 |
| unpatched | 50331648 | 3700293621 | 6144 / 77,643,776 |
| CodeWalker | 131072 | 3489685528 | 8192 / 83,886,080 |

The unpatched build crashed on load. `_keep_size()` pads both sections back to
the sizes the source flags describe, keeps the source flags, and raises instead
of silently overflowing when the new payload cannot fit. `lite.pack_native()`
passes `keep_size_flags=True` for legacy archives only.

**Rule 3 — the semantic header fields.** After the two rules above, the only
remaining byte differences on `Mai.ytd` are `name_ptr` and `data_ptr` (relocated
into the rebuilt section, unavoidable): `vft`, `0x04`, `0x32` and `stride` are
preserved, RSC7 stays 13, pixels 32/32 identical, and CodeWalker reads the
result to a byte-identical texture table for all 32 entries.

In-game (legacy install, 2026-11-25): `05_Mai_aligned` (shrunk 4096 → 1024,
`21,448,527 → 6,766,450 B`) loads, outfit switching works, face and clothes
render correctly; `06_gtr_aligned` (repacked with no texture changed,
`1,906,693 → 1,879,228 B`) loads and renders, no
`ERR_SYS_INVALIDRESOURCE_5`. CodeWalker's own legacy writer is **not** a safe
fallback: editing one texture in `gtr.ytd` with it crashed the game, and
restoring the original texture without restoring the file did not help — the
archive had been rewritten.

### 4. `script_rt_*` render targets

These are the textures whose descriptor bit (`0x20`) makes the game treat an
archive as a render target. Dropping it is the "spawn crash on dials" bug:

```
buffalo.ytd (46 textures), unpatched:
  texture_vft      0xB6F0EE97 -> 0x1406B7940   (runtime address leaked into the file)
  image_flags      0x28 -> 0x00                (silently zeroed)
  descriptor_flags on script_rt_dials_digital: 0x260228 -> 0x260208 (0x20 bit dropped)
  after patch #1:  field differences: {}
```

Patch #1 covers this because it preserves all fifteen fields per texture rather
than special-casing render targets; the same patch fixes `pack --original`
(the `-Original` switch exists for exactly this bug) and `lite`.

### 5. `.ymt` read / write

`read_ymt` opened all 41 vanilla peds plus 18 add-on peds and agreed with the
CodeWalker XML on `availComp`, `numAvailTex`, per-component drawable lists and
`compInfos` on every pair. Round-trip (`read → save → read`, no value changed)
is semantically lossless: 0 differences on 16/16, sizes 854 / 854 / 1352 B; the
system flag word changes but nothing semantic does. `iter_ped_drawables` returns
the same counts the ymt declares.

Write lands on the **same** component — the `dev48` failure mode does not appear.
That build re-laid components: `numAvailTex [3,2,6,6]` became
`[0,3,0,2,0,6,0,6,0]`, `compInfos` 7 → 15 rows, re-exported XML 7,172 → 15,070
chars. fivefury keeps component 0 at component 0.

**The `compInfos` key trap.** Rows come back keyed by raw field-name hashes,
because fivefury's schema has no name for 6 of the 10 `CComponentInfo` fields.
The order is stable across four unrelated peds and maps positionally:

| idx | fivefury key | CodeWalker XML |
| --- | --- | --- |
| 0 | `0x2FD08CEF` | `pedXml_audioID` |
| 1 | `0xFC507D28` | `pedXml_audioID2` |
| 2 | `0x07AE529D` | `pedXml_expressionMods` (5-tuple) |
| 3 | `flags` | `flags` |
| 4 | `0x817AF4D5` | `inclusions` |
| 5 | `0x72039CC8` | `exclusions` |
| 6 | `0x6032815C` | `pedXml_vfxComps` |
| 7 | `0x7E103C8B` | `pedXml_flags` |
| **8** | **`0xD12F579D`** | **`pedXml_compIdx`** |
| **9** | **`0xFA1F27BF`** | **`pedXml_drawblIdx`** |

`jenk_hash`/`joaat` of the field names do **not** produce these hashes — index by
position rather than deriving them. `compIdx` is the `availComp` slot number
(0..11), not the `aComponentData3` position.

### 6. `.ydd` read, legacy — trailing adler32 (patch #3)

`fivefury/resource.py:394-404` uses raw deflate (`wbits=-15`) **and** demands
`unused_data == b""`. Legacy YDD streams carry a 4-byte adler32 after the
deflate data, so all three `Mai*.ydd` raised
`ValueError: resource deflate stream contains trailing data`:

```
Mai.ydd   raw inflate -> 6,291,456 B, zlib.adler32(out) = 7a9e65c2
          trailing 4 bytes                            = 7a9e65c2   <- identical
Mai.ytd   same path, unused = 0                     <- gen8 YTD has no tail
```

The tail is a genuine adler32, not a parser artefact. The fix lives in
`ped.py::_patch_deflate_tail` (accept `unused_data <= 4` when it equals
`adler32(output)`), keeping the vendored tree pristine. After it all six probed
files agree with CodeWalker: `Mai`/`MaiS`/`MaiT` 7/7, `HarleySS` 7/7, `adare4`
2/2, `a_f_m_beach_01` 17/17.

## End-to-end proofs

**Repair `adare4`** (gen9): the ymt claims 3 drawables, the ydd ships 2.
Picking the ghost component from the file: slot 4 (lower/pants) is inherited
from the vanilla ymt, and the ydd has no lower drawable, so nothing can point at
it. Repair = release `availComp[4]`, drop that component, drop its `compInfos`
row — three edits, nothing else touched. After: `availComp [0,255,1,255,…]`,
2 components, `numAvailTex [4,1]`, `compInfos [(0,0),(2,0)]`, audit 0 problems,
and the verify step re-exported with CodeWalker to confirm.

**Repair `Kasumi`** (34 declared, 31 shipped): both generations ship the
identical 1004-byte ymt, and the ydd sizes differ only because the conversion
rewrote geometry — so the mismatch predates the conversion and the generation
converter does not repair it. Trim is order-based to the ydd count: the three
missing drawables are assumed to sit at the tail, which keeps the first five
components (17/4/1/4/4) untouched and shortens the last from 4 to 1.
**This one is a structural pass with a stated assumption, not a verified
repair** — drawable names are hashes, so the missing three cannot be identified.
If the author instead dropped three drawables from an earlier component, every
later drawable shifts by one, which is the dev48 failure mode. The in-game pass
later confirmed the tail assumption (next section).

## In-game verification

Everything above is XML-level: it proves the structure is self-consistent and
unchanged, not that the game accepts it. Three failure modes only the running
game shows:

| symptom | what it means | covered by |
| --- | --- | --- |
| crash when opening the Clothing menu | `availComp` slot ↔ component mapping disagrees with the menu | A, B |
| hair on the waist, torso missing, parts detached | drawable order inside a component is permuted | A, B |
| a slot shows but selecting it does nothing | `compInfos` row points at a drawable that does not exist | B |

**A. Vanilla round-trip.** 41 vanilla ymt files rewritten by fivefury with no
value changed; audit says 41/41 ok, so any disagreement would mean the XML is
lying. Tested on five of them (`a_f_y_beach_01`, `a_f_y_business_01`,
`a_f_y_hiker_01`, `a_f_y_soucent_02`, `a_f_y_yoga_01`): each spawns, the
clothing menu opens, every slot applies, outfit matches vanilla.
**Passed — the gen9 write path is accepted by the game.**

**B. Repaired `adare4`.** Spawns, head and hair render, no lower/pants part
(the ydd has none — that is the whole repair), randomize does not crash.
**Passed.**

**C. Randomise stress.** 20–30 randomise cycles walk combinations the menu
rarely hits; a dangling `compInfos` row usually dies here.
**Passed on the above.**

**Kasumi, after the trim:** the 16 head variants are all present and usable,
confirming component 0 stayed intact. The last component (slot 10, `decl`) went
from four blank options to one blank option, and nothing else moved — exactly
what "the ydd ships 1 decl drawable, the ymt claimed 4" looks like in game. The
trim was correct and did not shift any other drawable.

Related: the gen8 and gen9 `.ydd` list the **same 31 drawable hashes in the same
order**, so one repair applies to both generations. And releasing the whole
component is **not** the right fix: setting `availComp[10] = 255` would leave the
ymt declaring 30 drawables against a ydd that ships 31, failing invariant ④
again. Removing the empty slot outright requires deleting a drawable from the
ydd — a model edit, out of scope for a ymt repair.

### Why a gen8 `.ymt` needs no separate game test

Three independent lines of evidence say the ymt layer has no generation concept:

1. **Header bytes are identical.** `Mai.ymt` (gen8, 975 B) and `HarleySS.ymt`
   (gen9, 987 B) both carry `RSC7 magic 0x37435352, version 2, system_flags
   0x20000, system_span 8192, graphics_flags 0x20000000`; only content length
   differs.
2. **The writer has no branch.** `fivefury/meta/__init__.py:219` derives
   container flags from the file's own `resource_version`; only YTD has a
   generation split (`_prepare_gen9_ytd` vs `_prepare_legacy_ytd`).
3. **The conversion tool agrees.** CodeWalker's gen8→gen9 conversion copies the
   ymt verbatim — both Kasumi generations ship a byte-identical 1004-byte ymt
   while the ydd sizes differ by 450 KB.

So `ped check` / `ped fix` do not branch on generation at the ymt level;
generation only enters through ydd reading (patch #3) and `.ytd`. The one
residual difference is the recomputed `system_flags` (`0x20000` → `0x8000004`
on a repacked file, same 8192-byte span) — a repack consequence, not a field
change.

If a gen8 write is ever tested in game, the clean experiment is two conversions
of the same ped: control = original ymt, experiment = the round-trip. Because
the converter copies the ymt byte for byte, the ymt is then the only variable.

## Packaging and vendoring

The wheel ships `fivefury/_native_abi3.pyd` (576,000 B, machine `0x8664`). Its
import table:

```
python3.dll (stable ABI → CPython 3.11+)   ✓
MSVCP140.dll  MSVCP140_ATOMIC_WAIT.dll  VCRUNTIME140.dll  VCRUNTIME140_1.dll
bcrypt.dll  KERNEL32.dll  api-ms-win-crt-*-l1-1-0.dll
```

`MSVCP140_ATOMIC_WAIT.dll` is not in a stock portable zip and must be collected
explicitly or a clean machine gets `ImportError: DLL load failed`.
`fivefury/_native.py:11` raises on import when the pyd is missing — there is no
pure-Python fallback, and RSC7 page packing lives in native code
(`resource.py:178`), so the module is mandatory.

`import fivefury` also pulls `trimesh` eagerly (`ydr/trimesh/materials.py:8`),
which nothing on our paths uses; `src/gtav_asset_repair/vendor/trimesh/` holds
three stub modules (`Trimesh`, `Scene`, `PointCloud`, `MultiMaterial`,
`PBRMaterial`, `SimpleMaterial`, `__version__ = "0.0.0-stub"`).

The vendored tree is
`src/gtav_asset_repair/vendor/fivefury/` — 459 modules, `_native_abi3.pyd`,
3.9 MB of `data/*.dat`, two shader XMLs, 11 MB total. `gtav-asset-repair.spec`
collects the pyd, `fivefury/data/*`, both shader XMLs and the VC runtime DLLs
from `%SystemRoot%\System32`. PyInstaller puts fivefury at the top level of
`_internal/` (because `pathex` puts `vendor/` on the path), so its `.pyd` and
data must land in `_internal/fivefury/`, not under
`gtav_asset_repair/vendor/`, or `Path(__file__).with_name()` fails at runtime.

### Migration cost (what actually changed)

| area | change |
| --- | --- |
| `ytd.py::inspect` | drop `ytd_inspect.ps1`, call `read_ytd` (~30 lines; `YtdInfo`/`Texture` unchanged, so the GUI needed no edit) |
| `pack` path | drop `pack_ytd.ps1`: `read_ytd` → mutate → `save_ytd` + header patches (60–100 lines) |
| `ped.py` | binary ymt/ydd read/write; `export_pair`, `repair_xml`, `align_xml`, `_reexport` deleted (80–120 lines) |
| `ymt.py` | audits the fivefury dict instead of `.ymt.xml` — key names identical |
| `cw.py`, `resources/*.ps1` | deleted; `pack` without `--original` now errors instead of guessing header fields |

Gains: three PowerShell launches and two XML serialisation passes disappear per
ped; `ped check` used to cost a `powershell.exe` cold start plus a full
ydd/ymt re-export per ped. Read throughput went from ~25 s and 4 .NET processes
for 41 dictionaries to 0.68 s with 4 workers.

### Risks worth stating

1. **Upstream is moving to .NET.** fivefury's README calls 0.5.1 the last planned
   feature release of the Python implementation; the vendored fork is therefore
   permanent, and the eventual "switch to the .NET build + sidecar" decision
   should be budgeted.
2. **The pyd is a binary blob.** Unlicense removes the *licence* problem, not the
   *trust* problem; 576 KB of prebuilt object code cannot be reviewed. This
   belongs in `NOTICE.md`.
3. **Round-trip is not byte-identical.** Sizes change (`buffalo` 7,187,987 →
   7,102,179 B) because fivefury re-packs pages at its own alignment and
   compression level. Header fields and pixels match; container layout may not.
   Any byte-wise diff workflow needs a field-level compare.
4. **No XML intermediate** means hand-editing an XML export is no longer a
   stage. It was never a user-facing feature, so this is a simplification.

## Known limits

- **Non-ASCII texture names.** fivefury reads the name table with
  `binary.py:139 .decode("ascii", errors="ignore")` and writes it with
  `resource.py:676 .encode(encoding, errors="ignore")`, so a stored
  `disque cot\xe9_n` comes back as `disque cot_n` — the byte is gone before our
  code sees the string. A write-after verify caught it as
  `written archive does not preserve the source headers: 3 texture(s) missing`.
  `ytd_write.save()` now refuses such archives up front:
  `this archive stores 3 texture name(s) outside ASCII (…); rewriting it would
  silently drop those bytes and rename the textures. Refusing to write.`
  Four sample archives hit this (`renventon.ytd`, `penumbra.ytd`, `feltzer2.ytd`,
  and the 61-byte placeholder), so the sweep result is **99 of 103 round-trip,
  4 refused with a stated reason**.
- **61-byte placeholder.** `Audi TTS/penumbra+hi.ytd` is a valid RSC7 header with
  no texture data — car packs ship an empty `+hi.ytd` so the game's extra-high
  block resolves. `ytd list` names it explicitly
  (`placeholder archive (61 bytes, no texture data)`).
- **Legacy `stride` on scaled textures.** The source stores a quarter of the
  value fivefury computes, and it is only echoed back when width/height/format
  are unchanged — so a scaled legacy texture is exactly the case where the new
  value reaches the game. That path has no in-game verification yet; the old
  CodeWalker escape hatch was removed on 2026-11-25, so it is now unsupported.
- **`compInfos` surplus rows.** A ymt declaring more drawables than the ydd
  ships is ignored by the engine (verified in game), but `ped check` still
  reports it and `ped fix` trims it. See `ped-ymt-rules.md` invariant ④.

## Reproduction

The probe scripts used for this evaluation lived outside the repository and are
not shipped. Each number above came from one of these operations:

```bash
# read parity: fivefury table vs CodeWalker XML, diff the two payloads
# gen9 header fidelity: save with and without the harvested header table
# ymt round-trip: read -> save -> read, deep-compare the dicts
# ydd: drawable counts vs the ymt; gen8 read with and without the adler32 patch
# full sweep: read -> write -> read over every .ytd under the sample tree
# baseline: ped check over the 41-vanilla folder
```

Current baselines, runnable from a checkout:

```bash
PYTHONPATH=src python -m gtav_asset_repair.cli ped check <41-vanilla-folder>   # 41/41 ok
PYTHONPATH=src python -m unittest discover -s tests -q                        # 176 tests OK
```
