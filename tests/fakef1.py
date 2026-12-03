"""Simulierter F1 hinter kf1usb.

Grundlage: kf1usb-Analyse [B, docs/PRUEFUNG_RECHERCHE.md] und - fuer die Moduswechsel - das am Z2 beobachtete
Verhalten (Vortest 19.11.2026, gleicher XMOS-Referenzcode angenommen [V]):
- Laufzeitmodus (PID 1120) und DFU-Modus (PID 1122); ENTER/EXIT starten neu.
- INFO liefert 6 Byte (kf1usb FUN_000158cc), wTransferSize 64.
- Beim Start laeuft eine gueltige Update-Kopie, sonst das Werks-Image.
- REVERTFACTORY loescht die Update-Kopie beim naechsten Neustart; erstes ENTER danach -> Laufzeitmodus.
- Erstes EXIT nach einem Download -> wieder DFU-Modus.
- DNLOAD: Eingabe >= 0x204 Byte (kf1usb), sonst 87; fortlaufende Blocknummern ab 0; Zustand dfuIDLE/DNLOAD-IDLE.
- Upload liefert die Update-Kopie nur, wenn sie beim Betreten des DFU-Modus gueltig war (direkt nach Download 0 Byte).
  upload_mode: "voll" (gespeicherte Datei, 0xBE00), "image" (nur Laenge + 4), "stall" (voll, Ende mit Fehler 31
  statt Leerblock), "endlos" (liefert immer volle Bloecke).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "f1dfu"))
from f1 import dfu, image  # noqa: E402

ERR_INVALID_PARAMETER = 87
ERR_GEN_FAILURE = 31


class FakeF1:
    def __init__(self, factory_version=0, upgrade=None, poll_ms=250, busy_polls=1, transfer_size=64,
                 upload_mode="voll"):
        self.factory_version = factory_version
        self.upgrade = upgrade            # rohe Update-Kopie im Flash oder None
        self.poll_ms = poll_ms
        self.busy_polls = busy_polls
        self.transfer_size = transfer_size
        self.upload_mode = upload_mode
        self.calls = []                   # (code, inbuf, outlen)
        self.fail_at_block = None
        self.status_error_at_block = None
        self.revert_pending = False
        self.flashed = False
        self.opened = 0
        self.boot("runtime")

    def __enter__(self):
        self.opened += 1
        return self

    def __exit__(self, *a):
        pass

    def _upgrade_valid(self):
        return self.upgrade is not None and image.is_valid(image.bitrev(self.upgrade))

    def boot(self, mode):
        if self.revert_pending:
            self.upgrade, self.revert_pending = None, False
        self.mode = mode
        self.state = dfu.DFU_IDLE if mode == "dfu" else dfu.APP_IDLE
        self.status_code = 0
        self.readable_upgrade = self.upgrade if self._upgrade_valid() else None
        self.running = self.upgrade if self._upgrade_valid() else "werk"
        self.rx, self.next_block, self.busy_left = bytearray(), 0, 0

    def ioctl(self, code, inb=b"", outlen=0):
        self.calls.append((code, bytes(inb), outlen))
        if code == dfu.INFO:
            if outlen < 6:
                return False, ERR_INVALID_PARAMETER, b""
            return True, 0, bytes([2 if self.mode == "dfu" else 1, 7, 0xFA, 0]) + self.transfer_size.to_bytes(2, "little")
        if code == dfu.GETSTATE:
            return True, 0, bytes([self.state])
        if code == dfu.GETSTATUS:
            if self.busy_left:
                self.busy_left -= 1
                st = 4
                if not self.busy_left:
                    self.state = dfu.DNLOAD_IDLE
            else:
                st = self.state
            return True, 0, bytes([self.status_code]) + self.poll_ms.to_bytes(3, "little") + bytes([st, 0])
        if code == dfu.ENTER:
            self.boot("runtime" if self.revert_pending else "dfu")
            return True, 0, b""
        if code == dfu.EXIT:
            flashed, self.flashed = self.flashed, False
            self.boot("dfu" if flashed else "runtime")
            return True, 0, b""
        if code == dfu.REVERT:
            if self.mode == "dfu":          # am F1 beobachtet: im Laufzeitmodus ohne Wirkung
                self.revert_pending = True
            return True, 0, b""
        if code == dfu.CLRSTATUS:
            self.status_code, self.state = 0, (dfu.DFU_IDLE if self.mode == "dfu" else dfu.APP_IDLE)
            return True, 0, b""
        if code == dfu.UPLOAD:
            if self.mode != "dfu" or outlen < 64:
                return False, ERR_GEN_FAILURE, b""
            blk = int.from_bytes(inb[:2], "little")
            src = self.readable_upgrade or b""
            if self.upload_mode == "endlos":
                return True, 0, b"\xff" * outlen
            if self.upload_mode == "image" and src:
                src = src[:image.image_end(image.parse_header(image.bitrev(src[:256])))]
            self.state = dfu.UPLOAD_IDLE
            d = src[blk * outlen:(blk + 1) * outlen]
            if self.upload_mode == "stall" and src and not d:
                self.state, self.status_code = dfu.DFU_ERROR, 0x0F
                return False, ERR_GEN_FAILURE, b""
            if len(d) < outlen:
                self.state = dfu.DFU_IDLE
            return True, 0, d
        if code == dfu.DNLOAD:
            if len(inb) < 0x204 or self.mode != "dfu":
                return False, ERR_INVALID_PARAMETER, b""
            blk = int.from_bytes(inb[0:2], "little")
            ln = int.from_bytes(inb[2:4], "little")
            if self.fail_at_block is not None and blk == self.fail_at_block[0]:
                return False, self.fail_at_block[1], b""
            if self.state not in (dfu.DFU_IDLE, dfu.DNLOAD_IDLE) or blk != self.next_block:
                self.state, self.status_code = dfu.DFU_ERROR, 0x0F
                return False, ERR_GEN_FAILURE, b""
            if blk == 0:
                self.upgrade = None                      # erster Block loescht die Update-Kopie
                self.readable_upgrade = None
            self.next_block += 1
            if ln == 0:
                self.upgrade = bytes(self.rx)
                self.flashed = True
                self.state = dfu.DFU_IDLE
                return True, 0, b""
            self.rx += inb[4:4 + ln]
            if self.status_error_at_block == blk:
                self.status_code = 0x0A
            self.busy_left = self.busy_polls
            self.state = 4
            return True, 0, b""
        return False, ERR_INVALID_PARAMETER, b""

    def codes(self):
        return [c for c, _, _ in self.calls]

    def dnloads(self):
        return [(int.from_bytes(i[0:2], "little"), int.from_bytes(i[2:4], "little"), i) for c, i, _ in self.calls
                if c == dfu.DNLOAD]
