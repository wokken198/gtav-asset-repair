# Syncing the DSH plugin vendor tree

The DSH plugin does not import the package from `src/`. `index.js` spawns
`python -m gtav_asset_repair.cli` with `PYTHONPATH` pointing at its own
`dsh-plugin/vendor/`, so the plugin ships a **frozen copy** of the Python
package — including the vendored fivefury build. The npm package cannot depend
on `pip install`, so the copy is part of the tarball.

Only `src/` is under version control for the vendored *library*; the plugin copy
is regenerated. Sync before `npm pack` or before cutting a release, not on every
edit.

## What is out of date

Compare by content, not by timestamp:

```bash
python - <<'PY'
import hashlib, os
S, V = "src/gtav_asset_repair", "dsh-plugin/vendor/gtav_asset_repair"
h = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
diff = [os.path.relpath(os.path.join(b, f), S)
        for b, _, fs in os.walk(S) if "__pycache__" not in b
        for f in fs
        if not os.path.exists(os.path.join(V, os.path.relpath(os.path.join(b, f), S)))
        or h(os.path.join(b, f)) != h(os.path.join(V, os.path.relpath(os.path.join(b, f), S)))]
print(len(diff), diff)
PY
```

At the time of writing the drift was three files — `gui_pages.py`, `lite.py`,
`ped.py` — which is the current generation of user-visible fixes: the YTD page's
red mip flag, `lite.needs_mips`, and the component-aware trim in
`ped.align_ymt`. A user installing the plugin from the market without a sync
gets the older behaviour.

Everything else is in step: `ytd_write.py`, `vendor/fivefury/`,
`vendor/trimesh/`, and the package `version` field (both `pyproject.toml` and
`dsh-plugin/package.json` carry the same number).

## How to sync

```bash
python packaging/sync_plugin.py
```

It removes `dsh-plugin/vendor/gtav_asset_repair/` and copies `src/gtav_asset_repair/`
into it, skipping `__pycache__` and `*.pyc`, then prints the file count. The
result is about 17 MB unpacked (11 MB of that is fivefury).

Then:

1. bump `dsh-plugin/package.json` `version` to match `pyproject.toml` (the sync
   script does **not** touch it)
2. keep `files` in `package.json` listing `vendor` and `docs`
3. re-run the checks below

## Two preconditions the copy brings

1. **Python ≥ 3.11.** fivefury declares `Requires-Python: >=3.11` and
   `pyproject.toml` now matches. The plugin probes candidates in order:
   `GTA_TOOLS_PYTHON`, `python3`, `python`, the DSH runtime under
   `%LOCALAPPDATA%\Programs\DeepSeek Harness\...`, then
   `%USERPROFILE%\.dsh\dsh-runtimes\...`. On Windows, `python` on PATH may be
   the Microsoft Store stub, which fails the `import sys, numpy, PIL` probe and
   falls through to the next candidate — that is expected, not a bug.
2. **VC++ runtime.** `_native_abi3.pyd` imports `MSVCP140.dll`,
   `MSVCP140_ATOMIC_WAIT.dll`, `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`. A
   machine without the redistributable fails at import with
   `ImportError: DLL load failed`; the failure is reported as the interpreter
   probe failing, which is indistinguishable from "no python" unless the
   runtime is checked first. Worth an explicit pre-check in `index.js` before
   the first spawn.

## Proving the copy works

Run against `dsh-plugin/vendor` as `PYTHONPATH`, not against `src/` — this is
what catches a half-synced tree:

```bash
PYTHONPATH=dsh-plugin/vendor python -m gtav_asset_repair.cli ytd list <a gen9 ytd>   # 32 textures
PYTHONPATH=dsh-plugin/vendor python -m gtav_asset_repair.cli ped check <41-ped folder>  # 41/41 ok
PYTHONPATH=dsh-plugin/vendor python -m gtav_asset_repair.cli mips check <a .dds>    # rows, not 0
PYTHONPATH=dsh-plugin/vendor python -m unittest discover -s tests -q                # 145 tests OK
```

`ytd list` is the one that proves the `.pyd` loads outside the packaged `.exe`;
if it raises `ImportError: DLL load failed`, the VC runtime precondition is what
bit.

## When

Before any release that changes `src/`. The order is in
[release.md](release.md) step 1: tests → vendor sync → version bump → build.
