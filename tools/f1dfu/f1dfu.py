"""DFU-Kommandozeile fuer den Traktor Kontrol F1 (MK1). Windows: ueber NIs Treiber kf1usb (ohne Admin/Treibertausch).
macOS/Linux: ueber libusb (pyusb, f1/usbio.py) - experimentell, am Geraet noch nicht getestet.

  python -I tools/f1dfu/f1dfu.py diag              Zustand anzeigen und deuten (nur lesen)
  python -I tools/f1dfu/f1dfu.py status            INFO / GETSTATUS (nur lesen)
  python -I tools/f1dfu/f1dfu.py enter             Neustart in den DFU-Modus (17CC:1122), kein Flash-Zugriff
  python -I tools/f1dfu/f1dfu.py exit              Neustart in den Laufzeitmodus, kein Flash-Zugriff
  python -I tools/f1dfu/f1dfu.py clear             CLRSTATUS nach einem dfuERROR
  python -I tools/f1dfu/f1dfu.py upload DATEI      Update-Kopie auslesen (nur im DFU-Modus, neue Datei im Datenordner)
  python -I tools/f1dfu/f1dfu.py revert --schreiben-freigegeben          SCHREIBT: Update-Kopie loeschen (0xF1)
  python -I tools/f1dfu/f1dfu.py download DATEI --schreiben-freigegeben  SCHREIBT: Image in die Update-Kopie
         [--unbekannt-erlaubt]   zusaetzlich noetig fuer Images, deren SHA-256 nicht in der Whitelist steht
  python -I tools/f1dfu/f1dfu.py pruefen DATEI     nur Datei: Struktur + Whitelist (kein Geraet); Rueckgabe
                                                    0 = zulaessig, 1 = Strukturfehler, 2 = unbekannt
  python -I tools/f1dfu/f1dfu.py auffuellen QUELLE ZIEL   nur Datei: Ausschnitt (0xBD84) -> volle Form (0xBE00)

Ohne --schreiben-freigegeben wird nichts in den Flash geschrieben und das Geraet nicht einmal geoeffnet.
download sendet nur volle F1-Images (0xBE00 Byte, 17CC:1120/1122, Groesse 0xBD80, CRCs gueltig), deren SHA-256 das
Original ist oder in tools/f1dfu/known_images.json steht. Ablauf: docs/ANLEITUNG_FLASHEN.md.

Datenordner (f1/paths.py): aus den Quellen gestartet der Projektordner, als fertiges Programm Dokumente/ReConnect-F1,
Umgebungsvariable F1_RECONNECT_DATA setzt ihn fest. upload/auffuellen schreiben nur dorthin (Firmware-Bytes bleiben
beisammen).
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from f1 import dfu, image, known, paths, transport  # noqa: E402

WRITE_FLAG = "--schreiben-freigegeben"
UNKNOWN_FLAG = "--unbekannt-erlaubt"
PROJECT_ROOT = os.path.dirname(os.path.dirname(HERE))   # Projektordner (Quellen)


def data_root():
    return paths.data_root()


def inside_project(path):
    """Liegt path im Datenordner (paths.data_root(): Projektordner bzw. Dokumente/ReConnect-F1)?"""
    root = os.path.normcase(os.path.realpath(data_root()))
    p = os.path.normcase(os.path.realpath(path))
    return p.startswith(root + os.sep)


def open_device():
    prob = transport.problem()
    if prob:
        sys.exit(prob)
    try:
        t, seen = transport.open_control()
    except OSError as e:
        sys.exit("Geraetezugriff nicht moeglich: %s" % e)
    for p, ok in seen:
        print({True: "  offen    ", False: "  fehlt    ", None: "  ignoriert "}[ok] + p)
    if not t and not transport.is_windows():
        sys.exit("Kein F1 ueber libusb erreichbar. F1 angeschlossen (kein Hub)? Traktor/Controller Editor beendet? "
                 "Linux: Zugriffsrechte fuer USB 17cc:1120/1122 (udev-Regel) oder mit sudo. Direkt nach enter/exit: "
                 "einige Sekunden warten. (macOS/Linux-Weg experimentell, am Geraet noch nicht getestet.)")
    if not t:
        sys.exit("Keine kf1usb-Schnittstelle des F1 erreichbar. F1 angeschlossen? NI-Treiber (Traktor Kontrol F1 "
                 "Driver, kf1usb) installiert? Traktor/Controller Editor beendet? Direkt nach enter/exit: einige "
                 "Sekunden warten (beim ersten DFU-Eintritt installiert Windows erst den Treiber fuer PID 1122).")
    return t


def show(dev):
    i = dev.info()
    s = dev.status()
    print("  Modus %s, Uebertragungsgroesse %d, Attribute %02x, INFO %d Byte" % (
        "DFU" if i.in_dfu else "Laufzeit", i.transfer_size, i.attributes, len(i.raw)))
    print("  Zustand %s, DFU-Status %d, Wartezeit %d ms" % (dfu.state_name(s.state), s.status, s.poll_ms))
    return i, s


def diag(dev):
    i, s = show(dev)
    seen = "zuletzt gesehen" if transport.is_windows() else "angeschlossen"
    for pid, rev, inst in transport.device_revisions():
        name = {transport.PID_RUNTIME: "Laufzeit", transport.PID_DFU: "DFU"}.get(pid, "?")
        print("  %s: %04x:%04x (%s) bcdDevice %#06x = Firmware %d  [%s]" % (
            seen, transport.VID, pid, name, rev, rev, inst))
    if s.status != 0 or s.state == dfu.DFU_ERROR:
        print("Deutung: dfuERROR. 'clear' ausfuehren; danach 'exit'. Haengt er weiter: USB kurz abziehen.")
    elif i.in_dfu:
        print("Deutung: DFU-Modus (17CC:1122). Upload/Download moeglich. 'exit' startet die Firmware wieder normal.")
    else:
        print("Deutung: normaler Betrieb. bcdDevice 0x000B = Firmware 11 - das gilt fuer das NI-Original UND alle "
              "Stufen (bcdDevice bleibt gleich). Welche Firmware laeuft, zeigen nur die Deskriptoren "
              "(dump_descriptors.py) oder ein Upload mit Hash-Vergleich.")
    if i.transfer_size != image.DFU_BLOCK:
        print("Achtung: wTransferSize %d statt %d - download wuerde abbrechen." % (i.transfer_size, image.DFU_BLOCK))


def load_known(strict):
    try:
        return known.load()
    except known.KnownListError as e:
        if strict:
            sys.exit("Whitelist kaputt, nichts gesendet: %s" % e)
        print("Warnung: %s - es gilt nur das Original." % e)
        return known.original_only()


def report_file(raw, kn):
    p = image.transfer_problems(raw)
    print("  %d Byte (%#x), SHA-256 %s" % (len(raw), len(raw), known.sha256(raw)))
    print("  Whitelist: %s" % known.describe(raw, kn))
    print("  Struktur: %s" % ("ok (volles F1-Image)" if not p else "; ".join(p)))
    return p


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("befehl", choices=["diag", "status", "enter", "exit", "clear", "upload", "revert", "download",
                                       "pruefen", "auffuellen"])
    ap.add_argument("datei", nargs="?")
    ap.add_argument("ziel", nargs="?")
    ap.add_argument("--blockgroesse", type=lambda x: int(x, 0), default=image.DFU_BLOCK)
    ap.add_argument(WRITE_FLAG, dest="write", action="store_true")
    ap.add_argument(UNKNOWN_FLAG, dest="unknown", action="store_true")
    a = ap.parse_args(argv)
    if a.befehl in ("upload", "download", "pruefen", "auffuellen") and not a.datei:
        ap.error("%s braucht eine Datei" % a.befehl)
    if a.befehl == "auffuellen" and not a.ziel:
        ap.error("auffuellen braucht QUELLE und ZIEL")
    if a.unknown and a.befehl != "download":
        ap.error("%s gilt nur fuer download" % UNKNOWN_FLAG)
    if a.befehl in ("revert", "download") and not a.write:
        sys.exit("'%s' schreibt in den Flash des F1 und laeuft nur mit %s." % (a.befehl, WRITE_FLAG))

    # --- nur Dateien, kein Geraet ----------------------------------------------------------------
    if a.befehl == "pruefen":
        with open(a.datei, "rb") as fh:
            raw = fh.read()
        kn = load_known(strict=False)
        p = report_file(raw, kn)
        if p:
            return 1
        if not known.lookup(raw, kn):
            print("  -> Struktur ok, aber unbekannt: download nur mit %s (oder Hash in known_images.json)" % UNKNOWN_FLAG)
            return 2
        return 0
    if a.befehl == "auffuellen":
        if not inside_project(a.ziel):
            sys.exit("Ziel muss im Datenordner %s liegen (Projektordner bzw. Dokumente/ReConnect-F1; "
                     "Firmware-Bytes bleiben beisammen)." % data_root())
        if os.path.exists(a.ziel):
            sys.exit("%s existiert bereits und wird nicht ueberschrieben." % a.ziel)
        with open(a.datei, "rb") as fh:
            raw = fh.read()
        try:
            out = image.pad_to_file(raw)
        except ValueError as e:
            sys.exit("Nicht aufgefuellt: %s" % e)
        if not image.is_valid(image.bitrev(out)):
            sys.exit("Nicht aufgefuellt: Quelle ist kein gueltiges Image (" + "; ".join(image.problems(image.bitrev(out))) + ")")
        with open(a.ziel, "xb") as fh:
            fh.write(out)
        print("%s geschrieben." % a.ziel)
        report_file(out, load_known(strict=False))
        return 0

    # --- Pruefungen vor dem Oeffnen des Geraets --------------------------------------------------
    if a.befehl == "download":
        with open(a.datei, "rb") as fh:
            raw = fh.read()
        kn = load_known(strict=True)
        p, entry = dfu.check_image(raw, allow_unknown=a.unknown, known=kn)
        if p:
            sys.exit("Datei ist kein zulaessiges F1-Image, nichts gesendet: " + "; ".join(p))
        print("Image ok, %d Byte = %d Bloecke + Leerblock, SHA-256 %s" % (
            len(raw), len(raw) // image.DFU_BLOCK, known.sha256(raw)))
        print("  %s" % (known.describe(raw, kn) if entry else "UNBEKANNT - gesendet nur wegen " + UNKNOWN_FLAG))
    if a.befehl == "upload":
        if os.path.exists(a.datei):
            sys.exit("%s existiert bereits und wird nicht ueberschrieben (koennte das Original sein)." % a.datei)
        if not inside_project(a.datei):
            sys.exit("Upload-Datei muss im Datenordner %s liegen (Projektordner bzw. Dokumente/ReConnect-F1; "
                     "Firmware-Bytes bleiben beisammen)." % data_root())
        kn = load_known(strict=False)

    with open_device() as t:
        dev = dfu.Device(t)
        try:
            if a.befehl == "diag":
                return diag(dev)
            show(dev)
            if a.befehl == "status":
                return 0
            if a.befehl == "enter":
                dev.enter_dfu()
                print("ENTER gesendet, der F1 startet neu. Nach einigen Sekunden mit 'diag' pruefen, ob er im "
                      "DFU-Modus ist (beim Z2 kam er nach einem revert zuerst im Laufzeitmodus zurueck: dann erneut "
                      "'enter').")
            elif a.befehl == "exit":
                dev.exit_dfu()
                print("EXIT gesendet, der F1 startet neu. Mit 'diag' pruefen (beim Z2 kam er nach einem Download "
                      "zuerst im DFU-Modus zurueck: dann erneut 'exit').")
            elif a.befehl == "clear":
                dev.clear_status()
                show(dev)
            elif a.befehl == "upload":
                data = dev.upload(a.blockgroesse)
                if not data:
                    print("0 Byte gelesen, keine Datei geschrieben. Moegliche Gruende: direkt nach einem Download "
                          "(erst 'exit', pruefen, dass er im DFU-Modus zurueckkam, dann erneut lesen); nach einem "
                          "revert; oder es gibt keine Update-Kopie (dann laeuft das Werks-Image).")
                    return 0
                with open(a.datei, "xb") as fh:
                    fh.write(data)
                print("%s geschrieben:" % a.datei)
                report_file(data, kn)
            elif a.befehl == "revert":
                dev.revert_factory(allow_write=True)
                print("REVERTFACTORY gesendet. Beim naechsten Neustart (z. B. 'enter') laeuft das Werks-Image.")
            elif a.befehl == "download":
                def prog(n, total):
                    if n % 128 == 0 or n == total:
                        print("  Block %d / %d" % (n, total))
                        sys.stdout.flush()
                dev.download(raw, allow_write=True, allow_unknown=a.unknown, known=kn, progress=prog)
                print("Download fertig. Zur Kontrolle: exit (kommt vermutlich im DFU-Modus zurueck), diag, upload in "
                      "NEUE Datei, Hash vergleichen, exit (Laufzeitmodus). Siehe docs/ANLEITUNG_FLASHEN.md.")
                show(dev)
        except dfu.DfuError as e:
            sys.exit("Fehler: %s" % e)
        except KeyboardInterrupt:
            sys.exit("Abgebrochen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
