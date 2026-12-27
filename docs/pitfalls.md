# Implementation notes

The details behind the bugs this repository exists to encode. None of it is
needed to *use* the tool; it matters if you change the code or want to
reproduce the numbers. Each section states the rule first, then why.

## Normal maps

**Height field.** `0.7 * percentile-normalised luma + 0.3 * alpha`, then a
Gaussian blur, then the gradient scaled by `--strength`. Luminance drives relief
so engraved lettering keeps its shape instead of becoming a bump.

**Atlas margin.** Forced flat to `(128,128,255)`. Without it the gradient picks
up the atlas border and a rectangle shows around the art.

**Strength.** Measured on vanilla badges: median slope 0.7–2.3°, bevels 25–35°,
flat areas 53–71 %. The default `--strength` is 2.0 and matches vanilla badge
intensity; raise it only if the result reads flat in game. Starting points when
raising: chrome or baked specular 4–5, text-only art 6–7, flat printed decals
8–10.

**Green channel sign.** The G channel follows the *negative* height gradient
(`-gy`). Writing `+gy` produces an engraving where vanilla has a raised badge —
it looks plausible in isolation and wrong in game.

## Rescaling

**Resize RGB and alpha separately.** Pillow ≥ 12 premultiplies alpha when
resizing an RGBA image and does not reverse it, which darkens translucent art.
Reading the four channels apart avoids it.

**Never upscale.** A target long edge larger than the source keeps the original
size; the tool does not interpolate detail that does not exist.

**Mip depth.** Preserved through the resize, then capped to the new chain length.
Target sizes round to a multiple of 4, which is what the DXT block layout wants.

## Repacking a `.ytd`

**`--original` is the default that matters.** `pack --original` copies
`G9_UsageData`, `G9_Flags`, `UsageData`, `UsageFlags` and `ExtraFlags` from an
existing archive, matched by texture name. CodeWalker's XML export does not carry
those gen9 render-target bits. The archive still loads without them, but scripted
render targets (dashboard dials and similar) crash when drawn — the classic
"restart the engine and it dies on spawn" bug.

XML → `.ytd` is lossy for `script_rt_*` textures in general. Always pack with
`--original` when a reference archive is available.

**The render-target bit also constrains format.** A gen9 texture carrying the
render-target bit (`dflags` 0x20; `G9_Flags` 0x260228) must not be converted to
a BC format by Option 3. Converting a 657×184, 1-mip A8R8G8B8 texture with that
bit to BC1 hit a `0x80000003` breakpoint at `GTA5_Enhanced.exe+0x1E8368A`; the
same BC1 payload with only the bit cleared did not crash, and keeping the bit
with the original A8 format was safe. Detect the flag in the descriptor, not by
the texture name, and preserve it on write-back. Resizing (Option 1/2) and mip
filling are separate operations and were not implicated in this assertion. See
[ingame-texture-format-rules.md](ingame-texture-format-rules.md) §14.

**CodeWalker's DDS export flattens `A8R8G8B8`** to 8 bpp grayscale, so exported
channel statistics lie for mask-style textures (plate fonts, glyph atlases).
Read `TextureData.FullData` if the channel values matter.

**Legacy vertex data exports as `<Data2>`** while the importer only reads
`<Data>`, so a legacy `.ydd` round-tripped through XML silently loses its meshes.
Merge legacy peds from the binary.

## Ped variation files

The key in `compInfos` is the **slot index inside `availComp`**, not the
component's position in `aComponentData3`. `numAvailTex` is the sum of `aTexData`
over that component's drawables. `texId` is a race variant selector (0 uni,
1 whi, 2 bla, 3 chi, 4 lat), not a texture slot. Full structure, the four
invariants and the traps that still pass every count check are in
[ped-ymt-rules.md](ped-ymt-rules.md).

## Override order

Patch-DLC override order follows `dlclist.xml`, **not** `setup2.xml`'s
`<order>`: a texture shipped in a later-loading pack wins even when an earlier
pack declares the same name. When two mods both replace a badge, the one whose
pack loads last is the one visible in game regardless of filename.

## Texture format selection is about the shader, not the pixels

A neutral-grey image is not necessarily single-channel data. BC4 stores one
channel and BC5 stores two, so a grey colour map read by a `DiffuseSampler` as
RGB loses G/B — it renders red, not grey. Option 3 therefore chooses by what the
texture is used for, not by `R≈G≈B`, by a name substring (an `_n` inside
`leather_new_001` is not a normal map), or by statistics sampled from a
thumbnail (a 0.3 % transparent area is averaged away and the alpha is lost).
Grey opaque maps go to BC1, alpha maps to BC3, true normals without alpha to
BC5; a normal that carries alpha keeps its format. Alpha is probed at full
resolution (`<255`). See `docs/ingame-texture-format-rules.md` §5/§7.
