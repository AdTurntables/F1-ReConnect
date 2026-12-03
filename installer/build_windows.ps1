# Baut die Windows-Programme und das Setup von Re:Connect F1 (Python 3.10+, PyInstaller; Pillow fuer die Symbole).
#
#   installer\build_windows.ps1              -> dist_win\ReConnect-F1-Installer.exe, dist_win\ReEdit.exe
#                                               und, falls Inno Setup 6 (ISCC.exe) gefunden wird,
#                                               release\F1-ReConnect-1.0.0-beta1-Windows-Setup.exe
#   installer\build_windows.ps1 -NoSetup     -> nur die beiden Programme
#
# Die Programme enthalten keinen NI-Code: die Firmware entsteht erst beim Nutzer aus NIs Device Updater
# (build_programs.py prueft das bei jedem Bau). Vorher bei Bedarf:  python -m pip install pyinstaller pillow
param([switch]$NoSetup)
$ErrorActionPreference = "Continue"   # Fehler ueber $LASTEXITCODE (PyInstaller schreibt viel nach stderr)
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

python -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('PyInstaller') is None)"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller fehlt: python -m pip install pyinstaller pillow" }

python (Join-Path $PSScriptRoot "build_programs.py")
if ($LASTEXITCODE -ne 0) { throw "Bau der Programme fehlgeschlagen (Code $LASTEXITCODE)" }

if ($NoSetup) { Write-Host "Setup uebersprungen (-NoSetup)."; exit 0 }

# Inno Setup 6 suchen (PATH, Programme, Benutzer-Installation)
$iscc = $null
$cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if ($cmd) { $iscc = $cmd.Source }
if (-not $iscc) {
    $cands = @()
    foreach ($base in @(${env:ProgramFiles(x86)}, $env:ProgramFiles, (Join-Path $env:LOCALAPPDATA "Programs"))) {
        if ($base) { $cands += (Join-Path $base "Inno Setup 6\ISCC.exe") }
    }
    foreach ($c in $cands) { if (Test-Path $c) { $iscc = $c; break } }
}
if (-not $iscc) {
    Write-Host ""
    Write-Host "HINWEIS: Inno Setup 6 (ISCC.exe) nicht gefunden - Setup.exe wird nicht gebaut."
    Write-Host "         Die Programme liegen in $root\dist_win. Inno Setup: https://jrsoftware.org/isdl.php"
    Write-Host "         (GitHub Actions installiert es automatisch, siehe .github\workflows\release.yml)"
    exit 0
}
$iss = Join-Path $PSScriptRoot "windows\ReConnect-F1.iss"
Write-Host "Inno Setup: $iscc"
& $iscc /Q $iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup fehlgeschlagen (Code $LASTEXITCODE)" }
Get-ChildItem (Join-Path $root "release\*-Windows-Setup.exe") | ForEach-Object {
    Write-Host ("Fertig: {0} ({1:N1} MB)" -f $_.FullName, ($_.Length / 1MB))
}
