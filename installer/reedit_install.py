"""Re:Edit mit dem Installer auf den Rechner bringen (es gibt kein eigenes Setup: der Firmware-Installer ist das
einzige Programm, das man herunterlaedt).

Der Installer traegt Re:Edit fertig in sich:
  Windows:  <RES>/reedit_app/ReEdit.exe                     (build_programs.py, PyInstaller --add-data)
  macOS:    Re-Connect F1 Installer.app/Contents/Resources/Re-Edit.app   (make_mac_app.py)
<RES> ist der Ressourcen-Ordner des Installers (siehe run_installer.py).

Ziel:
  Windows:  %LOCALAPPDATA%\\Programs\\Re-Connect F1\\ReEdit.exe, Verknuepfungen "Re-Edit" im Startmenue (Ordner
            "Re-Connect F1") und auf dem Desktop, Eintrag unter "Installierte Apps" (nur fuer den eigenen Benutzer,
            keine Adminrechte). Entfernen dort oder mit uninstall.cmd im Programmordner.
  macOS:    /Applications/Re-Edit.app (wenn beschreibbar, sonst ~/Applications). Entfernen: in den Papierkorb.
Die Daten (Dokumente/ReConnect-F1) gehoeren nicht dazu und bleiben immer erhalten.
"""
import os
import shutil
import subprocess
import sys

APP_DIR_NAME = "Re-Connect F1"
EXE = "ReEdit.exe"
MAC_APP = "Re-Edit.app"
LINK = "Re-Edit.lnk"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ReConnectF1.ReEdit"
NO_WINDOW = 0x08000000                                     # CREATE_NO_WINDOW (keine Konsole aufblitzen lassen)

TEXT = {
    "ok": ("Re:Edit ist installiert: %s", "Re:Edit is installed: %s"),
    "links": ("Verknüpfungen: Startmenü (Re-Connect F1 → Re-Edit) und Desktop",
              "Shortcuts: Start menu (Re-Connect F1 → Re-Edit) and desktop"),
    "nolinks": ("Verknüpfungen konnten nicht angelegt werden (%s). Re:Edit liegt trotzdem unter %s.",
                "Could not create shortcuts (%s). Re:Edit is still in %s."),
    "busy": ("Re:Edit läuft gerade. Bitte Re:Edit schließen und noch einmal versuchen.",
             "Re:Edit is running. Please close Re:Edit and try again."),
    "missing": ("Re:Edit ist in diesem Installer nicht enthalten (Start aus den Quellen: tools/reedit/reedit_start.py).",
                "Re:Edit is not included in this installer (from source: tools/reedit/reedit_start.py)."),
    "platform": ("Re:Edit kann hier nicht installiert werden (nur Windows und macOS). Start: tools/reedit/reedit_start.py",
                 "Re:Edit cannot be installed here (Windows and macOS only). Start: tools/reedit/reedit_start.py"),
    "fail": ("Re:Edit konnte nicht installiert werden: %s", "Re:Edit could not be installed: %s"),
}


def _t(key, lang, *a):
    s = TEXT[key][1 if lang else 0]
    return s % a if a else s


def res_dir():
    """<RES> = Ordner ueber installer/ (Quellbetrieb: der Projektordner)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def payload(res=None):
    """Pfad zur mitgelieferten ReEdit.exe bzw. Re-Edit.app oder None."""
    res = res or res_dir()
    for p in (os.path.join(res, "reedit_app", EXE),                       # Windows (PyInstaller)
              os.path.join(os.path.dirname(res), MAC_APP)):               # macOS: Contents/Resources/Re-Edit.app
        if os.path.exists(p):
            return p
    return None


# --------------------------------------------------------------------------------------------- Windows
def _known_folder(csidl, fallback):
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
            return buf.value
    except Exception:                                      # noqa: BLE001
        pass
    return fallback


def win_dirs():
    """(Programmordner, Startmenue-Ordner, Desktop)"""
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
    roaming = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    programs = _known_folder(0x02, os.path.join(roaming, "Microsoft", "Windows", "Start Menu", "Programs"))
    desktop = _known_folder(0x10, os.path.join(home, "Desktop"))
    return (os.path.join(local, "Programs", APP_DIR_NAME), os.path.join(programs, APP_DIR_NAME), desktop)


PS_LINK = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:F1_LNK); $s.TargetPath = $env:F1_TGT; "
           "$s.WorkingDirectory = $env:F1_WD; $s.IconLocation = $env:F1_TGT + ',0'; "
           "$s.Description = 'Re:Edit - MIDI editor for Re:Connect F1'; $s.Save()")


def _shortcut(lnk, target):
    env = dict(os.environ, F1_LNK=lnk, F1_TGT=target, F1_WD=os.path.dirname(target))
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-Command", PS_LINK], env=env, capture_output=True, text=True, encoding="oem",
                       errors="replace", timeout=60, creationflags=NO_WINDOW)     # PowerShell 5.1: OEM-Codepage
    if r.returncode != 0 or not os.path.isfile(lnk):
        raise OSError((r.stderr or r.stdout or "PowerShell %d" % r.returncode).strip()[:300])


def _uninstall_cmd(app_dir, menu_dir, desktop):
    # Pfade immer in Anfuehrungszeichen (schuetzt & | ^ im Benutzernamen), % verdoppelt (wird sonst auch dort ersetzt)
    q = lambda p: '"%s"' % p.replace("%", "%%")                                  # noqa: E731
    return "\r\n".join([
        "@echo off",
        "chcp 65001 >nul",
        "rem Re:Edit (Re:Connect F1) entfernen / remove. Die Daten in Dokumente\\ReConnect-F1 bleiben erhalten.",
        "taskkill /im %s /f >nul 2>&1" % EXE,
        "del /q %s >nul 2>&1" % q(os.path.join(menu_dir, LINK)),
        "rmdir %s >nul 2>&1" % q(menu_dir),
        "del /q %s >nul 2>&1" % q(os.path.join(desktop, LINK)),
        "reg delete \"HKCU\\%s\" /f >nul 2>&1" % UNINSTALL_KEY,
        "cd /d \"%TEMP%\"",
        # eigener Ordner erst nach dem Ende dieser Datei (ping statt timeout: laeuft auch ohne Konsole)
        # (^> und ^& gehoeren zum zweiten cmd; keine verschachtelten Anfuehrungszeichen um den Pfad)
        "start \"\" /b cmd /c ping -n 3 127.0.0.1 ^>nul ^& rmdir /s /q %s" % q(app_dir),
        "",
    ])


def _register(app_dir, exe, size):
    import winreg
    k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import reconnect_f1_installer as zi                                     # Version an einer Stelle
        vals = {
            "DisplayName": "Re:Edit (Re:Connect F1)",
            "DisplayVersion": zi.VERSION,
            "Publisher": "AdTurntables",
            "DisplayIcon": exe,
            "InstallLocation": app_dir,
            "UninstallString": 'cmd.exe /c ""%s""' % os.path.join(app_dir, "uninstall.cmd"),
            "URLInfoAbout": "https://github.com/AdTurntables/F1-ReConnect",
        }
        for name, v in vals.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, v)
        for name in ("NoModify", "NoRepair"):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, max(1, size // 1024))
    finally:
        winreg.CloseKey(k)


def _copy_licenses(res, dst):
    out = os.path.join(dst, "licenses")
    os.makedirs(out, exist_ok=True)
    for name, target in (("LICENSE", "LICENSE.txt"), ("THIRD_PARTY_NOTICES.txt", "THIRD_PARTY_NOTICES.txt")):
        p = os.path.join(res, name)
        if os.path.isfile(p):
            shutil.copyfile(p, os.path.join(dst, target))
    lic = os.path.join(res, "installer", "licenses")
    if os.path.isdir(lic):
        for name in os.listdir(lic):
            shutil.copyfile(os.path.join(lic, name), os.path.join(out, name))


# Fruehere Testfassung mit eigenem Setup (Inno Setup, gleicher Ordner und Startmenue-Ordner): wird vorher still
# entfernt, damit nichts doppelt ist und ihre Deinstallation spaeter nicht das neue Re:Edit loescht.
OLD_SETUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{E28C5713-48F8-4BF7-81E8-E6C9BB392B7D}_is1"


def remove_old_setup(app_dir, wait=60.0):
    """Altes Setup deinstallieren, falls vorhanden. Rueckgabe True, wenn eins gefunden wurde."""
    import time
    import winreg
    unins = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, OLD_SETUP_KEY) as k:
            unins = winreg.QueryValueEx(k, "UninstallString")[0].strip().strip('"')
    except OSError:
        cand = os.path.join(app_dir, "unins000.exe")
        unins = cand if os.path.isfile(cand) else None
    if not unins or not os.path.isfile(unins):
        return False
    subprocess.run([unins, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=120, creationflags=NO_WINDOW)
    end = time.time() + wait                     # Inno startet eine Kopie im Temp-Ordner und kehrt sofort zurueck
    while time.time() < end and os.path.exists(unins):
        time.sleep(0.5)
    return True


def install_windows(src, res, lang, app_dir=None, shortcuts=True):
    own = app_dir is None
    std_dir, menu_dir, desktop = win_dirs()
    app_dir = app_dir or std_dir
    if own:
        try:
            remove_old_setup(app_dir)
        except (OSError, subprocess.SubprocessError):
            pass
    os.makedirs(app_dir, exist_ok=True)
    exe = os.path.join(app_dir, EXE)
    tmp = exe + ".new"
    shutil.copyfile(src, tmp)
    try:
        os.replace(tmp, exe)
    except PermissionError:
        os.remove(tmp)
        raise OSError(_t("busy", lang))
    _copy_licenses(res, app_dir)
    lines = [_t("ok", lang, exe)]
    if own:
        with open(os.path.join(app_dir, "uninstall.cmd"), "w", encoding="utf-8", newline="") as fh:
            fh.write(_uninstall_cmd(app_dir, menu_dir, desktop))
        try:
            _register(app_dir, exe, os.path.getsize(exe))
        except OSError:
            pass
    if shortcuts:
        try:
            os.makedirs(menu_dir, exist_ok=True)
            _shortcut(os.path.join(menu_dir, LINK), exe)
            _shortcut(os.path.join(desktop, LINK), exe)
            lines.append(_t("links", lang))
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            lines.append(_t("nolinks", lang, e, app_dir))
    return exe, lines


# --------------------------------------------------------------------------------------------- macOS
MAC_DIRS = ("/Applications", os.path.join(os.path.expanduser("~"), "Applications"))


def _swap(tmp, dst):
    """Neue App an ihren Platz; die alte erst beiseite, bei einem Fehler zurueck (nie ohne App zuruecklassen)."""
    old = dst + ".alt"
    if os.path.exists(old):
        shutil.rmtree(old, ignore_errors=True)
    if os.path.exists(dst):
        os.rename(dst, old)                     # scheitert ohne Schaden, wenn die alte App nicht uns gehoert
    try:
        os.rename(tmp, dst)
    except OSError:
        if os.path.exists(old):
            os.rename(old, dst)
        raise
    shutil.rmtree(old, ignore_errors=True)


def _install_mac_into(src, app_dir):
    os.makedirs(app_dir, exist_ok=True)
    dst = os.path.join(app_dir, MAC_APP)
    tmp = dst + ".neu"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    try:
        subprocess.run(["ditto", src, tmp], check=True, timeout=300)
        # Der Installer selbst wurde schon geoeffnet und bestaetigt; die mitgebrachte Re-Edit.app soll nicht ein
        # zweites Mal als "aus dem Internet geladen" gesperrt werden.
        subprocess.run(["xattr", "-dr", "com.apple.quarantine", tmp], capture_output=True, timeout=120)
        _swap(tmp, dst)
    finally:
        if os.path.exists(tmp):
            shutil.rmtree(tmp, ignore_errors=True)
    return dst


def install_mac(src, lang, app_dir=None):
    """Nach /Applications; geht das nicht (kein Schreibrecht, alte App eines anderen Benutzers): ~/Applications."""
    err = None
    for d in ([app_dir] if app_dir else MAC_DIRS):
        try:
            dst = _install_mac_into(src, d)
        except (OSError, subprocess.SubprocessError) as e:
            err = e
            continue
        return dst, [_t("ok", lang, dst)]
    raise err


# --------------------------------------------------------------------------------------------- gemeinsam
def install(lang=0, target_dir=None, shortcuts=True, res=None, platform=None):
    """Re:Edit installieren. Rueckgabe (ok, Pfad oder None, [Textzeilen]). target_dir: anderer Ordner (Tests) -
    dann ohne Eintrag unter 'Installierte Apps'."""
    platform = platform or sys.platform
    res = res or res_dir()
    if platform not in ("win32", "darwin"):
        return False, None, [_t("platform", lang)]
    src = payload(res)
    if not src:
        return False, None, [_t("missing", lang)]
    try:
        if platform == "win32":
            path, lines = install_windows(src, res, lang, target_dir, shortcuts and target_dir is None)
        else:
            path, lines = install_mac(src, lang, target_dir)
    except (OSError, subprocess.SubprocessError) as e:
        return False, None, [_t("fail", lang, e)]
    return True, path, lines


def launch(path):
    """Installiertes Re:Edit starten."""
    if sys.platform == "win32":
        os.startfile(path)                                 # noqa: S606 - eigenes Programm
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        raise OSError(path)
