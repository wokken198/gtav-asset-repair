# Docs

Every document in this folder answers one question. Start with the table below
and follow one link instead of reading top to bottom.

| you want to | read |
| --- | --- |
| install the toolkit and run one command | [README](../README.md) |
| use a window instead of a command line | [README](../README.md) |
| build the Windows exe | [release.md](release.md) |
| understand why badges shimmer without mip maps | [why-mips.md](why-mips.md) |
| find textures whose mip chain is too short | `gtav-asset-repair mips check`, then [why-mips.md](why-mips.md) |
| see what is inside a `.ytd` without CodeWalker | `gtav-asset-repair ytd list` |
| check or repair a ped `.ymt` | [ped-ymt-rules.md](ped-ymt-rules.md) |
| understand why CodeWalker was replaced | [fivefury-probe.md](fivefury-probe.md) |
| know which header fields must never be guessed | [pitfalls.md](pitfalls.md) |
| ship a DSH plugin release | [dsh-plugin-sync.md](dsh-plugin-sync.md) |
| see what changed in each version | [CHANGELOG.md](../CHANGELOG.md) |

## Reference documents

| document | covers | for |
| --- | --- | --- |
| [ped-ymt-rules.md](ped-ymt-rules.md) | CPedVariationInfo field layout, the four invariants, the traps that pass every count check while being wrong | anyone touching `ped.py`; the source of truth for `ped check` / `ped fix` |
| [pitfalls.md](pitfalls.md) | implementation details behind the normal-map, rescale, repack, render-target format and override-order bugs the repo exists to encode | anyone changing the code or reproducing the numbers |
| [fivefury-probe.md](fivefury-probe.md) | the evaluation that removed CodeWalker: read/write parity, the three header patches, in-game verification, packaging cost | anyone maintaining the binary writers |
| [yft-octant-crash.md](yft-octant-crash.md) | YFT physics-bound empty-octant crash: rule, observed Emperor case, implemented WARN detection in `rpf check --deep`, fix | anyone extending `rpf check` / touching YFT bounds |
| [rpf-check.md](rpf-check.md) | RPF check / ls / extract / replace, AES / NG handling, deep checks, gap report, write-back verification | anyone auditing or changing RPF support |
| [rpf-error-signatures.md](rpf-error-signatures.md) | community vs reproduced RPF / DLC error signatures and which ones are safe to turn into hard rules | anyone extending `rpf check` |
| [why-mips.md](why-mips.md) | what a mip chain is, what missing levels look like in motion, what it costs, and which textures are exempt | users troubleshooting shimmer |
| [ingame-texture-format-rules.md](ingame-texture-format-rules.md) | the formats, sizes and mip habits of vanilla in-game YTDs (19 vehicle ytds incl. the 2023-12 vanilla vehshare, 41-ped baseline), what is NOT standard (BC7 absent in vanilla; one uncompressed plate-font texture), how Option 3 should re-format by texture use, and the gen9 render-target flag rule (§14) | anyone changing YTD compression / Option 3 |
| [release.md](release.md) | the release checklist: version pins, vendor sync, build, smoke test, publish | maintainers |
| [dsh-plugin-sync.md](dsh-plugin-sync.md) | why the DSH plugin ships a frozen copy of the package, what is out of date, two new preconditions, how to prove the copy works | maintainers |

## The commands

| command | does |
| --- | --- |
| `normals` | badge diffuse → tangent-space normal map (DDS), optional contact sheet |
| `audit` | audit a `CPedVariationInfo` `.ymt.xml` against the vanilla rules |
| `scale` | rescale DDS files, keeping pixel format and mip depth |
| `pack` | build a `.ytd` from a CodeWalker XML export plus a DDS folder; no CodeWalker install needed |
| `ytd list` | inspect a texture dictionary: names, sizes, formats, mip counts |
| `lite` | write a smaller `.ytd` (cap / tier / aggressive) |
| `mips check` / `mips fix` | check `.ytd` textures and loose `.dds` files; fill short chains in `.ytd` dictionaries |
| `ped` | audit or repair a ped `.ymt` against its `.ydd` |
| `gen8to9` | upgrade a gen8 pack to gen9: YTD re-header, YDD/YFT rebuild, YMT/YLD passthrough, `.yed` VFT raise |
| `rpf` | compact an `.rpf` container so freed space reaches disk |
| `rpf check` | read-only crash scan of an `.rpf` (missing/broken RSC7 headers, compressed streams; `--deep` also reads YED tables and YFT collision octants) |
| `rpf ls` / `extract` / `replace` | list or extract plain / AES / NG archives; replace one entry while keeping its stored form |
| `ped shoes` | audit or set the shoe (footstep) hash in a ped `.ymt` |
| `yed check` / `yed fix` | print a `.yed`'s VFTs, or raise gen8 VFTs to the gen9 pair |

Full flags: `gtav-asset-repair <command> --help`.

## Repository layout

```
src/gtav_asset_repair/      the Python package
tests/                      unittest suite, no game files required
packaging/gui_entry.py      PyInstaller entry point for the GUI
packaging/build_win.ps1     the Windows build script
resources/                  window icon and generators
dsh-plugin/                 the installable DeepSeek Harness bundle
  vendor/gtav_asset_repair/ a frozen copy of src/gtav_asset_repair (see dsh-plugin-sync.md)
  docs/DETAIL.md            what each tool does and how it is configured
market/index.json           market index entry (git source, pinned commit)
docs/images/                figures used by the README and why-mips.md
```

`src/gtav_asset_repair` and `dsh-plugin/vendor/gtav_asset_repair` are the same
package, synced by `packaging/sync_plugin.py`. The bundle has to work without
`pip install`, so it carries its own copy; the plugin copy can lag `src/` between
releases, and [dsh-plugin-sync.md](dsh-plugin-sync.md) has the check that catches
it.

## Not covered here

Game assets. None are in this repository; every command reads from your own
install, and the figures under `docs/images/` are drawn by a script, not
extracted from the game.
