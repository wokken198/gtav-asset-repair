# Build the Windows portable distribution.
#
#   pwsh -File packaging/build_win.ps1 -Texconv D:\tools\texconv.exe
#
# Steps: PyInstaller onedir -> prune unused bytes -> drop README/LICENSE next to
# the exe -> zip. The README ships inside the archive on purpose: people who
# unzip the folder should find the instructions without going back to GitHub.

param(
    [string]$Py = "python",
    [string]$Name = "gtav-asset-repair",
    [string]$Texconv = "",
    [switch]$KeepBuildDir
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not $Texconv) {
        $cand = @("texconv.exe", "..\texconv.exe", "..\..\texconv.exe") |
            ForEach-Object { if (Test-Path $_) { (Resolve-Path $_).Path } } | Select-Object -First 1
        if (-not $cand) { throw "texconv.exe not found; pass -Texconv <path>" }
        $Texconv = $cand
    }

    # The portable package ships the PyCryptodome AES backend, so for this script it
    # is a build requirement. Fail loudly instead of silently producing a CNG-only
    # build when the package is missing from the build environment.
    & $Py -c "import Crypto.Cipher.AES"
    if ($LASTEXITCODE -ne 0) {
        throw "PyCryptodome is required in the build environment (pip install pycryptodome)"
    }

    # fivefury uses PyCryptodome for AES when it is importable and falls back to
    # Windows CNG otherwise. packaging/hooks/hook-Crypto.py overrides the stock
    # PyCryptodome hook so only the AES-256-ECB native modules ship, instead of
    # every cipher/hash/public-key binary (~2.7 MB). cffi is optional as well:
    # Crypto uses its ctypes backend in the frozen app; Cryptodome is a
    # different package name and is not needed.
    # The app only opens PNG/ICO through Pillow: resize, filters, ImageDraw
    # and ImageTk. AVIF/WebP codecs and FreeType text rendering are not used;
    # excluding them removes ~5.7 MB from the portable zip.
    Write-Host "==> PyInstaller ($Name)"
    & $Py -m PyInstaller --noconfirm --clean --onedir --windowed --name $Name `
        --icon resources/gtatools.ico `
        --add-binary "$Texconv;." `
        --add-data "resources;resources" `
        --add-data "src/gtav_asset_repair/vendor/fivefury/data;fivefury/data" `
        --add-data "src/gtav_asset_repair/vendor/fivefury/drawable/Shaders.xml;fivefury/drawable" `
        --add-data "src/gtav_asset_repair/vendor/fivefury/ydr/ShadersGen9Conversion.xml;fivefury/ydr" `
        --paths src `
        --paths "src/gtav_asset_repair/vendor" `
        --collect-all fivefury `
        --additional-hooks-dir packaging/hooks `
        --exclude-module PIL.AvifImagePlugin `
        --exclude-module PIL._avif `
        --exclude-module PIL.WebPImagePlugin `
        --exclude-module PIL._webp `
        --exclude-module PIL._imagingft `
        --exclude-module Cryptodome `
        --exclude-module cffi `
        --exclude-module _cffi_backend `
        --hidden-import PIL.ImageTk `
        packaging/gui_entry.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

    $out = Join-Path $root "dist\$Name"
    $internal = Join-Path $out "_internal"

    foreach ($rel in @("Crypto\Cipher\_raw_aes.pyd", "Crypto\Cipher\_raw_aesni.pyd",
                       "Crypto\Cipher\_raw_ecb.pyd", "Crypto\Util\_cpuid_c.pyd")) {
        if (-not (Test-Path -LiteralPath (Join-Path $internal $rel))) {
            throw "PyCryptodome AES backend missing from the packaged build: $rel"
        }
    }

    Write-Host "==> prune"
    foreach ($junk in @("_tcl_data\tzdata", "libssl-3-x64.dll", "libcrypto-3-x64.dll", "_ssl.pyd", "_hashlib.pyd")) {
        $p = Join-Path $internal $junk
        if (Test-Path $p) { Remove-Item $p -Recurse -Force }
    }
    foreach ($dir in @("_tcl_data\msgs", "_tk_data\msgs")) {
        $msgs = Join-Path $internal $dir
        if (-not (Test-Path $msgs)) { continue }
        Get-ChildItem $msgs -File |
            Where-Object { $_.Name -notin @("en.msg", "en_gb.msg", "zh_cn.msg", "zh_tw.msg") } |
            Remove-Item -Force
        Get-ChildItem $msgs -Directory |
            Where-Object { $_.Name -notin @("en", "en_gb", "zh_cn", "zh_tw") } |
            Remove-Item -Recurse -Force
    }

    Write-Host "==> ship docs next to the exe"
    # The GitHub README is written for people browsing the repo; the zip gets the
    # user guide instead, renamed to README.md so it is the first thing people open.
    # Two editions: README.md (English) and README.cn.md (Chinese). The old
    # single bilingual README-portable.md is gone on purpose - one language per
    # file means neither reader scrolls past paragraphs they cannot read.
    $guides = @{ "packaging\README.md" = "README.md"; "packaging\README.cn.md" = "README.cn.md" }
    foreach ($src in $guides.Keys) {
        if (-not (Test-Path $src)) { throw "missing $src" }
        Copy-Item $src (Join-Path $out $guides[$src]) -Force
    }
    foreach ($doc in @("CHANGELOG.md", "LICENSE", "NOTICE.md")) {
        if (Test-Path $doc) { Copy-Item $doc (Join-Path $out $doc) -Force }
    }
    Copy-Item "packaging\LICENSE-PyCryptodome.rst" (Join-Path $out "LICENSE-PyCryptodome.rst") -Force
    # SmartScreen blocks freshly built unsigned exes on every rebuild. A tiny
    # launcher next to it starts without that prompt, so ship one.
    $launcher = Join-Path $out "Run.bat"
    Set-Content -Path $launcher -Value "@echo off`r`nstart `"`" `"%~dp0gtav-asset-repair.exe`"" -Encoding ASCII -NoNewline

    $zip = Join-Path $root "dist\$Name-portable.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    Write-Host "==> zip"
    Compress-Archive -Path "$out\*" -DestinationPath $zip -CompressionLevel Optimal

    $exe = Join-Path $out "$Name.exe"
    $size = [math]::Round((Get-Item $zip).Length / 1MB, 1)
    $payload = [math]::Round(((Get-ChildItem $out -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
    Write-Host ("done: {0} ({1} MB zip, {2} MB unpacked)" -f $exe, $size, $payload)
}
finally {
    Pop-Location
}
