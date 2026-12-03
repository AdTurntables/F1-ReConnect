#!/bin/bash
# Re:Edit starten (macOS). Einmalig ausfuehrbar machen: chmod +x "Re-Edit starten.command"
cd "$(dirname "$0")/../.."
python3 -I tools/reedit/reedit.py
