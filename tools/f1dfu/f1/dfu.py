"""DFU-Ablauf des F1 ueber NIs Treiber kf1usb, unabhaengig vom Transport.

F1-Fassung von tools/ni_xmos_tools/z2/dfu.py. Transport = Objekt mit
ioctl(code, inbuf: bytes, outlen: int) -> (ok: bool, err: int, data: bytes). Unter Windows liefert ihn f1.winio,
die Tests ein simuliertes Geraet (tests/fakef1.py).

IOCTLs von kf1usb.sys - gleiche Konstanten wie nikz2usb.sys [B, Analyse von kf1usb.sys]:
  INFO      0x80862400  kein USB-Transfer, kf1usb schreibt 6 Byte (Z2-Kommentar sagte 7): Modus (1 Laufzeit, 2 DFU),
                        bmAttributes, wDetachTimeout, wTransferSize. Modus aus dem Interface-Protokoll (1/2) [B].
  ENTER     0x80862404  0x21 / 0xF2 RESETINTODFU, wIndex = DFU-Interface, keine Daten -> Neustart als 17CC:1122
  DNLOAD    0x80862408  Eingabe >= 0x204 Byte [B kf1usb]; wir senden wie beim Z2 genau 0x2004: [u16 Block][u16 Laenge][Daten]
  UPLOAD    0x8086240C  Eingabe u16 Blocknummer, Ausgabe >= 64
  GETSTATUS 0x80862410  6 Byte: bStatus, bwPollTimeout[3], bState, iString
  CLRSTATUS 0x80862414, GETSTATE 0x80862418 (1 Byte), ABORT 0x8086241C
  EXIT      0x80862420  0xF3 RESETFROMDFU
  RESET     0x80862424  0xF0
  REVERT    0x80862428  0xF1 REVERTFACTORY - SCHREIBT (Update-Kopie loeschen)

Abweichungen gegenueber dem Z2 (geprueft):
  - kein interner Hub (Z2: PID 1133), Steuerung ueber MI_01 (Z2: MI_03) bzw. das ganze Geraet PID 1122 (Z2: 1132)
  - INFO 6 statt 7 Byte (dfu.py verlangt >= 6, wie bisher)
  - Image 0xBE00 Byte = genau 760 Bloecke zu 64 Byte, das Ende kommt also nur durch einen Leerblock (Download) bzw.
    eine leere Antwort (Upload). Beim Z2 war es genauso (96 000 = 1500 * 64, am Geraet bestanden).
  - Upload-Grenze 256 KiB statt 16 MiB (ein F1-Image hat 48 640 Byte)

Ob der F1 die Moduswechsel genauso macht wie der Z2 (nach Download: erstes EXIT wieder DFU-Modus; nach REVERT:
erstes ENTER Laufzeitmodus; Upload direkt nach Download 0 Byte) ist [V] - gleicher XMOS-Referenzcode (module_dfu)
angenommen, am F1 nicht getestet. Deshalb nach jedem Neustart mit info()/diag pruefen, statt einen Modus anzunehmen.
"""
import time
from dataclasses import dataclass

from . import image, known as known_mod

INFO, ENTER, DNLOAD, UPLOAD = 0x80862400, 0x80862404, 0x80862408, 0x8086240C
GETSTATUS, CLRSTATUS, GETSTATE, ABORT = 0x80862410, 0x80862414, 0x80862418, 0x8086241C
EXIT, RESET, REVERT = 0x80862420, 0x80862424, 0x80862428

DNLOAD_BUFFER = 0x2004
UPLOAD_LIMIT = 0x40000
STATES = ["appIDLE", "appDETACH", "dfuIDLE", "dfuDNLOAD-SYNC", "dfuDNBUSY", "dfuDNLOAD-IDLE",
          "dfuMANIFEST-SYNC", "dfuMANIFEST", "dfuMANIFEST-WAIT-RESET", "dfuUPLOAD-IDLE", "dfuERROR"]
APP_IDLE, DFU_IDLE, DNLOAD_IDLE, UPLOAD_IDLE, DFU_ERROR = 0, 2, 5, 9, 10
END_STATES = (DFU_IDLE, DNLOAD_IDLE, 6, 7, 8)   # nach dem leeren Abschlussblock akzeptiert
ERROR_HINTS = {
    87: "ERROR_INVALID_PARAMETER: Puffergroesse falsch (DNLOAD braucht >= 0x204 Byte, wir senden 0x2004) "
        "oder falscher Modus (Upload/Download nur im DFU-Modus)",
    31: "ERROR_GEN_FAILURE: Geraet hat die Anfrage abgelehnt (STALL). Zustand pruefen ('diag'), ggf. 'clear'",
    1167: "ERROR_DEVICE_NOT_CONNECTED: F1 wurde getrennt oder startet gerade neu (nach enter/exit normal: "
          "einige Sekunden warten, dann 'diag')",
}

INCOMPLETE_HINT = ("Abbruch bei Block %d von %d. Die Update-Kopie ist jetzt unvollstaendig. Laut XMOS-Doku startet "
                   "der F1 dann das Werks-Image, falls es eins gibt (am F1 nicht getestet). F1 neu starten "
                   "(USB ab/an), mit 'diag' pruefen, dann das Original erneut schreiben "
                   "(docs/ANLEITUNG_FLASHEN.md, Abschnitt 8).")


class DfuError(Exception):
    pass


class WriteNotAllowed(DfuError):
    pass


def state_name(st):
    return STATES[st] if st is not None and 0 <= st < len(STATES) else "?(%r)" % (st,)


def describe_error(err):
    return "Fehler %d%s" % (err, (" - " + ERROR_HINTS[err]) if err in ERROR_HINTS else "")


@dataclass
class Info:
    mode: int
    attributes: int
    detach_timeout: int
    transfer_size: int
    raw: bytes

    @property
    def in_dfu(self):
        return self.mode == 2


@dataclass
class Status:
    status: int
    poll_ms: int
    state: int
    istring: int

    @classmethod
    def parse(cls, d):
        return cls(d[0], int.from_bytes(d[1:4], "little"), d[4], d[5])


def dnload_buffer(block, data):
    if len(data) > DNLOAD_BUFFER - 4:
        raise ValueError("Block zu gross")
    return (block.to_bytes(2, "little") + len(data).to_bytes(2, "little") + data).ljust(DNLOAD_BUFFER, b"\x00")


def split_blocks(raw, chunk=image.DFU_BLOCK):
    """Datenbloecke + leerer Abschlussblock. 0xBE00 Byte -> 760 + 1."""
    return [raw[i:i + chunk] for i in range(0, len(raw), chunk)] + [b""]


def check_image(raw, allow_unknown=False, known=None):
    """Alle Pruefungen vor einem Download. Liefert (Liste Probleme, Whitelist-Eintrag oder None)."""
    p = image.transfer_problems(raw)
    if known is None:
        known = known_mod.load()
    entry = known_mod.lookup(raw, known) if not p else None
    if entry and entry.get("ohne_auffuellung"):
        entry = None                  # gesendet wird nur die volle Form (transfer_problems hat sie schon geprueft)
    if not p and entry is None and not allow_unknown:
        p = ["SHA-256 %s steht nicht in der Whitelist (Original oder known_images.json); "
             "nur mit --unbekannt-erlaubt" % known_mod.sha256(raw)]
    return p, entry


class Device:
    def __init__(self, transport, sleep=None, log=print):
        self.t = transport
        self.sleep = sleep if sleep is not None else time.sleep
        self.log = log

    def _call(self, code, inb=b"", outlen=0, what="IOCTL"):
        ok, err, d = self.t.ioctl(code, inb, outlen)
        if not ok:
            raise DfuError("%s: %s" % (what, describe_error(err)))
        return d

    # --- nur lesen -------------------------------------------------------------------------------
    def info(self):
        d = self._call(INFO, outlen=7, what="INFO")   # kf1usb schreibt 6 Byte, Puffer 7 ist am Geraet erprobt
        if len(d) < 6:
            raise DfuError("INFO: nur %d Byte" % len(d))
        return Info(d[0], d[1], int.from_bytes(d[2:4], "little"), int.from_bytes(d[4:6], "little"), d)

    def state(self):
        d = self._call(GETSTATE, outlen=1, what="GETSTATE")
        return d[0] if d else None

    def status(self):
        d = self._call(GETSTATUS, outlen=6, what="GETSTATUS")
        if len(d) < 6:
            raise DfuError("GETSTATUS: nur %d Byte" % len(d))
        return Status.parse(d)

    def upload(self, block_size=image.DFU_BLOCK, limit=UPLOAD_LIMIT):
        """Liest die Update-Kopie per DFU_UPLOAD. Nur im DFU-Modus (dfuIDLE / dfuUPLOAD-IDLE).

        Ende: kuerzere oder leere Antwort (bei 0xBE00 Byte = nach 760 vollen Bloecken eine leere).
        [V] Meldet der F1 das Ende stattdessen mit einem Fehler (STALL), wird das bis dahin Gelesene nur dann
        zurueckgegeben, wenn es ein vollstaendiges, gueltiges Image ist; sonst DfuError.
        Direkt nach einem Download liefert der Z2 0 Byte; erst nach EXIT (zurueck im DFU-Modus) ist das neue Image
        lesbar. Nach REVERT oder ohne Update-Kopie ebenfalls 0 Byte."""
        st = self.state()
        if st not in (DFU_IDLE, UPLOAD_IDLE):
            raise DfuError("Upload nur im DFU-Modus moeglich, Zustand ist %s" % state_name(st))
        data, blk = bytearray(), 0
        while True:
            try:
                d = self._call(UPLOAD, blk.to_bytes(2, "little"), block_size, what="UPLOAD Block %d" % blk)
            except DfuError:
                if blk and self._complete_image(bytes(data)):
                    self.log("Hinweis: UPLOAD Block %d mit Fehler beendet, die %d Byte davor sind ein vollstaendiges "
                             "Image - wird als Ende gewertet." % (blk, len(data)))
                    return bytes(data)
                raise
            data += d
            if len(d) < block_size:
                return bytes(data)
            blk += 1
            if blk > 0xFFFF or len(data) >= limit:
                raise DfuError("Upload abgebrochen: Grenze erreicht (%d Byte) - kein F1-Image" % len(data))

    @staticmethod
    def _complete_image(data):
        try:
            h = image.parse_header(image.bitrev(data[:image.PAGE_END]))
        except ValueError:
            return False
        return len(data) >= image.image_end(h) and image.is_valid(image.bitrev(data))

    # --- Moduswechsel (kein Flash-Zugriff) -------------------------------------------------------
    def enter_dfu(self):
        self._call(ENTER, what="ENTER (0xF2)")

    def exit_dfu(self):
        self._call(EXIT, what="EXIT (0xF3)")

    def clear_status(self):
        self._call(CLRSTATUS, what="CLRSTATUS")

    def abort(self):
        self._call(ABORT, what="ABORT")

    # --- schreibt in den Flash -------------------------------------------------------------------
    def revert_factory(self, allow_write=False):
        """0xF1: loescht die Update-Kopie. Wirkt beim naechsten Neustart (z. B. exit_dfu).

        Nur im DFU-Modus: Am F1 (22.11.2026) wurde 0xF1 im Laufzeitmodus angenommen, die Update-Kopie blieb aber
        erhalten (Rücklesen nach Neustart = volles Image). Im DFU-Modus gesendet war sie nach dem Neustart weg."""
        if not allow_write:
            raise WriteNotAllowed("REVERTFACTORY schreibt in den Flash und braucht allow_write=True")
        if not self.info().in_dfu:
            raise DfuError("REVERTFACTORY nur im DFU-Modus (im Laufzeitmodus wirkt er am F1 nicht): erst 'enter', "
                           "dann mit 'diag' pruefen")
        self._call(REVERT, what="REVERTFACTORY (0xF1)")

    def wait_state(self, wanted, max_polls=600):
        """GETSTATUS pollen wie NIs Updater: Wartezeit aus bwPollTimeout (5..1000 ms)."""
        for _ in range(max_polls):
            s = self.status()
            if s.status != 0:
                raise DfuError("DFU-Status %d im Zustand %s" % (s.status, state_name(s.state)))
            if s.state in wanted:
                return s
            self.sleep(min(max(s.poll_ms, 5), 1000) / 1000.0)
        raise DfuError("Zeitueberschreitung beim Warten auf %s" % [state_name(x) for x in wanted])

    def download(self, raw, allow_write=False, allow_unknown=False, known=None, progress=None):
        """Schreibt ein rohes F1-Image (volle xflash-Ausgabe 0xBE00) in die Update-Kopie.

        Ablauf je Block: DNLOAD-IOCTL, dann GETSTATUS bis dfuDNLOAD-IDLE. Zum Schluss ein leerer Block.
        Vorher (ohne jeden Geraetezugriff): Freigabe, Strukturpruefung, Whitelist."""
        if not allow_write:
            raise WriteNotAllowed("Download schreibt in den Flash und braucht allow_write=True")
        p, _entry = check_image(raw, allow_unknown=allow_unknown, known=known)
        if p:
            raise DfuError("Kein zulaessiges F1-Image, nichts gesendet: " + "; ".join(p))
        info = self.info()
        if not info.in_dfu:
            raise DfuError("F1 ist nicht im DFU-Modus (erst 'enter', dann mit 'diag' pruefen)")
        if info.transfer_size != image.DFU_BLOCK:
            raise DfuError("Geraet meldet wTransferSize %d statt %d - unerwartet fuer den F1, nichts gesendet"
                           % (info.transfer_size, image.DFU_BLOCK))
        st = self.state()
        if st != DFU_IDLE:
            raise DfuError("Download nur aus dfuIDLE, Zustand ist %s" % state_name(st))
        blocks = split_blocks(raw)
        if len(blocks) != image.F1_FILE_LENGTH // image.DFU_BLOCK + 1:
            raise DfuError("Blockzahl %d unerwartet, nichts gesendet" % len(blocks))
        n = 0
        try:
            for n, blk in enumerate(blocks):
                self._call(DNLOAD, dnload_buffer(n, blk), what="DNLOAD Block %d" % n)
                self.wait_state((DNLOAD_IDLE,) if blk else END_STATES)
                if progress:
                    progress(n + 1, len(blocks))
        except BaseException:   # auch Strg+C: der Hinweis ist dann am wichtigsten
            self.log(INCOMPLETE_HINT % (n, len(blocks)))
            raise
        return len(raw)
