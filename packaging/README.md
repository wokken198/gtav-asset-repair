# gtav-asset-repair — user guide

**A note from the author:** I put this together in a week, building one feature a day. I'm stopping
feature development for now, unless a breaking issue comes up.

If this tool helped you out, a link back to <https://github.com/wokken198/gtav-asset-repair> would be
much appreciated. The license requires you retain the copyright notice; linking back is just a kind
gesture, not required.

This guide is for people who just unzipped the folder and want to get on with modding. The Chinese
edition is [README.cn.md](README.cn.md).

No Python, no install, no admin rights, and **no external tool** — archive reading and writing run on
the bundled engine.

Encrypted (AES / NG) RPF support is self-contained too: the package carries the fast AES backend, so
there is nothing to install on your PC. If that backend cannot load on a machine, the tool uses
Windows' built-in CNG automatically and keeps working (only slower).

---

## 1. Quick start

1. **Unzip the whole folder.** Do not drag `gtav-asset-repair.exe` out on its own — it needs the
   `_internal` folder sitting next to it.
2. Double-click `gtav-asset-repair.exe` (or `Run.bat` if Windows blocks it).
3. Pick a page on the left. Language and theme are at the top right and the window remembers both.

---

## 2. What runs on what

| Page | What it does | Writes |
|---|---|---|
| **Normal maps (DDS)** | Builds tangent-space normal maps from badge/emblem `.dds` files | `<input folder>\normals\…_n.dds` |
| **Textures (YTD)** — *Analyze* | Reads archive headers and estimates savings | report panel only |
| **Textures (YTD)** — *Compress* | Rescales or reformats textures inside `.ytd` (three modes) | `.ytd` rewritten in place, `.bak` kept |
| **Mip check (YTD)** — *Check* | One row per `.ytd` with its short mip-chain count | report table |
| **Mip check** — *Fill selected* | Fills every short chain in the selected `.ytd` by the in-game rule | `.ytd` rewritten in place, `.bak` kept |
| **Ped repair (YMT)** — *Check* | Compares each `.ymt` with its `.ydd` | report panel |
| **Ped repair** — *Fix selected* | Repairs the `.ymt` of the ticked peds | `.ymt` rewritten, `.bak` kept |
| **Ped repair** — *details & shoes* | Click a row for the detail card; pick a shoe sound and apply it to that ped | `.ymt` rewritten, `.bak` kept |
| **Defragment (RPF)** | Reclaims internal gaps in plain or AES / NG-encrypted archives; readable child RPFs are compacted recursively, locked ones stay untouched | `.rpf` rewritten, `.bak` kept |
| **RPF diagnosis** | Read-only crash scan of `.rpf` archives; decrypts AES / NG tables, walks nested child archives, reports unused space; deep scan adds YED tables and YFT collision octants | report only |
| **Convert Gen8→9** | Rewrites Legacy assets in the Enhanced layout (including `.yed` vtables) | mirror tree under the output folder |

---

## 3. Using the pages

### 3.1 Normal maps

1. `Add files` or `Add folder`.
2. Tune **Strength** (how deep the relief is), **Blur** (how smooth), **Alpha weight** (how much the
   alpha silhouette counts as height). The toolbar `?` explains each one and shows the vanilla range.
3. `Generate`.

Output is written next to each source file, in a `normals` subfolder. Existing normal maps
(`*_n.dds`) are skipped.

### 3.2 Textures (YTD)

1. `Add YTD`.
2. Pick a long-edge limit (1024 / 1536 / 2048).
3. Choose one of the three options (`--mode` on the CLI):
   - **Option 1 · Snap to tier** (`--mode tier`) — long edge snaps to the nearest tier below.
   - **Option 2 · Ceiling** (`--mode cap`) — anything above the limit is scaled down; smaller textures are left
     alone. This is the safe default.
   - **Option 3 · Cap + in-game format rules** (`--mode agg`) — ceiling plus format conversion by the measured
     in-game rule: opaque → BC1, alpha → BC3, normal → BC5 (a normal with alpha keeps its format); grey
     colour maps never go to BC4. Already-compressed
     textures are not re-encoded (only opaque BC3 → BC1); `script_rt`, skip-process and
     render-target-flagged textures keep their format. Smaller files, but **verify in game**.
4. `Analyze` shows what you would save without writing anything. `Compress` rewrites the `.ytd` in
   place and keeps the original as `.bak` (when backups are on); the report is shown on the page.

Only textures above 1024 px are resized; Option 3 can still reformat smaller textures. `script_rt_*`
render targets, textures carrying the gen9 render-target flag and textures marked skip-processing /
do-not-optimize are never reformatted.

### 3.3 Mip check

`Check` lists one row per `.ytd` with its texture count and how many chains are short. Select the
dictionaries you want and press `Fill selected`.

Mip fill follows the in-game rule: the chain runs until the short side reaches 4 (1024² → 9 levels,
256×128 → 6, 4×4 → 1). 1-mip badges/dials, `script_rt_*` render targets and chains that are already
longer than the convention are left alone. Only `.ytd` files are accepted.

### 3.4 Ped repair

Add a folder that holds `.ydd` + `.ymt` pairs. `Check` marks every ped green (drawables and texture
counts match) or red (the `.ymt` declares more parts than the `.ydd` ships). Red rows are ticked
automatically; click a row to untick it. `Fix selected` only touches ticked rows and keeps a `.bak`.

A repaired ped is re-read before the app reports success, so a broken write is reported instead of
being kept.

Click any row to open its detail card: ymt/ydd version and size, the list of problems with fix advice,
and the shoe channel with its rows. The **Shoe** dropdown can leave the value as is, or set default,
barefoot, slippers, sneakers, high heels or boots; **Apply shoe** writes it to that one ped and keeps a
`.bak`.

### 3.5 Defragment (RPF)

Add one or more `.rpf` archives and press `Defrag RPF`. Plain, AES and NG archives are compacted:
stored payloads are copied unchanged and laid out contiguously, and the directory table is rewritten
and re-encrypted under the same archive-level encryption. Entry flags and stored forms are kept.
Child RPFs are compacted only when their table and entries can be read, and replaced only when the
rebuild is smaller. Unreadable children stay untouched; NG/AES children inside a plain (OPEN)
archive stay untouched too and are counted as locked. A `.bak` is kept by default.

Every rewritten archive is read back and verified (encryption id, entry flags, stored-byte hashes)
before it replaces the original. Encrypted archives are padded to 2,048 bytes at the end, so tail
gaps smaller than 2 KB are not reclaimed. Useful after compression: FiveM and the game stream faster
when the archive is not full of holes.

### 3.6 Convert Gen8 → Gen9

1. Pick the **input folder** (your Legacy mod, e.g. a saved vehicle or ped).
2. Pick the **output folder**. Leave it empty and the app writes to `<input>-gen9` next to your
   source folder.
3. Press **Convert**. The report pane lists every file as it finishes; **Stop** interrupts between
   files — files already written stay written.

**What it converts**

| Type | What happens |
|---|---|
| `.ytd` | Rebuilt in the gen9 layout: new page table, gen9 texture descriptors, `script_rt_*` render-target flags preserved |
| `.ydd` | Rebuilt: gen9 drawable layout, legacy structural VFTs kept for Sollumz-style packs |
| `.yft` | Rebuilt: gen9 fragment runtime tables, gen9 material defaults, octants kept as shipped |
| `.ymt` / `.yld` | Copied byte for byte. Both editions ship both files, but the native gen9 payload is not byte-identical to gen8 (`.ymt`: different leading VFT; sampled `.yld`: 509 of 24,576 payload bytes) and is not rebuilt |
| `.yed` | Expression dictionary vtables raised from the gen8 pair to the gen9 pair; the data page is untouched |
| anything else | Listed as skipped, nothing written |

Files the converter accepts: `.ytd`, `.ydd`, `.yft`, `.ymt`, `.yld` and `.yed`.

**Three things to know**

- **Convert the whole set.** A vehicle is usually three files — `car.yft`, `car_hi.yft`, `car.ytd`.
  Converting only `car.yft` leaves half the car in the Legacy layout and the brake calipers and
  steering wheel fly around in game.
- **Files that are already gen9 are skipped**, so running the tool twice is safe.
- **No size limit.** There is no hard cap on how large a converted fragment may be: a 34 MB system
  segment loads fine.

Conversion rebuilds each asset in the gen9 layout, which is what keeps `script_rt_*` render-target
flags intact. Lose that flag and the car still spawns, but the dashboard render target fails and the
game crashes a few seconds later.

A 13 MB body file takes about 8 seconds; one car (body, `_hi` and paint) around 15.

### 3.7 RPF diagnosis

Add one or more `.rpf` archives and press `Diagnose` for the quick scan, or tick `Deep scan` to also
read the YED expression tables and the YFT collision octants. AES / NG directory tables are
decrypted through the vendored fivefury backend and checked like plain ones; nested child `.rpf`
archives (plain or encrypted) are walked recursively.

The page reports missing or wrong RSC7 headers, compression streams that do not decompress, entries
that run past the archive and empty YED vtables. A YFT octant map with an empty octant
(`YFT-OCTANT-EMPTY`) or an out-of-range index (`YFT-OCTANT-BADIDX`) is a WARN that states the
possible consequence (a collision query landing in an empty octant can read past the item array and
crash with 0xC0000005; a latent risk, not a guaranteed crash; `octants is None` is legal). The
default scan also reports `RES-FLAGS-MISMATCH` when a resource entry with a standalone RSC7 header has
word3/word4 different from the RPF TOC sysf/gfxf.

Every archive, parent and child, gets a `GAP RPF-GAP` line with its unused space in bytes and
percent. INFO notices (encrypted table, plain storage) are written to JSON only. Nothing is written
to your files; an archive with no findings ends with an `OK` line. The report follows the UI
language and switches in place without a rescan.

---

## 4. Command line

The same engine, for batch work:

```
gtav-asset-repair normals <src> [--out DIR] [--strength 2.0] [--blur 1.2]
gtav-asset-repair lite <ytd…> [--mode cap|tier|agg] [--cap 1024] [--inplace]
gtav-asset-repair mips check <ytd|dds…>
gtav-asset-repair mips fix   <ytd…> [--out DIR | --inplace]
gtav-asset-repair ped check <folder|ydd|ymt…> [--json report.json]
gtav-asset-repair ped fix   <folder…> [--apply]
gtav-asset-repair ped shoes <folder…> [--fix shoe_heels] [--rows 4:0,4:1] [--apply]
gtav-asset-repair ytd list  <ytd…> [--legacy]
gtav-asset-repair scale     <dds…> --out DIR --long-edge 1536
gtav-asset-repair audit     <ped.ymt.xml> [--json report.json]
gtav-asset-repair pack      --xml a.ytd.xml --build DIR --out a.ytd
gtav-asset-repair rpf defrag <rpf…> [--dry-run] [--backup]
gtav-asset-repair rpf check  <rpf|folder…> [--deep] [--json report.json]
gtav-asset-repair gen8to9   <src> [dst] [--dry-run] [--json]
gtav-asset-repair yed check  <file.yed>
gtav-asset-repair yed fix    <src.yed> <dst.yed>
```

Most commands accept `--json` for machine-readable output. `--work DIR` moves every default output
under one folder, which is handy for scripts.

---

## 5. Backups and rollback

Any command that rewrites a file you own keeps a `.bak` beside it the first time (`foo.ytd` →
`foo.ytd.bak`). An existing `.bak` is never overwritten, so the first backup is the pristine one.

To roll back: delete the rewritten file and rename `foo.ytd.bak` → `foo.ytd`. The GUI also shows this
reminder in the lower left corner, permanently.

---

## 6. Troubleshooting

**`WinError 5` / access denied.** The folder is read-only or the file is locked by another tool
(OpenIV, CodeWalker, a running game). Close the tool, or copy the file somewhere writable. Desktop
root folders are often protected by Windows itself — pick a folder you can write to.

**The exe does nothing when double-clicked.** Either you took the exe out of its folder (unzip again
and keep the structure), or Windows SmartScreen blocked it. Right-click the exe → *More info* →
*Run anyway*, or use the supplied `Run.bat`.

**A converted car crashes the moment it spawns.** Check that the car's `.ytd` was converted too, and
that any `script_rt_*` texture inside it went through a converter that preserves render-target flags.

**Only the brake calipers / steering wheel fly around.** Only the main `.yft` was converted;
`_hi.yft` is still the Legacy file. Convert the whole pack together.

**A ped stays red after "Fix selected".** The repaired `.ymt` did not read back cleanly, so it was
not kept.

**Mip check flags many textures in a mod.** Chains that stop at the wrong level and are several
levels short of the in-game rule (short side to 4) are flagged. 1-mip badges/dials and `script_rt_*`
render targets are not. Whether to fill them is your call.

**Compression seems too gentle on some files.** Only textures above 1024 px are resized; `script_rt_*`,
skip-process and render-target-flagged textures are never reformatted. Option 3 converts formats
only by the in-game rule and leaves already-compressed textures alone (except opaque BC3 → BC1). The
report says why for each.

---

## 7. Feedback

Bug reports and questions: <https://github.com/wokken198/gtav-asset-repair/issues>

Please include the file type, the page or command, and the last few lines of the log panel — that is
usually enough to pinpoint it.

MIT licensed. No game assets are included; everything reads from your own install.
