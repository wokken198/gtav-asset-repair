# Ped variation files: `.ymt` ↔ `.ydd`

Source of truth for `src/gtav_asset_repair/ped.py`. Derived from 41 vanilla
peds (gen9 `a_f_y_*` / `a_m_y_*`) plus 18 add-on peds, read through the
binary path.

- [Where the fields live](#where-the-fields-live)
- [The four invariants](#the-four-invariants)
- [Traps that pass every count check](#traps-that-pass-every-count-check)
- [Baseline](#baseline)
- [Why CodeWalker is no longer used](#why-codewalker-is-no-longer-used)

## Where the fields live

```xml
<CPedVariationInfo>
  <availComp>0 255 1 2 3 255 255 255 4 255 255 255</availComp>   <!-- 12 entries -->
  <aComponentData3>
    <Item>
      <numAvailTex value="4" />
      <aDrawblData3>
        <Item>
          <propMask value="0" />
          <numAlternatives value="1" />
          <aTexData>
            <Item><texId value="1" /><distribution value="255" /></Item>
            <Item><texId value="2" /><distribution value="255" /></Item>
          </aTexData>
          <clothData>…</clothData>
        </Item>
      </aDrawblData3>
    </Item>
  </aComponentData3>
  <compInfos>
    <Item>
      <pedXml_compIdx value="0" />      <!-- index into availComp, NOT list position -->
      <pedXml_drawblIdx value="0" />    <!-- index inside that component's aDrawblData3 -->
      <pedXml_vfxComps>PV_COMP_HEAD</pedXml_vfxComps>
      …
    </Item>
  </compInfos>
</CPedVariationInfo>
```

`availComp` maps slot → ped component id (0 head, 1 berd, 2 hair, 3 uppr,
4 lowr, 5 hand, 6 feet, 7 teef, 8 accs, 9 task, 10 decl, 11 jbib); `255` means
"no component in this slot", and `aComponentData3` lists only the non-255 slots,
in order.

## The four invariants

1. `numAvailTex` of a component == sum of `len(aTexData)` over that component's
   drawables.
2. `len(compInfos)` == number of drawables that actually carry textures.
3. Every `(pedXml_compIdx, pedXml_drawblIdx)` points at a real drawable, no
   duplicates. `compIdx` is the **availComp slot number** (0..11); the component
   objects are only the non-255 entries of `availComp`, in order.
4. Textured drawables in the ymt == drawables in the ydd.

   When the ymt is the *larger* side the engine ignores the surplus entries
   instead of crashing: a gen8 ymt declaring 22 drawables against a 21-drawable
   ydd still spawned every outfit in game (measured 2026-11, converted and
   repaired builds side by side). `ped check` keeps reporting it — the file is
   still inconsistent — and `ped fix` trims one component at a time, keeping each
   component's first variant, so the `decl` slot is not the one that gets eaten.
   Ship the trimmed build: tools that enumerate `compInfos` (Menyoo's wardrobe
   among them) do read the list.

## Shoe (footstep) audio

Each `compInfos` row carries two audio hashes; only one of them is the shoe:

| hash | XML name | meaning |
| --- | --- | --- |
| `0xFC507D28` | `pedXml_audioID2` | **shoe / footstep** (`shoe_*` enum) |
| `0x2FD08CEF` | `pedXml_audioID` | cloth (`cloth_*` enum) |

Measured on the 41 vanilla `a_f_y_*` peds (2026-12) and on the addon peds in
`addonped ymt`:

1. A real `shoe_*` hash only ever appears on **`lowr` (slot 4)** rows, plus a
   few `feet` (slot 6) rows (`a_f_y_behvills_01` `feet` = `shoe_heels`).
   Every other row carries `0x1D632BA1` — vanilla's "no audio" value, not 0.
2. Examples: `a_f_y_business_01.lowr#0` = `shoe_heels`;
   `a_f_y_genhot_01.lowr#1` = `shoe_rubber_boots`.
3. The 13 `shoe_*` values come from CodeWalker's `MetaNames.cs` (the
   "more ped.ymt's hashes from Siprus" block); `joaat` reproduces all of them,
   locked by `tests/test_shoe_audio.py`. Community corroboration (YMTEditor mod
   page comment, 2022-12-16): `hash_2fD08CEF` "denotes the sound file that will
   play for the type of shoe" — shoe_trainer, shoe_flip_flop, dress shoes, heavy
   boots, heels and so on — matching the table above.
4. **Which rows the engine actually reads (measured in game, 2026-12-10, on
   `2b`/`2bdlcw`/`a2`/`gentiana`/`momininja`/`misaki`/`adare6`/`kasumi`):**
   - `lowr` (slot 4): read. Writing a new `shoe_*` here changes the sound.
   - `uppr` (slot 3): read **only when the ped has no `lowr` row** — `misaki`
     (`uppr` 5 rows, no `lowr`) plays `shoe_flip_flops`; `adare6` (which has
     `lowr` rows) keeps playing trainers even with `uppr` = `shoe_high_heels`.
   - `head` (0), `accs` (8), `hair` (2), `task` (9), `decl` (10): **never**
     read. `kasumi` with all 17 `head` rows / 4 `accs` / 4 `hair` / 4 `task` /
     1 `decl` set to `shoe_high_heels` still plays the default trainers sound.
   - Moving a row to the `lowr` slot (`compIdx` 0 → 4) is **not** a workaround:
     no sound change, and the game crashes when switching clothes. Rejected.
   - A ped with no shoe hash anywhere plays the game default footstep. The user
     compared it against the enum values in game (2026-12-10) and identifies it
     as `shoe_heels` (earlier described as a "trainers" sound); the default is
     therefore not neutral — it is a heel-style step, not silence.
   - Audibility (user, in game, 2026-12-10): `shoe_trainers` and
     `shoe_high_heels` are almost indistinguishable by ear; the difference is
     minimal. Distinct types (`shoe_flip_flops`, `shoe_heavy_boots`) are clearly
     audible. Do not use "sounds like trainers vs heels" as a verification
     signal — it cannot tell the two apart reliably.
5. Consequence for the addon set: 14 peds have `lowr` rows (writable, even
   `gentiana` whose original value was `none`); 4 have only `uppr` rows
   (`leifang`, `misaki`, `ped_alin`, `tamaki`); and 9 with neither
   (`adare4`, `kasumi`, `mai_beach`, `mai_bikini`, `marin_kitagawa`, `nanami`,
   `tamaki_bn`, `yukino`, `yukino_bn`) cannot get a shoe sound from the ymt at
   all — they play the default footstep unless the ydd gains a lowr drawable.

The write path (`shoe_audio.apply_set_shoe`) rewrites the target rows only,
re-reads the packed file, checks that every other field is byte-identical, keeps
`<name>.ymt.bak`, then renames. `gtav-asset-repair ped shoes <dir>` audits (and
`--fix SHOE --apply` writes) it; the GUI can call the same functions.

## Traps that pass every count check

- **`aTexData` length is not the ydd texture count.** A vanilla head component
  can hold `len(aTexData) = 2` while the ydd ships 10 textures for it — the ydd
  number counts shader parameters. Comparing them marks every vanilla ped
  broken.
- **Drawable names are hashes.** CodeWalker prints `hash_976FBF04` when it cannot
  resolve (`976FBF04` = `head_000`, `4BD0197A` = `hair`, `A1286BE2` = `head_001`);
  mods may use arbitrary names such as `Yukino_THICC` and may repeat them. Never
  match by name.
- **`availComp` maps slot → component id, never the reverse.** The n-th entry of
  `aComponentData3` sits in the n-th *occupied* slot (`[0,255,1,2,3,…]` → slots
  0,2,3,4), not in `availComp[n]`. Getting this backwards shifts every name after
  the first gap (`Mai` came out as 255/1/2 instead of 2/3/4) and still passes
  every count check, because the counts never look at the slot — only the
  reported component name is wrong.
- **`texId` is a variant selector, not a texture-slot index.** One drawable can
  carry several skin variants (`[1,1,1,2,2,2]` = three white-skin maps then
  three black-skin maps). Measured over 59 peds: the value is always in
  `{0,1,2,3,4,10}`, and `distribution` is 255 in 1072 of 1080 rows, so it is not
  the selector. Which value maps to which suffix (`0=uni 1=whi 2=bla 3=chi
  4=lat 10=pak`) comes from community docs and is **not verified entry by
  entry**. Do not add a hard whitelist: it would fire zero times on vanilla and
  would turn a harmless unknown value into a `ped check` failure that `ped fix`
  cannot repair. The repair path never rewrites `texId`.
- **"This ped ships N outfits" is not `aSelectionSets` / `numAlternatives`.**
  Those are 0 and empty across all samples; the number is the entry count of that
  component's `aDrawblData3` (Kasumi's 16 extra heads are 17 entries under
  slot 0).
- **A dangling component** (`availComp` entry cleared but the component still has
  drawables) is not vanilla and makes random-outfit menus read a null pointer.
  Repair by releasing the slot, dropping the component and its `compInfos` row —
  three edits, in that order.

## Baseline

```bash
gtav-asset-repair ped check <folder-of-ped-pairs>      # one line per ped + N/N ok
gtav-asset-repair audit <exported .ymt.xml>            # problems for a single XML
```

Current baseline: **41/41 vanilla peds pass**; 24/35 user mod peds pass, and the
11 failures all report `ymt declares N drawables, the ydd has M` — real defects
in those files, not false positives.

The vanilla set is not in the repository (copyright). `ped check` against any
matching gen8 or gen9 folder works; a synthetic folder only proves the code does
not crash, not that the rules are right.

## Why CodeWalker is no longer used

`ped check`, `ped fix` and `ped align` parse and rewrite CPedVariationInfo
through the vendored fivefury reader — no `.NET`, no XML round trip. The move
was forced by two measured facts about the old XML path:

| build | read | write |
| --- | --- | --- |
| CodeWalker `dev48` (4.5 MB) | ok | **corrupts** — 4 components / 7 drawables / 7 `compInfos` come back as 9 / 18 / 15, re-exported XML grows 7,172 → 15,070 chars |
| the 10 MB build bundled inside ModDrop | ok | byte-identical round trip |

A corrupted pack was caught, not shipped: `fix_pair()`'s verify step re-exports
the packed file and `audit()` reports e.g. `compInfos has 15 entries for 7
drawable(s)`. The binary path has no such window — the repaired file is written
by the same library that parsed it, audited again before the original is
replaced, and the previous file kept as `<name>.bak`.

The CodeWalker dependency is gone from the repair path entirely: `ped check` and
`ped fix` never touch .NET, and the `--core-dir` flag still accepted by
`ped` / `ytd list` / `lite` / `mips` is kept for command-line compatibility only
— `ytd.inspect()` documents it as unused. `pack` reads a CodeWalker `.ytd.xml`
plus a folder of DDS files and needs no installed tool; with `--original` it
copies the header fields fivefury does not model from the archive the textures
came from instead of rebuilding them from a hard-coded profile.

A CodeWalker build is usable for ped work only if it survives
parse → compile → parse; reading a file proves nothing on its own, which is how
the corrupting `dev48` build went unnoticed until a packed ped was re-exported.
