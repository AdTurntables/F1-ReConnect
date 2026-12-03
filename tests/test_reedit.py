"""Tests fuer Re:Edit: Belegungstabelle (tools/reedit/f1cfg.py) und Flash-Freigabe (f1/known.lookup_reedit).

  python -I -m unittest discover -s tests
Ohne gebautes Stufe-4-Image (work/stage4/f1_stage4_raw.bin, tools/f1_patch/stage4/build_all.py) werden die
Image-Tests uebersprungen.
"""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "reedit"))
sys.path.insert(0, os.path.join(ROOT, "tools", "f1dfu"))
import f1cfg  # noqa: E402
from f1 import known, image  # noqa: E402

BASE = os.path.join(ROOT, "work", "stage4", "f1_stage4_raw.bin")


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
        cls.base = open(BASE, "rb").read()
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
                f1cfg.patch_image(open(s2, "rb").read(), f1cfg.default_table())


if __name__ == "__main__":
    unittest.main()
