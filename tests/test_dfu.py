import unittest

import _setup
from _setup import known_with, make_raw
from fakef1 import ERR_INVALID_PARAMETER, FakeF1
from f1 import dfu, image, known


def device(fake, sleeps=None, logs=None):
    return dfu.Device(fake, sleep=(sleeps.append if sleeps is not None else (lambda s: None)),
                      log=(logs.append if logs is not None else (lambda m: None)))


class ReadOnlyTest(unittest.TestCase):
    def test_info_six_bytes(self):
        f = FakeF1()
        d = device(f)
        i = d.info()
        self.assertEqual(len(i.raw), 6)                 # kf1usb liefert 6 statt 7 Byte
        self.assertFalse(i.in_dfu)
        d.enter_dfu()
        i = d.info()
        self.assertTrue(i.in_dfu)
        self.assertEqual(i.transfer_size, 64)
        self.assertEqual(d.state(), dfu.DFU_IDLE)

    def test_info_too_short(self):
        class Short:
            def ioctl(self, code, inb=b"", outlen=0):
                return True, 0, b"\x01\x07\xfa\x00\x40"
        with self.assertRaises(dfu.DfuError):
            device(Short()).info()

    def test_upload_needs_dfu_mode(self):
        f = FakeF1(upgrade=make_raw())
        with self.assertRaises(dfu.DfuError):
            device(f).upload()
        self.assertNotIn(dfu.UPLOAD, f.codes())

    def test_upload_full_image_ends_with_empty_block(self):
        raw = make_raw()
        f = FakeF1(upgrade=raw)
        d = device(f)
        d.enter_dfu()
        self.assertEqual(d.upload(), raw)
        ups = [i for c, i, _ in f.calls if c == dfu.UPLOAD]
        self.assertEqual(len(ups), 760 + 1)            # 0xBE00 / 64 = 760 volle Bloecke + leere Antwort
        self.assertEqual([int.from_bytes(i, "little") for i in ups], list(range(761)))

    def test_upload_only_image_part(self):
        """[V] Liefert der F1 nur Laenge + 4 Byte, erkennt die Whitelist das Original trotzdem."""
        raw = make_raw()
        f = FakeF1(upgrade=raw, upload_mode="image")
        d = device(f)
        d.enter_dfu()
        data = d.upload()
        self.assertEqual(len(data), 0xBD84)
        e = known.lookup(data, known_with(raw))
        self.assertTrue(e["ohne_auffuellung"])

    def test_upload_end_by_stall_after_complete_image(self):
        logs = []
        raw = make_raw()
        f = FakeF1(upgrade=raw, upload_mode="stall")
        d = device(f, logs=logs)
        d.enter_dfu()
        self.assertEqual(d.upload(), raw)
        self.assertTrue(any("als Ende gewertet" in m for m in logs))

    def test_upload_stall_in_the_middle_raises(self):
        f = FakeF1(upgrade=make_raw())
        d = device(f)
        d.enter_dfu()
        orig = f.ioctl

        def failing(code, inb=b"", outlen=0):
            if code == dfu.UPLOAD and int.from_bytes(inb[:2], "little") == 100:
                return False, 31, b""
            return orig(code, inb, outlen)
        f.ioctl = failing
        with self.assertRaises(dfu.DfuError):
            d.upload()

    def test_upload_limit(self):
        f = FakeF1(upgrade=make_raw(), upload_mode="endlos")
        d = device(f)
        d.enter_dfu()
        with self.assertRaises(dfu.DfuError) as cm:
            d.upload()
        self.assertIn("Grenze", str(cm.exception))
        self.assertLessEqual(f.codes().count(dfu.UPLOAD), dfu.UPLOAD_LIMIT // 64)

    def test_upload_without_upgrade_is_empty(self):
        f = FakeF1(upgrade=None)
        d = device(f)
        d.enter_dfu()
        self.assertEqual(d.upload(), b"")

    def test_error_hints(self):
        for e in (87, 31, 1167):
            self.assertIn(str(e), dfu.describe_error(e))
        self.assertIn("0x204", dfu.describe_error(87))
        self.assertEqual(dfu.describe_error(5), "Fehler 5")


class WriteGuardTest(unittest.TestCase):
    def setUp(self):
        self.raw = make_raw(seed=11)
        self.known = known_with(self.raw)

    def dfu_dev(self, **kw):
        f = FakeF1(**kw)
        d = device(f)
        d.enter_dfu()
        return f, d

    def test_download_needs_permission_and_sends_nothing(self):
        f, d = self.dfu_dev()
        n = len(f.calls)
        with self.assertRaises(dfu.WriteNotAllowed):
            d.download(self.raw, known=self.known)
        self.assertEqual(len(f.calls), n)

    def test_revert_needs_permission(self):
        f = FakeF1()
        with self.assertRaises(dfu.WriteNotAllowed):
            device(f).revert_factory()
        self.assertNotIn(dfu.REVERT, f.codes())

    def test_unknown_image_needs_extra_switch(self):
        f, d = self.dfu_dev()
        other = make_raw(seed=12)
        n = len(f.calls)
        with self.assertRaises(dfu.DfuError) as cm:
            d.download(other, allow_write=True, known=self.known)
        self.assertIn("Whitelist", str(cm.exception))
        self.assertEqual(len(f.calls), n)               # nicht einmal INFO
        d.download(other, allow_write=True, allow_unknown=True, known=self.known)
        self.assertEqual(f.upgrade, other)

    def test_bad_images_never_sent_even_with_unknown_switch(self):
        f, d = self.dfu_dev()
        bad = bytearray(self.raw)
        bad[500] ^= 1
        cases = [bytes(bad), make_raw(ids=((0x17CC, 0x1130), (0x17CC, 0x1132))), self.raw[:0xBD84],
                 self.raw + b"\x00" * 64, image.bitrev(self.raw), make_raw(length=0xBE80)]
        for c in cases:
            with self.assertRaises(dfu.DfuError):
                d.download(c, allow_write=True, allow_unknown=True, known=known_with(c))
        self.assertNotIn(dfu.DNLOAD, f.codes())

    def test_download_refused_in_runtime_mode(self):
        f = FakeF1()
        with self.assertRaises(dfu.DfuError):
            device(f).download(self.raw, allow_write=True, known=self.known)
        self.assertNotIn(dfu.DNLOAD, f.codes())

    def test_download_only_from_dfu_idle(self):
        f, d = self.dfu_dev()
        f.state = dfu.DNLOAD_IDLE
        with self.assertRaises(dfu.DfuError):
            d.download(self.raw, allow_write=True, known=self.known)
        self.assertNotIn(dfu.DNLOAD, f.codes())

    def test_unexpected_transfer_size_refused(self):
        f, d = self.dfu_dev(transfer_size=512)
        with self.assertRaises(dfu.DfuError) as cm:
            d.download(self.raw, allow_write=True, known=self.known)
        self.assertIn("wTransferSize", str(cm.exception))
        self.assertNotIn(dfu.DNLOAD, f.codes())

    def test_ctrl_c_prints_hint(self):
        logs = []
        f = FakeF1()
        d = device(f, logs=logs)
        d.enter_dfu()
        calls = {"n": 0}

        def sleep(_s):
            calls["n"] += 1
            if calls["n"] == 3:
                raise KeyboardInterrupt
        d.sleep = sleep
        with self.assertRaises(KeyboardInterrupt):
            d.download(self.raw, allow_write=True, known=self.known)
        self.assertTrue(any("unvollstaendig" in m for m in logs))


class BlockSequenceTest(unittest.TestCase):
    def test_split_blocks(self):
        b = dfu.split_blocks(b"\x01" * 0xBE00)
        self.assertEqual(len(b), 761)
        self.assertTrue(all(len(x) == 64 for x in b[:-1]))
        self.assertEqual(b[-1], b"")

    def test_buffer_layout(self):
        b = dfu.dnload_buffer(759, b"\xAA" * 64)
        self.assertEqual(len(b), 0x2004)
        self.assertEqual(b[:4], (759).to_bytes(2, "little") + b"\x40\x00")
        self.assertEqual(b[4:68], b"\xAA" * 64)
        self.assertEqual(set(b[68:]), {0})
        self.assertEqual(dfu.dnload_buffer(760, b"")[:4], b"\xf8\x02\x00\x00")

    def test_wire_sequence(self):
        raw = make_raw(seed=21)
        f = FakeF1()
        d = device(f)
        d.enter_dfu()
        start = len(f.calls)
        d.download(raw, allow_write=True, known=known_with(raw))
        dn = f.dnloads()
        self.assertEqual(len(dn), 761)
        self.assertEqual([b for b, _, _ in dn], list(range(761)))
        self.assertEqual([ln for _, ln, _ in dn], [64] * 760 + [0])
        self.assertTrue(all(len(buf) == dfu.DNLOAD_BUFFER for _, _, buf in dn))
        self.assertEqual(b"".join(buf[4:4 + ln] for _, ln, buf in dn), raw)
        # nach jedem DNLOAD mindestens ein GETSTATUS, bevor der naechste Block kommt
        seq = [c for c, _, _ in f.calls[start:] if c in (dfu.DNLOAD, dfu.GETSTATUS)]
        for i, c in enumerate(seq):
            if c == dfu.DNLOAD:
                self.assertEqual(seq[i + 1], dfu.GETSTATUS)
        self.assertEqual(f.upgrade, raw)

    def test_wrong_buffer_size_rejected_by_device(self):
        f = FakeF1()
        f.boot("dfu")
        ok, err, _ = f.ioctl(dfu.DNLOAD, b"\x00" * 68)
        self.assertEqual((ok, err), (False, ERR_INVALID_PARAMETER))

    def test_polling_uses_device_timeout_and_clamps(self):
        raw = make_raw()
        for poll, want in ((250, 0.25), (0x7FFFFF, 1.0), (0, 0.005)):
            sleeps = []
            f = FakeF1(poll_ms=poll, busy_polls=2)
            d = device(f, sleeps=sleeps)
            d.enter_dfu()
            d.download(raw, allow_write=True, known=known_with(raw))
            self.assertTrue(sleeps)
            self.assertTrue(all(s == want for s in sleeps), (poll, set(sleeps)))

    def test_interrupted_download(self):
        logs = []
        orig = make_raw(seed=1)
        new = make_raw(seed=2)
        f = FakeF1(upgrade=orig)
        f.fail_at_block = (10, 1167)
        d = device(f, logs=logs)
        d.enter_dfu()
        with self.assertRaises(dfu.DfuError) as cm:
            d.download(new, allow_write=True, known=known_with(new))
        self.assertIn("1167", str(cm.exception))
        self.assertTrue(any("Block 10" in m and "unvollstaendig" in m for m in logs))
        d.exit_dfu()
        self.assertEqual(f.running, "werk")             # Update-Kopie geloescht/ungueltig -> Werks-Image

    def test_device_status_error_aborts(self):
        raw = make_raw()
        f = FakeF1()
        f.status_error_at_block = 4
        d = device(f)
        d.enter_dfu()
        with self.assertRaises(dfu.DfuError) as cm:
            d.download(raw, allow_write=True, known=known_with(raw))
        self.assertIn("DFU-Status", str(cm.exception))
        self.assertEqual(f.codes().count(dfu.DNLOAD), 5)


class CycleTest(unittest.TestCase):
    def test_flash_stage_and_back_to_original(self):
        """Ablauf der Anleitung: Ist-Stand lesen, Stufe schreiben, kontrollieren, Original zurueck."""
        original, stage = make_raw(seed=1), make_raw(seed=2)
        kn = known_with(original, stage)
        f = FakeF1(upgrade=original)
        d = device(f)
        d.enter_dfu()
        self.assertTrue(d.info().in_dfu)
        self.assertEqual(d.upload(), original)          # Vortest: Ist-Stand = Original
        d.download(stage, allow_write=True, known=kn)
        self.assertEqual(d.upload(), b"")               # direkt danach 0 Byte (Z2-Verhalten)
        d.exit_dfu()
        self.assertTrue(d.info().in_dfu)                # erstes EXIT nach Download: wieder DFU (Z2-Verhalten)
        self.assertEqual(d.upload(), stage)
        d.exit_dfu()
        self.assertFalse(d.info().in_dfu)
        self.assertEqual(f.running, stage)
        d.enter_dfu()                                   # DFU-Eintritt mit neuem Image
        self.assertTrue(d.info().in_dfu)
        d.download(original, allow_write=True, known=kn)
        d.exit_dfu()
        self.assertEqual(d.upload(), original)
        d.exit_dfu()
        self.assertEqual(f.running, original)

    def test_revert_then_rewrite(self):
        original = make_raw(seed=1)
        f = FakeF1(upgrade=original)
        d = device(f)
        with self.assertRaises(dfu.DfuError):           # Laufzeitmodus: abgelehnt, nichts gesendet
            d.revert_factory(allow_write=True)
        self.assertNotIn(dfu.REVERT, f.codes())
        d.enter_dfu()
        self.assertTrue(d.info().in_dfu)
        d.revert_factory(allow_write=True)
        self.assertEqual(f.running, original)           # wirkt erst nach Neustart
        d.exit_dfu()
        self.assertEqual(f.running, "werk")
        self.assertFalse(d.info().in_dfu)
        d.enter_dfu()
        self.assertTrue(d.info().in_dfu)
        self.assertEqual(d.upload(), b"")               # keine Update-Kopie
        d.download(original, allow_write=True, known=known_with(original))
        d.exit_dfu()
        self.assertEqual(d.upload(), original)

    def test_clear_status_recovers(self):
        f = FakeF1()
        f.boot("dfu")
        f.state, f.status_code = dfu.DFU_ERROR, 0x0F
        d = device(f)
        d.clear_status()
        self.assertEqual(d.status().state, dfu.DFU_IDLE)


if __name__ == "__main__":
    unittest.main()
