"""MIDI-Test fuer den F1 mit Stufe 2/3 unter Windows (winmm, nur Standardbibliothek).

  python -I tools/f1_test/midi_test_win.py dump            Zustand anfordern (Kanal 16 CC 127), Antwort zeigen
  python -I tools/f1_test/midi_test_win.py leds            LED-Testmuster (Pads Regenbogen, Anzeige 42, Tasten)
  python -I tools/f1_test/midi_test_win.py leds-aus        alle LEDs aus (Pads 0, Anzeige leer)
  python -I tools/f1_test/midi_test_win.py lauschen [SEK]  eingehende Nachrichten zeigen (Regler/Tasten bewegen)
  python -I tools/f1_test/midi_test_win.py last [SEK]      Dauerlast: LED-Nachrichten + Dump-Anforderungen, zaehlt Antworten

Schreibt nichts in den Flash; LED-Nachrichten wirken nur auf den Output-Report im RAM.
"""
import ctypes
import sys
import time
from ctypes import wintypes

NAME = "Traktor Kontrol F1 MIDI"
w = ctypes.WinDLL("winmm")
CALLBACK_FUNCTION = 0x30000
MIM_DATA = 0x3C3

class INCAPS(ctypes.Structure):
    _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                ("szPname", wintypes.WCHAR * 32), ("dwSupport", wintypes.DWORD)]

class OUTCAPS(ctypes.Structure):
    _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                ("szPname", wintypes.WCHAR * 32), ("wTechnology", wintypes.WORD), ("wVoices", wintypes.WORD),
                ("wNotes", wintypes.WORD), ("wChannelMask", wintypes.WORD), ("dwSupport", wintypes.DWORD)]

CB = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.UINT, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t)
received = []

@CB
def _on_in(h, msg, inst, p1, p2):
    if msg == MIM_DATA:
        received.append((time.perf_counter(), p1 & 0xFF, (p1 >> 8) & 0xFF, (p1 >> 16) & 0xFF))

def find(n_func, caps_cls, caps_func):
    for i in range(n_func()):
        c = caps_cls()
        caps_func(i, ctypes.byref(c), ctypes.sizeof(c))
        if c.szPname == NAME:
            return i
    sys.exit("MIDI-Port '%s' nicht gefunden" % NAME)

def open_ports(need_in=True):
    hin, hout = wintypes.HANDLE(), wintypes.HANDLE()
    if need_in:
        i = find(w.midiInGetNumDevs, INCAPS, w.midiInGetDevCapsW)
        r = w.midiInOpen(ctypes.byref(hin), i, ctypes.cast(_on_in, ctypes.c_void_p), 0, CALLBACK_FUNCTION)
        if r:
            sys.exit("midiInOpen Fehler %d" % r)
        w.midiInStart(hin)
    o = find(w.midiOutGetNumDevs, OUTCAPS, w.midiOutGetDevCapsW)
    r = w.midiOutOpen(ctypes.byref(hout), o, 0, 0, 0)
    if r:
        sys.exit("midiOutOpen Fehler %d" % r)
    return hin, hout

def send(hout, s, d1, d2=0):
    r = w.midiOutShortMsg(hout, s | (d1 << 8) | (d2 << 16))
    if r:
        raise RuntimeError("midiOutShortMsg Fehler %d" % r)

def close(hin, hout):
    if hin:
        w.midiInStop(hin); w.midiInReset(hin); w.midiInClose(hin)
    w.midiOutReset(hout); w.midiOutClose(hout)

def fmt(s, d1, d2):
    ch = (s & 15) + 1
    kind = {0x80: "NoteOff", 0x90: "NoteOn", 0xB0: "CC"}.get(s & 0xF0, "%02X" % s)
    return "Kanal %d %s %d = %d" % (ch, kind, d1, d2)

def leds(hout, on=True):
    for i in range(16):                                    # Pads: Regenbogen, volle Stufe
        send(hout, 0x90, 36 + i, (0x70 | i) if on else 0)
    for n in (52, 53, 54, 55, 56, 60, 61, 62, 63, 64, 65, 66):
        send(hout, 0x90, n, 127 if on else 0)
    send(hout, 0xB0, 100, 42 if on else 127)               # Anzeige 42 bzw. leer

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "dump"
    sec = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
    hin, hout = open_ports(need_in=cmd not in ("leds", "leds-aus"))
    try:
        if cmd == "dump":
            time.sleep(0.3); received.clear()
            t0 = time.perf_counter()
            send(hout, 0xBF, 127, 0)
            time.sleep(1.5)
            for t, s, d1, d2 in received:
                print("  +%5.0f ms  %s" % ((t - t0) * 1000, fmt(s, d1, d2)))
            ccs = sorted(d1 for _, s, d1, _ in received if s == 0xB0)
            print("%d Nachrichten, Regler-CC: %s" % (len(received), ccs))
            return 0 if set(range(20, 28)) <= set(ccs) else 1
        if cmd in ("leds", "leds-aus"):
            leds(hout, cmd == "leds")
            time.sleep(0.2)
            print("LED-Muster gesendet" if cmd == "leds" else "LEDs aus")
            return 0
        if cmd == "lauschen":
            print("lausche %.0f s ..." % sec)
            t0 = time.perf_counter(); seen = 0
            while time.perf_counter() - t0 < sec:
                time.sleep(0.05)
                while seen < len(received):
                    t, s, d1, d2 = received[seen]; seen += 1
                    print("  %6.2f s  %s" % (t - t0, fmt(s, d1, d2)))
            print("%d Nachrichten" % len(received))
            return 0
        if cmd == "last":
            t0 = time.perf_counter(); n_out = dumps = 0; k = 0
            while time.perf_counter() - t0 < sec:
                for i in range(16):
                    send(hout, 0x90, 36 + i, ((k + i) & 0x7F) or 1); n_out += 1
                send(hout, 0xB0, 100, k % 100); n_out += 1
                if k % 10 == 0:
                    send(hout, 0xBF, 127, 0); n_out += 1; dumps += 1
                k += 1
                time.sleep(0.01)
            time.sleep(1.0)
            ccs = sum(1 for _, s, _, _ in received if s == 0xB0)
            print("%.0f s: %d Nachrichten gesendet (%d Dump-Anforderungen), %d empfangen (%d CC, erwartet >= %d)"
                  % (sec, n_out, dumps, len(received), ccs, 8 * dumps))
            return 0 if ccs >= 8 * dumps else 1
        sys.exit("unbekannter Befehl " + cmd)
    finally:
        close(hin, hout)

if __name__ == "__main__":
    sys.exit(main())
