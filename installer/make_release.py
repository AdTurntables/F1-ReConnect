"""Sammelt die Release-Dateien von Re:Connect F1 in release/ und schreibt release/SHA256SUMS.txt.

  python installer/make_release.py                 nimmt, was in release/ schon liegt
  python installer/make_release.py --from DIR ...  kopiert passende Dateien zuerst aus DIR (z. B. Artefakte von
                                                    GitHub Actions) nach release/

Erwartet werden (vorher bauen):
  F1-ReConnect-<Version>-Windows-Setup.exe   installer/build_windows.ps1 (braucht Inno Setup 6)
  F1-ReConnect-<Version>-Mac.dmg             installer/build_mac_dmg.sh (nur auf macOS)
  F1-ReConnect-<Version>-Mac.pkg             installer/build_mac_pkg.sh (nur auf macOS)
  F1-ReConnect-<Version>-Mac.zip             installer/make_mac_app.py (auch unter Windows)
Fehlende Dateien werden gemeldet, aber nicht verlangt (lokal unter Windows entsteht keine DMG).
SHA256SUMS.txt hat das uebliche Format ("<sha256>  <datei>", pruefbar mit  shasum -a 256 -c  bzw.
sha256sum -c; die Kommentarzeilen darunter mit den Groessen erzeugen dabei hoechstens eine Warnung).
"""
import argparse
import glob
import hashlib
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_programs as bp  # noqa: E402

PREFIX = "F1-ReConnect-%s" % bp.VERSION_TAG
EXPECTED = [PREFIX + "-Windows-Setup.exe", PREFIX + "-Mac.dmg", PREFIX + "-Mac.zip", PREFIX + "-Mac.pkg"]
SUMS = "SHA256SUMS.txt"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def collect(sources):
    for src in sources:
        for name in EXPECTED:
            for p in glob.glob(os.path.join(src, "**", name), recursive=True):
                dst = os.path.join(bp.RELEASE, name)
                if os.path.abspath(p) != os.path.abspath(dst):
                    shutil.copyfile(p, dst)
                    print("kopiert:", p)


def check_zip(path):
    """Mac-ZIP: keine NI-Firmware (bekannte SHA-256 / Bytefolgen)."""
    with zipfile.ZipFile(path) as z:
        return bp.ni_guard([(i.filename, z.read(i)) for i in z.infolist()], strict=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Release-Dateien sammeln und Pruefsummen schreiben")
    ap.add_argument("--from", dest="sources", action="append", default=[], help="Ordner mit gebauten Dateien")
    ap.add_argument("--require", action="append", default=[], choices=["windows", "dmg", "zip", "pkg"],
                    help="diese Datei muss vorhanden sein (sonst Fehler)")
    args = ap.parse_args(argv)
    os.makedirs(bp.RELEASE, exist_ok=True)
    collect(args.sources)
    found, missing = [], []
    for name in EXPECTED:
        (found if os.path.isfile(os.path.join(bp.RELEASE, name)) else missing).append(name)
    if not found:
        raise SystemExit("Keine Release-Dateien in %s - zuerst bauen (siehe Kopf dieser Datei)." % bp.RELEASE)
    lines, sizes = [], []
    for name in found:
        p = os.path.join(bp.RELEASE, name)
        if name.endswith(".zip"):
            check_zip(p)
        digest = sha256(p)
        size = os.path.getsize(p)
        lines.append("%s  %s" % (digest, name))
        sizes.append("# %-45s %12d Byte  (%.1f MB)" % (name, size, size / 1e6))
        print("%-45s %8.1f MB  %s" % (name, size / 1e6, digest))
    with open(os.path.join(bp.RELEASE, SUMS), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n\n# %s %s - Groessen / sizes\n" % (bp.PRODUCT, bp.VERSION_TEXT))
        fh.write("\n".join(sizes) + "\n")
    print("geschrieben:", os.path.join(bp.RELEASE, SUMS))
    for name in missing:
        print("fehlt (nicht gebaut):", name)
    need = {"windows": EXPECTED[0], "dmg": EXPECTED[1], "zip": EXPECTED[2], "pkg": EXPECTED[3]}
    lack = [need[r] for r in args.require if need[r] in missing]
    if lack:
        raise SystemExit("Pflichtdateien fehlen: " + ", ".join(lack))


if __name__ == "__main__":
    main()
