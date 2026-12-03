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


class ServerCase(DataDirCase):
    """Server auf einem freien Port (nur 127.0.0.1)."""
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



class ServerTest(ServerCase):
    """Status und Upload der Device-Updater-Datei."""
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


class LanguageTest(unittest.TestCase):
    """Zweisprachige Meldungen (de/en) aus f1cfg und reedit; str(e) bleibt deutsch."""
    def bad(self, **kw):
        m = f1cfg.default_mapping()
        m["tasten"]["enc_push"]["ebene"][1]["kanal"] = 17
        m.update(kw)
        return m

    def test_cfg_error_both_languages(self):
        with self.assertRaises(f1cfg.CfgError) as cm:
            f1cfg.encode(self.bad())
        e = cm.exception
        self.assertEqual(str(e), e.de)
        self.assertEqual(e.text("de"), "Encoder drücken Ebene 2 Kanal: 17 liegt nicht in 1..16")
        self.assertEqual(e.text("en"), "Encoder push layer 2 channel: 17 is not in 1..16")
        for m, de, en in (({"tasten": {"pad17": {}}}, "unbekannte Taste", "unknown button"),
                          ({"format": 9}, "unbekanntes Format", "unknown format"),
                          ({"regler": {"knob1": {"ebene": [{"typ": "note"}, {}]}}}, "nicht erlaubt", "not allowed"),
                          ({"encoder": {"ebene": [{"typ": "cc", "modus": "x"}, {}]}}, "unbekannt", "unknown mode"),
                          ({"baenke": []}, "genau 3 Einträge", "exactly 3 entries")):
            with self.assertRaises(f1cfg.CfgError, msg=str(m)) as cm:
                f1cfg.encode(m)
            self.assertIn(de, str(cm.exception))
            self.assertIn(en, cm.exception.text("en"))

    def test_validate_and_decode_both_languages(self):
        t = bytearray(f1cfg.default_table())
        t[5] = 0x80
        t[f1cfg.O_ENC + 2] = 3
        p = f1cfg.validate(bytes(t))
        self.assertEqual(p, ["unbekannte Flags 0x80", "Encoder Ebene 1 ungültig"])     # Liste deutscher Texte
        self.assertEqual([x.en for x in p], ["unknown flags 0x80", "Encoder layer 1 invalid"])
        with self.assertRaises(f1cfg.CfgError) as cm:
            f1cfg.decode(bytes(t))
        self.assertEqual(cm.exception.text("en"), "unknown flags 0x80; Encoder layer 1 invalid")
        self.assertEqual(f1cfg.validate(b"x")[0].en, "Table has 1 instead of %d bytes" % f1cfg.CFG_SIZE)

    def test_lang_of(self):
        for v, want in ((None, "de"), ("", "de"), ("de", "de"), ("en", "en"), ("EN-us", "en"), ("fr", "de")):
            self.assertEqual(reedit.lang_of(v), want, v)

    def test_server_texts(self):
        with mock.patch.object(reedit, "windows", return_value=False), \
                mock.patch.object(reedit, "is_mac", return_value=True), \
                mock.patch.object(reedit, "_transport", return_value=None):
            self.assertIn("Windows flashen", reedit.can_flash()[1])
            self.assertIn("Writing to the F1 on the Mac", reedit.can_flash("en")[1])
            self.assertIn("Reading from the F1 on the Mac", reedit.can_flash("en", lesen=True)[1])
            self.assertIn("Lesen aus dem F1 auf dem Mac", reedit.can_flash("de", lesen=True)[1])
            self.assertIn("experimental", reedit.flash_info("en"))
            self.assertIn("without a USB hub", reedit.not_found_text("en"))
        self.assertEqual(reedit.ext_text("Ergebnis stimmt nicht (SHA-256 abc).", "en"), "Result does not match (SHA-256 abc).")
        self.assertEqual(reedit.ext_text("Ergebnis stimmt nicht (SHA-256 abc).", "de"), "Ergebnis stimmt nicht (SHA-256 abc).")
        self.assertEqual(reedit.ext_text("etwas Unbekanntes", "en"), "etwas Unbekanntes")

    def test_templates_have_both_languages(self):
        files = sorted(f for f in os.listdir(reedit.PRESETS) if f.endswith(".json"))
        self.assertTrue(files)
        for f in files:
            with open(os.path.join(reedit.PRESETS, f), encoding="utf-8") as fh:
                m = json.load(fh)
            for k in ("name", "beschreibung", "name_en", "beschreibung_en"):
                self.assertTrue(isinstance(m.get(k), str) and m[k].strip(), "%s: %s" % (f, k))
            plain = {k: v for k, v in m.items() if not k.endswith("_en")}
            self.assertEqual(f1cfg.encode(m), f1cfg.encode(plain), f)       # Zusatzfelder stoeren die Pruefung nicht
            self.assertTrue(m["name_en"].isascii() and len(m["name_en"]) <= 23, f)   # wird ggf. in den F1 geschrieben

    def test_base_name(self):
        names = [e["name"] for e in known.load().values() if e.get("rolle") == "stufe4"]
        self.assertTrue(names)
        for n in names:
            self.assertEqual(reedit.base_name(n, "de"), n)
            en = reedit.base_name(n, "en")
            self.assertNotEqual(en, n, "englischer Name fehlt fuer: %s" % n)
            self.assertNotIn("Stufe", en)
        self.assertEqual(reedit.base_name("unbekannt", "en"), "unbekannt")


class FlashJobLanguageTest(DataDirCase):
    def run_job(self, lang):
        job = reedit.FlashJob(b"\x00" * 16, "X", lang=lang)
        with mock.patch.object(reedit, "run_f1dfu", return_value=(2, "Datei abgelehnt (roh)")):
            job.run()
        return job

    def test_log_language_and_raw_output(self):
        de, en = self.run_job("de"), self.run_job("en")
        self.assertEqual((de.state, en.state), ("fehler", "fehler"))
        self.assertTrue(any("FEHLER: Datei nicht zulässig (prüfen = 2)" in x for x in de.log), de.log)
        self.assertTrue(any("ERROR: File not allowed (check = 2), nothing sent." in x for x in en.log), en.log)
        self.assertTrue(any("Firmware file " in x for x in en.log), en.log)
        self.assertTrue(any("Firmware-Datei " in x for x in de.log), de.log)
        for job in (de, en):                                     # f1dfu-Ausgabe bleibt roh
            self.assertTrue(any("$ f1dfu pruefen" in x for x in job.log))
            self.assertTrue(any(x.endswith("    Datei abgelehnt (roh)") for x in job.log))


class ServerLanguageTest(ServerCase):
    """Dieselben Endpunkte mit X-ReEdit-Lang: en (englisch) und ohne Header (deutsch)."""
    EN = {"X-ReEdit-Lang": "en"}

    def bad_mapping(self):
        m = f1cfg.default_mapping()
        m["tasten"]["pad1"]["ebene"][0]["nummer"] = 200
        return json.dumps(m).encode()

    def test_pruefen_both_languages(self):
        st, j = self.req("POST", "/api/pruefen", self.bad_mapping())
        self.assertEqual(st, 200)
        self.assertEqual(j["fehler"], "Pad 1 Ebene 1 Nummer: 200 liegt nicht in 0..127")
        st, j = self.req("POST", "/api/pruefen", self.bad_mapping(), self.EN)
        self.assertEqual(j["fehler"], "Pad 1 layer 1 number: 200 is not in 0..127")
        st, j = self.req("POST", "/api/image", self.bad_mapping(), self.EN)
        self.assertEqual(st, 409)                               # ohne Basis zuerst die Basis-Meldung
        self.assertIn("base firmware", j["fehler"])

    def test_status_and_errors_english(self):
        st, j = self.req("GET", "/api/status", headers=self.EN)
        self.assertEqual(st, 200)
        self.assertEqual(j["sprache"], "en")
        self.assertIn("The base firmware is still missing", j["basis_info"])
        st, j = self.req("GET", "/api/status")
        self.assertEqual(j["sprache"], "de")
        self.assertIn("Die Basis-Firmware fehlt", j["basis_info"])
        self.assertEqual(self.req("POST", "/api/gibtsnicht", b"{}", self.EN)[1]["fehler"], "unknown")
        self.assertEqual(self.req("POST", "/api/gibtsnicht", b"{}")[1]["fehler"], "unbekannt")
        self.assertEqual(self.req("GET", "/gibtsnicht.js", headers=self.EN)[1]["fehler"], "not found")
        self.assertEqual(self.req("GET", "/api/im_f1", headers=self.EN)[1]["fehler"], "nothing known yet")
        st, j = self.req("POST", "/api/basis", b"x", {"X-ReEdit": None, "X-ReEdit-Lang": "en"})
        self.assertEqual((st, j["fehler"]), (403, "only from the Re:Edit page"))
        st, j = self.req("POST", "/api/flash", b"{}", self.EN)
        if j["fehler"] != reedit.can_flash("en")[1]:           # Flashen moeglich: Bestaetigung fehlt
            self.assertEqual(j["fehler"], "Writing to the F1 must be confirmed.")

    def test_upload_junk_english_and_status_message(self):
        st, j = self.req("POST", "/api/basis", os.urandom(70000), {"X-Dateiname": "DeviceUpdater.exe",
                                                                     "X-ReEdit-Lang": "en"})
        self.assertEqual(st, 200)
        self.assertFalse(j["ok"])
        self.assertIn("No F1 image (17CC:1120) found", j["fehler"])
        self.assertIn("F1-Image", self.req("GET", "/api/status")[1]["basis_meldung"])
        self.assertIn("No F1 image", self.req("GET", "/api/status", headers=self.EN)[1]["basis_meldung"])
        st, j = self.req("POST", "/api/basis", b"", self.EN)
        self.assertIn("File empty or too large", j["fehler"])

    def test_templates_endpoint(self):
        st, j = self.req("GET", "/api/vorlagen", headers=self.EN)
        self.assertEqual(st, 200)
        self.assertTrue(j)
        for v in j:
            self.assertNotIn("fehler", v)
            self.assertTrue(v["name_en"] and v["beschreibung_en"], v["datei"])
            self.assertNotEqual(v["name_en"], v["name"], v["datei"])

    def test_serves_i18n_js(self):
        d = os.path.join(self.data, "ui")
        os.makedirs(d)
        _setup.write_file(os.path.join(d, "i18n.js"), b"window.I18N = {};\n")
        with mock.patch.object(reedit, "UI", d):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
            try:
                c.request("GET", "/i18n.js")
                r = c.getresponse()
                body = r.read()
            finally:
                c.close()
        self.assertEqual(r.status, 200)
        self.assertTrue(r.getheader("Content-Type").startswith("text/javascript"))
        self.assertEqual(body, b"window.I18N = {};\n")


if __name__ == "__main__":
    unittest.main()
