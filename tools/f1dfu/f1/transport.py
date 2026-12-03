"""Waehlt den Geraetezugriff je nach System: Windows ueber NIs Treiber kf1usb (f1.winio), macOS/Linux ueber libusb
(f1.usbio, experimentell). Beide liefern einen Transport mit ioctl(code, inbuf, outlen) -> (ok, err, data) fuer
f1.dfu.Device.
"""
import sys

VID = 0x17CC
PID_RUNTIME, PID_DFU = 0x1120, 0x1122
PIDS = (PID_RUNTIME, PID_DFU)


def is_windows():
    return sys.platform == "win32"


def name():
    return "winio" if is_windows() else "usbio"


def _mod():
    if is_windows():
        from . import winio
        return winio
    from . import usbio
    return usbio


def problem():
    """None, wenn der Zugriff grundsaetzlich moeglich ist; sonst Hinweistext (z. B. pyusb fehlt)."""
    if is_windows():
        return None
    from . import usbio
    return usbio.problem()


def open_control():
    """(Transport oder None, Liste (Pfad/Beschreibung, Status True/False/None))."""
    return _mod().open_control()


def device_revisions():
    """(PID, bcdDevice, Instanz/Beschreibung). Windows: alle je gesehenen F1 (Registry), sonst die angeschlossenen."""
    return _mod().device_revisions()
