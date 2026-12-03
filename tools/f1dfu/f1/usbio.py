"""macOS/Linux-Zugriff auf den F1 ueber libusb (pyusb): dieselbe Schnittstelle wie f1.winio.

Transport.ioctl(code, inbuf, outlen) -> (ok, err, data) nimmt die kf1usb-IOCTL-Codes aus f1/dfu.py entgegen und
uebersetzt sie in USB-DFU-Steuertransfers an das DFU-Interface (Klasse 0xFE, Unterklasse 1). So laeuft f1.dfu.Device
unveraendert ueber diesen Transport. Vorbild: UsbBackend im Z2-Installer (installer/z2_installer.py).

  IOCTL      USB-Anfrage (bmRequestType / bRequest, wIndex = DFU-Interface)
  INFO       kein Transfer: Modus = bInterfaceProtocol (1 Laufzeit, 2 DFU), bmAttributes/wDetachTimeout/
             wTransferSize aus dem DFU-Functional-Descriptor (Typ 0x21) der Extra-Deskriptoren -> 6 Byte wie kf1usb
  ENTER      0x21 / 0xF2   EXIT 0x21 / 0xF3   RESET 0x21 / 0xF0   REVERT 0x21 / 0xF1   (ohne Daten)
  DNLOAD     0x21 / 1  wValue = Block, Daten = nur die echten Laenge-Bytes aus [u16 Block][u16 Laenge][Daten]
  UPLOAD     0xA1 / 2  wValue = Block (u16 aus der Eingabe)
  GETSTATUS  0xA1 / 3 (6 Byte)   CLRSTATUS 0x21 / 4   GETSTATE 0xA1 / 5 (1 Byte)   ABORT 0x21 / 6

Fehler werden auf die Windows-Codes abgebildet, die dfu.ERROR_HINTS kennt: STALL/Pipe -> 31, Geraet weg -> 1167,
falscher Puffer -> 87, sonst 1. ENTER/EXIT/RESET: der F1 startet waehrend der Antwort neu und kann dabei vom Bus gehen,
ein Fehler dort zaehlt deshalb als Erfolg (wie beim Z2); ob er im richtigen Modus zurueckkam, pruefen die Aufrufer
ohnehin mit info()/diag.

Laufzeitmodus PID 0x1120: DFU-Interface 1 (neben Audio/MIDI). DFU-Modus PID 0x1122: das ganze Geraet. Das Interface
wird ueber die Deskriptoren gesucht, nicht fest angenommen. Linux: nur vom DFU-Interface wird ein Kernel-Treiber
geloest (Audio/MIDI bleiben unberuehrt). [V] Am F1 unter macOS/Linux noch nicht getestet (experimentell).
"""
import errno as _errno

from . import dfu

VID = 0x17CC
PID_RUNTIME, PID_DFU = 0x1120, 0x1122
PIDS = (PID_RUNTIME, PID_DFU)

OUT_TIMEOUT_MS = 30000   # erster DNLOAD-Block loescht den Update-Bereich vor der Statusphase (Z2: bis ~10 s)
IN_TIMEOUT_MS = 5000

ERR_FUNCTION = 1            # ERROR_INVALID_FUNCTION: alles Uebrige
ERR_GEN_FAILURE = 31        # STALL
ERR_INVALID_PARAMETER = 87
ERR_NOT_CONNECTED = 1167

NEED_USB = ("Fuer macOS/Linux fehlt das Python-Paket 'pyusb' (und libusb, z. B. ueber 'libusb-package'): "
            "pip install pyusb libusb-package. / "
            "macOS/Linux needs the Python package 'pyusb' (and libusb, e.g. via 'libusb-package'): "
            "pip install pyusb libusb-package.")
NO_BACKEND = ("libusb wurde nicht gefunden (pip install libusb-package oder libusb ueber das System installieren). / "
              "libusb was not found (pip install libusb-package or install libusb through the system).")

_OUT, _IN = 0x21, 0xA1
_SIMPLE_OUT = {dfu.ENTER: 0xF2, dfu.EXIT: 0xF3, dfu.RESET: 0xF0, dfu.REVERT: 0xF1,
               dfu.CLRSTATUS: 4, dfu.ABORT: 6}
_RESTARTS = (dfu.ENTER, dfu.EXIT, dfu.RESET)


class UsbUnavailable(OSError):
    """pyusb oder libusb fehlt - Text fuer den Nutzer in str(e)."""


def _load_usb():
    """(usb.core, usb.util, find). find bevorzugt libusb_package.find (bringt libusb mit), sonst usb.core.find."""
    try:
        import usb.core
        import usb.util
    except ImportError:
        raise UsbUnavailable(NEED_USB)
    try:
        import libusb_package
        find = libusb_package.find
    except ImportError:
        find = usb.core.find
    return usb.core, usb.util, find


def problem():
    """None, wenn pyusb und libusb nutzbar sind; sonst der Hinweistext (DE/EN). Zaehlt dazu einmal die USB-Geraete."""
    try:
        core, _util, find = _load_usb()
        _f1_devices(core, find)
    except UsbUnavailable as e:
        return str(e)
    except Exception:          # noqa: BLE001 - andere USB-Fehler meldet erst das Oeffnen
        pass
    return None


def map_error(e):
    """USBError -> Windows-Fehlercode wie bei kf1usb."""
    code = getattr(e, "backend_error_code", None)
    en = getattr(e, "errno", None)
    msg = str(e).lower()
    if code == -9 or en == _errno.EPIPE or "pipe" in msg or "stall" in msg:
        return ERR_GEN_FAILURE
    if code == -4 or en in (_errno.ENODEV, _errno.ENXIO) or "no such device" in msg or "no device" in msg:
        return ERR_NOT_CONNECTED
    return ERR_FUNCTION


def _not_sent(e):
    """libusb: Zugriff verweigert (-3), belegt (-6), Zeitueberschreitung (-7) - die Anfrage hat das Geraet nie erreicht."""
    code = getattr(e, "backend_error_code", None)
    en = getattr(e, "errno", None)
    msg = str(e).lower()
    return (code in (-3, -6, -7) or en in (_errno.EACCES, _errno.EBUSY, _errno.ETIMEDOUT)
            or "access denied" in msg or "busy" in msg or "timed out" in msg or "timeout" in msg)


def find_dfu_interface(dev):
    """Erstes Interface mit Klasse 0xFE / Unterklasse 1 -> (Interface, Konfiguration) oder (None, None)."""
    for cfg in dev:
        for intf in cfg:
            if intf.bInterfaceClass == 0xFE and intf.bInterfaceSubClass == 1:
                return intf, cfg
    return None, None


def functional_descriptor(*extras):
    """(bmAttributes, wDetachTimeout, wTransferSize) aus dem ersten DFU-Functional-Descriptor (Typ 0x21) oder None."""
    for extra in extras:
        d = bytes(bytearray(extra or b""))
        i = 0
        while i + 2 <= len(d):
            ln, typ = d[i], d[i + 1]
            if ln < 2:
                break
            if typ == 0x21 and ln >= 7 and i + 7 <= len(d):
                return d[i + 2], d[i + 3] | d[i + 4] << 8, d[i + 5] | d[i + 6] << 8
            i += ln
    return None


def describe(dev):
    return "USB %04x:%04x (Bus %s, Adresse %s)" % (dev.idVendor, dev.idProduct, getattr(dev, "bus", "?"),
                                                   getattr(dev, "address", "?"))


class Transport:
    def __init__(self, dev, core=None, util=None):
        if core is None or util is None:
            core, util, _f = _load_usb()
        self.dev, self.core, self.util = dev, core, util
        self.path = describe(dev)
        intf, cfg = find_dfu_interface(dev)
        if intf is None:
            raise OSError(ERR_FUNCTION, "kein DFU-Interface: " + self.path)
        self.intf = intf.bInterfaceNumber
        proto = intf.bInterfaceProtocol
        if proto not in (1, 2):
            proto = 2 if dev.idProduct == PID_DFU else 1
        fd = functional_descriptor(getattr(intf, "extra_descriptors", None), getattr(cfg, "extra_descriptors", None))
        attrs, detach, xfer = fd if fd else (0, 0, 0)    # ohne Deskriptor: wTransferSize 0 -> download bricht ab
        self.info_bytes = bytes([proto, attrs]) + detach.to_bytes(2, "little") + xfer.to_bytes(2, "little")
        self.detached = False
        try:                                             # Linux: nur das DFU-Interface vom Kernel loesen
            if dev.is_kernel_driver_active(self.intf):
                dev.detach_kernel_driver(self.intf)
                self.detached = True
        except (NotImplementedError, AttributeError, core.USBError):
            pass
        try:
            util.claim_interface(dev, self.intf)
        except core.USBError:
            pass                                         # wie Z2: Steuertransfers gehen oft trotzdem

    # --- Transfers
    def _out(self, req, value=0, data=b""):
        self.dev.ctrl_transfer(_OUT, req, value, self.intf, data, OUT_TIMEOUT_MS)

    def _in(self, req, value, n):
        return bytes(bytearray(self.dev.ctrl_transfer(_IN, req, value, self.intf, n, IN_TIMEOUT_MS)))

    def ioctl(self, code, inb=b"", outlen=0):
        inb = bytes(inb or b"")
        if self.dev is None:
            return False, ERR_NOT_CONNECTED, b""
        if code == dfu.INFO:
            if outlen < 6:
                return False, ERR_INVALID_PARAMETER, b""
            return True, 0, self.info_bytes
        try:
            if code in _SIMPLE_OUT:
                try:
                    self._out(_SIMPLE_OUT[code])
                except self.core.USBError as e:
                    # Geraet ging waehrend der Antwort vom Bus (kein Geraet, Pipe, I/O): Erfolg. Zugriff verweigert,
                    # belegt oder Zeitueberschreitung heisst dagegen, der Befehl kam nie an -> als Fehler melden.
                    if code in _RESTARTS and not _not_sent(e):
                        return True, 0, b""
                    raise
                return True, 0, b""
            if code == dfu.DNLOAD:
                if len(inb) < 0x204:                    # wie kf1usb: Eingabe >= 0x204 Byte
                    return False, ERR_INVALID_PARAMETER, b""
                blk = int.from_bytes(inb[0:2], "little")
                ln = int.from_bytes(inb[2:4], "little")
                if 4 + ln > len(inb):
                    return False, ERR_INVALID_PARAMETER, b""
                self._out(1, blk, inb[4:4 + ln])
                return True, 0, b""
            if code == dfu.UPLOAD:
                if len(inb) < 2 or outlen <= 0:
                    return False, ERR_INVALID_PARAMETER, b""
                return True, 0, self._in(2, int.from_bytes(inb[0:2], "little"), outlen)
            if code == dfu.GETSTATUS:
                return True, 0, self._in(3, 0, max(outlen, 6))[:max(outlen, 6)]
            if code == dfu.GETSTATE:
                return True, 0, self._in(5, 0, max(outlen, 1))[:max(outlen, 1)]
        except self.core.USBError as e:
            return False, map_error(e), b""
        return False, ERR_FUNCTION, b""

    def close(self):
        if self.dev is None:
            return
        try:
            self.util.release_interface(self.dev, self.intf)
        except Exception:      # noqa: BLE001
            pass
        if self.detached:
            try:
                self.dev.attach_kernel_driver(self.intf)
            except Exception:  # noqa: BLE001
                pass
        try:
            self.util.dispose_resources(self.dev)
        except Exception:      # noqa: BLE001
            pass
        self.dev = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _f1_devices(core, find):
    try:
        devs = list(find(find_all=True, idVendor=VID) or [])
    except core.NoBackendError:
        raise UsbUnavailable(NO_BACKEND)
    return [d for d in devs if d.idProduct in PIDS]


def open_control():
    """Oeffnet den ersten erreichbaren F1. Liefert (Transport oder None, Liste (Beschreibung, Status)).
    UsbUnavailable, wenn pyusb/libusb fehlt."""
    core, util, find = _load_usb()
    seen = []
    for d in _f1_devices(core, find):
        try:
            t = Transport(d, core, util)
        except (OSError, ValueError, core.USBError):
            seen.append((describe(d), False))
            continue
        seen.append((describe(d), True))
        return t, seen
    return None, seen


def device_revisions():
    """(PID, bcdDevice, Beschreibung) der gerade angeschlossenen F1 (leer, wenn pyusb/libusb fehlt)."""
    try:
        core, _util, find = _load_usb()
        return [(d.idProduct, d.bcdDevice, describe(d)) for d in _f1_devices(core, find)]
    except (OSError, ValueError):
        return []
