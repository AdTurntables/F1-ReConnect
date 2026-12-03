import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import _setup
from _setup import make_raw, read_file, tmpdir, write_file
from fakef1 import FakeF1
import f1dfu
from f1 import dfu, known


def run(argv, device=None):
    """CLI aufrufen. Ohne device darf das Geraet nicht geoeffnet werden (AssertionError)."""
    opener = (lambda: device) if device is not None else mock.Mock(side_effect=AssertionError("Geraet geoeffnet"))
    out = io.StringIO()
    with mock.patch.object(f1dfu, "open_device", opener), contextlib.redirect_stdout(out):
        try:
            rc = f1dfu.main(argv)
        except SystemExit as e:
            return e.code, out.getvalue()
    return rc, out.getvalue()


class GuardTest(unittest.TestCase):
    """Ohne Freigabe/zulaessiges Image wird das Geraet nicht einmal geoeffnet."""

    def test_revert_without_flag(self):
        rc, _ = run(["revert"])
        self.assertIn("--schreiben-freigegeben", str(rc))

    def test_download_without_flag(self):
        with tmpdir() as d:
            p = os.path.join(d, "x.bin")
            write_file(p, make_raw())
            rc, _ = run(["download", p])
        self.assertIn("--schreiben-freigegeben", str(rc))

    def test_download_invalid_file_with_flag(self):
        with tmpdir() as d:
            p = os.path.join(d, "x.bin")
            write_file(p, b"\x00" * 0xBE00)
            rc, _ = run(["download", p, "--schreiben-freigegeben"])
        self.assertIn("kein zulaessiges F1-Image", str(rc))

    def test_download_z2_image_with_both_flags(self):
        with tmpdir() as d:
            p = os.path.join(d, "x.bin")
            write_file(p, make_raw(ids=((0x17CC, 0x1130), (0x17CC, 0x1132))))
            rc, _ = run(["download", p, "--schreiben-freigegeben", "--unbekannt-erlaubt"])
        self.assertIn("fremde USB-IDs", str(rc))

    def test_download_unknown_needs_switch(self):
        with tmpdir() as d:
            p = os.path.join(d, "x.bin")
            write_file(p, make_raw(seed=99))
            rc, _ = run(["download", p, "--schreiben-freigegeben"])
        self.assertIn("Whitelist", str(rc))

    def test_unknown_switch_only_for_download(self):
        with contextlib.redirect_stderr(io.StringIO()):
            rc, _ = run(["upload", os.path.join(_setup.WORK_TMP, "neu.bin"), "--unbekannt-erlaubt"])
        self.assertEqual(rc, 2)

    def test_broken_whitelist_blocks_download(self):
        raw = make_raw(seed=5)
        with tmpdir() as d:
            p, k = os.path.join(d, "x.bin"), os.path.join(d, "k.json")
            write_file(p, raw)
            write_file(k, b"{kaputt")
            with mock.patch.object(known, "DEFAULT_PATH", k):
                rc, _ = run(["download", p, "--schreiben-freigegeben", "--unbekannt-erlaubt"])
        self.assertIn("Whitelist kaputt", str(rc))

    def test_upload_never_overwrites(self):
        with tmpdir() as d:
            p = os.path.join(d, "original.bin")
            write_file(p, b"wichtig")
            rc, _ = run(["upload", p])
            self.assertEqual(read_file(p), b"wichtig")
        self.assertIn("nicht ueberschrieben", str(rc))

    def test_upload_outside_project_refused(self):
        p = os.path.join(tempfile.gettempdir(), "f1dfu_test_nie_angelegt.bin")
        self.assertFalse(os.path.exists(p))
        rc, _ = run(["upload", p])
        self.assertIn("Projektordner", str(rc))
        self.assertFalse(os.path.exists(p))


    def test_data_dir_from_environment(self):
        with tmpdir() as d:
            data = os.path.join(d, "daten")
            os.makedirs(data)
            with mock.patch.dict(os.environ, {"F1_RECONNECT_DATA": data}):
                self.assertTrue(f1dfu.inside_project(os.path.join(data, "x.bin")))
                self.assertFalse(f1dfu.inside_project(os.path.join(_setup.ROOT, "work", "x.bin")))
                rc, _ = run(["upload", os.path.join(_setup.ROOT, "work", "f1_nie_angelegt.bin")])
            self.assertIn(os.path.abspath(data), str(rc))


class DeviceMessagesTest(unittest.TestCase):
    """open_device ueber f1/transport.py: Windows-Text unveraendert, sonst libusb-Hinweise."""

    def test_missing_pyusb_message(self):
        with mock.patch.object(f1dfu.transport, "problem", lambda: "pyusb fehlt / missing"):
            with self.assertRaises(SystemExit) as cm:
                f1dfu.open_device()
        self.assertIn("pyusb", str(cm.exception.code))

    def test_no_device_messages(self):
        for win, text in ((True, "kf1usb"), (False, "libusb")):
            with mock.patch.object(f1dfu.transport, "problem", lambda: None), \
                    mock.patch.object(f1dfu.transport, "is_windows", lambda w=win: w), \
                    mock.patch.object(f1dfu.transport, "open_control", lambda: (None, [])), \
                    contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    f1dfu.open_device()
            self.assertIn(text, str(cm.exception.code))

    def test_diag_lists_connected_devices(self):
        f = FakeF1()
        with mock.patch.object(f1dfu.transport, "is_windows", lambda: False), \
                mock.patch.object(f1dfu.transport, "device_revisions", lambda: [(0x1120, 0x000B, "USB 17cc:1120")]):
            rc, out = run(["diag"], device=f)
        self.assertIn("angeschlossen: 17cc:1120 (Laufzeit) bcdDevice 0x000b", out)
        self.assertIn("normaler Betrieb", out)


class WithFakeDeviceTest(unittest.TestCase):
    def test_download_known_image(self):
        raw = make_raw(seed=5)
        f = FakeF1()
        f.boot("dfu")
        with tmpdir() as d:
            p, k = os.path.join(d, "s1.bin"), os.path.join(d, "k.json")
            write_file(p, raw)
            write_file(k, json.dumps({"images": [{"sha256": known.sha256(raw), "name": "Stufe 1 Test",
                                                  "rolle": "stufe1"}]}).encode())
            with mock.patch.object(known, "DEFAULT_PATH", k), mock.patch.object(dfu.time, "sleep", lambda s: None):
                rc, out = run(["download", p, "--schreiben-freigegeben"], device=f)
        self.assertEqual(rc, 0, out)
        self.assertIn("Stufe 1 Test", out)
        self.assertIn("Block 761 / 761", out)
        self.assertEqual(f.upgrade, raw)
        self.assertEqual(f.codes().count(dfu.DNLOAD), 761)

    def test_upload_writes_new_file_and_names_it(self):
        raw = make_raw(seed=6)
        f = FakeF1(upgrade=raw)
        f.boot("dfu")
        with tmpdir() as d:
            p, k = os.path.join(d, "ist.bin"), os.path.join(d, "k.json")
            write_file(k, json.dumps({"images": [{"sha256": known.sha256(raw), "name": "Ist-Test",
                                                  "rolle": "ist"}]}).encode())
            with mock.patch.object(known, "DEFAULT_PATH", k):
                rc, out = run(["upload", p], device=f)
            self.assertEqual(read_file(p), raw)
        self.assertEqual(rc, 0, out)
        self.assertIn("Ist-Test", out)
        self.assertIn(known.sha256(raw), out)

    def test_upload_zero_bytes_writes_nothing(self):
        f = FakeF1(upgrade=None)
        f.boot("dfu")
        with tmpdir() as d:
            p = os.path.join(d, "leer.bin")
            rc, out = run(["upload", p], device=f)
            self.assertFalse(os.path.exists(p))
        self.assertIn("0 Byte", out)

    def test_enter_exit_status(self):
        f = FakeF1()
        rc, out = run(["enter"], device=f)
        self.assertIn("ENTER gesendet", out)
        self.assertEqual(f.mode, "dfu")
        rc, out = run(["status"], device=f)
        self.assertIn("Modus DFU", out)
        self.assertIn("INFO 6 Byte", out)
        run(["exit"], device=f)
        self.assertEqual(f.mode, "runtime")
        self.assertNotIn(dfu.DNLOAD, f.codes())
        self.assertNotIn(dfu.REVERT, f.codes())


class OfflineCommandsTest(unittest.TestCase):
    def test_pruefen_codes(self):
        with tmpdir() as d:
            p = os.path.join(d, "x.bin")
            write_file(p, make_raw(seed=8))
            self.assertEqual(run(["pruefen", p])[0], 2)          # Struktur ok, unbekannt
            write_file(p, b"\x00" * 300)
            self.assertEqual(run(["pruefen", p])[0], 1)

    def test_auffuellen(self):
        raw = make_raw(seed=9)
        with tmpdir() as d:
            q, z = os.path.join(d, "cut.bin"), os.path.join(d, "voll.bin")
            write_file(q, raw[:0xBD84])
            rc, _ = run(["auffuellen", q, z])
            self.assertEqual(rc, 0)
            self.assertEqual(read_file(z), raw)
            rc, _ = run(["auffuellen", q, z])                    # nie ueberschreiben
            self.assertNotEqual(rc, 0)
        rc, _ = run(["auffuellen", q, os.path.join(tempfile.gettempdir(), "f1_nie.bin")])
        self.assertIn("Projektordner", str(rc))

    @unittest.skipUnless(os.path.exists(_setup.ORIGINAL_FULL), "Original fehlt")
    def test_pruefen_original(self):
        rc, out = run(["pruefen", _setup.ORIGINAL_FULL])
        self.assertEqual(rc, 0, out)
        self.assertIn("[original]", out)


if __name__ == "__main__":
    unittest.main()
