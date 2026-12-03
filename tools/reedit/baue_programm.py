"""Entwickler-Bau von Re:Edit als eigenstaendiges Programm: dist/ReEdit.exe (Windows) bzw. dist/ReEdit.app (macOS).

  python tools/reedit/baue_programm.py             (braucht: pip install pyinstaller; pillow fuer das Symbol)

Einstieg ist reedit_start.py. Editor, Oberflaeche, Vorlagen, f1dfu, aus_ni_firmware und die Patch-Datei werden
NICHT eingefroren, sondern als Daten mitgegeben (--add-data, Liste reedit_start.RESOURCES) und zur Laufzeit von der
Platte importiert. So laeuft dist/ReEdit.exe auch ausserhalb des Projektordners; seine Daten (Basis-Image,
Re:Edit-Stand) legt es in Dokumente/ReConnect-F1 ab (f1/paths.py; F1_RECONNECT_DATA ueberschreibt).

Windows: eine Datei (--onefile). macOS: auf dem Mac ausfuehren (PyInstaller baut nur fuer das eigene System); fuer
das Flashen dort vorher  pip install pyusb libusb-package . Die offiziellen Release-Bauten (Windows-Installer mit
ReEdit.exe darin, Mac-App mit python-build-standalone und DMG) liegen unter installer/ und benutzen ebenfalls reedit_start.py als Einstieg.
Zwischendateien: work/tmp/reedit_build.
"""
import importlib.util
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BUILD = os.path.join(ROOT, "work", "tmp", "reedit_build")
DIST = os.path.join(ROOT, "dist")
sys.path.insert(0, HERE)
import reedit_start  # noqa: E402


def make_icon():
    """Programmsymbol: kleiner F1 (Gehaeuse, zwei Knoepfe, vier Pads in Re:Edit-Farben). None ohne Pillow."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("Hinweis: Pillow fehlt, Programm ohne eigenes Symbol.")
        return None
    n = 512
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((96, 16, 416, 496), 52, fill=(52, 55, 62), outline=(120, 124, 132), width=8)
    for x in (192, 320):
        d.ellipse((x - 46, 66, x + 46, 158), fill=(205, 208, 214), outline=(30, 31, 35), width=6)
        d.line((x, 112, x - 26, 86), fill=(30, 31, 35), width=10)
    pads = [(255, 122, 26), (57, 198, 255), (255, 79, 176), (61, 220, 132)]
    for i, c in enumerate(pads):
        x0 = 136 + (i % 2) * 128
        y0 = 216 + (i // 2) * 128
        d.rounded_rectangle((x0, y0, x0 + 112, y0 + 112), 18, fill=c)
    d.rounded_rectangle((136, 464 - 6, 376, 476), 6, fill=(255, 122, 26))
    os.makedirs(BUILD, exist_ok=True)
    png = os.path.join(BUILD, "reedit.png")
    ico = os.path.join(BUILD, "reedit.ico")
    im.save(png)
    im.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico if os.name == "nt" else png


def pyinstaller_args(icon=None):
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "ReEdit",
            "--distpath", DIST, "--workpath", os.path.join(BUILD, "work"), "--specpath", BUILD]
    if icon:
        args += ["--icon", icon]
    for mod in ("reedit", "f1cfg", "f1dfu", "f1", "aus_ni_firmware", "tkinter"):
        args += ["--exclude-module", mod]                 # kommen als Daten mit, nicht eingefroren
    for src, dest in reedit_start.resource_files(ROOT):
        args += ["--add-data", "%s%s%s" % (src, os.pathsep, dest)]
    for mod in ("usb", "libusb_package"):                 # macOS/Linux: USB-Zugriff, falls installiert
        if importlib.util.find_spec(mod) is not None:
            args += ["--collect-all", mod]
    if sys.platform != "darwin":
        args.append("--onefile")
    args.append(os.path.join(HERE, "reedit_start.py"))
    return args


def main():
    if sys.platform not in ("win32", "darwin"):
        print("Hinweis: gebaut wird fuer", sys.platform)
    args = pyinstaller_args(make_icon())
    print("$", " ".join('"%s"' % a if " " in a else a for a in args))
    subprocess.run(args, check=True)
    out = os.path.join(DIST, "ReEdit.exe" if os.name == "nt" else "ReEdit.app" if sys.platform == "darwin" else "ReEdit")
    print("Fertig:", out)
    print("Daten des Programms: Dokumente/ReConnect-F1 (Basis-Firmware richtet Re:Edit beim ersten Start ein).")


if __name__ == "__main__":
    main()
