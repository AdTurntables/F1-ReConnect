"""Z2-Update-Image pruefen, umwandeln und aus NIs DeviceUpdater gewinnen. Schreibt nur Dateien, nie auf den Mixer.

  python tools/z2image.py check ROH.bin                Kopf anzeigen, beide CRCs pruefen (Rueckgabe 0 = gueltig)
  python tools/z2image.py unpack ROH.bin LESBAR.bin    Flash-Fassung -> lesbare Fassung
  python tools/z2image.py pack LESBAR.bin ROH.bin      lesbare Fassung -> Flash-Fassung, CRCs neu berechnet
  python tools/z2image.py scan DATEI                   alle XMOS-Images in einer Datei auflisten (z. B. DeviceUpdater.exe)
  python tools/z2image.py extract DeviceUpdater.exe ROH.bin [--pid 0x1130]
                                                       Z2-Original aus NIs Updater holen (Rettungsweg ohne eigenen Dump)
"""
import argparse
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z2 import image  # noqa: E402

ORIGINAL_SHA256 = "208c0767c06baa0b99bd0600ced536dbef336b0218af885cd58f71e228198b16"   # Firmware 42, 96000 Byte
BLOCK = 64


def show(readable):
    h = image.parse_header(readable)
    print("  Tag %08x  Version %d  Groesse %#x  Laenge %#x" % (h.tag, h.version, h.size, h.length))
    print("  Seiten-CRC %08x  Image-CRC %08x" % (h.page_crc, h.image_crc))
    for n, (off, flags, words) in enumerate(h.cores):
        print("  Kern-Image %d: Offset %#x, Flags %#x, %d Woerter (bis %#x)" % (n, off, flags, words, off + words * 4))
    ids = image.usb_ids(readable)
    if ids:
        print("  USB-IDs im Image: " + ", ".join("%04x:%04x bcd %#x" % x for x in ids))


def padded(raw):
    return raw + b"\x00" * (-len(raw) % BLOCK)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("befehl", choices=["check", "unpack", "pack", "scan", "extract"])
    ap.add_argument("eingabe")
    ap.add_argument("ausgabe", nargs="?")
    ap.add_argument("--pid", type=lambda x: int(x, 0), default=0x1130)
    a = ap.parse_args(argv)
    with open(a.eingabe, "rb") as fh:
        data = fh.read()
    if a.befehl in ("unpack", "pack", "extract") and not a.ausgabe:
        ap.error("Ausgabedatei fehlt")

    if a.befehl == "check":
        sha = hashlib.sha256(data).hexdigest()
        print("  SHA-256 %s%s" % (sha, "  (= Original Firmware 42)" if sha == ORIGINAL_SHA256 else ""))
        r = image.bitrev(data)
        p = image.problems(r)
        if len(r) >= image.HEADER_WORDS * 4:
            show(r)
        if not p:
            t = image.transfer_problems(data)
            print("  gueltig" + ("" if not t else ", aber nicht per DFU sendbar: " + "; ".join(t)))
        else:
            print("  UNGUELTIG: " + "; ".join(p))
        return 0 if not p else 1
    if a.befehl == "unpack":
        with open(a.ausgabe, "wb") as fh:
            fh.write(image.bitrev(data))
        return 0
    if a.befehl == "pack":
        try:
            raw = image.pack(data)
        except ValueError as e:
            sys.exit("Kopf ungueltig, nichts geschrieben: %s" % e)
        with open(a.ausgabe, "wb") as fh:
            fh.write(raw)
        print("  %d Byte, SHA-256 %s" % (len(raw), hashlib.sha256(raw).hexdigest()))
        return 0

    found = image.find_images(data)
    if a.befehl == "scan":
        for f in found:
            h = f["header"]
            print("  %#09x  Version %d  Laenge %#7x  %s  %s" % (
                f["offset"], h.version, h.length, "ok " if not f["problems"] else "CRC?",
                ", ".join(sorted({"%04x:%04x fw %d" % x for x in f["usb_ids"]}))))
        print("  %d Images" % len(found))
        return 0
    # extract
    hits = [f for f in found if not f["problems"] and (image.Z2_VID, a.pid) in [(v, p) for v, p, _ in f["usb_ids"]]]
    if len(hits) != 1:
        sys.exit("Erwartet genau ein gueltiges Image mit %04x:%04x, gefunden %d" % (image.Z2_VID, a.pid, len(hits)))
    if os.path.exists(a.ausgabe):
        sys.exit("%s existiert bereits und wird nicht ueberschrieben." % a.ausgabe)
    raw = padded(hits[0]["raw"])
    with open(a.ausgabe, "xb") as fh:
        fh.write(raw)
    sha = hashlib.sha256(raw).hexdigest()
    print("  Offset %#x -> %s, %d Byte, SHA-256 %s%s" % (
        hits[0]["offset"], a.ausgabe, len(raw), sha, "  (= Original Firmware 42)" if sha == ORIGINAL_SHA256 else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
