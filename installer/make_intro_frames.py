"""Baut installer/intro.frames (Startanimation des Installers) aus grafik/re_connect_intro_f1.gif.

  python installer/make_intro_frames.py        (braucht Pillow)

Format wie beim Z2-Installer: b"F1FRAMES", Anzahl (u32), Bilddauer in ms (u32), dann je Bild Laenge (u32) + PNG.
tkinter zeigt PNG ohne Zusatzpakete an; die GIF selbst wird nicht ins Programm gepackt.
"""
import io
import os
import struct

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "grafik", "re_connect_intro_f1.gif")
OUT = os.path.join(HERE, "intro.frames")


def main():
    im = Image.open(SRC)
    ms = int(im.info.get("duration") or 70)
    pngs = []
    for i in range(getattr(im, "n_frames", 1)):
        im.seek(i)
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "PNG", optimize=True)
        pngs.append(buf.getvalue())
    with open(OUT, "wb") as fh:
        fh.write(b"F1FRAMES" + struct.pack("<II", len(pngs), ms))
        for p in pngs:
            fh.write(struct.pack("<I", len(p)) + p)
    print("%s: %d Bilder, %d ms, %.1f MB" % (OUT, len(pngs), ms, os.path.getsize(OUT) / 1e6))


if __name__ == "__main__":
    main()
