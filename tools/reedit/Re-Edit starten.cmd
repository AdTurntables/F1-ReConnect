@echo off
rem Re:Edit starten (Windows). Oeffnet den Editor im Browser; Fenster offen lassen, Beenden mit Strg+C.
cd /d "%~dp0..\.."
python -I tools\reedit\reedit.py
pause
