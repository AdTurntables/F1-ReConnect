"""Erzeugt die Firmware Re:Connect F1 (Stufe 4, mit Re:Edit belegbar) aus NIs eigener Firmware - ohne dass NI-Code in diesem Projekt liegt.

  python tools/f1_patch/aus_ni_firmware.py DeviceUpdater_170_PC.zip
  python tools/f1_patch/aus_ni_firmware.py DeviceUpdater.exe
  python tools/f1_patch/aus_ni_firmware.py f1_original.bin          (schon ausgeschnittenes F1-Image)

Quelle: NIs "Device Updater" 1.7.0 fuer Windows (DeviceUpdater_170_PC.zip), enthaelt die F1-Firmware 0x000B
(17CC:1120). Das Skript
  1. sucht darin das F1-Image, fuellt es auf die volle xflash-Form (0xBE00 Byte) auf und prueft die SHA-256,
  2. wendet firmware/reedit_stufe4.patch.json an (nur die eigenen, geaenderten Bytes) und prueft das Ergebnis,
  3. schreibt
       work/original/f1_ni_original.bin   NIs Original (Rueckweg, docs/ANLEITUNG_FLASHEN.md)
       work/stage4/f1_stage4_raw.bin      Re:Edit-Basis (Standardbelegung), von Re:Edit und f1dfu benutzt
       work/core0.bin                     Kern-Image ab 0x10000 (nur fuer den Neubau aus den Quellen)
Schreibt nichts ins Geraet.
"""
import hashlib
import io
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools", "f1dfu"))
from f1 import image  # noqa: E402

PATCH = os.path.join(ROOT, "firmware", "reedit_stufe4.patch.json")
F1_PID = 0x1120


def find_f1_image(blob):
    """F1-Image (17CC:1120) in einer Datei finden: Tag in roher Form suchen, Kopf und CRCs pruefen."""
    pos = blob.find(image.RAW_TAG_BYTES)
    while pos >= 0:
        head = image.bitrev(blob[pos:pos + image.PAGE_END])
        try:
            h = image.parse_header(head)
            end = pos + image.image_end(h)
            if end <= len(blob):
                readable = image.bitrev(blob[pos:end])
                if not image.problems(readable) and any(p == F1_PID for _v, p, _b in image.usb_ids(readable)):
                    return blob[pos:end]
        except ValueError:
            pass
        pos = blob.find(image.RAW_TAG_BYTES, pos + 1)
    return None


def load_source(path):
    """NI-Original (volle Form 0xBE00) aus ZIP, DeviceUpdater.exe oder ausgeschnittenem Image. ValueError bei Fehlern."""
    with open(path, "rb") as fh:
        data = fh.read()
    raw = None
    if data[:2] == b"PK":                                   # ZIP: in allen Dateien suchen (DeviceUpdater.exe / Mac-App)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in sorted(z.namelist(), key=lambda n: not n.lower().endswith(".exe")):
                if z.getinfo(n).file_size > 50000:
                    raw = find_f1_image(z.read(n))
                    if raw is not None:
                        break
    else:
        raw = find_f1_image(data)
    if raw is None:
        raise ValueError("Kein F1-Image (17CC:1120) in %s gefunden. Benoetigt wird NIs Device Updater (z. B. 1.7.0 oder 1.2.0, Windows oder Mac)."
                         % os.path.basename(path))
    return image.pad_to_file(raw)


def load_patch(path=PATCH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def apply_patch(orig, doc):
    """Wendet die Patch-Datei auf NIs Original an. Rueckgabe: neues Image; ValueError, wenn etwas nicht stimmt."""
    if hashlib.sha256(orig).hexdigest() != doc["basis_sha256"]:
        raise ValueError("Das gefundene F1-Image ist nicht NIs Firmware 0x000B (SHA-256 %s)."
                         % hashlib.sha256(orig).hexdigest())
    out = bytearray(orig)
    for off, hx in doc["abschnitte"]:
        b = bytes.fromhex(hx)
        out[off:off + len(b)] = b
    out = bytes(out)
    if len(out) != doc["laenge"] or hashlib.sha256(out).hexdigest() != doc["ergebnis_sha256"]:
        raise ValueError("Ergebnis stimmt nicht (SHA-256 %s)." % hashlib.sha256(out).hexdigest())
    p = image.transfer_problems(out)
    if p:
        raise ValueError("Ergebnis ist kein sendbares F1-Image: " + "; ".join(p))
    return out


def build_from(path, patch=PATCH):
    """(NI-Original, Re:Connect-F1-Image) aus einer Datei von NIs Device Updater."""
    orig = load_source(path)
    return orig, apply_patch(orig, load_patch(patch))


def write(rel, data):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(data)
    print("  %-34s %6d Byte  SHA-256 %s" % (rel, len(data), hashlib.sha256(data).hexdigest()[:16]))


def main(argv):
    if len(argv) != 1:
        sys.exit(__doc__)
    try:
        orig, out = build_from(argv[0])
    except (OSError, ValueError) as e:
        sys.exit("Nichts geschrieben: %s" % e)
    readable = image.bitrev(orig)
    h = image.parse_header(readable)
    off, _flags, words = h.cores[0]
    print("NIs Firmware 0x000B gefunden und geprueft. Geschrieben:")
    write("work/original/f1_ni_original.bin", orig)
    write("work/stage4/f1_stage4_raw.bin", out)
    write("work/core0.bin", readable[off:off + 4 * words])
    print("Fertig. Re:Edit starten: python tools/reedit/reedit.py")


if __name__ == "__main__":
    main(sys.argv[1:])
