"""Tests fuer den Installer (installer/reconnect_f1_installer.py) gegen den simulierten F1 (tests/fakef1.py).

  python -I -m unittest discover -s tests
Ohne NI-Daten: Original und Ziel sind synthetische F1-Images; die Hashes werden im Test gesetzt.
"""
import io
import os
import sys
import unittest
from contextlib import redirect_stdout

import _setup
from fakef1 import FakeF1

sys.path.insert(0, os.path.join(_setup.ROOT, "installer"))
import reconnect_f1_installer as zi  # noqa: E402

ORIG = _setup.make_raw(seed=11)
TARGET = _setup.make_raw(seed=22)
OTHER = _setup.make_raw(seed=33)


def answers(*vals):
    it = iter(vals)

    def ask(prompt, key=None):
        return next(it)
    return ask


class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = _setup.tmpdir()
        self.dev = FakeF1(poll_ms=0)
        self.out = io.StringIO()
        self.orig_sha = zi.known.ORIGINAL_SHA256

    def tearDown(self):
        zi.known.ORIGINAL_SHA256 = self.orig_sha
        self.tmp.cleanup()

    def make(self, *ask):
        i = zi.Installer(opener=lambda: self.dev, backup_dir=self.tmp.name, ask=answers(*ask),
                         sleep=lambda s: None, poll=0.01)
        i.orig, i.target, i.target_sha = ORIG, TARGET, zi.known.sha256(TARGET)
        zi.known.ORIGINAL_SHA256 = zi.known.sha256(ORIG)
        return i

    def run_q(self, fn, *a):
        with redirect_stdout(self.out):
            return fn(*a)

    def test_check_factory_only(self):
        i = self.make()
        kind, _t, img = self.run_q(i.check)
        self.assertEqual((kind, img), ("werk", b""))
        self.assertEqual(i.backups(), [])
        self.assertEqual(self.dev.mode, "runtime")

    def test_check_ni_copy_makes_backup(self):
        self.dev.upgrade = ORIG
        self.dev.boot("runtime")
        i = self.make()
        kind, _t, _img = self.run_q(i.check)
        self.assertEqual(kind, "ni")
        self.assertEqual(len(i.backups()), 1)
        self.assertEqual(_setup.read_file(i.backups()[0]), ORIG)
        self.run_q(i.check)                               # gleiches Backup nicht doppelt
        self.assertEqual(len(i.backups()), 1)

    def test_install_from_factory(self):
        i = self.make("I understand", "JA")
        self.assertTrue(self.run_q(i.install))
        self.assertEqual(self.dev.upgrade, TARGET)
        self.assertEqual(self.dev.mode, "runtime")
        self.assertEqual(self.dev.running, TARGET)

    def test_install_needs_disclaimer_and_yes(self):
        for ask in (("nein",), ("I UNDERSTAND", "nein")):
            dev = self.dev
            i = self.make(*ask)
            self.assertFalse(self.run_q(i.install))
            self.assertIsNone(dev.upgrade)
            self.assertFalse(dev.dnloads())
            self.assertEqual(dev.mode, "runtime")

    def test_unknown_is_refused(self):
        self.dev.upgrade = OTHER
        self.dev.boot("runtime")
        i = self.make()
        self.assertFalse(self.run_q(i.install))
        self.assertFalse(self.dev.dnloads())
        self.assertEqual(self.dev.upgrade, OTHER)
        self.assertEqual(len(i.backups()), 1)              # auch Unbekanntes wird gesichert

    def test_already_installed(self):
        self.dev.upgrade = TARGET
        self.dev.boot("runtime")
        i = self.make()
        self.assertTrue(self.run_q(i.install))
        self.assertFalse(self.dev.dnloads())

    def test_verify_mismatch_restores_backup(self):
        self.dev.upgrade = ORIG
        self.dev.boot("runtime")
        i = self.make("I UNDERSTAND", "JA")
        real = i.write_and_verify
        calls = []

        def flaky(raw, kn):
            calls.append(raw)
            if len(calls) == 1:
                real(raw, kn)
                return False                              # Kontrolle "weicht ab"
            return real(raw, kn)
        i.write_and_verify = flaky
        self.assertFalse(self.run_q(i.install))
        self.assertEqual(calls, [TARGET, ORIG])
        self.assertEqual(self.dev.upgrade, ORIG)

    def test_write_error_from_factory_reverts(self):
        self.dev.fail_at_block = (100, 31)
        i = self.make("I UNDERSTAND", "JA")
        self.assertFalse(self.run_q(i.install))
        self.assertIsNone(self.dev.upgrade)                # Werks-Firmware laeuft
        self.assertEqual(self.dev.running, "werk")

    def test_restore_factory(self):
        self.dev.upgrade = TARGET
        self.dev.boot("runtime")
        i = self.make("w", "JA")
        self.assertTrue(self.run_q(i.restore))
        self.assertIsNone(self.dev.upgrade)
        self.assertEqual(self.dev.mode, "runtime")
        self.assertEqual(len(i.backups()), 1)              # Stand davor gesichert

    def test_restore_backup_file(self):
        self.dev.upgrade = ORIG
        self.dev.boot("runtime")
        i = self.make()
        self.run_q(i.check)
        bk = i.backups()[0]
        self.dev.upgrade = TARGET
        self.dev.boot("runtime")
        i.ask = answers("JA")
        self.assertTrue(self.run_q(i.restore, bk))
        self.assertEqual(self.dev.upgrade, ORIG)

    def test_restore_rejects_unknown_file(self):
        p = os.path.join(self.tmp.name, "x.f1backup")
        _setup.write_file(p, OTHER)
        i = self.make()
        self.assertFalse(self.run_q(i.restore, p))
        self.assertFalse(self.dev.dnloads())

    def test_cli_main_install(self):
        old = zi.LANG
        try:
            env_dir = self.tmp.name
            ins = []
            orig_init = zi.Installer.__init__

            def init(s, *a, **k):
                orig_init(s, *a, **k)
                s.orig, s.target, s.target_sha = ORIG, TARGET, zi.known.sha256(TARGET)
                s.sleep, s.poll = (lambda x: None), 0.01
                ins.append(s)
            zi.Installer.__init__ = init
            try:
                with redirect_stdout(self.out):
                    rc = zi.main(["--lang", "en", "--backup-dir", env_dir, "install"], opener=lambda: self.dev,
                                 ask=answers("I UNDERSTAND", "YES"))
            finally:
                zi.Installer.__init__ = orig_init
            self.assertEqual(rc, 0)
            self.assertEqual(self.dev.upgrade, TARGET)
        finally:
            zi.LANG = old


if __name__ == "__main__":
    unittest.main()
