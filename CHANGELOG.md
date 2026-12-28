# Changelog

Notable changes only. UI polish, internal fixes and development notes are left out on purpose.

## [0.9.3] - 2026-12-29

### Changed

- **Smaller portable build.** Pillow's AVIF and WebP codecs and its FreeType text-rendering
  module are no longer bundled: this tool only opens PNG/ICO images through Pillow and draws
  with ImageDraw/ImageTk. The portable zip drops from about 35.2 MB to about 29.5 MB. Tcl/Tk
  message catalogs are also trimmed to English and Chinese.
- **Encrypted RPF handling is faster.** The portable build now includes PyCryptodome's
  AES-256-ECB backend, which is used for encrypted RPF entries ahead of the Windows
  CNG fallback. In a packaged probe, decrypting 8 MiB took 2.2 ms with Crypto against
  120.3 ms with CNG (about 56x faster, identical output). Only the native modules the
  AES path needs are bundled: the portable zip grows by about 0.35 MB instead of the
  roughly 2.8 MB that the complete PyCryptodome hook would add. Portable users install
  nothing; `pip install` pulls PyCryptodome in automatically, and Windows CNG remains
  the fallback if the Crypto modules cannot load.
- **RPF diagnosis: `RES-FLAGS-MISMATCH` runs in the default scan.** Resource entries with a
  standalone RSC7 header are now compared against the RPF TOC `sysf/gfxf` by `rpf check` and
  GUI Diagnose without `--deep` / Deep scan. Deep scan remains for the YED and YFT checks.
- **Gen8 → Gen9: legacy-only material parameters no longer abort a conversion.** A parameter
  that Gen9 has no slot for is dropped, matching CodeWalker and Alchemist, and the per-file
  note names the shader, parameter and dropped value (for example
  `ped_default.specularFalloffMult = 250`). Legacy default values are still dropped silently.
  Covers `.ydd` and `.yft` material conversion.

### Fixed

- **Texture compression: option cards no longer clip their descriptions.** The Option 2
  and Option 3 descriptions wrap and size their cards in both languages, including the
  minimum window width. The Option 3 copy is shorter and the full rules sit under its
  `?` help dot.

## [0.9.2] - 2026-12-27

### Fixed

- **Option 3: gen9 render-target textures keep their original format.** A 657×184, 1-mip
  A8R8G8B8 dashboard texture converted to BC1 hit a `0x80000003` breakpoint at
  `GTA5_Enhanced.exe+0x1E8368A`. The trigger is the gen9 render-target descriptor bit
  (`G9_Flags` 0x260228): the same BC1 payload without that bit did not crash, and the original
  A8 format with the bit kept is safe. Textures carrying the flag now keep their original
  format in Option 3, and the flag is preserved on write-back. Detection uses the descriptor
  bit; the texture name does not matter.

## [0.9.1] - 2026-12-27

### Fixed

- Option 3: dashboard instrument textures keep their original format.
  The detection rule was revised in 0.9.2.

## [0.9.0] - 2026-12-25

### Changed

- **RPF diagnosis through encryption**: `rpf check` and the diagnosis page now decrypt AES / NG
  directory tables via fivefury, apply the same entry checks (including the deep YED / YFT checks)
  and recurse into plain or encrypted nested child `.rpf` archives. Every archive (mother and each
  child) gets a `GAP RPF-GAP` report with unused bytes and percent. Deep scan also reports
  `RES-FLAGS-MISMATCH` when a resource entry with a standalone RSC7 header has header word3/word4
  different from the RPF TOC sysf/gfxf (ERR_GEN_ZLIB_1 / BREAKPOINT risk). INFO notices are JSON
  only; the text report and the page show errors, warnings and the gap lines.
- **Defrag through encryption**: `rpf defrag` (CLI and GUI page) now also compacts AES / NG archives.
  The archive-level encryption is kept and stored payload bytes are copied verbatim (entry flags and
  stored forms unchanged). Inside an encrypted archive, encrypted child archives and readable plain
  children are compacted recursively and kept only when smaller; deflated / entry-encrypted child
  entries stay untouched (counted as locked). In a plain (OPEN) archive, encrypted child archives
  cannot be read by the plain writer, so they stay untouched and are counted as locked. The rewrite
  is read back (encryption, entry flags, stored-byte hashes) before it replaces the target. The
  encrypted writer pads the file end to 2,048 bytes, so sub-2 KB tail gaps are not reclaimed.

### Fixed

- `rpf ls` printed 0 bytes for stored (uncompressed) entries such as child `.rpf` archives; it now
  reports their real size.
- The defrag report printed the shrink percentage with a double minus (`--0.4%`) in the GUI. The
  percentage now carries its own sign, the Defrag page's status and report follow the UI language,
  and the report states how many items were left locked (encrypted or unreadable).
- `rpf replace` on an entry marked encrypted inside a plain (OPEN) archive is refused up front with
  a clear message instead of being rejected later as an encryption-flag change in the read-back.

### Added

- **Encrypted RPF archives (AES / NG)**: `rpf check` now reads archives with an encrypted
  directory table through the vendored fivefury backend instead of skipping them, and
  `rpf ls` / `rpf extract` work for plain and encrypted archives alike. New
  `rpf replace <archive> <member> <file>` replaces one entry and keeps the archive-level
  encryption id and the entry's stored form (deflated binary entries stay deflated and
  encrypted, stored and resource entries stay plain). The result is read back under its
  final file name and verified before the target is replaced; in-place writes keep a
  `.bak`. See `docs/rpf-check.md` for the write-back policy and measurements. A 3.15 GB mod
  `update.rpf` repacked to an OPEN outer table plus 222 NG child archives then entered and played
  normally in the game without read errors or crashes.

## [0.8.10] - 2026-12-22

### Fixed

- **Option 3 texture format selection**: corrected a few edge cases in the colour / normal /
  alpha detection. Results now match the rules in `docs/ingame-texture-format-rules.md`.

## [0.8.9] - 2026-12-22

### Added

- **YFT collision-octant check** in `rpf check --deep` and the GUI deep scan. A physics bound
  whose octant map has an empty octant (count 0), or an octant item outside the vertex array,
  gets a `YFT-OCTANT-EMPTY` / `YFT-OCTANT-BADIDX` **WARN** listing the affected physics
  children, the octant counts and the possible consequence (a collision query landing in an
  empty octant can read past the item array and crash with 0xC0000005; trigger-dependent).
  `octants is None` is legal and silent. The deep checkbox is now "Deep scan (YED + YFT)";
  the report and summary follow the UI language and rebuild in place without a rescan.
  The CLI and `--json` stay English.

### Changed

- **Texture compression — Option 3** is now "cap + in-game format rules": opaque → BC1, alpha →
  BC3, normal → BC5, single-channel grey → BC4 (measured on the 2015 / 2026 vehicle and ped
  archives). Already-compressed textures are kept except opaque BC3 → BC1; `script_rt_*` and
  skip-process textures stay as they are. The 1024 px size gate no longer blocks Option 3 from
  reformatting small textures (it only gates resizing).
- **The mip page** now works on `.ytd` dictionaries only (no `.dds`), one row per dictionary
  (`textures` / `missing mips`). Filling builds the chain by the in-game rule: it stops when the
  short side reaches 4 (1024² → 9, 256×128 → 6, 4×4 → 1); 1-mip badges/dials are left alone and
  `script_rt` is skipped. `expected_mips`, `mips check` and resized chains use the same
  short-side-to-4 rule (was: all the way to 1×1); 1-mip textures are no longer reported as incomplete.

### Fixed

- **VRAM / size estimates were wrong.** `tex_bytes()` did not strip the `D3DFMT_` prefix,
  counted uncompressed 32-bit textures as 4×4 blocks (16× too small) and did not know the `BC7`
  name (4 bytes per pixel instead of 16 bytes per block), so an A8R8G8B8 → BC3 job could read
  as growing by 70 % when it actually shrinks. Block formats now count 4×4 blocks (rounded up,
  matching fivefury) and plain formats per pixel. Percentages now carry a sign (negative =
  smaller, positive = larger); the file figure is marked `~` and labelled as an estimate.
- **The in-place report printed the new size twice** (`file X -> X (0%)`): the before size was
  sampled after the overwrite. It is now taken before writing.
- **Mip fill stopped at the first file it could not write and looked frozen.** A dictionary
  whose texture-name table holds a non-ASCII byte raised out of the batch. Observed: the raw
  byte `0xFD` inside the texture names `disque cot\xfd_n`, `cot\xfd_n` and `disque cot\xfd` in
  `penumbra.ytd`, and `cot\xfd_n` in `feltzer2.ytd`. `save()` refuses such names on purpose:
  fivefury's name table is ASCII with errors ignored, so the byte would be dropped and the name
  (and its hash) changed. The error was then overwritten by the finish handler. Each selected
  file is now attempted on its own: a failure is skipped with a visible reason, the rest
  continues, and the summary refreshes afterwards. Files already at their full chain are no
  longer re-exported.

## [0.8.8] - 2026-12-11

The crash-scanner release.

### Added

- **RPF diagnosis page** (the GUI face of `rpf check`): pick one or more `.rpf`
  archives, hit Diagnose, and every page lists what a crash typically leaves behind —
  missing/wrong RSC7 headers on resource entries (CodeWalker writes), broken
  compression streams (OpenIV/CW rewrites), entries that run past the archive (the
  ≥16 MiB header quirk), encrypted directories, and in deep mode the YED expression
  tables. Clean archives print a single `OK` line; the corner summary stays numeric.
- `rpf check` on the command line (`--deep`, `--json`, exit code 1 when any ERROR is
  found).
- **PED repair page** gained the per-ped detail card: select a row to see the
  ymt/ydd sizes and version pair, the drift problems and their fix advice, and the
  shoe (footstep) channel rows; the shoe combobox writes the hash through `.bak` +
  readback, one ped at a time.
- **Convert Gen8→9** accepts `.yed` expression dictionaries: the gen8 vtables
  (`0x40573560`/`0x405A3558`) are raised to the gen9 pair (`0x40700198`/`0x4074F320`)
  and the RSC7 container is rebuilt around the untouched data page; files that already
  carry gen9 are copied through. README (EN/CN) and the page description list `.yed`.

### Fixed

- `rpf check` on a 0-byte archive printed a traceback; it now reports
  `RPF-UNREADABLE · archive is too short to hold an RPF7 header` (exit 1).
- `yed check` / `yed fix` crashed with `ModuleNotFoundError: fivefury` outside the
  bundled environment; they now load the reader from `vendor/`, like the rest of the tool.
- The diagnosis deep check reported every plain-data `.yed` entry as `YED-BROKEN` (the
  import error was swallowed): plain entries are `PLAIN-STORAGE` INFO, and only a
  resource entry without an RSC7 header is an ERROR.

## [0.8.1] - 2026-12-09

### Fixed

- An empty `.yft` — a mod pack whose mesh header survived but whose vertex declaration
  did not — is now rebuilt with the retail 25-vertex base mesh instead of being copied
  unchanged. The copy kept the gen8 format, so the ped could not load and the game fell
  back to the default model. The rebuilt fragment is gen9 (171) and keeps its own
  skeleton, materials and physics.
- The conversion report shows the repair in the row note; CLI runs print it too.

## [0.8.0] - 2026-12-03

Last feature release: legal text, and the documentation rewritten against the current code.

### Added

- Every module in `src/gtav_asset_repair/` now carries a copyright and licence header.
- `NOTICE.md` gains a `Disclaimers` section: the project is unofficial, ships no game
  assets, and only rebuilds containers from an install the user already owns.

### Changed

- `docs/` is reorganised around tasks instead of history. `README.md` is a command and
  document index; `ped-ymt-rules.md` states the four invariants plus what the engine
  actually tolerates; `fivefury-probe.md` is condensed to verdict, results and limits;
  `release.md` matches `packaging/build_win.ps1`; `dsh-plugin-sync.md` describes the
  vendoring that exists now.
- The test workflow cancels superseded runs (`concurrency`), so a multi-commit push no
  longer leaves red runs behind.

## [0.7.7.8] - 2026-11-30

Three defects on the texture and ped pages.

### Fixed

- `ped fix`: trimming a `.ymt` that declares more drawables than its `.ydd` no longer removes the
  last component's only variant. Entries are trimmed component by component, keeping each
  component's first variant, so a file whose `decl` component has a single drawable keeps it.
- MIP check page: a loose `.dds` added to the list was inspected as a texture dictionary and came
  back with zero rows. It is now read through its DDS header, so its mip chain is reported.
- Textures YTD page: a file whose textures are missing usable mips is listed in red with a
  `N short mip` note. Textures below 256 px and `script_rt_*` render targets are not flagged,
  and the MIP check page counts its problems with the same rule.

## [0.7.7.7] - 2026-11-28

Two Convert-page defects, the scratch-directory fallback, and the YTD page banner.

### Fixed

- Convert page: only the last line of the report survived on multi-file runs, and the progress bar
  stopped one slice short of the end.
- Mip check and texture compression failed with `no writable scratch directory` when `%TEMP%`,
  `%TMP%` and `%LOCALAPPDATA%` were all unusable; the program folder is now the last resort.
- The YTD page banner kept its English text after switching language and still pointed at CodeWalker.

## [0.7.7] - 2026-11-27

**Gen8 to Gen9 conversion, in the GUI.**

### Added

- **Convert page** — folder in, folder out. Walks every subfolder, mirrors the tree, reports one line
  per file and stops on demand. Files that are already gen9, carry an unsupported extension or fail
  to decode are reported and skipped instead of aborting the run.
- **`gen8to9`** converts a Legacy folder to the Enhanced edition without CodeWalker: `.ytd` gets a
  gen9 layout over the same pixels, `.ydd` and `.yft` are rebuilt against the gen9 runtime tables,
  `.ymt` and `.yld` are copied through because their RSC7 version does not change. All 41 vanilla
  ped drawables and all 24 vanilla vehicle fragments come out channel-identical to their sources.
- **Render-target flags survive.** A converted car used to crash the moment it spawned when its
  texture dictionary carried `script_rt_*` dashboard textures: the converter dropped the high bits of
  `usage_data` and the game could not create the render target. Those textures keep their source flags
  now and get the gen9 render-target descriptor bit.

### Changed

- Badge normal maps default to **strength 2.0** (was 4.5) — on the page, in
  `tools/rebuild_badge_normals.py`, in the library and in `gtav-asset-repair normals --strength`.
  The slider still goes higher.
- Fragments convert about twice as fast: the preparation pass no longer walks every vertex array.
- A `.ydd` whose drawables are plain `YdrDrawable` objects keeps the gen8 structural VFTs. Raising
  them to the gen9 table crashed that pack in game while CodeWalker's untouched output loads; retail
  and streamed ped dictionaries still use the gen9 table.

### Fixed

- Bad files no longer abort a folder run. A file that cannot be decoded or written is reported with
  its error and the rest of the folder continues.
- A short but real `.ytd` (186 bytes, one texture) is no longer mistaken for a placeholder and
  version-bumped into a broken file.
- The MIP check page reads loose `.dds` files through their DDS header instead of the dictionary
  reader.

## [0.7.1] - 2026-11-25

**CodeWalker is gone. Every page is pure Python.**

Reading, compressing, MIP repair, ped work and RPF defragging run on a vendored fivefury build plus a
self-contained RPF7 reader. No CodeWalker, no OpenIV, no .NET, no PowerShell.

### Added

- **Defrag (RPF)**: rebuild an archive so the space freed by compression actually reaches disk. A child
  archive is only rebuilt when every entry inside it can be read; archives carrying encrypted children
  are left untouched, and the report says how many were skipped.

### Changed

- `pack` requires `--original`. Without the source archive the texture header fields can only be
  guessed, and guesses write archives the game rejects.
- Legacy (gen8) `.ytd` writes keep the source container flags and put every texture on a 4 KB
  boundary. That is what makes them load in game.
- RPF entries stored uncompressed stay uncompressed — the game uses `stored_size != 0` to decide
  whether to inflate.
- Portable build: 85 MB → 73 MB (zip 34.3 MB).

### Fixed

- Badge normal maps wrote the green channel with the wrong sign, so a generated emboss read as an
  engraved groove in game. **Regenerate any normal map made before this release** — the command and
  the parameters are unchanged.
- Archives larger than 1 GB no longer hang; a 3 GB `.rpf` finishes in about 13 seconds.

### Removed

- `cw.py` and the five PowerShell helpers. Only the Python readers remain.

## [0.7.0] - 2026-11-24

**Everything is called `gtav-asset-repair` now.** Breaking for anyone who scripted the old command.

### Changed

- Command: `gtatools …` → `gtav-asset-repair …`; the old entry point is gone on purpose.
- Python package: `gtatools` → `gtav_asset_repair`; the exe, the window and the bundle follow the new
  name.
- DSH bundle: `dsh-gta-tools` → `dsh-gtav-asset-repair`; tool names keep their `gta_*` prefix, so
  existing scripts still call the same functions.
- Repository: `github.com/wokken198/gtav-asset-repair` (old links redirect).

## [0.6.3] and earlier

The 0.4–0.6 line built the five pages one at a time — normal maps, YTD compression, MIP repair,
`ped check` / `ped fix` (Legacy-gen8 peds arrived in 0.6.0) — and settled the visual language.
Per-release notes for that period were mostly UI polish and are not repeated here; the tags still
carry them.
