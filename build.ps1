# Build RDC-Quote-Checker.exe with PyInstaller (Windows, Python 3.12).
# Usage:  powershell -ExecutionPolicy Bypass -File .\build.ps1
# PyInstaller is a BUILD-time dependency only; the app itself is stdlib-only.

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host "1/3 tests + selftest"
python -m pytest tests -q
if ($LASTEXITCODE -ne 0) { throw "tests failed" }
python -m rdc_quote_checker --selftest
if ($LASTEXITCODE -ne 0) { throw "selftest failed" }

Write-Host "2/3 PyInstaller"
python -m PyInstaller --noconfirm --clean `
    --onefile `
    --windowed `
    --name RDC-Quote-Checker `
    --add-data "data;data" `
    rdc_quote_checker/__main__.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (pip install pyinstaller)" }

Write-Host "3/3 portable zip"
$dist = Join-Path $PSScriptRoot "dist"
Compress-Archive -Force -Path `
    (Join-Path $dist "RDC-Quote-Checker.exe"), `
    (Join-Path $PSScriptRoot "README.md"), `
    (Join-Path $PSScriptRoot "LICENSE") `
    -DestinationPath (Join-Path $dist "RDC-Quote-Checker-0.1.0-portable.zip")

Write-Host "Done: dist\RDC-Quote-Checker.exe"
Write-Host "Installer: iscc installer.iss  (Inno Setup 6)"
