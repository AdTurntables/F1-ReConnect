import json
import os
import struct
import unittest

import _setup
from _setup import make_raw, make_readable, read_file, tmpdir, write_file
from f1 import image, known


class CrcTest(unittest.TestCase):
    def test_step_golden(self):
        self.assertEqual(image.crc_step(0xFFFFFFFF, 0), 0xDEBB20E3)
        self.assertEqual(image.crc_step(0, 0), 0)

    def test_fast_equals_reference(self):
        x = 12345
        for _ in range(300):
            x = (x * 1103515245 + 12345) & 0xFFFFFFFF
            y = (x * 69069 + 1) & 0xFFFFFFFF
            self.assertEqual(image.crc_step_fast(x, y), image.crc_step(x, y))

    def test_bitrev_involution(self):
        data = bytes(range(256))
        self.assertEqual(image.bitrev(image.bitrev(data)), data)
        self.assertEqual(image.bitrev(image.RAW_TAG_BYTES), struct.pack("<I", image.TAG))


class SyntheticF1Test(unittest.TestCase):
    def test_valid(self):
        raw = make_raw()
        self.assertEqual(len(raw), 0xBE00)
        self.assertEqual(image.transfer_problems(raw), [])
        h = image.parse_header(image.bitrev(raw))
        self.assertEqual((h.length, h.ncores, h.cores[0][2]), (0xBD80, 1, 12118))

    def test_every_covered_byte_matters(self):
        raw = make_raw()
        for pos in list(range(0x10, 0xBD80, 997)) + [0xBD7F]:
            v = bytearray(raw)
            v[pos] ^= 0x01
            self.assertTrue(image.transfer_problems(bytes(v)), "Aenderung bei %#x nicht erkannt" % pos)

    def test_z2_image_rejected(self):
        p = image.transfer_problems(make_raw(ids=((0x17CC, 0x1130), (0x17CC, 0x1132))))
        self.assertTrue(any("fremde USB-IDs" in x for x in p))
        self.assertTrue(any("1120 fehlt" in x for x in p))

    def test_missing_dfu_descriptor_rejected(self):
        p = image.transfer_problems(make_raw(ids=((0x17CC, 0x1120),)))
        self.assertTrue(any("1122 fehlt" in x for x in p), p)

    def test_foreign_extra_id_rejected(self):
        p = image.transfer_problems(make_raw(ids=((0x17CC, 0x1120), (0x17CC, 0x1122), (0x17CC, 0x1110))))
        self.assertTrue(any("fremde" in x for x in p), p)

    def test_cut_without_padding_rejected_with_hint(self):
        raw = make_raw(pad=False)
        self.assertEqual(len(raw), 0xBD84)
        p = image.transfer_problems(raw)
        self.assertTrue(any("auffuellen" in x for x in p), p)
        self.assertEqual(image.transfer_problems(image.pad_to_file(raw)), [])

    def test_extra_data_rejected(self):
        self.assertTrue(image.transfer_problems(make_raw() + b"\x00" * 0x100))
        self.assertTrue(image.transfer_problems(make_raw()[:-1] + b"\x01"))     # Auffuellung nicht Null

    def test_other_length_rejected(self):
        raw = make_raw(length=0xBD80 + 0x100)                                  # sonst gueltig, nur laenger
        self.assertEqual(image.problems(image.bitrev(raw)), [])
        self.assertTrue(any("DFU-Merker" in x for x in image.transfer_problems(raw)))
        self.assertTrue(image.transfer_problems(make_raw(length=0xBD00)))

    def test_two_cores_rejected(self):
        raw = make_raw(ncores=2)
        self.assertEqual(image.problems(image.bitrev(raw)), [])
        self.assertTrue(any("Kern-Images" in x for x in image.transfer_problems(raw)))

    def test_readable_form_rejected(self):
        p = image.transfer_problems(image.bitrev(make_raw()))
        self.assertTrue(any("lesbaren Fassung" in x for x in p), p)

    def test_garbage(self):
        self.assertTrue(image.transfer_problems(b""))
        self.assertTrue(image.transfer_problems(b"\x00" * 0xBE00))


class KnownListTest(unittest.TestCase):
    def test_missing_file_gives_original_only(self):
        k = known.load(os.path.join(_setup.WORK_TMP, "gibt_es_nicht.json"))
        self.assertEqual(list(k), [known.ORIGINAL_SHA256])

    def test_shipped_file(self):
        k = known.load()
        self.assertIn(known.ORIGINAL_SHA256, k)
        self.assertEqual(k[known.ORIGINAL_SHA256]["rolle"], "original")

    def test_entries_and_errors(self):
        raw = make_raw(seed=7)
        with tmpdir() as d:
            p = os.path.join(d, "k.json")
            write_file(p, json.dumps({"images": [{"sha256": known.sha256(raw).upper(), "name": "S1",
                                                  "rolle": "stufe1"}]}).encode())
            k = known.load(p)
            self.assertEqual(known.lookup(raw, k)["rolle"], "stufe1")
            for bad in (b"{kaputt", b'{"bilder": []}', b'{"images": [{"sha256": "abc"}]}',
                        json.dumps({"images": [{"sha256": known.ORIGINAL_SHA256, "rolle": "stufe2"}]}).encode()):
                write_file(p, bad)
                with self.assertRaises(known.KnownListError):
                    known.load(p)

    def test_bom_accepted(self):   # W3
        raw = make_raw(seed=8)
        with tmpdir() as d:
            p = os.path.join(d, "k.json")
            body = json.dumps({"images": [{"sha256": known.sha256(raw), "name": "S1", "rolle": "stufe1"}]})
            write_file(p, b"\xef\xbb\xbf" + body.encode())
            self.assertEqual(known.lookup(raw, known.load(p))["rolle"], "stufe1")

    def test_role_original_reserved(self):   # W4
        raw = make_raw(seed=9)
        with tmpdir() as d:
            p = os.path.join(d, "k.json")
            write_file(p, json.dumps({"images": [{"sha256": known.sha256(raw), "rolle": "original"}]}).encode())
            with self.assertRaises(known.KnownListError):
                known.load(p)

    def test_shipped_stages_are_real_builds(self):
        k = known.load()
        for name in ("stage1/f1_stage1_raw.bin", "stage2/f1_stage2_raw.bin"):
            path = os.path.join(_setup.ROOT, "work", *name.split("/"))
            if os.path.exists(path):
                with open(path, "rb") as fh:
                    self.assertIsNotNone(known.lookup(fh.read(), k), name)

    def test_lookup_with_padding(self):
        raw = make_raw(seed=3)
        k = _setup.known_with(raw)
        e = known.lookup(raw[:0xBD84], k)
        self.assertTrue(e and e["ohne_auffuellung"])
        self.assertIsNone(known.lookup(make_raw(seed=4), k))
        self.assertIsNone(known.lookup(b"", k))


@unittest.skipUnless(os.path.exists(_setup.ORIGINAL_FULL) and os.path.exists(_setup.ORIGINAL_CUT),
                     "Original-Images fehlen")
class RealImagesTest(unittest.TestCase):
    def test_original_full(self):
        raw = read_file(_setup.ORIGINAL_FULL)
        self.assertEqual(known.sha256(raw), known.ORIGINAL_SHA256)
        self.assertEqual(image.transfer_problems(raw), [])
        self.assertEqual(known.lookup(raw, known.original_only())["rolle"], "original")

    def test_original_cut_is_original_plus_zeros(self):
        cut = read_file(_setup.ORIGINAL_CUT)
        self.assertEqual(len(cut), 0xBD84)
        self.assertTrue(image.transfer_problems(cut))                   # so nicht sendbar
        self.assertEqual(known.sha256(image.pad_to_file(cut)), known.ORIGINAL_SHA256)

    def test_stages_structurally_ok(self):
        for p in (_setup.STAGE1, _setup.STAGE2):
            if os.path.exists(p):
                self.assertEqual(image.transfer_problems(read_file(p)), [], p)


if __name__ == "__main__":
    unittest.main()
