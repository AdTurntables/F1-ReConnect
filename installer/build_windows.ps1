# Baut den Windows-Installer von Re:Connect F1 (Python 3.10+, PyInstaller; Pillow fuer die Symbole).
#
#   installer\build_windows.ps1   -> release\F1-ReConnect-1.0.0-beta1-Windows.exe
#                                    (der Installer, mit dem Editor Re:Edit darin; kein eigenes Setup)
#
# Die Programme enthalten keinen NI-Code: die Firmware entsteht erst beim Nutzer aus NIs Device Updater
# (build_programs.py prueft das bei jedem Bau). Vorher bei Bedarf:  python -m pip install pyinstaller pillow
$ErrorActionPreference = "Continue"   # Fehler ueber $LASTEXITCODE (PyInstaller schreibt viel nach stderr)
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

python -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('PyInstaller') is None)"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller fehlt: python -m pip install pyinstaller pillow" }

python (Join-Path $PSScriptRoot "build_programs.py")
if ($LASTEXITCODE -ne 0) { throw "Bau fehlgeschlagen (Code $LASTEXITCODE)" }
