"""Fenster des Re:Connect-F1-Installers (tkinter).

Schritte: Sprache -> Willkommen -> Hinweis (muss bestaetigt werden) -> NI-Firmware -> Geraet pruefen -> Installieren
(Firmware auf den F1 und, wenn angehakt, der Editor Re:Edit auf den Rechner: reedit_install.py) -> Fertig. Dazu "Wiederherstellen ..." (NIs Werks-Firmware oder ein Backup). Die Arbeit macht die getestete Klasse
Installer aus reconnect_f1_installer.py in einem eigenen Thread; Ausgaben und Fortschritt kommen ueber eine
Warteschlange zurueck.
"""
import colorsys
import os
import queue
import sys
import threading

try:
    import tkinter as tk
    from tkinter import ttk, filedialog
    import tkinter.font as tkfont
except Exception:                                   # noqa: BLE001 - ohne tkinter: Textmenue
    tk = None

BG, PANEL, PANEL2, LINE, TEXT, MUTE, ACC, ACC2, OK, BAD = (
    "#e9ecf1", "#ffffff", "#f4f6f9", "#dde2e9", "#1c2028", "#566070", "#f06a00", "#c65600", "#1fa45d", "#d63c3c")

G = {
    "steps": (["Sprache", "Willkommen", "Hinweis", "NI-Firmware", "Gerät prüfen", "Installieren", "Fertig"],
              ["Language", "Welcome", "Notice", "NI firmware", "Check device", "Install", "Done"]),
    "lang_title": "Language  ·  Sprache",
    "lang_sub": "Choose the language for the installer.\nWähle die Sprache für den Installer.",
    "yes": ("Ja", "Yes"), "no": ("Nein", "No"), "ok": ("OK", "OK"),
    "back": ("< Zurück", "< Back"), "next": ("Weiter >", "Next >"), "cancel": ("Abbrechen", "Cancel"),
    "close": ("Schließen", "Close"), "restore": ("Wiederherstellen …", "Restore …"),
    "welcome_sub": ("Der Traktor Kontrol F1 als frei belegbarer USB-MIDI-Controller – auch am iPad, ohne Treiber.",
                    "The Traktor Kontrol F1 as a freely mappable USB MIDI controller – also on the iPad, no drivers."),
    "welcome_body": ("Dieser Assistent bringt die Firmware %s auf deinen F1: Standard-USB-MIDI (class compliant), "
                     "SHIFT-Ebene, Umschalter, lokales LED-Licht und vier Pad-Bänke (SHIFT + Encoder). "
                     "Die Belegung änderst du mit dem Editor Re:Edit.\n\n"
                     "Vorher wird geprüft, ob dein Gerät passt, und die Firmware im F1 wird gesichert. "
                     "NIs Werks-Firmware bleibt immer im F1 und lässt sich jederzeit wieder aktivieren.",
                     "This wizard puts the %s firmware on your F1: standard USB MIDI (class compliant), "
                     "SHIFT layer, toggles, local LED feedback and four pad banks (SHIFT + encoder). "
                     "You change the mapping with the Re:Edit editor.\n\n"
                     "It first checks that your device is suitable and backs up the firmware in the F1. "
                     "NI's factory firmware always stays in the F1 and can be re-activated at any time."),
    "needs": ("Bitte vorbereiten", "Before you start"),
    "needs_list": (["Traktor Kontrol F1 (MK1) mit NI-Firmware",
                    "NIs „Device Updater“ (z. B. DeviceUpdater_170_PC.zip) von native-instruments.com, "
                    "in „Downloads“ oder neben diesem Programm",
                    "Treiber „Traktor Kontrol F1“ von Native Instruments installiert",
                    "USB-Kabel direkt am Computer, kein Hub; Traktor und Controller Editor geschlossen"],
                   ["Traktor Kontrol F1 (MK1) with NI firmware",
                    "NI's “Device Updater” (e.g. DeviceUpdater_170_PC.zip) from native-instruments.com, "
                    "in “Downloads” or next to this program",
                    "Native Instruments “Traktor Kontrol F1” driver installed",
                    "USB cable directly to the computer, no hub; Traktor and Controller Editor closed"]),
    "notice_title": ("Bitte lesen", "Please read"),
    "agree": ("Ich habe diesen Hinweis gelesen und verstanden. Ich benutze %s vollständig auf eigene Gefahr.",
              "I have read and understood this notice. I use %s entirely at my own risk."),
    "ni_title": ("NI-Firmware", "NI firmware"),
    "ni_sub": ("Die Firmware wird aus NIs eigenem Device Updater gebaut. Dieses Programm enthält keinen Code von "
               "Native Instruments, nur die eigenen Änderungen. Die Datei wird nur gelesen.",
               "The firmware is built from NI's own Device Updater. This program contains no Native Instruments "
               "code, only its own changes. The file is only read."),
    "ni_search": ("Suche …", "Searching …"),
    "ni_pick": ("Datei wählen …", "Choose file …"),
    "ni_ok": ("Gefunden und geprüft:", "Found and verified:"),
    "ni_bad": ("Nicht gefunden.", "Not found."),
    "check_title": ("Gerät prüfen", "Check device"),
    "check_sub": ("Der F1 startet kurz in den Update-Modus. Seine Firmware wird zweimal gelesen, automatisch als "
                  "Backup gespeichert und erkannt. Auf den F1 wird nichts geschrieben.",
                  "The F1 briefly restarts into update mode. Its firmware is read twice, saved automatically as a "
                  "backup and identified. Nothing is written to the F1."),
    "check_go": ("Prüfen", "Check"), "check_again": ("Erneut prüfen", "Check again"),
    "running": ("Bitte warten …", "Please wait …"),
    "res_ok": ("Dein F1 ist geeignet.", "Your F1 is suitable."),
    "res_done": ("%s ist schon installiert.", "%s is already installed."),
    "res_map": ("%s ist installiert (eigene Belegung). Neu installieren setzt die Standardbelegung.",
                "%s is installed (own mapping). Installing again sets the default mapping."),
    "res_no": ("Unbekannte Firmware im F1. Es wird nichts geschrieben.", "Unknown firmware in the F1. Nothing will be written."),
    "res_err": ("Prüfung nicht möglich. Details siehe unten.", "Check not possible. See details below."),
    "backup_dir": ("Backups: %s", "Backups: %s"),
    "inst_title": ("Installieren", "Install"),
    "inst_warn": ("Während des Schreibens (etwa 20 Sekunden) das USB-Kabel nicht trennen. Danach startet der F1 neu, "
                  "die Firmware wird zur Kontrolle zurückgelesen. Weicht etwas ab, wird automatisch zurückgespielt.",
                  "Do not unplug the USB cable while writing (about 20 seconds). The F1 then restarts and the "
                  "firmware is read back for verification. On any mismatch the previous state is restored automatically."),
    "inst_go": ("Jetzt installieren", "Install now"),
    "inst_confirm": ("%s jetzt auf den F1 schreiben?", "Write %s to the F1 now?"),
    "inst_map": ("Deine eigene Belegung im F1 wird durch die Standardbelegung ersetzt (sie ist im Backup). Weiter?",
                 "Your own mapping in the F1 will be replaced by the default mapping (it is in the backup). Continue?"),
    "inst_ok": ("Installiert und geprüft.", "Installed and verified."),
    "inst_bad": ("Nicht installiert. Details siehe unten.", "Not installed. See details below."),
    "done_title": ("Fertig", "Done"),
    "done_body": ("%s läuft. Der F1 meldet sich jetzt als USB-MIDI-Gerät – am iPad (mit Kamera-Adapter), am Mac und "
                  "unter Windows.\n\n"
                  "• Belegung ändern: mit dem Editor Re:Edit\n"
                  "• Pad-Bänke: SHIFT gedrückt halten und den Encoder drehen (Anzeige b1 … b4)\n"
                  "• Windows: Fehlt der MIDI-Port, den F1 kurz abziehen oder den Dienst „midisrv“ neu starten\n"
                  "• Zurück zu NIs Firmware: „Wiederherstellen …“",
                  "%s is running. The F1 now shows up as a USB MIDI device – on the iPad (with camera adapter), on the "
                  "Mac and on Windows.\n\n"
                  "• Change the mapping: with the Re:Edit editor\n"
                  "• Pad banks: hold SHIFT and turn the encoder (display b1 … b4)\n"
                  "• Windows: if the MIDI port is missing, unplug the F1 briefly or restart the “midisrv” service\n"
                  "• Back to NI's firmware: “Restore …”"),
    "reedit_opt": ("Editor Re:Edit mit installieren (Startmenü und Desktop)",
                   "Also install the Re:Edit editor (Start menu and desktop)"),
    "reedit_run": ("Re:Edit wird installiert …", "Installing Re:Edit …"),
    "reedit_open": ("Re:Edit öffnen", "Open Re:Edit"),
    "reedit_again": ("Re:Edit installieren", "Install Re:Edit"),
    "rs_title": ("Wiederherstellen", "Restore"),
    "rs_sub": ("Vorher wird der aktuelle Stand im F1 gesichert.", "The current state of the F1 is backed up first."),
    "rs_factory": ("NIs Werks-Firmware aktivieren", "Activate NI's factory firmware"),
    "rs_factory_sub": ("Löscht die Update-Kopie. Das Werks-Image im F1 wurde nie verändert.",
                       "Deletes the update copy. The factory image in the F1 was never changed."),
    "rs_file": ("Backup-Datei zurückspielen …", "Write back a backup file …"),
    "rs_confirm_f": ("NIs Werks-Firmware jetzt aktivieren?", "Activate NI's factory firmware now?"),
    "rs_confirm_b": ("Dieses Backup jetzt in den F1 schreiben?\n%s", "Write this backup to the F1 now?\n%s"),
    "rs_ok": ("Wiederhergestellt.", "Restored."), "rs_bad": ("Nicht wiederhergestellt. Details im Protokoll.",
                                                              "Not restored. See the log."),
    "busy": ("Bitte warten, bis der Vorgang fertig ist.", "Please wait until the operation has finished."),
    "footer": ("Privates Hobby-Projekt, nicht von Native Instruments. Keine Gewähr.",
               "Private hobby project, not by Native Instruments. No warranty."),
}


def disclaimer_paragraphs(text):
    """Den Hinweis aus dem Textmenue (feste Zeilen, ===-Rahmen) als Ueberschrift + Absaetze/Punkte."""
    blocks, cur = [], []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or set(ln) == {"="}:
            if cur:
                blocks.append(cur)
                cur = []
            continue
        cur.append(ln)
    if cur:
        blocks.append(cur)
    head, paras = blocks[0][0], []
    for blk in blocks[1:]:
        start = True
        for ln in blk:
            if start or ln.startswith("- "):
                paras.append("•  " + ln[2:] if ln.startswith("- ") else ln)
                start = False
            else:
                paras[-1] += " " + ln
    return head, paras


MAC_TEXTS = {
    "driver": ("macOS/Linux: kein NI-Treiber nötig – der Zugriff über libusb ist experimentell und am Gerät noch "
               "nicht getestet",
               "macOS/Linux: no NI driver needed – access via libusb is experimental and not yet tested on the device"),
    "win_midi": ("• Windows: Fehlt der MIDI-Port, den F1 kurz abziehen oder den Dienst „midisrv“ neu starten\n",
                 "• Windows: if the MIDI port is missing, unplug the F1 briefly or restart the “midisrv” service\n"),
    "reedit_opt": ("Editor Re:Edit mit installieren (Ordner Programme)",
                   "Also install the Re:Edit editor (Applications folder)"),
    "mac_midi": ("• macOS: Der F1 erscheint in „Audio-MIDI-Setup“; fehlt er, den F1 kurz abziehen\n",
                 "• macOS: the F1 shows up in “Audio MIDI Setup”; if it is missing, unplug the F1 briefly\n"),
}


def platform_texts(platform=None):
    """Texte ausserhalb von Windows anpassen: kein NI-Treiber (libusb, experimentell), MIDI-Hinweis fuer macOS."""
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return
    for L in (0, 1):
        G["needs_list"][L][2] = MAC_TEXTS["driver"][L]
    if platform == "darwin":
        G["reedit_opt"] = MAC_TEXTS["reedit_opt"]
    G["done_body"] = tuple(b.replace(MAC_TEXTS["win_midi"][L], MAC_TEXTS["mac_midi"][L] if platform == "darwin" else "")
                           for L, b in enumerate(G["done_body"]))


platform_texts()


def reedit_available():
    """Bringt dieses Installer-Programm Re:Edit mit (reedit_install.py)? Aus den Quellen bzw. unter Linux: nein."""
    try:
        import reedit_install
        return sys.platform in ("win32", "darwin") and reedit_install.payload() is not None
    except Exception:                               # noqa: BLE001
        return False


def dpi_aware():
    """Windows: scharfe Schrift bei Skalierung > 100 %."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:                           # noqa: BLE001
            pass


def available():
    if tk is None:
        return False
    try:
        r = tk.Tk()
        r.withdraw()
        r.destroy()
        return True
    except Exception:                               # noqa: BLE001
        return False


class _QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s:
            self.q.put(("log", s))

    def flush(self):
        pass


def make_ask(zi, holder):
    """ask() fuer den Installer im Fenster: Entscheidungen fallen vorher im Fenster, hier nur nach Schluessel."""
    def ask(prompt, key=None):
        a = holder.answers
        if key == "disclaimer":
            return zi.DISCLAIMER_WORD if a.get("disclaimer") else "-"
        if key in ("confirm", "confirm_mapping"):
            return zi.t("yes_word") if a.get(key) else "-"
        if key == "pick":
            return a.get("pick", "-")
        return "-"
    ask.keyed = True
    return ask


class App:
    def __init__(self, zi, backup_dir, updater, intro, opener=None):
        self.zi = zi
        self.L = zi.LANG
        self.q = queue.Queue()
        self.busy = False
        self.accepted = None
        self.kind = None
        self.answers = {}
        self.page = 0
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("%s – Installer %s" % (zi.PRODUCT, zi.VERSION))
        self.root.configure(bg=BG)
        self.k = max(1.0, self.root.winfo_fpixels("1i") / 96.0)      # Windows-Skalierung (DPI-fest)
        self.root.geometry("%dx%d" % (self.px(880), self.px(620)))
        self.root.minsize(self.px(800), self.px(580))
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        fams = set(tkfont.families())
        self.font = next((f for f in ("Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Helvetica Neue", "Arial")
                          if f in fams), "TkDefaultFont")
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("R.Horizontal.TProgressbar", troughcolor=PANEL2, background=ACC, bordercolor=LINE,
                     lightcolor=ACC, darkcolor=ACC, thickness=14)
        self.reedit_avail = reedit_available()      # nur, wenn der Installer Re:Edit mitbringt (Windows/macOS)
        self.want_reedit = tk.BooleanVar(master=self.root, value=self.reedit_avail)
        self.reedit_offered = False                 # Haken auf der Seite "Installieren" gesehen?
        self.reedit = None                          # (ok, Pfad, Zeilen) nach dem Einrichten von Re:Edit
        self.inst = zi.Installer(opener=opener or zi.device_opener, backup_dir=backup_dir, ask=make_ask(zi, self))
        if updater:
            self.inst.updater_path = updater
        self.inst.on_progress = lambda p: self.q.put(("progress", p))
        self._build()
        sys.stdout = _QueueWriter(self.q)
        self.root.after(60, self._pump)
        if intro:
            self._intro()
        else:
            self._show_main()

    # ------------------------------------------------------------------ Grundgeruest
    def next_on(self, state):
        on = state == "normal"
        self.b_next.configure(state=state, bg=ACC if on else PANEL2, cursor="hand2" if on else "arrow")

    def px(self, n):
        return int(n * self.k)

    def g(self, key):
        v = G[key]
        return v[self.L] if isinstance(v, tuple) else v

    def F(self, size, weight="normal"):
        return (self.font, size, weight)

    def button(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd, font=self.F(10, "bold" if primary else "normal"),
                         bg=ACC if primary else PANEL, fg="#ffffff" if primary else TEXT,
                         activebackground=ACC2 if primary else PANEL2, activeforeground="#ffffff" if primary else TEXT,
                         disabledforeground="#a3abb8", relief="flat", bd=0, padx=16, pady=7, cursor="hand2",
                         highlightthickness=1, highlightbackground=LINE)

    def _build(self):
        r = self.root
        side = tk.Frame(r, bg=PANEL, width=self.px(230), highlightthickness=1, highlightbackground=LINE)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        head = tk.Frame(side, bg=PANEL)
        head.pack(anchor="w", padx=24, pady=(26, 0))
        tk.Label(head, text="Re:", font=self.F(20, "bold"), bg=PANEL, fg=ACC, padx=0, bd=0).pack(side="left")
        tk.Label(head, text="Connect", font=self.F(20, "bold"), bg=PANEL, fg=TEXT, padx=0, bd=0).pack(side="left")
        tk.Label(side, text="F1", font=self.F(30, "bold"), bg=PANEL, fg=TEXT).pack(anchor="w", padx=22)
        tk.Label(side, text="Installer %s" % self.zi.VERSION, font=self.F(9), bg=PANEL, fg=MUTE).pack(
            anchor="w", padx=26, pady=(2, 22))
        self.step_labels = []
        for _ in self.g("steps"):
            lab = tk.Label(side, text="", font=self.F(11), bg=PANEL, fg=MUTE, anchor="w")
            lab.pack(fill="x", padx=14, pady=2, ipady=5)
            self.step_labels.append(lab)
        self.footer = tk.Label(side, text="", font=self.F(8), bg=PANEL, fg=MUTE, wraplength=self.px(190), justify="left")
        self.footer.pack(side="bottom", anchor="w", padx=20, pady=18)
        main = tk.Frame(r, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(main, bg=BG)
        self.body.pack(fill="both", expand=True, padx=34, pady=(28, 10))
        bar = tk.Frame(main, bg=BG)
        bar.pack(fill="x", padx=34, pady=(0, 22))
        self.b_rs = self.button(bar, "", self.restore_dialog)
        self.b_rs.pack(side="left")
        self.b_cancel = self.button(bar, "", self.quit)
        self.b_cancel.pack(side="right")
        self.b_next = self.button(bar, "", self.next, primary=True)
        self.b_next.pack(side="right", padx=(0, 10))
        self.b_back = self.button(bar, "", self.back)
        self.b_back.pack(side="right", padx=(0, 10))
        self._relabel()

    def _relabel(self):
        for i, name in enumerate(self.g("steps")):
            self.step_labels[i].configure(text="  %d   %s" % (i + 1, name))
        self.footer.configure(text=self.g("footer"))
        self.b_rs.configure(text=self.g("restore"))
        self.b_back.configure(text=self.g("back"))
        self.b_cancel.configure(text=self.g("cancel"))

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def h1(self, text, sub=None):
        tk.Label(self.body, text=text, font=self.F(20, "bold"), bg=BG, fg=TEXT, anchor="w").pack(fill="x")
        if sub:
            tk.Label(self.body, text=sub, font=self.F(10), bg=BG, fg=MUTE, anchor="w", justify="left",
                     wraplength=self.px(580)).pack(fill="x", pady=(6, 14))

    def text(self, parent, txt, size=10, fg=TEXT, bold=False, bg=BG):
        lab = tk.Label(parent, text=txt, font=self.F(size, "bold" if bold else "normal"), bg=bg, fg=fg, anchor="w",
                       justify="left", wraplength=self.px(580))
        lab.pack(fill="x")
        return lab

    def logbox(self, height=9):
        fr = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        fr.pack(fill="both", expand=True, pady=(12, 0))
        self.log = tk.Text(fr, height=height, bg=PANEL, fg=TEXT, font=("Consolas", 9), relief="flat", bd=8,
                           wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True)

    def dialog(self, text, question=True):
        top = tk.Toplevel(self.root, bg=BG)
        top.title(self.zi.PRODUCT)
        top.transient(self.root)
        top.resizable(False, False)
        tk.Label(top, text=text, font=self.F(11), bg=BG, fg=TEXT, wraplength=self.px(440), justify="left").pack(
            anchor="w", padx=26, pady=(24, 18))
        res = {"v": False}
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x", padx=26, pady=(0, 22))

        def done(v):
            res["v"] = v
            top.grab_release()
            top.destroy()
        if question:
            self.button(bar, self.g("no"), lambda: done(False)).pack(side="right")
            self.button(bar, self.g("yes"), lambda: done(True), primary=True).pack(side="right", padx=(0, 10))
        else:
            self.button(bar, self.g("ok"), lambda: done(True), primary=True).pack(side="right")
        top.protocol("WM_DELETE_WINDOW", lambda: done(False))
        top.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - top.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - top.winfo_height()) // 3
        top.geometry("+%d+%d" % (max(x, 0), max(y, 0)))
        top.grab_set()
        top.focus_force()
        self.root.wait_window(top)
        return res["v"]

    # ------------------------------------------------------------------ Intro (Pad-Welle wie in der Firmware)
    def _intro(self):
        """Startanimation aus intro.frames (wie beim Z2-Installer); fehlt die Datei: eingebaute Animation."""
        data = self.zi.load_intro_frames()
        if not data:
            return self._intro_canvas()
        pngs, ms = data
        top = tk.Toplevel(self.root, bg="black")
        top.overrideredirect(True)
        try:
            top.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            first = tk.PhotoImage(data=pngs[0])
        except tk.TclError:
            top.destroy()
            return self._intro_canvas()
        w, h = first.width(), first.height()
        top.geometry("%dx%d+%d+%d" % (w, h, (top.winfo_screenwidth() - w) // 2, (top.winfo_screenheight() - h) // 2))
        lab = tk.Label(top, image=first, bg="black", bd=0, cursor="hand2")
        lab.pack()
        st = {"done": False, "img": first}

        def finish(_=None):
            if st["done"]:
                return
            st["done"] = True
            top.destroy()
            self._show_main()

        def step(i):
            if st["done"]:
                return
            if i >= len(pngs):
                self.root.after(600, finish)
                return
            try:
                st["img"] = tk.PhotoImage(data=pngs[i])
            except tk.TclError:
                return finish()
            lab.configure(image=st["img"])
            self.root.after(ms, step, i + 1)

        for wdg in (top, lab):
            wdg.bind("<Button-1>", finish)
        top.bind("<Key>", finish)
        top.focus_force()
        self.root.after(15000, finish)
        self.root.after(ms, step, 1)

    def _intro_canvas(self):
        W, H = self.px(420), self.px(520)
        top = tk.Toplevel(self.root, bg="#15181e")
        top.overrideredirect(True)
        try:
            top.attributes("-topmost", True)
        except tk.TclError:
            pass
        top.geometry("%dx%d+%d+%d" % (W, H, (top.winfo_screenwidth() - W) // 2, (top.winfo_screenheight() - H) // 2))
        c = tk.Canvas(top, width=W, height=H, bg="#15181e", highlightthickness=0, cursor="hand2")
        c.pack()
        c.create_rectangle(40, 40, 380, 480, fill="#23272f", outline="#3a404b", width=2)
        pads = []
        for r in range(4):
            for k in range(4):
                x, y = 78 + k * 70, 170 + r * 70
                pads.append((r, k, c.create_rectangle(x, y, x + 56, y + 56, fill="#30353f", outline="#454c58")))
        disp = c.create_text(210, 112, text="", font=("Consolas", 26, "bold"), fill="#ff3b30")
        title = c.create_text(210, 506, text="Re:Connect F1", font=self.F(12, "bold"), fill="#15181e")
        msg = "rE.connEct F1   "
        st = {"i": 0, "done": False}

        def finish(_=None):
            if st["done"]:
                return
            st["done"] = True
            top.destroy()
            self._show_main()

        def frame():
            if st["done"]:
                return
            i = st["i"]
            for r, k, item in pads:
                hue = ((r + k) / 8.0 - i / 24.0) % 1.0
                fade = 1.0 if i < 50 else max(0.0, 1 - (i - 50) / 12.0)
                rr, gg, bb = colorsys.hsv_to_rgb(hue, 0.85, 0.95 * fade)
                c.itemconfigure(item, fill="#%02x%02x%02x" % (int(rr * 255) or 0x30, int(gg * 255) or 0x35,
                                                              int(bb * 255) or 0x3f))
            p = (i // 4) % len(msg)
            c.itemconfigure(disp, text=(msg + msg)[p:p + 2])
            c.itemconfigure(title, fill=ACC if i > 8 else "#15181e")
            st["i"] += 1
            if st["i"] > 64:
                self.root.after(200, finish)
            else:
                self.root.after(45, frame)
        c.scale("all", 0, 0, self.k, self.k)
        for w in (top, c):
            w.bind("<Button-1>", finish)
        top.bind("<Key>", finish)
        frame()

    def _show_main(self):
        self.root.deiconify()
        self.show(0)

    # ------------------------------------------------------------------ Seiten
    def show(self, n):
        self.page = n
        for i, lab in enumerate(self.step_labels):
            lab.configure(fg=ACC if i == n else (TEXT if i < n else MUTE), bg=PANEL2 if i == n else PANEL,
                          font=self.F(11, "bold" if i == n else "normal"))
        self.clear()
        self.b_back.configure(state="normal" if 0 < n < 6 else "disabled")
        self.b_next.configure(text=self.g("next"))
        self.next_on("normal")
        self.b_cancel.configure(text=self.g("close") if n == 6 else self.g("cancel"))
        getattr(self, "p%d" % n)()

    def p0(self):
        self.h1(G["lang_title"], G["lang_sub"])
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        for L, name in ((0, "Deutsch"), (1, "English")):
            b = self.button(row, name, lambda L=L: self.set_lang(L), primary=(L == self.L))
            b.pack(side="left", padx=(0, 12))
        self.next_on("disabled")

    def set_lang(self, L):
        self.L = L
        self.zi.LANG = L
        self._relabel()
        self.show(1)

    def p1(self):
        self.h1(self.zi.PRODUCT, self.g("welcome_sub"))
        self.text(self.body, self.g("welcome_body") % self.zi.PRODUCT)
        tk.Frame(self.body, bg=BG, height=14).pack()
        box = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="x")
        inner = tk.Frame(box, bg=PANEL)
        inner.pack(fill="x", padx=16, pady=12)
        self.text(inner, self.g("needs"), 10, bold=True, bg=PANEL)
        for s in self.g("needs_list"):
            self.text(inner, "•  " + s, 10, fg=MUTE, bg=PANEL)

    def p2(self):
        self.h1(self.g("notice_title"))
        fr = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        fr.pack(fill="both", expand=True)
        tx = tk.Text(fr, bg=PANEL, fg=TEXT, font=self.F(10), relief="flat", bd=12, wrap="word", height=14,
                     spacing1=2, spacing3=4)
        head, paras = disclaimer_paragraphs(self.zi.disclaimer_text())
        tx.tag_configure("h", font=self.F(12, "bold"), spacing3=8)
        tx.insert("end", head + "\n", "h")
        tx.insert("end", "\n".join(paras))
        tx.configure(state="disabled")
        tx.pack(fill="both", expand=True)
        if self.accepted is None:
            self.accepted = tk.BooleanVar(value=False)
        cb = tk.Checkbutton(self.body, text=self.g("agree") % self.zi.PRODUCT, variable=self.accepted,
                            font=self.F(10), bg=BG, fg=TEXT, activebackground=BG, selectcolor=PANEL,
                            wraplength=self.px(560), justify="left", anchor="w",
                            command=lambda: self.next_on("normal" if self.accepted.get() else "disabled"))
        cb.pack(fill="x", pady=(12, 0))
        self.next_on("normal" if self.accepted.get() else "disabled")

    def p3(self):
        self.h1(self.g("ni_title"), self.g("ni_sub"))
        self.ni_state = self.text(self.body, self.g("ni_search"), 11, bold=True)
        self.ni_path = self.text(self.body, "", 9, fg=MUTE)
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=12)
        self.button(row, self.g("ni_pick"), self.pick_updater).pack(side="left")
        self.logbox(6)
        self.next_on("normal" if self.inst.target is not None else "disabled")
        if self.inst.target is not None:
            self._ni_done(True)
        else:
            self.work(self.inst.prepare, self._ni_done)

    def _ni_done(self, ok):
        good = ok is True
        self.ni_state.configure(text=self.g("ni_ok") if good else self.g("ni_bad"), fg=OK if good else BAD)
        self.ni_path.configure(text=self.inst.updater_path if good else "")
        self.next_on("normal" if good else "disabled")

    def pick_updater(self):
        if self.busy:
            return
        p = filedialog.askopenfilename(parent=self.root, title="Device Updater",
                                       filetypes=[("Device Updater", "*.zip *.exe *.app"), ("*", "*")])
        if p:
            self.inst.target = None
            self.work(lambda: self.inst.prepare(p), self._ni_done)

    def p4(self):
        self.h1(self.g("check_title"), self.g("check_sub"))
        self.res = self.text(self.body, "", 12, bold=True)
        self.text(self.body, self.g("backup_dir") % self.inst.backup_dir, 9, fg=MUTE)
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        self.b_check = self.button(row, self.g("check_again") if self.kind else self.g("check_go"), self.run_check,
                                   primary=self.kind is None)
        self.b_check.pack(side="left")
        self.logbox()
        self._show_kind()

    def _show_kind(self):
        k = self.kind
        if k is None:
            self.res.configure(text="")
        elif k == "fehler":
            self.res.configure(text=self.g("res_err"), fg=BAD)
        elif k == "ziel":
            self.res.configure(text=self.g("res_done") % self.zi.PRODUCT, fg=OK)
        elif k == "belegung":
            self.res.configure(text=self.g("res_map") % self.zi.PRODUCT, fg=ACC2)
        elif k == "unbekannt":
            self.res.configure(text=self.g("res_no"), fg=BAD)
        else:
            self.res.configure(text=self.g("res_ok"), fg=OK)
        self.next_on("normal" if k in ("werk", "ni", "aelter", "belegung", "ziel") else "disabled")

    def run_check(self):
        self.res.configure(text=self.g("running"), fg=MUTE)

        def done(r):
            self.kind = r[0] if isinstance(r, tuple) else "fehler"
            if self.page == 4:
                self.b_check.configure(text=self.g("check_again"))
                self._show_kind()
        self.work(self.inst.check, done)

    def p5(self):
        if self.kind == "ziel":
            self.show(6)
            return
        self.h1(self.g("inst_title"), self.g("inst_warn"))
        self.res = self.text(self.body, "", 12, bold=True)
        self.bar = ttk.Progressbar(self.body, style="R.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x", pady=(10, 6))
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=6)
        self.b_inst = self.button(row, self.g("inst_go"), self.run_install, primary=True)
        self.b_inst.pack(side="left")
        if self.reedit_avail:
            tk.Checkbutton(self.body, text=self.g("reedit_opt"), variable=self.want_reedit, font=self.F(10), bg=BG,
                           fg=TEXT, activebackground=BG, selectcolor=PANEL, anchor="w").pack(fill="x", pady=(4, 0))
            self.reedit_offered = True
        self.logbox(8)
        self.next_on("disabled")

    def run_install(self):
        if self.kind == "belegung" and not self.dialog(self.g("inst_map")):
            return
        if not self.dialog(self.g("inst_confirm") % self.zi.PRODUCT):
            return
        self.answers = {"disclaimer": bool(self.accepted and self.accepted.get()), "confirm": True,
                        "confirm_mapping": self.kind == "belegung"}
        self.b_inst.configure(state="disabled", bg=PANEL2)
        self.res.configure(text=self.g("running"), fg=MUTE)

        def done(ok):
            self.answers = {}
            if ok is True:
                self.res.configure(text=self.g("inst_ok"), fg=OK)
                self.kind = "ziel"
                self.next_on("normal")
                if self.reedit_avail and self.want_reedit.get():
                    self.install_reedit()
            else:
                self.res.configure(text=self.g("inst_bad"), fg=BAD)
                self.b_inst.configure(state="normal", bg=ACC)
        self.work(self.inst.install, done, expect_kind=self.kind)

    def p6(self):
        self.h1(self.g("done_title"))
        self.text(self.body, self.g("done_body") % self.zi.PRODUCT, 11)
        self.next_on("disabled")
        if not self.reedit_avail:
            return
        tk.Frame(self.body, bg=BG, height=16).pack()
        self.reedit_state = self.text(self.body, "", 10)
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        self.b_reedit = self.button(row, self.g("reedit_open"), self.open_reedit, primary=True)
        self.b_reedit.pack(side="left")
        # automatisch nur, wenn der Haken zu sehen war (sonst, z. B. Firmware schon drauf: Knopf "Re:Edit installieren")
        if self.reedit is None and self.reedit_offered and self.want_reedit.get():
            self.install_reedit()
        else:
            self._show_reedit()

    # ------------------------------------------------------------------ Re:Edit auf den Rechner
    def install_reedit(self):
        if self.busy or not self.reedit_avail:
            return
        import reedit_install
        if hasattr(self, "reedit_state") and self.reedit_state.winfo_exists():
            self.reedit_state.configure(text=self.g("reedit_run"), fg=MUTE)

        def run():
            ok, path, lines = reedit_install.install(self.L)
            for ln in lines:
                print(ln)
            return (ok, path, lines)

        def done(r):
            self.reedit = r if isinstance(r, tuple) else (False, None, [str(r)])
            if self.page == 5:
                self.next_on("normal")
            elif self.page == 6:
                self.next_on("disabled")
            self._show_reedit()
        self.work(run, done)

    def _show_reedit(self):
        if self.page != 6 or not hasattr(self, "b_reedit") or not self.b_reedit.winfo_exists():
            return
        r = self.reedit
        if r is None:
            self.reedit_state.configure(text="")
            self.b_reedit.configure(text=self.g("reedit_again"), command=self.install_reedit)
            return
        ok, path, lines = r
        self.reedit_state.configure(text="\n".join(lines), fg=OK if ok else BAD)
        if ok:
            self.b_reedit.configure(text=self.g("reedit_open"), command=self.open_reedit)
        else:
            self.b_reedit.configure(text=self.g("reedit_again"), command=self.install_reedit)

    def open_reedit(self):
        if self.reedit and self.reedit[0]:
            import reedit_install
            try:
                reedit_install.launch(self.reedit[1])
            except OSError as e:
                self.dialog(str(e), question=False)

    # ------------------------------------------------------------------ Wiederherstellen
    def restore_dialog(self):
        if self.busy:
            self.dialog(self.g("busy"), question=False)
            return
        top = tk.Toplevel(self.root, bg=BG)
        top.title(self.g("rs_title"))
        top.transient(self.root)
        top.resizable(False, False)
        tk.Label(top, text=self.g("rs_title"), font=self.F(16, "bold"), bg=BG, fg=TEXT).pack(anchor="w", padx=26, pady=(22, 2))
        tk.Label(top, text=self.g("rs_sub"), font=self.F(10), bg=BG, fg=MUTE).pack(anchor="w", padx=26, pady=(0, 14))
        choice = {}

        def pick(v):
            choice["v"] = v
            top.grab_release()
            top.destroy()
        self.button(top, self.g("rs_factory"), lambda: pick("werk"), primary=True).pack(anchor="w", padx=26)
        tk.Label(top, text=self.g("rs_factory_sub"), font=self.F(9), bg=BG, fg=MUTE, wraplength=self.px(420),
                 justify="left").pack(anchor="w", padx=26, pady=(4, 14))
        self.button(top, self.g("rs_file"), lambda: pick("datei")).pack(anchor="w", padx=26)
        self.button(top, self.g("cancel"), lambda: pick(None)).pack(anchor="e", padx=26, pady=20)
        top.update_idletasks()
        top.geometry("+%d+%d" % (self.root.winfo_rootx() + 160, self.root.winfo_rooty() + 120))
        top.grab_set()
        self.root.wait_window(top)
        v = choice.get("v")
        if v == "datei":
            v = filedialog.askopenfilename(parent=self.root, initialdir=self.inst.backup_dir,
                                           filetypes=[("F1 backup", "*.f1backup")])
            if not v or not self.dialog(self.g("rs_confirm_b") % os.path.basename(v)):
                return
        elif v == "werk":
            if not self.dialog(self.g("rs_confirm_f")):
                return
        else:
            return
        self.answers = {"confirm": True}
        if self.page not in (3, 4, 5):
            self.show(4)
        if not hasattr(self, "log") or not self.log.winfo_exists():
            self.logbox(8)

        def done(ok):
            self.answers = {}
            self.kind = None
            self.dialog(self.g("rs_ok") if ok is True else self.g("rs_bad"), question=False)
            if self.page == 4:
                self._show_kind()
        self.work(lambda: self.inst.restore(v), done)

    # ------------------------------------------------------------------ Arbeit im Hintergrund
    def work(self, fn, done, **kw):
        if self.busy:
            return
        self.busy = True
        self.b_back.configure(state="disabled")
        self.next_on("disabled")

        def run():
            try:
                r = fn(**kw)
                if r is None:
                    r = True
            except Exception as e:                  # noqa: BLE001 - jeder Fehler ins Protokoll
                print(self.zi.t("err", e))
                r = e
            self.q.put(("done", (done, r)))
        threading.Thread(target=run, daemon=True).start()

    def _pump(self):
        try:
            while True:
                kind, v = self.q.get_nowait()
                if kind == "log":
                    if hasattr(self, "log") and self.log.winfo_exists():
                        self.log.configure(state="normal")
                        self.log.insert("end", v)
                        self.log.see("end")
                        self.log.configure(state="disabled")
                elif kind == "progress":
                    if hasattr(self, "bar") and self.bar.winfo_exists():
                        self.bar["value"] = v
                elif kind == "done":
                    self.busy = False
                    self.b_back.configure(state="normal" if 0 < self.page < 6 else "disabled")
                    fn, r = v
                    fn(r)
        except queue.Empty:
            pass
        self.root.after(60, self._pump)

    def next(self):
        if not self.busy and self.page < 6:
            self.show(self.page + 1)

    def back(self):
        if not self.busy and self.page > 0:
            self.show(self.page - 1)

    def quit(self):
        if self.busy and not self.dialog(self.g("busy") + "\n\n" + self.g("cancel") + "?"):
            return
        sys.stdout = sys.__stdout__
        self.root.destroy()


def run(zi, backup_dir, updater, intro=True):
    dpi_aware()
    try:
        app = App(zi, backup_dir, updater, intro)
    except zi.F1Error as e:
        print(zi.t("err", e))
        return 1
    app.root.mainloop()
    return 0
