"""Windows-Zugriff auf den F1: Geraetepfade von kf1usb finden, DeviceIoControl, Geraete-Revision lesen.
Braucht keine Adminrechte und keinen Treibertausch.

F1-Fassung von tools/ni_xmos_tools/z2/winio.py. Unterschiede zum Z2 [B kf1usb.inf, ANALYSE.md]:
  - Interface-GUID {7add3c28-6348-4940-8c10-9ed751f1a543} (kf1usb)
  - kf1usb bindet nur USB\\VID_17CC&PID_1120&MI_01 (Laufzeit, DFU-Interface 1) und USB\\VID_17CC&PID_1122
    (ganzes Geraet = DFU-Modus). MI_00 ist im Original Windows-HID, nach Stufe 1 AudioControl - beides nie kf1usb.
  - kein interner Hub (Z2: PID 1133)
  Nach den Patches (Layout A: If0 AC, If1 DFU unter eigener IAD, If2 MS) bleibt das DFU-Interface MI_01, kf1usb
  bindet weiter [V: aus IAD-Regel von usbccgp geschlossen, am Geraet erst nach dem Flashen pruefbar].
"""
import ctypes
import winreg
from ctypes import wintypes

GUID = "{7add3c28-6348-4940-8c10-9ed751f1a543}"   # Interface-Klasse von kf1usb (Traktor Kontrol F1)
VID = 0x17CC
PID_RUNTIME, PID_DFU = 0x1120, 0x1122
PIDS = (PID_RUNTIME, PID_DFU)

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateFileW.restype = wintypes.HANDLE
_k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                 ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_INVALID = wintypes.HANDLE(-1).value


def interface_paths():
    """Alle registrierten Interface-Pfade von kf1usb (auch gerade nicht angeschlossene)."""
    out = []
    base = r"SYSTEM\CurrentControlSet\Control\DeviceClasses" + "\\" + GUID
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                out.append("\\\\?\\" + name[4:])
    except OSError:
        pass
    return out


def is_control_interface(path):
    """Laufzeit: nur MI_01 von PID 1120. DFU-Modus: PID 1122 ohne MI_ (ganzes Geraet). Alles andere nicht."""
    p = path.lower()
    if "vid_17cc&pid_1120" in p:
        return "&mi_01" in p
    if "vid_17cc&pid_1122" in p:
        return "&mi_" not in p
    return False


class Transport:
    def __init__(self, path):
        h = _k32.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)
        if h == _INVALID or h is None:
            raise OSError(ctypes.get_last_error(), "Geraet nicht erreichbar: " + path)
        self.path, self.h = path, h

    def ioctl(self, code, inb=b"", outlen=0):
        ib = ctypes.create_string_buffer(inb, len(inb)) if inb else None
        ob = ctypes.create_string_buffer(outlen) if outlen else None
        ret = wintypes.DWORD(0)
        ok = _k32.DeviceIoControl(self.h, code, ib, len(inb), ob, outlen, ctypes.byref(ret), None)
        err = ctypes.get_last_error() if not ok else 0
        return bool(ok), err, (ob.raw[:ret.value] if ob else b"")

    def close(self):
        if self.h:
            _k32.CloseHandle(self.h)
            self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def open_control():
    """Oeffnet die erste erreichbare Steuer-Schnittstelle. Liefert (Transport, Liste (Pfad, Status))."""
    seen = []
    for p in interface_paths():
        if not is_control_interface(p):
            seen.append((p, None))
            continue
        try:
            t = Transport(p)
        except OSError:
            seen.append((p, False))
            continue
        seen.append((p, True))
        return t, seen
    return None, seen


def decode_rev(rev):
    """Windows schreibt bcdDevice mit Zeichen ab '0' weiter: 'REV_000;' = 0x000B."""
    return int("".join("%x" % (ord(c) - 48) for c in rev), 16)


def device_revisions():
    """(PID, bcdDevice, Instanz) aller in der Registry bekannten F1-Geraete (aus HardwareID REV_xxxx)."""
    out = []
    for pid in PIDS:
        key = r"SYSTEM\CurrentControlSet\Enum\USB\VID_%04X&PID_%04X" % (VID, pid)
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                i = 0
                while True:
                    try:
                        inst = winreg.EnumKey(k, i)
                    except OSError:
                        break
                    i += 1
                    try:
                        with winreg.OpenKey(k, inst) as ki:
                            ids, _ = winreg.QueryValueEx(ki, "HardwareID")
                    except OSError:
                        continue
                    for hid in ids:
                        if "&REV_" in hid:
                            out.append((pid, decode_rev(hid.split("&REV_")[1][:4]), inst))
                            break
        except OSError:
            pass
    return out
