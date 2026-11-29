# Why mip levels matter

A texture is almost never drawn at its native size. When a badge is far away it
might cover 30 pixels on screen while the file is 512 pixels wide. The GPU has to
answer, sixty times a second: *which texels represent this surface right now?*

A **mip chain** is the pre-computed answer. Each level is half the size of the
previous one:

```
512x256  256x128  128x64  64x32  32x16  16x8  8x4  4x2  2x1  1x1
  m0       m1       m2      m3     m4     m5    m6   m7   m8   m9
```

The hardware picks the level whose texel size is closest to one screen pixel and
samples that. A file with only level 0 has nothing to pick — it keeps sampling
the full-size image at random texel positions, and the result changes from frame
to frame.

## What a missing chain looks like

![the letter R, sampled at 100%, 25% and 12% of its native size, with and without a chain](images/mips-compare.png)

At full size the two are identical. At 25% and below the single-level version
keeps raw high-frequency edges — the R's thin stroke breaks into bright steps
that move from frame to frame — while the chain settles on a stable shape.

The figure crops a thin-stroked letter on purpose, because that is where the
difference lives. A dense letterform such as the M behaves differently: its
strokes are closer together than one screen pixel at that distance, so it
collapses into a grey blob whether or not a chain exists. **That is a resolution
limit, not a filtering one** — mips cannot invent detail the screen has no room
for.

![the two Ms, at 100%, 25% and 12% — both columns end up as the same grey mush](images/mips-dense.png)

Both columns degrade the same way once the strokes fall below a pixel. If a badge
has to stay legible far away, the answer is fewer or simpler strokes, or a bigger
on-screen size — not a better chain.

In motion it is worse than noisy: it *boils*.

![same sub-pixel motion, 1 mip level on the left, full chain on the right](images/mips-shimmer.gif)

This is why a badge that looks fine in the showroom shimmers the moment the
camera moves away from it.

## Which textures suffer most

| texture | missing mips look like | severity |
| --- | --- | --- |
| normal maps | lighting jumps per frame, chrome sparkles | worst |
| alpha-tested detail (badges, foliage, fences) | edges crawl and disappear | high |
| spec / diffuse on paint and metal | boiling, moire | medium-high |
| flat interior colour | barely noticeable | low |
| UI / HUD | often *better* without mips | n/a |

## What it costs

Each level is a quarter of the previous one, so a full chain is about **+33 %**
over level 0 alone.

| DXT1 512x256 | level 0 only | full chain |
| --- | --- | --- |
| bytes | 64 KB | 87.5 KB |

23 KB, once, in exchange for not shimmering at any distance. Every texture the
game ships has a full chain; a file with `mipLevels = 1` is a mistake, not an
optimisation.

## Two exceptions worth knowing

1. **Alpha cutouts.** Plain box filtering makes the alpha fade with every level,
   so leaves and thin lettering shrink and vanish in the distance. Those need
   coverage-preserving filtering (`texconv -keepcoverage`) rather than a naive
   downsample.
2. **Normal maps.** Averaging normals shortens them, so every generated level has
   to be re-normalised. Skip that and the surface looks flat and dark far away
   even though the chain exists.

## How to tell a file needs fixing

A full chain satisfies, for any texture:

```
mipLevels == floor(log2(max(width, height))) + 1
```

A 512x256 texture should have 10 levels; a 648x324 texture should have 11. A
count of 1 means the texture came out of a tool that does not write mips —
Photoshop's DDS exporter is the usual suspect.

Small textures are the exception: below 256 px the first few levels are all the
GPU ever samples, so the flag is only raised where it changes anything. Render
targets (`script_rt_*`) are exempt from flagging — the engine owns those and
overwrites their mips while drawing.

## What the toolkit does about it

| command | behaviour |
| --- | --- |
| `normals` | always emits a complete chain (`--max-mips` caps it) |
| `scale` | keeps the input's mip depth and regenerates the levels for the new size |
| `lite` | rescales textures and rebuilds their chains to match |
| `mips check` / `mips fix` | reports short chains; `fix` regenerates the missing tail |
| `pack` | writes whatever the DDS files contain — fix at the DDS stage |
| Textures YTD page | lists a dictionary whose textures are missing usable mips in red, with an `N short mip` note |

The YTD page and `mips check` use the same rule, so "red on the left" and "flagged
on the right" never disagree.
