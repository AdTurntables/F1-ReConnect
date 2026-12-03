"""Tests fuer Re:Edit: Belegungstabelle (tools/reedit/f1cfg.py), Flash-Freigabe (f1/known.lookup_reedit),
Datenordner und Einrichtung der Basis-Firmware (tools/reedit/reedit.py) samt Server-Endpunkten.

  python -I -m unittest discover -s tests
Ohne gebautes Stufe-4-Image (work/stage4/f1_stage4_raw.bin, tools/f1_patch/stage4/build_all.py) werden die
Image-Tests uebersprungen; ohne NIs Original (work/original/f1_ni_original.bin, tools/f1_patch/aus_ni_firmware.py)
die Tests, die daraus die Basis bauen. Der Datenordner zeigt in den Re:Edit-Tests per F1_RECONNECT_DATA auf ein
temporaeres Verzeichnis unter work/tmp/tests.
"""
import copy
import http.client
import io
import json
import os
import shutil
import sys
import threading
import types
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "reedit"))
sys.path.insert(0, os.path.join(ROOT, "tools", "f1dfu"))
import f1cfg  # noqa: E402
from f1 import known, image, paths  # noqa: E402
import reedit  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _setup  # noqa: E402

BASE = os.path.join(ROOT, "work", "stage4", "f1_stage4_raw.bin")
ORIGINAL = _setup.ORIGINAL_FULL


class TableTest(unittest.TestCase):
    def test_default_roundtrip(self):
        t = f1cfg.default_table()
        self.assertEqual(len(t), f1cfg.CFG_SIZE)
        self.assertEqual(f1cfg.validate(t), [])
        self.assertEqual(f1cfg.encode(f1cfg.decode(t)), t)

    def test_roundtrip_changed(self):
        m = f1cfg.default_mapping()
        m["shift_umschalter"] = True
        m["lokale_leds"] = True
        m["tasten"]["pad3"]["ebene"][1] = {"typ": "pc", "kanal": 16, "nummer": 99, "an": 1, "aus": 2, "umschalter": True}
        m["tasten"]["sync"]["led_an"] = 42
        m["regler"]["fader2"]["ebene"][0].update(min=127, max=3, kanal=7)
        m["encoder"]["ebene"][0]["modus"] = "absolut"
        m["pad_baenke"] = True
        m["baenke"][2]["pad16"]["ebene"][1].update(typ="cc", kanal=9, nummer=77, umschalter=True)
        m["baenke"][0]["pad1"]["led_aus"] = 26
        m2 = f1cfg.decode(f1cfg.encode(m))
        self.assertEqual(m2, m)

    def test_banks_layout(self):
        m = f1cfg.default_mapping()
        m["pad_baenke"] = True
        m["baenke"][1]["pad3"]["ebene"][0].update(typ="cc", kanal=5, nummer=12)
        t = f1cfg.encode(m)
        self.assertEqual(len(t), 912)
        self.assertEqual(t[5] & f1cfg.F_BANKS, f1cfg.F_BANKS)
        o = f1cfg.O_BANK + 1 * f1cfg.BANK_SIZE + (2 * 2 + 0) * 4       # Bank 3, Pad 3, Ebene 1
        self.assertEqual(t[o:o + 2], bytes([f1cfg.T_CC | (4 << 4), 12]))
        with self.assertRaises(f1cfg.CfgError):
            f1cfg.encode(dict(m, baenke=m["baenke"][:2]))

    def test_old_format1_table_reads(self):
        t = bytearray(f1cfg.default_table()[:f1cfg.CFG_SIZE_V1])
        t[4] = 1
        self.assertEqual(f1cfg.validate(bytes(t)), [])
        m = f1cfg.decode(bytes(t))
        self.assertFalse(m["pad_baenke"])
        self.assertEqual(len(m["baenke"]), 3)

    def test_bad_values(self):
        for path, val in ((("tasten", "pad1", "ebene", 0, "kanal"), 17), (("tasten", "pad1", "ebene", 0, "nummer"), 128),
                          (("tasten", "pad1", "ebene", 0, "typ"), "sysex"), (("regler", "knob1", "ebene", 0, "typ"), "note"),
                          (("encoder", "ebene", 1, "modus"), "schnell"), (("tasten", "pad1", "led_an"), -1)):
            m = f1cfg.default_mapping()
            o = m
            for k in path[:-1]:
                o = o[k]
            o[path[-1]] = val
            with self.assertRaises(f1cfg.CfgError, msg=str(path)):
                f1cfg.encode(m)
        with self.assertRaises(f1cfg.CfgError):
            f1cfg.encode({"tasten": {"pad17": {}}})

    def test_validate_rejects(self):
        t = bytearray(f1cfg.default_table())
        t[f1cfg.O_BTN + 22 * 8] = 1          # Slot 22 ist kein Bedienelement
        self.assertTrue(f1cfg.validate(bytes(t)))
        t = bytearray(f1cfg.default_table())
        t[5] = 0x80
        self.assertTrue(f1cfg.validate(bytes(t)))
        t = bytearray(f1cfg.default_table())
        t[f1cfg.O_ENC + 2] = 3
        self.assertTrue(f1cfg.validate(bytes(t)))


@unittest.skipUnless(os.path.exists(BASE), "Stufe-4-Image nicht gebaut")
class ImageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = _setup.read_file(BASE)
        cls.kn = known.load()

    def mapping_image(self, name="Probe"):
        m = f1cfg.default_mapping()
        m["name"] = name
        m["tasten"]["pad1"]["ebene"][0].update(typ="cc", nummer=5)
        return f1cfg.patch_image(self.base, f1cfg.encode(m))

    def test_patch_keeps_crc_and_structure(self):
        img = self.mapping_image()
        self.assertEqual(len(img), len(self.base))
        self.assertEqual(image.transfer_problems(img), [])
        r0, r1 = image.bitrev(self.base), image.bitrev(img)
        self.assertEqual(image.parse_header(r0).image_crc, image.parse_header(r1).image_crc)
        diff = [i for i in range(len(r0)) if r0[i] != r1[i]]
        o = f1cfg.table_offset(r0)
        h = image.parse_header(r0)
        self.assertTrue(all(o <= i < o + f1cfg.CFG_SIZE or h.length - 4 <= i < h.length for i in diff))

    def test_default_table_gives_base(self):
        self.assertEqual(f1cfg.patch_image(self.base, f1cfg.default_table()), self.base)

    def test_whitelist_accepts_reedit_image(self):
        e = known.lookup(self.mapping_image("Hallo"), self.kn)
        self.assertIsNotNone(e)
        self.assertEqual(e["rolle"], "stufe4-belegung")
        self.assertIn("Hallo", e["name"])

    def test_whitelist_rejects_other_changes(self):
        img = bytearray(self.mapping_image())
        img[0x2000] ^= 0x10                 # Code ausserhalb der Tabelle
        self.assertIsNone(known.lookup(bytes(img), self.kn))
        r = bytearray(image.bitrev(self.mapping_image()))
        o = f1cfg.table_offset(r)
        r[o + f1cfg.CFG_SIZE] = 1           # hinter der Tabelle (Bereich muss leer sein)
        self.assertIsNone(known.lookup(image.bitrev(bytes(r)), self.kn))

    def test_whitelist_needs_base_file(self):
        kn = copy.deepcopy(self.kn)
        for e in kn.values():
            if e.get("rolle") == "stufe4":
                e["datei"] = "work/gibt/es/nicht.bin"
        self.assertIsNone(known.lookup(self.mapping_image(), kn))

    def test_not_stage4_base(self):
        s2 = os.path.join(ROOT, "work", "stage2", "f1_stage2_raw.bin")
        if os.path.exists(s2):
            with self.assertRaises(f1cfg.CfgError):
                f1cfg.patch_image(_setup.read_file(s2), f1cfg.default_table())


class DataDirCase(unittest.TestCase):
    """Datenordner = temporaeres Verzeichnis unter work/tmp/tests (nie der echte Projekt-/Dokumente-Ordner)."""
    def setUp(self):
        self._td = _setup.tmpdir()
        self.data = self._td.name
        self._env = mock.patch.dict(os.environ, {paths.ENV: self.data})
        self._env.start()
        reedit.BaseSetup.state, reedit.BaseSetup.message = "aus", ""

    def tearDown(self):
        self._env.stop()
        self._td.cleanup()

    def updater_zip(self, name="DeviceUpdater_170_PC.zip"):
        """ZIP wie NIs Device Updater: echtes NI-Original in einer 'DeviceUpdater.exe' (> 50 kB) verpackt."""
        with open(ORIGINAL, "rb") as fh:
            orig = fh.read()
        path = os.path.join(self.data, "dl", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("DeviceUpdater_170/LIESMICH.txt", "nur ein Test")
            z.writestr("DeviceUpdater_170/DeviceUpdater.exe", b"MZ" + b"\x00" * 30000 + orig + b"\x00" * 30000)
        return path


class DataRootTest(DataDirCase):
    def test_paths_follow_data_root(self):
        self.assertEqual(paths.data_root(), os.path.abspath(self.data))
        self.assertTrue(reedit.out_dir().startswith(os.path.abspath(self.data)))
        reedit.save_im_f1(f1cfg.default_mapping(), "0" * 64)
        self.assertTrue(os.path.isfile(os.path.join(self.data, "work", "reedit", "im_f1.json")))

    def test_base_missing(self):
        raw, why = reedit.base_image()
        self.assertIsNone(raw)
        self.assertIn("Device Updater", why)

    def test_build_rejects_wrong_file(self):
        junk = os.path.join(self.data, "DeviceUpdater_kaputt.zip")
        with zipfile.ZipFile(junk, "w") as z:
            z.writestr("DeviceUpdater.exe", os.urandom(60000))
        with self.assertRaises(ValueError):
            reedit.build_base_from(junk)
        fake = _setup.make_raw()                                 # gueltiges F1-Format, aber nicht NIs Firmware
        p = os.path.join(self.data, "f1.bin")
        _setup.write_file(p, fake)
        with self.assertRaises(ValueError):
            reedit.build_base_from(p)
        self.assertFalse(os.path.exists(paths.base_image_path()))
        self.assertFalse(reedit.auto_build_base(places=[junk, p]))
        self.assertEqual(reedit.BaseSetup.state, "fehlt")

    def test_updater_places(self):
        d = os.path.join(self.data, "such")
        os.makedirs(os.path.join(d, "DeviceUpdater_170", "x"))
        for rel in ("DeviceUpdater_170_PC.zip", "Traktor_Device_Updater.zip", "anderes.zip",
                    os.path.join("DeviceUpdater_170", "x", "DeviceUpdater.exe")):
            _setup.write_file(os.path.join(d, rel), b"x")
        names = sorted(os.path.basename(p) for p in reedit.updater_places([d]))
        self.assertEqual(names, ["DeviceUpdater.exe", "DeviceUpdater_170_PC.zip", "Traktor_Device_Updater.zip"])

    @unittest.skipUnless(os.path.exists(ORIGINAL), "NI-Original fehlt (tools/f1_patch/aus_ni_firmware.py)")
    def test_build_from_original(self):
        name = reedit.build_base_from(ORIGINAL)
        raw, info = reedit.base_image()
        self.assertIsNotNone(raw, info)
        self.assertEqual(info["rolle"], "stufe4")
        self.assertEqual(info["name"], name)
        self.assertTrue(os.path.isfile(os.path.join(self.data, "work", "original", "f1_ni_original.bin")))
        self.assertEqual(image.transfer_problems(f1cfg.patch_image(raw, f1cfg.default_table())), [])
        # Whitelist und f1dfu finden die Basis im Datenordner; Re:Edit uebergibt absolute Pfade darunter
        m = f1cfg.default_mapping()
        m["name"] = "Datenordner"
        m["tasten"]["pad1"]["ebene"][0].update(typ="cc", nummer=9)
        img = f1cfg.patch_image(raw, f1cfg.encode(m))
        e = known.lookup(img, known.load())
        self.assertIsNotNone(e)
        self.assertEqual(e["rolle"], "stufe4-belegung")
        os.makedirs(reedit.out_dir(), exist_ok=True)
        f = os.path.join(reedit.out_dir(), "flash_test.bin")
        _setup.write_file(f, img)
        rc, out = reedit.run_f1dfu(["pruefen", f], 120)            # eigener Prozess (Quellbetrieb)
        self.assertEqual(rc, 0, out)
        with mock.patch.object(reedit, "FROZEN", True):              # im selben Prozess (fertiges Programm)
            rc, out = reedit.run_f1dfu(["pruefen", f], 120)
        self.assertEqual(rc, 0, out)

    @unittest.skipUnless(os.path.exists(ORIGINAL), "NI-Original fehlt (tools/f1_patch/aus_ni_firmware.py)")
    def test_auto_build_from_zip(self):
        z = self.updater_zip()
        self.assertEqual(reedit.updater_places([os.path.dirname(z)]), [z])
        self.assertTrue(reedit.auto_build_base(places=[z]))
        self.assertEqual(reedit.BaseSetup.state, "fertig")
        self.assertIsNotNone(reedit.base_image()[0])
        self.assertTrue(reedit.auto_build_base(places=[]))      # schon da: nichts zu tun


class CanFlashTest(unittest.TestCase):
    def test_windows(self):
        with mock.patch.object(reedit, "windows", return_value=True):
            self.assertEqual(reedit.can_flash(), (True, ""))
            self.assertIn("NI-Treiber", reedit.flash_info())

    def test_mac_without_transport(self):
        with mock.patch.object(reedit, "windows", return_value=False), \
                mock.patch.object(reedit, "is_mac", return_value=True), \
                mock.patch.object(reedit, "_transport", return_value=None):
            ok, why = reedit.can_flash()
            self.assertFalse(ok)
            self.assertIn("Windows", why)

    def test_mac_without_pyusb(self):
        fake = types.SimpleNamespace(problem=lambda: "pyusb fehlt / pyusb missing")
        with mock.patch.object(reedit, "windows", return_value=False), \
                mock.patch.object(reedit, "is_mac", return_value=True), \
                mock.patch.object(reedit, "_transport", return_value=fake):
            ok, why = reedit.can_flash()
            self.assertFalse(ok)
            self.assertIn("pyusb", why)

    def test_mac_with_usb_is_experimental(self):
        fake = types.SimpleNamespace(problem=lambda: None)
        with mock.patch.object(reedit, "windows", return_value=False), \
                mock.patch.object(reedit, "is_mac", return_value=True), \
                mock.patch.object(reedit, "_transport", return_value=fake):
            self.assertEqual(reedit.can_flash(), (True, ""))
            self.assertIn("experimentell", reedit.flash_info())
            self.assertIn("ohne USB-Hub", reedit.not_found_text())


class ServerTest(DataDirCase):
    """Server auf einem freien Port (nur 127.0.0.1): Status und Upload der Device-Updater-Datei."""
    def setUp(self):
        super().setUp()
        self.srv = reedit.ThreadingHTTPServer(("127.0.0.1", 0), reedit.Handler)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, method, path, body=None, headers=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = {"X-ReEdit": "1", "Origin": "http://127.0.0.1:%d" % self.port}
        h.update(headers or {})
        h = {k: v for k, v in h.items() if v is not None}
        try:
            c.putrequest(method, path, skip_host=True)
            c.putheader("Host", host or "127.0.0.1:%d" % self.port)
            for k, v in h.items():
                c.putheader(k, v)
            if body is not None:
                c.putheader("Content-Length", str(len(body)))
            c.endheaders(body)
            r = c.getresponse()
            data = r.read()
            try:
                return r.status, json.loads(data)
            except ValueError:
                return r.status, data
        finally:
            c.close()

    def tmp_leftovers(self):
        d = os.path.join(self.data, "work", "tmp")
        return os.listdir(d) if os.path.isdir(d) else []

    def test_status_without_base(self):
        st, j = self.req("GET", "/api/status")
        self.assertEqual(st, 200)
        self.assertFalse(j["basis"])
        self.assertEqual(j["datenordner"], os.path.abspath(self.data))
        self.assertEqual(j["max_upload"], reedit.MAX_UPLOAD)
        for k in ("basis_suche", "basis_meldung", "flashen", "flashen_grund", "flashen_info", "flashen_experimentell"):
            self.assertIn(k, j)
        st, j = self.req("POST", "/api/image", json.dumps(f1cfg.default_mapping()).encode(),
                         {"Content-Type": "application/json"})
        self.assertEqual(st, 409)
        self.assertIn("Device Updater", j["fehler"])

    def test_upload_needs_own_page(self):
        body = b"PK" + b"\x00" * 100
        self.assertEqual(self.req("POST", "/api/basis", body, {"X-ReEdit": None})[0], 403)
        self.assertEqual(self.req("POST", "/api/basis", body, {"Origin": "http://boese.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/basis", body, host="boese.example:%d" % self.port,
                                  headers={"Origin": "http://boese.example:%d" % self.port})[0], 403)
        self.assertEqual(self.tmp_leftovers(), [])

    def test_upload_limits_and_junk(self):
        st, j = self.req("POST", "/api/basis", b"")
        self.assertEqual(st, 400)
        with mock.patch.object(reedit, "MAX_UPLOAD", 1000):
            st, j = self.req("POST", "/api/basis", b"x" * 1001)
            self.assertEqual(st, 413)
        st, j = self.req("POST", "/api/basis", os.urandom(70000), {"X-Dateiname": "DeviceUpdater.exe"})
        self.assertEqual(st, 200)
        self.assertFalse(j["ok"])
        self.assertIn("F1-Image", j["fehler"])
        self.assertEqual(self.tmp_leftovers(), [])
        self.assertFalse(self.req("GET", "/api/status")[1]["basis"])

    @unittest.skipUnless(os.path.exists(ORIGINAL), "NI-Original fehlt (tools/f1_patch/aus_ni_firmware.py)")
    def test_upload_builds_base(self):
        with open(self.updater_zip(), "rb") as fh:
            body = fh.read()
        st, j = self.req("POST", "/api/basis", body, {"Content-Type": "application/octet-stream",
                                                      "X-Dateiname": "DeviceUpdater_170_PC.zip"})
        self.assertEqual(st, 200, j)
        self.assertTrue(j["ok"], j)
        self.assertEqual(self.tmp_leftovers(), [])
        st, j = self.req("GET", "/api/status")
        self.assertTrue(j["basis"])
        self.assertEqual(j["basis_suche"], "fertig")
        self.assertIn("DeviceUpdater_170_PC.zip", j["basis_meldung"])
        st, img = self.req("POST", "/api/image", json.dumps(f1cfg.default_mapping()).encode(),
                           {"Content-Type": "application/json"})
        self.assertEqual(st, 200)
        self.assertEqual(img, reedit.base_image()[0])             # Standardbelegung = Basis


if __name__ == "__main__":
    unittest.main()
