"""Tests fuer installer/reedit_install.py: der Installer legt den mitgebrachten Editor Re:Edit auf den Rechner.

Ohne echtes Programm: ein kleiner Ersatz fuer ReEdit.exe bzw. Re-Edit.app in einem nachgebauten <RES>. Verknuepfungen,
Eintrag unter "Installierte Apps" und /Applications prueft GitHub Actions (release.yml) am fertigen Installer.
"""
import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import _setup

sys.path.insert(0, os.path.join(_setup.ROOT, "installer"))
import reedit_install as ri  # noqa: E402
import reconnect_f1_installer as zi  # noqa: E402


class ReEditInstallTest(unittest.TestCase):
    def setUp(self):
        self._td = _setup.tmpdir()
        self.tmp = self._td.name
        self.res = os.path.join(self.tmp, "Resources", "app")          # <RES> wie in der Mac-App
        os.makedirs(os.path.join(self.res, "installer", "licenses"))
        for name, text in (("LICENSE", "MIT"), ("THIRD_PARTY_NOTICES.txt", "notices"),
                           (os.path.join("installer", "licenses", "LGPL-2.1.txt"), "lgpl")):
            with open(os.path.join(self.res, name), "w", encoding="utf-8") as fh:
                fh.write(text)
        self.dest = os.path.join(self.tmp, "ziel")

    def tearDown(self):
        self._td.cleanup()

    def fake_exe(self, data=b"MZ-reedit"):
        d = os.path.join(self.res, "reedit_app")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, ri.EXE), "wb") as fh:
            fh.write(data)

    def test_payload_windows_and_mac(self):
        self.assertIsNone(ri.payload(self.res))
        app = os.path.join(os.path.dirname(self.res), ri.MAC_APP)       # Contents/Resources/Re-Edit.app
        os.makedirs(app)
        self.assertEqual(ri.payload(self.res), app)
        self.fake_exe()
        self.assertEqual(ri.payload(self.res), os.path.join(self.res, "reedit_app", ri.EXE))

    def test_missing_payload(self):
        ok, path, lines = ri.install(0, self.dest, res=self.res, platform="win32")
        self.assertFalse(ok)
        self.assertIsNone(path)
        self.assertIn("nicht enthalten", lines[0])
        self.assertFalse(os.path.exists(self.dest))

    def test_other_platform(self):
        self.fake_exe()
        ok, _p, lines = ri.install(1, self.dest, res=self.res, platform="linux")
        self.assertFalse(ok)
        self.assertIn("Windows and macOS only", lines[0])

    def test_windows_into_folder(self):
        """Mit eigenem Zielordner: Programm + Lizenzen, keine Verknuepfungen, kein Registry-Eintrag."""
        self.fake_exe(b"v1")
        with mock.patch.object(ri, "_shortcut") as sc, mock.patch.object(ri, "_register") as reg:
            ok, path, lines = ri.install(1, self.dest, res=self.res, platform="win32")
            self.assertTrue(ok, lines)
            sc.assert_not_called()
            reg.assert_not_called()
        self.assertEqual(path, os.path.join(self.dest, ri.EXE))
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), b"v1")
        for f in ("LICENSE.txt", "THIRD_PARTY_NOTICES.txt", os.path.join("licenses", "LGPL-2.1.txt")):
            self.assertTrue(os.path.isfile(os.path.join(self.dest, f)), f)
        self.fake_exe(b"v2")                                            # erneut: ersetzt das Programm
        ok, path, _ = ri.install(1, self.dest, res=self.res, platform="win32")
        self.assertTrue(ok)
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), b"v2")
        self.assertFalse(os.path.exists(path + ".new"))

    def test_windows_busy(self):
        """Laeuft Re:Edit (Datei gesperrt), kommt ein verstaendlicher Hinweis und nichts bleibt halb liegen."""
        self.fake_exe()
        with mock.patch.object(ri.os, "replace", side_effect=PermissionError("gesperrt")):
            ok, _p, lines = ri.install(0, self.dest, res=self.res, platform="win32")
        self.assertFalse(ok)
        self.assertIn("schließen", lines[0])
        self.assertFalse(os.path.exists(os.path.join(self.dest, ri.EXE + ".new")))

    def test_uninstall_script(self):
        text = ri._uninstall_cmd(r"C:\U\AppData\Local\Programs\Re-Connect F1", r"C:\U\Start Menu\Re-Connect F1",
                                 r"C:\U\Desktop")
        self.assertIn("\r\n", text)
        self.assertIn(r'del /q "C:\U\Desktop\Re-Edit.lnk"', text)
        self.assertIn(r'rmdir /s /q "C:\U\AppData\Local\Programs\Re-Connect F1"', text)
        self.assertIn(ri.UNINSTALL_KEY, text)
        self.assertNotIn("Documents", text)                             # Daten bleiben

    def test_cli_reedit_command(self):
        """--cli reedit braucht weder F1 noch NI-Datei."""
        out = io.StringIO()
        self.addCleanup(setattr, zi, "LANG", zi.LANG)                   # main() setzt die Sprache global
        with mock.patch.object(ri, "install", return_value=(True, "X", ["Re:Edit is installed: X"])) as inst, \
                redirect_stdout(out):
            rc = zi.main(["--cli", "reedit", "--lang", "en", "--reedit-dir", self.dest])
        self.assertEqual(rc, 0)
        inst.assert_called_once_with(1, self.dest)
        self.assertIn("Re:Edit is installed", out.getvalue())

    def test_cli_install_skips_reedit_from_source(self):
        """Im Quellbetrieb (kein mitgebrachtes Re:Edit) bleibt die Ausgabe des Installers unveraendert."""
        with mock.patch.object(ri, "payload", return_value=None), mock.patch.object(ri, "install") as inst:
            self.assertTrue(zi.install_reedit(skip_missing=True))
            inst.assert_not_called()


if __name__ == "__main__":
    unittest.main()
