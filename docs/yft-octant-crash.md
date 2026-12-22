# YFT physics bounds: an empty octant entry crashes the game

Status: 2026-12-20 (crash analysis); 2026-12-22: implemented as a WARN check in `rpf check --deep`
and the GUI deep scan. Related: [rpf-error-signatures.md](rpf-error-signatures.md) B13,
[rpf-check.md](rpf-check.md).

## Rule

A `phBoundGeometry` (fragment physics child bound) that **has** an octant map must have all
eight octant entries non-empty, and every vertex index inside them must be `0 <= idx < vertex_count`.

A zero-count octant is a crash candidate: the engine picks the octant from the query point's
three sign bits and walks the item range of that octant. With a zero count the range points past
the end of the array and the following bytes are read as a vertex index.

**Do not flag a bound whose octants are absent (`octants is None`).** No octant map is a legitimate
state (many retail bounds have none; a Sollumz round trip writes `None` for small bounds). The
hazard is only the *empty entry inside a present map* — the two states are different code paths.

## Observed case — GTA V Enhanced 1.0.1158.13

- Crash: `0xC0000005` at `0x1CBA148`. At the fault the chosen octant was 7 (R8 = 7).
- Culprit: `emperor.yft` / `emperor_hi.yft`, physics **child 2 and child 5** (same bound in both
  files). Bound identity: center `(0.114568, -0.674816, 0.443588)`, sphere_radius `0.73528868`,
  volume `0.0693179`.
- Its octant counts: **(12, 0, 12, 12, 0, 0, 12, 0)** → octants 0, 1, 4, 5 are empty. The crashing
  query fell into octant 7.
- Same file also had other empty-octant bounds:

  | children | octant counts | empty octants |
  |---|---|---|
  | 2, 3, 5, 7 | (12, 0, 12, 12, 0, 0, 12, 0) | 0, 1, 4, 5 |
  | 4, 8 | (6, 4, 6, 8, 0, 2, 4, 2) | 4 |
  | 10 | (12, 6, 18, 18, 0, 0, 12, 6) | 4, 5 |

  That is 7 of the 14 bounds with octant maps in this file.
- The same geometry was present in the 1203, 1217 and current vehicle packs. A single spawn of
  Emperor did **not** crash twice in isolation — the path is probabilistic (it depends on a
  collision query landing in the empty octant). "Spawned it once and it was fine" is not a clean bill.

## Detection (`rpf check --deep` / GUI "Deep scan (YED + YFT)")

`rpf_audit._yft_octant_checks`, deep pass only (it parses the whole YFT):

1. `read_yft(raw)` → `physics_children()`.
2. For each child, `undamaged_bound` and `damaged_bound`; only geometry bounds with an `octants`
   attribute (BoundBox / BoundDisc / ... are not applicable).
3. `octants is None` → silent skip. Otherwise `counts = [len(items) for items in octants.items]`.
   Any count 0 → `YFT-OCTANT-EMPTY`; any item `< 0` or `>= vertex_count` → `YFT-OCTANT-BADIDX`.
4. Both are **WARN**, one per YFT per rule: the detail lists the affected physics children and
   bound kinds, the empty octant indices (first 12, then `+N`), the example counts and the
   possible consequence (0xC0000005 when a collision query lands in an empty octant;
   trigger-dependent). `Issue.detail_zh` carries the Chinese copy; the GUI shows it in Chinese
   mode, CLI and `--json` stay English.
5. Reader / parse errors and malformed octant data are INFO (`YFT-NO-READER` / `YFT-UNREADABLE`);
   the scan continues. WARN does not change the exit code.

### Why WARN and not ERROR

Measured 2026-12-22: retail gen8 / gen9 `vehicles_ingame` (24 YFTs each) have none; a 34-model
`vehicles_gen9` folder has 44 of 88 YFTs (22 models, 126 bounds) with one; the dlcpacks give
`CP_Merge\dlc1.rpf` (4 YFT / 8 bounds) and `replacevehicles\dlc.rpf` (4 YFT / 24 bounds). The game
only faults when a collision query lands in the empty octant → latent risk, not a confirmed
crash → WARN. `octants is None` stays silent (12 of 1396 bounds in the vehicles_gen9 scan; a
pointer-level probe confirmed none was an all-empty map collapsed to None). The empty octant does
not show up in any bound / polygon count — only the eight item lists reveal it.

## Fix

Fill each empty octant with the item list of a valid octant of the same bound (same count, same
item pointer). For the observed file: children 2, 3, 5, 7: octant 7 → octant 0; children 4, 8:
octant 4 → octant 5; child 10: octants 4, 5 → octant 6. This is an in-place same-size patch;
afterwards the pack ran the heavy-spawn scenario without a crash. New files that still show an
empty octant should be reported by the detector above (read-only — no auto-fix).
