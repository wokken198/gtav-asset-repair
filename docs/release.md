# Release checklist

Run it top to bottom. The build is the only step that pins the CPU for a couple
of minutes, so everything that can fail cheaply is checked first.

## 1. Version and text

```bash
python -m unittest discover -s tests -q        # expect: Ran 209 tests, OK
node --check dsh-plugin/index.js               # syntax only
python -m json.tool dsh-plugin/package.json > /dev/null
python -m json.tool dsh-plugin/locale/en.json > /dev/null
python -m json.tool dsh-plugin/locale/zh.json > /dev/null
```

- Four places must carry the same version: `gui.py::VERSION`, `__init__.__version__`,
  `pyproject.toml` and `dsh-plugin/package.json` (tests/test_gui.py checks all four).
- `CHANGELOG.md` has a section for that version and no longer calls it
  `[Unreleased]`.
- Run a documentation pass: check README, packaging, docs and DETAIL for the version,
  test count, `--strength` default and removed rule names; read `docs/pitfalls.md` and
  `docs/README.md`. A changed rule ships only when every description of it agrees.
- `dsh-plugin/vendor/gtav_asset_repair/*.py` is byte-identical to
  `src/gtav_asset_repair/*.py`:
  `diff -r src/gtav_asset_repair dsh-plugin/vendor/gtav_asset_repair`.
  The plugin still works without this, but it quietly ships old behaviour —
  see [dsh-plugin-sync.md](dsh-plugin-sync.md).
- `tests/_tmp` does not exist any more; the test run recreates it, so delete it
  last.

## 2. Build

```powershell
powershell -ExecutionPolicy Bypass -File packaging/build_win.ps1 -Py "<python>"
```

Output: `dist/gtav-asset-repair/` (the onedir folder) and
`dist/gtav-asset-repair-portable.zip`. The script finds `texconv.exe` next to
the repo or one level up; pass `-Texconv <path>` when it lives elsewhere.

The build environment needs `numpy`, `Pillow`, PyInstaller (tested with 6.22.3) and
PyCryptodome (tested with 4.8.1). PyCryptodome is optional at runtime, but the
portable package ships its AES backend, so the build script checks for it and fails
if it is missing. `packaging/hooks/hook-Crypto.py` overrides the stock PyInstaller
hook: only the four native AES-256-ECB modules (`_raw_aes`, `_raw_aesni`, `_raw_ecb`,
`_cpuid_c`) are bundled, Crypto uses its ctypes raw API, and `Cryptodome`/`cffi` stay
excluded. After building, check that `_internal/Crypto` contains exactly those `.pyd`
files and that the zip includes `LICENSE-PyCryptodome.rst` and `NOTICE.md`.

The build also excludes Pillow's AVIF/WebP codecs and FreeType backend
(`PIL.AvifImagePlugin`, `PIL._avif`, `PIL.WebPImagePlugin`, `PIL._webp`,
`PIL._imagingft`): the tool only uses Pillow for PNG/ICO, resizing, filters, ImageDraw and
ImageTk. Keep those exclusions; they remove about 5.7 MB from the zip. The prune step
drops Tcl's tzdata, OpenSSL/hashlib pieces that are not needed and every Tcl/Tk message
catalog except English and Chinese.

The script has no one-file switch. That variant is optional, is not what the
release ships, and only helps when the exe has to sit somewhere writable — run
PyInstaller by hand if it is ever needed:

```powershell
pyinstaller --noconfirm --clean --onefile --windowed --name gtav-asset-repair `
  --runtime-tmpdir . --icon resources/gtatools.ico --add-binary "texconv.exe;." `
  --add-data "resources;resources" --paths src --hidden-import PIL.ImageTk `
  packaging/gui_entry.py
```

## 3. Smoke test the packaged build

Source-version tests passing does not mean the packaged build runs — a missing
`import` in a page module only fires when that page is opened.

- start it, check the title is `gtav-asset-repair (Enhanced & Legacy)` and the version shows in the bottom-left
- switch to English and back: navigation width must not move, both switches
  must stay visible
- open every page once
- compress one `.ytd` with a copy on hand and confirm `*.ytd.bak` appears
- `ped check` on a folder of pairs: rows either green or red, never blank
- `mips check` on a loose `.dds` and on a `.ytd`: both produce rows (CLI; the mip page itself
  takes `.ytd` only)
- `gen8to9` on one file: the output carries the gen9 RSC7 version
- `rpf check --deep` on an archive with YFT physics bounds: `YFT-OCTANT-EMPTY` WARN lines where
  expected, exit code still 0; `--json -` stays valid JSON on stdout
- RPF diagnosis page: the subtitle shows all wrapped lines (not clipped); after a scan, switch
  the UI language and back — the report and the summary follow, without a rescan

## 4. Publish

Confirm before every action — a previous release's permission does not carry
over. The order:

1. push the tree
2. re-pin `market/index.json` to the new commit
3. tag `vX.Y.Z`
4. create the release and upload the portable zip
5. verify the badge on CI
