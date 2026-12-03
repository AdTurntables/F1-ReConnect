"""Baut Re:Edit als fertiges Programm: ReEdit.exe (Windows) bzw. ReEdit.app (macOS), abgelegt im Projektordner.

  python tools/reedit/baue_programm.py             (braucht: pip install pyinstaller pillow)

Auf dem Mac auf dem Mac ausfuehren (PyInstaller baut nur fuer das eigene System). Zwischendateien: work/tmp/reedit_build.
Das Programm enthaelt nur Python und den Starter (reedit_start.py); Editor, Oberflaeche und f1dfu kommen zur Laufzeit
aus dem Projektordner. Darum muss es im Projektordner (oder darunter) bleiben.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BUILD = os.path.join(ROOT, "work", "tmp", "reedit_build")


def make_icon():
    """Programmsymbol: kleiner F1 (Gehaeuse, zwei Knoepfe, vier Pads in Re:Edit-Farben)."""
    from PIL import Image, ImageDraw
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


def main():
    icon = make_icon()
    dist = os.path.join(BUILD, "dist")
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "ReEdit",
            "--icon", icon, "--distpath", dist, "--workpath", os.path.join(BUILD, "work"), "--specpath", BUILD,
            "--exclude-module", "reedit", "--exclude-module", "f1cfg", "--exclude-module", "f1dfu",
            "--exclude-module", "f1", "--exclude-module", "tkinter"]
    if sys.platform != "darwin":
        args.append("--onefile")
    args.append(os.path.join(HERE, "reedit_start.py"))
    print("$", " ".join(args))
    subprocess.run(args, check=True)
    if os.name == "nt":
        src, dst = os.path.join(dist, "ReEdit.exe"), os.path.join(ROOT, "ReEdit.exe")
        shutil.copy2(src, dst)
    else:
        src, dst = os.path.join(dist, "ReEdit.app"), os.path.join(ROOT, "ReEdit.app")
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(src, dst, symlinks=True)
    print("Fertig:", dst)


if __name__ == "__main__":
    main()
