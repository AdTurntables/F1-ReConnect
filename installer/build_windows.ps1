# Baut dist\ReConnect-F1-Installer.exe (Python 3.9+ noetig). Die Patch-Datei wird ins Programm gepackt.
# Das Programm enthaelt keinen NI-Code: die Firmware entsteht erst beim Nutzer aus NIs Device Updater.
Set-Location $PSScriptRoot
python -m pip install --quiet pyinstaller
$root = Split-Path $PSScriptRoot -Parent
$patch = Join-Path $root "firmware\reedit_stufe4.patch.json"
python -m PyInstaller --noconfirm --onefile --windowed --name ReConnect-F1-Installer `
    --paths (Join-Path $root "tools\f1dfu") --paths (Join-Path $root "tools\reedit") --paths (Join-Path $root "tools\f1_patch") `
    --add-data "$patch;." `
    --distpath dist --workpath "$env:TEMP\reconnect_f1_build" --specpath "$env:TEMP\reconnect_f1_build" `
    reconnect_f1_installer.py
Write-Host "Fertig: $PSScriptRoot\dist\ReConnect-F1-Installer.exe"
