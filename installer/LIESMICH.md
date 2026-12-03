# Re:Connect F1 – Installer

Assistent (Windows) zum Aufspielen der Firmware Re:Connect F1 auf einen Traktor Kontrol F1 (MK1), nach dem Vorbild
des Z² Re:Connect-Installers.

## Ablauf

Sprache → Willkommen → Hinweis (muss bestätigt werden) → NI-Firmware → Gerät prüfen → Installieren → Fertig

- **NI-Firmware:** sucht NIs Device Updater (`DeviceUpdater*.zip` / `DeviceUpdater.exe`) neben dem Programm, in
  „Downloads“ und auf dem Schreibtisch, oder „Datei wählen …“. Daraus wird die Firmware gebaut und per SHA-256 geprüft.
- **Gerät prüfen:** startet den F1 in den Update-Modus, liest die Update-Kopie zweimal, sichert sie **immer**
  automatisch (`Dokumente\ReConnect-F1-Backup\F1_<Datum>_<SHA>.f1backup`) und erkennt den Inhalt: NIs Werks-Firmware,
  NIs Firmware als Update-Kopie, Re:Connect F1 (auch mit eigener Re:Edit-Belegung), ältere Testfassung oder unbekannt.
  Unbekannte Firmware wird nicht überschrieben.
- **Installieren:** schreiben, Neustart, zurücklesen und vergleichen. Bei einer Abweichung oder einem Fehler wird
  automatisch der vorherige Stand zurückgespielt (Backup bzw. NIs Werks-Firmware).
- **Wiederherstellen …:** NIs Werks-Firmware aktivieren (Update-Kopie löschen) oder ein Backup zurückschreiben.
  Vorher wird der aktuelle Stand gesichert.

## Aufruf

| Befehl | Wirkung |
|---|---|
| `ReConnect-F1-Installer.exe` | Assistent |
| `python reconnect_f1_installer.py --cli` | Textmenü |
| `… --cli check` / `backup` / `install` / `restore [DATEI\|werk]` | einzelner Schritt |
| `--lang de\|en`, `--updater DATEI`, `--backup-dir ORDNER`, `--no-intro` | Optionen |

## Für Entwickler

- `reconnect_f1_installer.py`: Klasse `Installer` (die ganze Logik), Texte DE/EN, Textmenü.
- `reconnect_f1_gui.py`: Oberfläche (tkinter); die Arbeit läuft in einem Thread über `Installer`.
- `build_windows.ps1` baut `dist\ReConnect-F1-Installer.exe` (PyInstaller, Patch-Datei eingepackt).
- Tests ohne Gerät: `python -I -m unittest discover -s tests` im Projektordner (`tests/test_installer.py` gegen
  den simulierten F1).

## Rechtliches

Das Programm enthält **keine** Firmware von Native Instruments. Die Patch-Datei enthält nur die eigenen, geänderten
Bytes; NIs Firmware kommt aus dem Device Updater, den du selbst herunterlädst. Backups (`*.f1backup`) können NIs
Firmware enthalten und dürfen **nicht** weitergegeben werden.
