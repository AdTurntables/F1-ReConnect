"""Tests fuer den macOS/Linux-Zugriff (tools/f1dfu/f1/usbio.py) ohne echtes pyusb.

Ein Fake-pyusb (Module usb, usb.core, usb.util) liefert Geraete, deren Steuertransfers auf den simulierten F1
(tests/fakef1.py, versteht kf1usb-IOCTLs) zurueckuebersetzt werden. So laeuft derselbe Ablauf wie unter Windows:
dfu.Device -> usbio.Transport -> USB-DFU-Anfragen -> FakeF1.

  python -I -m unittest discover -s tests
"""
import errno
import io
import os
import sys
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

import _setup
from fakef1 import FakeF1
from f1 import dfu, image, known, transport, usbio

sys.path.insert(0, os.path.join(_setup.ROOT, "installer"))
import reconnect_f1_installer as zi  # noqa: E402

FUNC_DESC = bytes([9, 0x21, 7, 0xFA, 0x00, 64, 0, 0x10, 0x01])     # bmAttributes 7, Detach 250 ms, 64 Byte


# --------------------------------------------------------------------------------------------- Fake-pyusb
class USBError(IOError):
    def __init__(self, strerror, error_code=None, errno=None):
        IOError.__init__(self, errno, strerror)
        self.backend_error_code = error_code


class NoBackendError(ValueError):
    pass


def pipe():
    return USBError("Pipe error", -9, errno.EPIPE)


def nodev():
    return USBError("No such device (it may have been disconnected)", -4, errno.ENODEV)


class FakeIntf:
    def __init__(self, num, cls, sub, proto, extra=b""):
        self.bInterfaceNumber, self.bInterfaceClass, self.bInterfaceSubClass = num, cls, sub
        self.bInterfaceProtocol = proto
        self.extra_descriptors = list(extra)


class FakeCfg(list):
    extra_descriptors = []


class FakeUsbDev:
    """Ein Geraet, wie usb.core.find es liefert. Nach einem Neustart des F1 ist das Objekt veraltet (wie echt)."""

    def __init__(self, bus, f1):
        self.bus, self.f1 = bus, f1
        self.idVendor = usbio.VID
        self.idProduct = usbio.PID_DFU if f1.mode == "dfu" else usbio.PID_RUNTIME
        self.bcdDevice = 0x000B
        self.address = 5
        self.boot_id = bus.boots
        self.kernel_active = {n: n in bus.kernel_intfs for n in range(3)}
        self.detached, self.attached = [], []
        fd = FUNC_DESC if bus.functional else b""
        if f1.mode == "dfu":
            self.dfu_intf = 0
            self.cfg = FakeCfg([FakeIntf(0, 0xFE, 1, 2, fd)])
        else:
            self.dfu_intf = 1
            self.cfg = FakeCfg([FakeIntf(0, 1, 1, 0), FakeIntf(1, 0xFE, 1, 1, fd), FakeIntf(2, 1, 3, 0)])

    def __iter__(self):
        return iter([self.cfg])

    def is_kernel_driver_active(self, n):
        return self.kernel_active.get(n, False)

    def detach_kernel_driver(self, n):
        self.detached.append(n)
        self.kernel_active[n] = False

    def attach_kernel_driver(self, n):
        self.attached.append(n)

    def ctrl_transfer(self, rt, req, value, index, data=None, timeout=None):
        self.bus.transfers.append((rt, req, value, index, data, timeout))
        if self.boot_id != self.bus.boots:
            raise nodev()
        if index != self.dfu_intf:
            raise pipe()
        f1 = self.f1
        restart = {0xF2: dfu.ENTER, 0xF3: dfu.EXIT, 0xF0: dfu.RESET}
        simple = {0xF1: dfu.REVERT, 4: dfu.CLRSTATUS, 6: dfu.ABORT}
        if rt == 0x21 and req in restart:
            ok, err, _ = f1.ioctl(restart[req])
            if not ok:
                raise pipe()
            self.bus.boots += 1                     # F1 startet neu
            if self.bus.drop_on_restart:
                raise nodev()                       # ... und geht waehrend der Antwort vom Bus
            return 0
        if rt == 0x21 and req in simple:
            ok, err, _ = f1.ioctl(simple[req])
        elif rt == 0x21 and req == 1:
            ok, err, _ = f1.ioctl(dfu.DNLOAD, dfu.dnload_buffer(value, bytes(data or b"")))
        elif rt == 0xA1 and req == 2:
            ok, err, d = f1.ioctl(dfu.UPLOAD, value.to_bytes(2, "little"), data)
        elif rt == 0xA1 and req == 3:
            ok, err, d = f1.ioctl(dfu.GETSTATUS, b"", data)
        elif rt == 0xA1 and req == 5:
            ok, err, d = f1.ioctl(dfu.GETSTATE, b"", data)
        else:
            raise pipe()
        if not ok:
            raise pipe()
        return bytearray(d) if rt == 0xA1 else len(data or b"")


class FakeBus:
    def __init__(self, f1, functional=True, drop_on_restart=True, kernel_intfs=(), no_backend=False):
        self.f1, self.functional, self.drop_on_restart = f1, functional, drop_on_restart
        self.kernel_intfs, self.no_backend = set(kernel_intfs), no_backend
        self.boots = 0
        self.transfers, self.claimed, self.released, self.disposed = [], [], [], []
        self.devices = []
        self.finds = 0

    def find(self, find_all=False, idVendor=None, **kw):
        self.finds += 1
        if self.no_backend:
            raise NoBackendError("No backend available")
        other = types.SimpleNamespace(idVendor=0x1234, idProduct=0x1120, bcdDevice=1)
        d = FakeUsbDev(self, self.f1)
        self.devices.append(d)
        return [x for x in (other, d) if idVendor is None or x.idVendor == idVendor]

    def modules(self, libusb_package=False):
        core = types.ModuleType("usb.core")
        core.USBError, core.NoBackendError, core.find = USBError, NoBackendError, self.find
        util = types.ModuleType("usb.util")
        util.claim_interface = lambda dev, n: self.claimed.append(n)
        util.release_interface = lambda dev, n: self.released.append(n)
        util.dispose_resources = lambda dev: self.disposed.append(dev)
        usb = types.ModuleType("usb")
        usb.core, usb.util = core, util
        mods = {"usb": usb, "usb.core": core, "usb.util": util, "libusb_package": None}
        if libusb_package:
            lp = types.ModuleType("libusb_package")
            lp.find = self.find
            mods["libusb_package"] = lp
            core.find = lambda **kw: (_ for _ in ()).throw(AssertionError("usb.core.find statt libusb_package"))
        return mods


def fake_usb(bus, **kw):
    return mock.patch.dict(sys.modules, bus.modules(**kw))


def no_sleep():
    return mock.patch.object(dfu.time, "sleep", lambda s: None)


# --------------------------------------------------------------------------------------------- Tests
class MissingPyusbTest(unittest.TestCase):
    def test_missing_pyusb_clear_message(self):
        with mock.patch.dict(sys.modules, {"usb": None, "usb.core": None, "usb.util": None}):
            p = usbio.problem()
            self.assertIn("pyusb", p)
            self.assertIn("pip install pyusb", p)
            with self.assertRaises(usbio.UsbUnavailable):
                usbio.open_control()
            self.assertEqual(usbio.device_revisions(), [])

    def test_no_libusb_backend(self):
        bus = FakeBus(FakeF1(), no_backend=True)
        with fake_usb(bus):
            self.assertIn("libusb", usbio.problem())
            with self.assertRaises(usbio.UsbUnavailable):
                usbio.open_control()

    def test_transport_problem_uses_usbio_off_windows(self):
        with mock.patch.object(transport, "is_windows", lambda: False), \
                mock.patch.dict(sys.modules, {"usb": None, "usb.core": None, "usb.util": None}):
            self.assertIn("pyusb", transport.problem())
        with mock.patch.object(transport, "is_windows", lambda: True):
            self.assertIsNone(transport.problem())


class DescriptorTest(unittest.TestCase):
    def test_functional_descriptor_parse(self):
        other = bytes([5, 0x24, 1, 2, 3])
        self.assertEqual(usbio.functional_descriptor(other + FUNC_DESC), (7, 250, 64))
        self.assertEqual(usbio.functional_descriptor(b"", list(FUNC_DESC)), (7, 250, 64))
        self.assertIsNone(usbio.functional_descriptor(other))
        self.assertIsNone(usbio.functional_descriptor(bytes([0, 0x21])))   # kaputt: Laenge 0
        self.assertIsNone(usbio.functional_descriptor(None))

    def test_info_runtime_and_dfu(self):
        f1 = FakeF1()
        bus = FakeBus(f1)
        with fake_usb(bus):
            t, seen = usbio.open_control()
            with t:
                self.assertEqual(t.intf, 1)
                i = dfu.Device(t).info()
            self.assertEqual((i.mode, i.attributes, i.detach_timeout, i.transfer_size, len(i.raw)), (1, 7, 250, 64, 6))
            self.assertFalse(i.in_dfu)
            self.assertEqual(len(seen), 1)
            self.assertTrue(seen[0][1])
            self.assertIn("17cc:1120", seen[0][0])
            self.assertEqual(bus.transfers, [])            # INFO braucht keinen Transfer
            self.assertEqual(bus.claimed, [1])
            self.assertEqual(bus.released, [1])
            f1.boot("dfu")
            with usbio.open_control()[0] as t:
                self.assertEqual(t.intf, 0)
                self.assertTrue(dfu.Device(t).info().in_dfu)
            self.assertEqual(usbio.device_revisions()[0][:2], (usbio.PID_DFU, 0x000B))

    def test_info_short_buffer(self):
        with fake_usb(FakeBus(FakeF1())):
            t = usbio.open_control()[0]
            self.assertEqual(t.ioctl(dfu.INFO, b"", 4), (False, usbio.ERR_INVALID_PARAMETER, b""))

    def test_without_functional_descriptor_download_refuses(self):
        f1 = FakeF1()
        f1.boot("dfu")
        bus = FakeBus(f1, functional=False)
        raw = _setup.make_raw(seed=3)
        with fake_usb(bus):
            t = usbio.open_control()[0]
            self.assertEqual(dfu.Device(t).info().transfer_size, 0)
            with self.assertRaises(dfu.DfuError) as cm:
                dfu.Device(t, sleep=lambda s: None).download(raw, allow_write=True, known=_setup.known_with(raw))
        self.assertIn("wTransferSize", str(cm.exception))
        self.assertFalse(f1.dnloads())

    def test_kernel_driver_only_on_dfu_interface(self):
        bus = FakeBus(FakeF1(), kernel_intfs=(0, 1, 2))
        with fake_usb(bus):
            t = usbio.open_control()[0]
            dev = t.dev
            t.close()
        self.assertEqual(dev.detached, [1])
        self.assertEqual(dev.attached, [1])
        self.assertTrue(dev.kernel_active[0] and dev.kernel_active[2])

    def test_libusb_package_preferred(self):
        bus = FakeBus(FakeF1())
        with fake_usb(bus, libusb_package=True):
            t, _ = usbio.open_control()
            self.assertIsNotNone(t)
        self.assertEqual(bus.finds, 1)


class TransferTest(unittest.TestCase):
    def setUp(self):
        self.f1 = FakeF1()
        self.f1.boot("dfu")
        self.bus = FakeBus(self.f1)
        self.p = fake_usb(self.bus)
        self.p.start()
        self.t = usbio.open_control()[0]

    def tearDown(self):
        self.t.close()
        self.p.stop()

    def test_requests_and_timeouts(self):
        self.t.ioctl(dfu.GETSTATUS, b"", 6)
        self.t.ioctl(dfu.GETSTATE, b"", 1)
        self.t.ioctl(dfu.CLRSTATUS)
        self.t.ioctl(dfu.ABORT)
        got = [(rt, req, val, idx, to) for rt, req, val, idx, _d, to in self.bus.transfers]
        self.assertEqual(got, [(0xA1, 3, 0, 0, 5000), (0xA1, 5, 0, 0, 5000), (0x21, 4, 0, 0, 30000),
                               (0x21, 6, 0, 0, 30000)])

    def test_dnload_sends_only_real_bytes(self):
        blk = bytes(range(64))
        self.assertEqual(self.t.ioctl(dfu.DNLOAD, dfu.dnload_buffer(0, blk)), (True, 0, b""))
        rt, req, val, idx, data, _to = self.bus.transfers[-1]
        self.assertEqual((rt, req, val, idx, bytes(data)), (0x21, 1, 0, 0, blk))
        n = len(self.bus.transfers)
        self.assertEqual(self.t.ioctl(dfu.DNLOAD, blk)[:2], (False, usbio.ERR_INVALID_PARAMETER))   # < 0x204
        bad = (b"\x01\x00" + (0x3000).to_bytes(2, "little") + blk).ljust(0x204, b"\x00")              # Laenge > Puffer
        self.assertEqual(self.t.ioctl(dfu.DNLOAD, bad)[:2], (False, usbio.ERR_INVALID_PARAMETER))
        self.assertEqual(len(self.bus.transfers), n)        # nichts gesendet

    def test_error_mapping(self):
        self.assertEqual(usbio.map_error(pipe()), 31)
        self.assertEqual(usbio.map_error(nodev()), 1167)
        self.assertEqual(usbio.map_error(USBError("Operation timed out", -7, errno.ETIMEDOUT)), 1)
        self.assertEqual(usbio.map_error(USBError("Pipe error")), 31)          # nur Text (aeltere pyusb)
        self.f1.boot("runtime")                                                  # Upload im Laufzeitmodus: STALL
        ok, err, _ = self.t.ioctl(dfu.UPLOAD, b"\x00\x00", 64)
        self.assertEqual((ok, err), (False, 31))
        with self.assertRaises(dfu.DfuError) as cm:
            dfu.Device(self.t)._call(dfu.UPLOAD, b"\x00\x00", 64, what="UPLOAD")
        self.assertIn("STALL", str(cm.exception))
        self.assertEqual(self.t.ioctl(0x80862499)[:2], (False, 1))              # unbekannter Code

    def test_restart_drop_counts_as_success_but_revert_errors_do_not(self):
        self.assertEqual(self.t.ioctl(dfu.EXIT), (True, 0, b""))               # Geraet ging vom Bus
        self.assertEqual(self.f1.mode, "runtime")
        ok, err, _ = self.t.ioctl(dfu.GETSTATE, b"", 1)                          # altes Objekt: Geraet weg
        self.assertEqual((ok, err), (False, 1167))
        with self.assertRaises(dfu.DfuError) as cm:
            dfu.Device(self.t).state()
        self.assertIn("ERROR_DEVICE_NOT_CONNECTED", str(cm.exception))
        self.assertEqual(self.t.ioctl(dfu.REVERT)[:2], (False, 1167))           # REVERT: Fehler bleibt Fehler

    def test_restart_not_sent_is_an_error(self):
        """Zugriff verweigert / belegt / Zeitueberschreitung bei ENTER: der Befehl kam nie an -> Fehler, kein Erfolg."""
        for e in (USBError("Access denied (insufficient permissions)", -3, errno.EACCES),
                  USBError("Resource busy", -6, errno.EBUSY),
                  USBError("Operation timed out", -7, errno.ETIMEDOUT)):
            dev = self.t.dev
            orig = dev.ctrl_transfer

            def boom(*a, _e=e, **k):
                raise _e
            dev.ctrl_transfer = boom
            try:
                ok, err, _ = self.t.ioctl(dfu.ENTER)
            finally:
                dev.ctrl_transfer = orig
            self.assertFalse(ok, str(e))
            self.assertEqual(err, 1)

    def test_closed_transport(self):
        self.t.close()
        self.assertEqual(self.t.ioctl(dfu.GETSTATE, b"", 1)[:2], (False, 1167))


class FlowTest(unittest.TestCase):
    """enter / download / exit / upload / revert ueber dfu.Device + usbio.Transport."""

    def test_full_flow(self):
        raw = _setup.make_raw(seed=44)
        kn = _setup.known_with(raw)
        f1 = FakeF1(poll_ms=0)
        bus = FakeBus(f1)

        def dev():
            t = usbio.open_control()[0]
            self.assertIsNotNone(t)
            return t
        with fake_usb(bus), no_sleep():
            with dev() as t:
                d = dfu.Device(t, sleep=lambda s: None)
                self.assertFalse(d.info().in_dfu)
                d.enter_dfu()
            self.assertEqual(f1.mode, "dfu")
            with dev() as t:
                d = dfu.Device(t, sleep=lambda s: None)
                self.assertTrue(d.info().in_dfu)
                prog = []
                self.assertEqual(d.download(raw, allow_write=True, known=kn, progress=lambda n, tot: prog.append(n)),
                                 len(raw))
                self.assertEqual(prog[-1], len(raw) // image.DFU_BLOCK + 1)
                d.exit_dfu()
            self.assertEqual(f1.upgrade, raw)
            dn = [x for x in bus.transfers if x[:2] == (0x21, 1)]
            self.assertEqual(len(dn), 761)
            self.assertEqual([x[2] for x in dn], list(range(761)))
            self.assertTrue(all(len(x[4]) == 64 for x in dn[:-1]))
            self.assertEqual(len(dn[-1][4]), 0)
            self.assertEqual(f1.mode, "dfu")                  # erstes EXIT nach Download: wieder DFU-Modus
            with dev() as t:
                d = dfu.Device(t, sleep=lambda s: None)
                self.assertEqual(d.upload(), raw)
                self.assertEqual(known.lookup(raw, kn)["name"], "Test 0")
                d.revert_factory(allow_write=True)
                d.exit_dfu()
            self.assertEqual(f1.mode, "runtime")
            self.assertIsNone(f1.upgrade)
            self.assertEqual(f1.running, "werk")

    def test_installer_over_usbio(self):
        orig, target = _setup.make_raw(seed=11), _setup.make_raw(seed=22)
        f1 = FakeF1(poll_ms=0)
        bus = FakeBus(f1)
        saved = zi.known.ORIGINAL_SHA256
        answers = iter(["I UNDERSTAND", "JA"])
        with _setup.tmpdir() as d, fake_usb(bus), no_sleep(), redirect_stdout(io.StringIO()):
            try:
                i = zi.Installer(opener=lambda: usbio.open_control()[0], backup_dir=d,
                                 ask=lambda p, k=None: next(answers), sleep=lambda s: None, poll=0.01)
                i.orig, i.target, i.target_sha = orig, target, zi.known.sha256(target)
                zi.known.ORIGINAL_SHA256 = zi.known.sha256(orig)
                self.assertTrue(i.install())
            finally:
                zi.known.ORIGINAL_SHA256 = saved
        self.assertEqual(f1.upgrade, target)
        self.assertEqual(f1.mode, "runtime")

    def test_transport_selects_usbio_off_windows(self):
        bus = FakeBus(FakeF1())
        with fake_usb(bus), mock.patch.object(transport, "is_windows", lambda: False):
            t, seen = transport.open_control()
            with t:
                self.assertIsInstance(t, usbio.Transport)
            revs = transport.device_revisions()
        self.assertEqual(revs[0][:2], (transport.PID_RUNTIME, 0x000B))
        self.assertEqual(transport.name() in ("winio", "usbio"), True)

    def test_installer_nodev_text_names_missing_pyusb(self):
        with mock.patch.object(transport, "is_windows", lambda: False), \
                mock.patch.dict(sys.modules, {"usb": None, "usb.core": None, "usb.util": None}):
            self.assertIn("pyusb", zi.nodev_text())
            with self.assertRaises(zi.F1Error) as cm:
                zi.device_opener()
        self.assertIn("pyusb", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
