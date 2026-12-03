"""Baut die eigenstaendige Mac-App von Re:Connect F1 (ohne Python- oder Internet-Voraussetzung beim Nutzer).
Laeuft unter Windows UND macOS (Vorbild: Z2-ReConnect installer/make_mac_app.py).

  python installer/make_mac_app.py                      ZIP bauen (Bausteine fehlen -> werden geladen und geprueft)
  python installer/make_mac_app.py --vendor-from DIR    Bausteine aus DIR kopieren statt laden (SHA-256-Pruefung)
  python installer/make_mac_app.py --dirs               zusaetzlich dist_mac/*.app als Ordner (auf macOS Standard)

Ergebnis:
  release/F1-ReConnect-<Version>-Mac.zip   mit "Re-Connect F1 Installer.app", "LIES MICH - READ ME.txt",
                                            LICENSE.txt, THIRD_PARTY_NOTICES.txt, licenses/
  dist_mac/LIES MICH - READ ME.txt          (fuer build_mac_dmg.sh)
  dist_mac/Re-Connect F1 Installer.app      nur mit --dirs bzw. auf macOS (Ausfuehrbar-Bits gesetzt)
Es gibt nur diese eine App: der Editor "Re-Edit.app" steckt fertig in ihr (Contents/Resources/Re-Edit.app) und wird
vom Installer nach /Programme kopiert (installer/reedit_install.py).

Aufbau jeder App (Installer und die eingebettete Re-Edit.app):
  Contents/Info.plist, Contents/PkgInfo
  Contents/MacOS/<Starter>                  Shellskript: waehlt python-arm64 oder python-x86_64, setzt
                                            F1_RECONNECT_PACKAGED=1, Protokoll nach ~/Library/Logs
  Contents/Resources/app/...                Spiegel des Repository-Ausschnitts (build_programs.RES_*)
  Contents/Resources/python-arm64/          python-build-standalone CPython 3.12 + pyusb, libusb-package,
  Contents/Resources/python-x86_64/         importlib_resources in lib/python3.12/site-packages
  Contents/Resources/AppIcon.icns           (nur mit Pillow)
Re:Edit braucht kein tkinter: dort fehlen tkinter und Tcl/Tk.

Bausteine in installer/mac_vendor/ (gitignored, SHA-256 fest, wie beim Z2):
  * python-build-standalone 20261110, CPython 3.12.16, install_only_stripped (github.com/astral-sh/python-build-standalone)
  * pyusb 1.3.1, libusb-package 1.0.30.1 (bringt libusb mit), importlib_resources 7.1.0 (pypi.org)
Symlinks aus dem Python-Archiv werden weggelassen (die Apps rufen bin/python3.12 direkt auf).
NIs Firmware ist nie enthalten: alle Dateien werden mit build_programs.ni_guard geprueft.
"""
import argparse
import hashlib
import io
import os
import plistlib
import re
import shutil
import sys
import tarfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_programs as bp  # noqa: E402

ROOT = bp.ROOT
NAME = "F1-ReConnect-%s-Mac" % bp.VERSION_TAG
ZIP_OUT = os.path.join(bp.RELEASE, NAME + ".zip")
VENDOR_DIR = os.path.join(HERE, "mac_vendor")
DATE = (2026, 12, 3, 0, 0, 0)
PBS = "https://github.com/astral-sh/python-build-standalone/releases/download/20261110/"
PYPI = "https://files.pythonhosted.org/packages/py3/"
VENDOR = {
    "py-aarch64.tar.gz": (PBS + "cpython-3.12.16%2B20261110-aarch64-apple-darwin-install_only_stripped.tar.gz",
                          "2f11b8aa3726bdbd87dd9eb76568412faddf4f47e26913fa45d6a2e424972acd"),
    "py-x86_64.tar.gz": (PBS + "cpython-3.12.16%2B20261110-x86_64-apple-darwin-install_only_stripped.tar.gz",
                         "b78a4c479f1964ec484880bee567568266f68da102269fb93a05fe8716b45f91"),
    "pyusb-1.3.1-py3-none-any.whl": (PYPI + "p/pyusb/pyusb-1.3.1-py3-none-any.whl",
                                     "bf9b754557af4717fe80c2b07cc2b923a9151f5c08d17bdb5345dac09d6a0430"),
    "importlib_resources-7.1.0-py3-none-any.whl": (
        PYPI + "i/importlib_resources/importlib_resources-7.1.0-py3-none-any.whl",
        "1bd7b48b4088eddb2cd16382150bb515af0bd2c70128194392725f82ad2c96a1"),
    "libusb_package-1.0.30.1-py3-none-macosx_11_0_arm64.whl": (
        PYPI + "l/libusb-package/libusb_package-1.0.30.1-py3-none-macosx_11_0_arm64.whl",
        "46c7ca9931c46cd63ff89ce17c947653c3c5dec46a441c6bc103f1fda86d52df"),
    "libusb_package-1.0.30.1-py3-none-macosx_10_9_x86_64.whl": (
        PYPI + "l/libusb-package/libusb_package-1.0.30.1-py3-none-macosx_10_9_x86_64.whl",
        "7ee86d9e1092f22239be28ae45e12cd47d65f4fa19f71e83f1f1036b97295cdc"),
}
ARCHS = {"arm64": ("py-aarch64.tar.gz", "libusb_package-1.0.30.1-py3-none-macosx_11_0_arm64.whl"),
         "x86_64": ("py-x86_64.tar.gz", "libusb_package-1.0.30.1-py3-none-macosx_10_9_x86_64.whl")}
COMMON_WHEELS = ("pyusb-1.3.1-py3-none-any.whl", "importlib_resources-7.1.0-py3-none-any.whl")
PYVER = "3.12"

APPS = [
    dict(key="installer", bundle="Re-Connect F1 Installer.app", exe="ReConnectF1Installer",
         ident="org.adturntables.reconnect-f1.installer", name="Re:Connect F1 Installer",
         starter=bp.STARTER_INSTALLER, patterns=bp.RES_INSTALLER, log="ReConnect-F1-Installer.log", tk=True,
         background=False),
    # Re:Edit ist ein lokaler Server, sein Fenster ist Chrome/Edge/Brave im App-Modus: kein eigenes Dock-Symbol
    dict(key="reedit", bundle="Re-Edit.app", exe="ReEdit",
         ident="org.adturntables.reconnect-f1.reedit", name="Re:Edit",
         starter=bp.STARTER_REEDIT, patterns=bp.RES_REEDIT, log="ReEdit.log", tk=False, background=True),
]

# Teile der Python-Distribution, die die Apps nicht brauchen
DROP_PREFIX = ("python/include/", "python/share/", "python/lib/pkgconfig/", "python/lib/libpython3.12.dylib",
               "python/lib/python3.12/site-packages/", "python/lib/python3.12/config-3.12-darwin/")
DROP_STDLIB = {"ensurepip", "idlelib", "lib2to3", "pydoc_data", "test", "turtledemo", "venv", "tkinter/test"}
DROP_TK_PREFIX = ("python/lib/tcl", "python/lib/tk", "python/lib/libtcl", "python/lib/libtk", "python/lib/itcl",
                  "python/lib/thread", "python/lib/python3.12/tkinter/", "python/lib/python3.12/turtle.py",
                  "python/lib/python3.12/lib-dynload/_tkinter")

LAUNCHER = """#!/bin/sh
# {name} - startet mit dem mitgelieferten Python (Apple Silicon oder Intel).
# Protokoll: ~/Library/Logs/{log}  (aus dem Terminal gestartet: Ausgabe im Terminal)
R="$(cd "$(dirname "$0")/../Resources" && pwd)"
if [ "$(uname -m)" = "arm64" ]; then P="$R/python-arm64"; else P="$R/python-x86_64"; fi
export F1_RECONNECT_PACKAGED=1
# aeltere macOS-Versionen uebergeben beim Start aus dem Finder -psn_...: weglassen
for a do shift; case "$a" in -psn_*) ;; *) set -- "$@" "$a" ;; esac; done
if [ -t 1 ]; then
  exec "$P/bin/python{pyver}" -I -B "$R/app/{starter}" "$@"
fi
LOG="$HOME/Library/Logs/{log}"
mkdir -p "$HOME/Library/Logs" 2>/dev/null
echo "--- $(date) $(uname -m) $(sw_vers -productVersion 2>/dev/null)" >>"$LOG" 2>/dev/null
exec "$P/bin/python{pyver}" -I -B "$R/app/{starter}" "$@" >>"$LOG" 2>&1
"""

PRIVACY = "%s / %s"
FOLDER_TEXTS = {
    "NSDocumentsFolderUsageDescription": PRIVACY % (
        "Erzeugte Firmware, Re:Edit-Stand und Backups liegen im Ordner Dokumente.",
        "Generated firmware, Re:Edit state and backups are kept in your Documents folder."),
    "NSDownloadsFolderUsageDescription": PRIVACY % (
        "Dort wird NIs Device Updater (DeviceUpdater_170_PC.zip) gesucht, nur lesend.",
        "NI's Device Updater (DeviceUpdater_170_PC.zip) is looked for there, read only."),
    "NSDesktopFolderUsageDescription": PRIVACY % (
        "Dort wird NIs Device Updater gesucht, nur lesend.",
        "NI's Device Updater is looked for there, read only."),
    "NSRemovableVolumesUsageDescription": PRIVACY % (
        "NIs Device Updater kann auch von einem Wechseldatenträger gelesen werden.",
        "NI's Device Updater can also be read from a removable volume."),
}

README = """Re:Connect F1 {ver} - macOS
============================

DEUTSCH
"Re-Connect F1 Installer" (Apple Silicon und Intel, alles drin - Python, libusb) spielt die Firmware
Re:Connect F1 auf den Traktor Kontrol F1 (MK1) und legt dabei den Editor Re-Edit nach "Programme".
1. Den Installer öffnen (direkt aus diesem Fenster oder vorher in "Programme" ziehen).
2. Er ist nicht von Apple beglaubigt, macOS blockiert deshalb den ersten Start:
   - Ältere macOS-Versionen: Rechtsklick (Ctrl-Klick) auf die App -> Öffnen -> Öffnen.
   - macOS 15 und neuer: Meldung schließen, dann Systemeinstellungen -> Datenschutz & Sicherheit ->
     ganz unten "Dennoch öffnen" klicken und bestätigen.
3. NIs kostenlosen "Device Updater" 1.7.0 für PC (DeviceUpdater_170_PC.zip) bei Native Instruments laden und im
   Ordner Downloads lassen. Auch am Mac diese PC-ZIP nehmen: sie dient nur als Quelle für die Firmware, die auf
   deinem Rechner gebaut wird. Der Installer enthält keine Firmware von Native Instruments.
4. Fragt macOS nach Zugriff auf "Dokumente" oder "Downloads": erlauben (Backup, Firmware, Device Updater).
5. F1 direkt per USB anschließen (kein Hub), Traktor und NIs Controller Editor schließen. Kein Treiber nötig.
   Während des Schreibens das USB-Kabel nie trennen.
Das Schreiben auf den F1 am Mac ist EXPERIMENTELL und am Gerät noch nicht getestet. Wenn möglich unter Windows
installieren. Re-Edit braucht Google Chrome, Microsoft Edge oder Brave (Web MIDI).
Re-Edit entfernen: aus "Programme" in den Papierkorb. Daten: ~/Documents/ReConnect-F1, Backups:
~/Documents/ReConnect-F1-Backup. Protokolle: ~/Library/Logs/ReConnect-F1-Installer.log und ~/Library/Logs/ReEdit.log

ENGLISH
"Re-Connect F1 Installer" (Apple Silicon and Intel, everything built in - Python, libusb) writes the
Re:Connect F1 firmware to the Traktor Kontrol F1 (MK1) and puts the Re-Edit editor into "Applications".
1. Open the installer (straight from this window, or drag it to "Applications" first).
2. It is not notarised by Apple, so macOS blocks the first start:
   - Older macOS: right-click (Ctrl-click) the app -> Open -> Open.
   - macOS 15 and newer: close the message, then System Settings -> Privacy & Security ->
     scroll down, click "Open Anyway" and confirm.
3. Download NI's free "Device Updater" 1.7.0 for PC (DeviceUpdater_170_PC.zip) from Native Instruments and leave
   it in your Downloads folder. Use this PC ZIP on the Mac too: it is only the source of the firmware, which is
   built on your computer. The installer contains no Native Instruments firmware.
4. If macOS asks for access to "Documents" or "Downloads": allow it (backup, firmware, Device Updater).
5. Connect the F1 directly via USB (no hub), close Traktor and NI's Controller Editor. No driver needed.
   Never unplug USB while writing.
Writing to the F1 on a Mac is EXPERIMENTAL and not yet tested on a device. If possible, install on Windows.
Re-Edit needs Google Chrome, Microsoft Edge or Brave (Web MIDI).
Remove Re-Edit: drag it from "Applications" to the Trash. Data: ~/Documents/ReConnect-F1, backups:
~/Documents/ReConnect-F1-Backup. Logs: ~/Library/Logs/ReConnect-F1-Installer.log and ~/Library/Logs/ReEdit.log

{url}
Private hobby project, not affiliated with Native Instruments, no warranty. Use at your own risk.
"""


# --------------------------------------------------------------------------------------------- Bausteine
def vendor(name, source=None):
    url, sha = VENDOR[name]
    path = os.path.join(VENDOR_DIR, name)
    if not os.path.exists(path):
        os.makedirs(VENDOR_DIR, exist_ok=True)
        if source:
            src = os.path.join(source, name)
            if not os.path.isfile(src):
                raise SystemExit("Baustein fehlt in %s: %s" % (source, name))
            print("kopiere", name)
            shutil.copyfile(src, path)
        else:
            print("lade", name)
            urllib.request.urlretrieve(url, path + ".part")
            os.replace(path + ".part", path)
    with open(path, "rb") as fh:
        data = fh.read()
    if hashlib.sha256(data).hexdigest() != sha:
        raise SystemExit("Pruefsumme falsch: %s (Datei loeschen und neu laden)" % path)
    return data


def keep(name, tk):
    if name.startswith(DROP_PREFIX):
        return False
    if not tk and name.startswith(DROP_TK_PREFIX):
        return False
    if "/bin/" in name and not name.endswith("/bin/python" + PYVER):
        return False
    if "/__pycache__/" in name:
        return False
    if name.startswith("python/lib/python%s/" % PYVER):
        rest = name[len("python/lib/python%s/" % PYVER):]
        if any(rest == d or rest.startswith(d + "/") for d in DROP_STDLIB):
            return False
    return True


# --------------------------------------------------------------------------------------------- Inhalt
def plist(app, icon):
    d = {
        "CFBundleName": app["name"],
        "CFBundleDisplayName": app["name"],
        "CFBundleIdentifier": app["ident"],
        "CFBundleExecutable": app["exe"],
        "CFBundlePackageType": "APPL",
        "CFBundleSignature": "????",
        "CFBundleShortVersionString": bp.VERSION_TAG.split("-")[0],
        "CFBundleVersion": bp.VERSION_TAG.replace("-beta", "b"),
        "CFBundleGetInfoString": "%s %s" % (bp.PRODUCT, bp.VERSION_TEXT),
        "NSHumanReadableCopyright": "MIT License - not affiliated with Native Instruments",
        "LSMinimumSystemVersion": "10.13",
        "LSApplicationCategoryType": "public.app-category.music",
        "NSHighResolutionCapable": True,
    }
    d.update(FOLDER_TEXTS)
    if app["background"]:
        d["LSUIElement"] = True
    if icon:
        d["CFBundleIconFile"] = "AppIcon"
    return plistlib.dumps(d, fmt=plistlib.FMT_XML, sort_keys=False)


INSTALLER, REEDIT = APPS
EMBED = "%s/%s/Contents/Resources/" % (NAME, INSTALLER["bundle"])     # dort liegt Re-Edit.app im Installer


def prefix(app):
    """Pfad im ZIP, unter dem das Bundle liegt: der Installer oben, Re-Edit.app in dessen Resources."""
    return EMBED if app is REEDIT else NAME + "/"


def app_entries(app, args, wheels):
    """[(Pfad im ZIP, Bytes, Modus)] fuer eine App."""
    c = "%s%s/Contents/" % (prefix(app), app["bundle"])
    out = []
    icns = bp.icon_icns(app["key"])
    out.append((c + "Info.plist", plist(app, icns), 0o644))
    out.append((c + "PkgInfo", b"APPL????", 0o644))
    launcher = LAUNCHER.format(name=app["name"], log=app["log"], pyver=PYVER, starter=app["starter"])
    out.append((c + "MacOS/" + app["exe"], launcher.encode("utf-8"), 0o755))
    if icns:
        out.append((c + "Resources/AppIcon.icns", icns, 0o644))
    res = []
    for rel, src in sorted(bp.resource_map(app["patterns"]).items()):
        with open(src, "rb") as fh:
            data = fh.read()
        if src.endswith((".py", ".json", ".js", ".html", ".css", ".txt")):
            data = data.replace(b"\r\n", b"\n")
        res.append((rel, data))
    bp.ni_guard(res)                                           # eigene Dateien: streng (kein work/, kein *.bin ...)
    for name in sorted(os.listdir(bp.LICENSE_DIR)):            # Lizenztexte: LGPL-2.1 (libusb), Apache-2.0, Tcl/Tk
        with open(os.path.join(bp.LICENSE_DIR, name), "rb") as fh:
            out.append((c + "Resources/licenses/" + name, fh.read(), 0o644))
    out += [(c + "Resources/app/" + rel, data, 0o644) for rel, data in res]
    for arch, (tgz, lwhl) in ARCHS.items():
        base = c + "Resources/python-%s/" % arch
        t = tarfile.open(fileobj=io.BytesIO(vendor(tgz, args.vendor_from)))
        for m in t:
            if not m.isfile() or not keep(m.name, app["tk"]):
                continue
            out.append((base + m.name[len("python/"):], t.extractfile(m).read(), 0o755 if m.mode & 0o111 else 0o644))
        site = base + "lib/python%s/site-packages/" % PYVER
        for whl in [wheels[w] for w in COMMON_WHEELS] + [zipfile.ZipFile(io.BytesIO(vendor(lwhl, args.vendor_from)))]:
            for n in whl.namelist():
                if not n.endswith("/") and re.search(r"\.dist-info/(licenses/|LICENSE|COPYING)", n):
                    if arch == "arm64":                    # Lizenztexte nur einmal (gelten fuer beide Architekturen)
                        out.append((c + "Resources/licenses/" + n.replace(".dist-info/", "/"), whl.read(n), 0o644))
                    continue
                if n.endswith("/") or ".dist-info/" in n or "__pyinstaller" in n or "/tests/" in n:
                    continue
                out.append((site + n, whl.read(n), 0o755 if n.endswith((".dylib", ".so")) else 0o644))
    return out


def text_entries():
    readme = README.format(ver=bp.VERSION_TEXT, url=bp.REPO_URL).encode("utf-8")
    out = [(NAME + "/LIES MICH - READ ME.txt", readme, 0o644)]
    for name, target in (("LICENSE", "LICENSE.txt"), ("THIRD_PARTY_NOTICES.txt", "THIRD_PARTY_NOTICES.txt")):
        with open(os.path.join(ROOT, name), "rb") as fh:
            out.append((NAME + "/" + target, fh.read().replace(b"\r\n", b"\n"), 0o644))
    for name in sorted(os.listdir(bp.LICENSE_DIR)):
        with open(os.path.join(bp.LICENSE_DIR, name), "rb") as fh:
            out.append((NAME + "/licenses/" + name, fh.read(), 0o644))
    return out


def add(z, path, data, mode):
    info = zipfile.ZipInfo(path, date_time=DATE)
    info.external_attr = (0o100000 | mode) << 16
    info.create_system = 3
    info.compress_type = zipfile.ZIP_DEFLATED
    z.writestr(info, data, compresslevel=9)


def write_dirs(entries):
    """dist_mac/<App>.app als Ordner (auf macOS mit Ausfuehrbar-Bits) und die Texte."""
    for app in APPS:                                      # auch eine alte, getrennte Re-Edit.app entfernen
        p = os.path.join(bp.DIST_MAC, app["bundle"])
        if os.path.isdir(p):
            shutil.rmtree(p)
    for path, data, mode in entries:
        rel = path[len(NAME) + 1:]
        dst = os.path.join(bp.DIST_MAC, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(data)
        os.chmod(dst, mode)


# --------------------------------------------------------------------------------------------- Pruefung
def verify(zpath):
    """ZIP nachpruefen: Starter (LF, ausfuehrbar), Info.plist, Python je Architektur, Ressourcen, keine NI-Firmware."""
    with zipfile.ZipFile(zpath) as z:
        names = set(z.namelist())
        items = []
        tops = {n.split("/")[1] for n in names if n.count("/") > 1}
        assert tops == {INSTALLER["bundle"], "licenses"}, "nur der Installer gehoert in die ZIP: %s" % tops
        for app in APPS:
            c = "%s%s/Contents/" % (prefix(app), app["bundle"])
            pl = plistlib.loads(z.read(c + "Info.plist"))
            assert pl["CFBundleExecutable"] == app["exe"], pl
            starter = z.getinfo(c + "MacOS/" + app["exe"])
            body = z.read(starter)
            assert body.startswith(b"#!/bin/sh\n") and b"\r" not in body, "Starter nicht LF"
            assert (starter.external_attr >> 16) & 0o777 == 0o755, "Starter nicht ausfuehrbar"
            assert b"F1_RECONNECT_PACKAGED=1" in body
            assert c + "Resources/app/" + app["starter"] in names, app["starter"]
            for rel in bp.resource_map(app["patterns"]):
                assert c + "Resources/app/" + rel in names, rel
            for arch in ARCHS:
                py = z.getinfo(c + "Resources/python-%s/bin/python%s" % (arch, PYVER))
                assert (py.external_attr >> 16) & 0o777 == 0o755, "python nicht ausfuehrbar"
                site = c + "Resources/python-%s/lib/python%s/site-packages/" % (arch, PYVER)
                for mod in ("usb/core.py", "libusb_package/__init__.py", "importlib_resources/__init__.py"):
                    assert site + mod in names, site + mod
                dylibs = [n for n in names if n.startswith(site + "libusb_package/") and n.endswith(".dylib")]
                assert dylibs and all((z.getinfo(n).external_attr >> 16) & 0o111 for n in dylibs), "libusb fehlt"
                tk = c + "Resources/python-%s/lib/python%s/tkinter/__init__.py" % (arch, PYVER)
                assert (tk in names) == app["tk"], "tkinter " + app["key"]
        for info in z.infolist():
            items.append((info.filename, z.read(info)))
        n = bp.ni_guard(items, strict=False)
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--vendor-from", help="Bausteine aus diesem Ordner kopieren statt laden")
    ap.add_argument("--dirs", action="store_true", help="dist_mac/*.app zusaetzlich als Ordner schreiben")
    ap.add_argument("--no-dirs", action="store_true", help="auch auf macOS keine Ordner schreiben")
    args = ap.parse_args(argv)
    bp.check_py312(bp.RES_INSTALLER)
    wheels = {w: zipfile.ZipFile(io.BytesIO(vendor(w, args.vendor_from))) for w in COMMON_WHEELS}
    entries = []
    for app in APPS:
        entries += app_entries(app, args, wheels)
    entries += text_entries()
    os.makedirs(bp.RELEASE, exist_ok=True)
    os.makedirs(bp.DIST_MAC, exist_ok=True)
    tmp = ZIP_OUT + ".part"
    with zipfile.ZipFile(tmp, "w") as z:
        for path, data, mode in entries:
            add(z, path, data, mode)
    os.replace(tmp, ZIP_OUT)
    with open(os.path.join(bp.DIST_MAC, "LIES MICH - READ ME.txt"), "wb") as fh:
        fh.write(text_entries()[0][1])
    if (sys.platform == "darwin" or args.dirs) and not args.no_dirs:
        write_dirs(entries)
        print("App als Ordner:", os.path.join(bp.DIST_MAC, INSTALLER["bundle"]))
    n = verify(ZIP_OUT)
    print("%s: %.1f MB, %d Dateien, geprueft (Starter, plist, Python arm64/x86_64, keine NI-Firmware: %d)"
          % (ZIP_OUT, os.path.getsize(ZIP_OUT) / 1e6, len(entries), n))


if __name__ == "__main__":
    main()
