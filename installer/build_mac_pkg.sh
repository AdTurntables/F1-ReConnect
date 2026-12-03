#!/bin/sh
# Baut das Mac-Installationspaket von Re:Connect F1 (nur auf macOS, braucht pkgbuild und productbuild).
#
#   python3 installer/make_mac_app.py      (legt dist_mac/*.app als Ordner an)
#   sh installer/build_mac_pkg.sh          -> release/F1-ReConnect-<Version>-Mac.pkg
#
# Das Paket installiert "Re-Connect F1 Installer.app" und "Re-Edit.app" nach /Programme (Assistent mit
# Willkommen, Hinweis/Lizenz, Installieren, Abschluss; Deutsch und Englisch). Nicht signiert: beim ersten
# Oeffnen Rechtsklick > Oeffnen bzw. Systemeinstellungen > Datenschutz & Sicherheit > Dennoch oeffnen.
# Die Apps werden nicht verschoben, falls es sie anderswo schon gibt (BundleIsRelocatable = false).
set -eu
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

if [ "$(uname)" != "Darwin" ]; then
  echo "build_mac_pkg.sh laeuft nur auf macOS (pkgbuild/productbuild)." >&2
  exit 1
fi

VER="$(python3 -c 'import sys; sys.path.insert(0, "installer"); import build_programs as b; print(b.VERSION_TAG)')"
PKGVER="$(echo "$VER" | sed 's/-.*//')"
OUT="$ROOT/release/F1-ReConnect-$VER-Mac.pkg"
ID="org.adturntables.reconnect-f1.pkg"

for a in "Re-Connect F1 Installer.app" "Re-Edit.app"; do
  [ -d "dist_mac/$a" ] || { echo "fehlt: dist_mac/$a - zuerst: python3 installer/make_mac_app.py" >&2; exit 1; }
done
MINOS="$(/usr/libexec/PlistBuddy -c 'Print :LSMinimumSystemVersion' "dist_mac/Re-Edit.app/Contents/Info.plist" 2>/dev/null || echo 10.13)"

WORK="$(mktemp -d -t f1reconnect_pkg)"
trap 'rm -rf "$WORK"' EXIT INT TERM
mkdir -p "$WORK/root/Applications" "$WORK/res/de.lproj" "$WORK/res/en.lproj"
ditto "dist_mac/Re-Connect F1 Installer.app" "$WORK/root/Applications/Re-Connect F1 Installer.app"
ditto "dist_mac/Re-Edit.app" "$WORK/root/Applications/Re-Edit.app"
xattr -cr "$WORK/root" 2>/dev/null || true

# Kontrolle: keine NI-Firmware (bekannte SHA-256) im Paketinhalt
NI1=210017e6d1879533612be6b2e950a8a106e8eee1fb3045f48c07cf8190358953
NI2=e8739d57a9d171d55f6e28bb5553abf7598208bef18ccd26d3896f39385194c9
if find "$WORK/root" -type f -size +40k -size -60k -exec shasum -a 256 {} + | grep -E "$NI1|$NI2" >/dev/null; then
  echo "ABBRUCH: NI-Firmware im Paketinhalt gefunden" >&2
  exit 1
fi

# Apps nicht "umziehen", falls der Nutzer sie woanders liegen hat: immer nach /Applications
pkgbuild --analyze --root "$WORK/root" "$WORK/comp.plist" >/dev/null
N="$(/usr/libexec/PlistBuddy -c 'Print' "$WORK/comp.plist" | grep -c 'RootRelativeBundlePath')"
i=0
while [ "$i" -lt "$N" ]; do
  /usr/libexec/PlistBuddy -c "Set :$i:BundleIsRelocatable false" "$WORK/comp.plist"
  i=$((i + 1))
done
pkgbuild --root "$WORK/root" --install-location / --component-plist "$WORK/comp.plist" \
  --identifier "$ID" --version "$PKGVER" "$WORK/apps.pkg"

# Texte des Assistenten (DE/EN) aus build_programs.py (gleicher Hinweis wie im Windows-Setup)
python3 - "$WORK/res" <<'PY'
import os, sys
sys.path.insert(0, "installer")
import build_programs as b
res = sys.argv[1]
WELCOME = {
    "de": ("<h2>{p} {v}</h2><p>Installiert zwei Programme in den Ordner <b>Programme</b>:</p><ul>"
           "<li><b>Re-Connect F1 Installer</b> spielt die Firmware Re:Connect F1 auf den Traktor Kontrol F1 (MK1) auf.</li>"
           "<li><b>Re-Edit</b> ist der grafische MIDI-Editor (Belegung ändern, testen, in den F1 schreiben).</li></ul>"
           "<p>Die Firmware selbst entsteht erst auf deinem Rechner aus NIs kostenlosem Device Updater "
           "(DeviceUpdater_170_PC.zip im Ordner Downloads). Das Schreiben in den F1 vom Mac aus ist experimentell.</p>"
           "<p>Privates Hobbyprojekt, kein Produkt von Native Instruments. Ohne Gewähr.</p>"),
    "en": ("<h2>{p} {v}</h2><p>Installs two programs into the <b>Applications</b> folder:</p><ul>"
           "<li><b>Re-Connect F1 Installer</b> writes the Re:Connect F1 firmware to the Traktor Kontrol F1 (MK1).</li>"
           "<li><b>Re-Edit</b> is the graphical MIDI editor (change the mapping, test it, write it to the F1).</li></ul>"
           "<p>The firmware itself is built on your computer from NI's free Device Updater "
           "(DeviceUpdater_170_PC.zip in your Downloads folder). Writing to the F1 from a Mac is experimental.</p>"
           "<p>Private hobby project, not a product of Native Instruments. No warranty.</p>"),
}
DONE = {
    "de": ("<h2>Fertig</h2><p>Beide Apps liegen jetzt in <b>Programme</b>. Zuerst <b>Re-Connect F1 Installer</b> öffnen "
           "und den Schritten folgen, danach die Belegung mit <b>Re-Edit</b> ändern.</p>"
           "<p>Die Apps sind nicht beglaubigt. Falls macOS das Öffnen verweigert: Rechtsklick auf die App → Öffnen, "
           "ab macOS 15 Systemeinstellungen → Datenschutz &amp; Sicherheit → Dennoch öffnen.</p>"
           "<p>Rückmeldungen gern als Issue: {u}</p>"),
    "en": ("<h2>Done</h2><p>Both apps are now in <b>Applications</b>. Open <b>Re-Connect F1 Installer</b> first and "
           "follow the steps, then change the mapping with <b>Re-Edit</b>.</p>"
           "<p>The apps are not notarised. If macOS refuses to open them: right-click the app → Open, on macOS 15 or newer "
           "System Settings → Privacy &amp; Security → Open Anyway.</p>"
           "<p>Feedback welcome as an issue: {u}</p>"),
}
page = '<html><head><meta charset="utf-8"></head><body style="font-family:-apple-system,Helvetica;font-size:13px">%s</body></html>'
for lang in ("de", "en"):
    d = os.path.join(res, lang + ".lproj")
    with open(os.path.join(d, "welcome.html"), "w", encoding="utf-8") as fh:
        fh.write(page % WELCOME[lang].format(p=b.PRODUCT, v=b.VERSION_TEXT))
    with open(os.path.join(d, "conclusion.html"), "w", encoding="utf-8") as fh:
        fh.write(page % DONE[lang].format(u=b.REPO_URL))
    with open(os.path.join(d, "license.txt"), "w", encoding="utf-8") as fh:
        fh.write(b.license_text(lang))
PY

cat > "$WORK/distribution.xml" <<XML
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
  <title>Re:Connect F1</title>
  <welcome file="welcome.html" mime-type="text/html"/>
  <license file="license.txt" mime-type="text/plain"/>
  <conclusion file="conclusion.html" mime-type="text/html"/>
  <options customize="never" require-scripts="false" hostArchitectures="arm64,x86_64"/>
  <domains enable_localSystem="true" enable_currentUserHome="false" enable_anywhere="false"/>
  <volume-check><allowed-os-versions><os-version min="$MINOS"/></allowed-os-versions></volume-check>
  <choices-outline><line choice="default"><line choice="$ID"/></line></choices-outline>
  <choice id="default"/>
  <choice id="$ID" visible="false"><pkg-ref id="$ID"/></choice>
  <pkg-ref id="$ID" version="$PKGVER" onConclusion="none">apps.pkg</pkg-ref>
</installer-gui-script>
XML

mkdir -p "$ROOT/release"
rm -f "$OUT"
productbuild --distribution "$WORK/distribution.xml" --resources "$WORK/res" --package-path "$WORK" "$OUT"

# Kontrolle: Paket lesbar, beide Apps enthalten
pkgutil --expand-full "$OUT" "$WORK/check"
test -f "$WORK/check/apps.pkg/Payload/Applications/Re-Edit.app/Contents/Info.plist"
test -f "$WORK/check/apps.pkg/Payload/Applications/Re-Connect F1 Installer.app/Contents/Info.plist"
echo "Fertig: $OUT ($(du -h "$OUT" | cut -f1))"
