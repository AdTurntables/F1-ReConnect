#!/bin/sh
# Baut das Mac-Disk-Image von Re:Connect F1 (nur auf macOS, braucht hdiutil).
#
#   python3 installer/make_mac_app.py      (legt dist_mac/Re-Connect F1 Installer.app an und release/...-Mac.zip)
#   sh installer/build_mac_dmg.sh          -> release/F1-ReConnect-<Version>-Mac.dmg
#
# Inhalt der DMG: "Re-Connect F1 Installer.app" (mit dem Editor Re-Edit.app darin, den der Installer nach
# /Programme legt), Verknuepfung auf /Applications, "LIES MICH - READ ME.txt", LICENSE.txt, THIRD_PARTY_NOTICES.txt,
# licenses/. Nicht beglaubigt (beim ersten Start
# Rechtsklick > Oeffnen bzw. Systemeinstellungen > Datenschutz & Sicherheit > Dennoch oeffnen).
set -eu
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

if [ "$(uname)" != "Darwin" ]; then
  echo "build_mac_dmg.sh laeuft nur auf macOS (hdiutil). Unter Windows: installer/make_mac_app.py baut die ZIP." >&2
  exit 1
fi

VER="$(python3 -c 'import sys; sys.path.insert(0, "installer"); import build_programs as b; print(b.VERSION_TAG)')"
APPS="Re-Connect F1 Installer.app"
OUT="$ROOT/release/F1-ReConnect-$VER-Mac.dmg"

OLDIFS="$IFS"; IFS="|"
for a in $APPS; do
  if [ ! -x "dist_mac/$a/Contents/MacOS/$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "dist_mac/$a/Contents/Info.plist")" ]; then
    echo "fehlt oder nicht ausfuehrbar: dist_mac/$a - zuerst: python3 installer/make_mac_app.py" >&2
    exit 1
  fi
done
IFS="$OLDIFS"
[ -f "dist_mac/LIES MICH - READ ME.txt" ] || { echo "fehlt: dist_mac/LIES MICH - READ ME.txt" >&2; exit 1; }

STAGE="$(mktemp -d -t f1reconnect_dmg)"
trap 'rm -rf "$STAGE"' EXIT INT TERM
VOLDIR="$STAGE/Re-Connect F1"
mkdir -p "$VOLDIR"

IFS="|"
for a in $APPS; do
  ditto "dist_mac/$a" "$VOLDIR/$a"
  plutil -lint "$VOLDIR/$a/Contents/Info.plist" >/dev/null
done
IFS="$OLDIFS"
ln -s /Applications "$VOLDIR/Applications"
cp "dist_mac/LIES MICH - READ ME.txt" "$VOLDIR/LIES MICH - READ ME.txt"
cp LICENSE "$VOLDIR/LICENSE.txt"
cp THIRD_PARTY_NOTICES.txt "$VOLDIR/THIRD_PARTY_NOTICES.txt"
cp -R installer/licenses "$VOLDIR/licenses"
xattr -cr "$VOLDIR" 2>/dev/null || true

# Kontrolle: keine NI-Firmware (bekannte SHA-256) im Image
NI1=210017e6d1879533612be6b2e950a8a106e8eee1fb3045f48c07cf8190358953
NI2=e8739d57a9d171d55f6e28bb5553abf7598208bef18ccd26d3896f39385194c9
if find "$VOLDIR" -type f -size +40k -size -60k -exec shasum -a 256 {} + | grep -E "$NI1|$NI2" >/dev/null; then
  echo "ABBRUCH: NI-Firmware im DMG-Inhalt gefunden" >&2
  exit 1
fi

mkdir -p "$ROOT/release"
rm -f "$OUT"
hdiutil create -volname "Re-Connect F1" -srcfolder "$VOLDIR" -fs HFS+ -format UDZO -imagekey zlib-level=9 -ov "$OUT"
hdiutil verify "$OUT"
echo "Fertig: $OUT ($(du -h "$OUT" | cut -f1))"
