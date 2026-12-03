"""Stufe 1 fuer den Traktor Kontrol F1 (MK1, NI-Firmware 0x000B): class-compliant USB-MIDI-Deskriptor.

  python -I f1_stage1.py ../../work/core0.bin ../../work/stage1/core0_s1.bin

Eingabe: core0.bin = Kern-Image ab 0x10000 (12118 Woerter inkl. Pruefwort), SHA-256 wird geprueft.
Ausgabe: gepatchtes Kern-Image gleicher Groesse (Pruefwort bleibt, build_f1.sh schneidet es ab und xflash haengt es neu an).

Layout (Entscheidung, abweichend vom ersten Plan):
  If 0  AudioControl (0 EPs), AC-Header zeigt auf If 2
  If 1  DFU (FE/01/01) -- bleibt Interface 1 = MI_01, damit NIs kf1usb.inf (USB\\VID_17CC&PID_1120&MI_01)
        unter Windows weiter bindet und der bekannte DFU-Weg (nidfu.py) erhalten bleibt. DFU-Variable 0x1b50c = 1 unveraendert.
  If 2  MIDIStreaming, Bulk OUT 0x01 / IN 0x81 (HS 512, FS 64), 1 Port (Jacks wie Z2, am iPad erprobt),
        iInterface 4 = "Traktor Kontrol F1 MIDI" (Config-Offset 0x3D, Laenge bleibt 127)
  IAD   nur fuer das DFU-Interface (8 Byte) -- bringt die Config auf genau 127 Byte (mkmsk r8,7). Geraeteklasse EF/02/01.
Die Firmware liest wTotalLength nie; die Laenge steht als 2-Byte-Befehl an 8 Stellen. 0x39 -> 0x7F per `mkmsk r8,7`.

Datenweg in Stufe 1 (kein neuer Code):
  * HID-IN-Sender sendet nichts mehr (0x10646 bl 0x17188 -> ldc r0,0; nop): kein Muell auf MIDI IN.
  * HID-OUT-Leser wird gar nicht erst aufgerufen (0x1056e bl 0x167a4 -> clre; waiteu): der Thread schlaeft nach der
    Startanimation fuer immer, EP 0x01 wird nie scharf gemacht (XUD NAKt). Verhindert den Ueberlauf des 0x80-Byte-
    Stackpuffers bei HS-Bulk-Paketen bis 512 Byte. Vom Host gesendetes MIDI bleibt einfach stecken (Host-Timeout).
  * Testmodi beim Einschalten aus (fn_10e34 gibt immer 0: 0x10e68 mkmsk r0,1 und 0x10e6e ldc r0,2 -> ldc r0,0).
    dp[0x3e8] (einziger Schreiber 0x106bc) bleibt 0 -> der Testmodus-Zweig 0x10512..0x1053c mit 0x10538
    (bl 0x167a4 in einen 0x80-Byte-Stackpuffer, Ueberlauf bei HS-Bulk 512) und Thread 0x10658 sind unerreichbar.
  * Klassen-Requests an If 0 gehen nicht mehr an den HID-Handler (0x16710 -> mkmsk r0,1; nop = nicht behandelt -> STALL).
    Damit sind auch die Feature-Report-Flash-Schreibzugriffe nicht mehr erreichbar.
Unangetastet: Programmstart, XUD, EP0-Schleife ausser den Laengen/Zeigern, DFU-Handler, DFU-Modus-Deskriptoren,
Image-Groesse (DFU-Merker 0x1c72c bleibt ausserhalb des Images).
"""
import hashlib
import struct
import sys

BASE = 0x10000
TILE0_SHA256 = "fb6f7f2513026e2a34f83b7de855a4f78120a28330f17aa1b532742abe72b582"  # core0.bin ohne Pruefwort, NI FW 0x000B


def cfg(speed_type, mps):
    d = bytes([0x09, speed_type]) + bytes.fromhex(
        "7f00030104" "80f0"                        # Config: 127 B, 3 Interfaces, Wert 1, iConfig 4, Bus-powered 480 mA (wie NI)
        "090400000001010000"                       # If 0 AudioControl, 0 EPs
        "092401000109000102"                       # AC-Header 1.0, total 9, 1 Streaming-If = 2
        "080b0101fe010105"                         # IAD: If 1, 1 Interface, DFU-Klasse, iFunction 5
        "0904010000fe010105"                       # If 1 DFU (wie NI)
        "092107fa0040001001"                       # DFU-Funktion 1.1: canDnload|canUpload|manifTolerant, 250 ms, 64 B
        "090402000201030004"                       # If 2 MIDIStreaming, 2 EPs, iInterface 4 "Traktor Kontrol F1 MIDI"
        "07240100014100"                           # MS-Header 1.0, wTotalLength 0x41
        "062402010100"                             # MIDI IN jack embedded id 1
        "062402020200"                             # MIDI IN jack external id 2
        "092403010301020100"                       # MIDI OUT jack embedded id 3 <- 2
        "092403020401010100"                       # MIDI OUT jack external id 4 <- 1
    )
    d += bytes.fromhex("09050102") + struct.pack("<H", mps) + bytes.fromhex("000000")   # EP 0x01 OUT Bulk
    d += bytes.fromhex("0525010101")                                                     # CS-EP: Jack 1
    d += bytes.fromhex("09058102") + struct.pack("<H", mps) + bytes.fromhex("000000")   # EP 0x81 IN Bulk
    d += bytes.fromhex("0525010103")                                                     # CS-EP: Jack 3
    assert len(d) == 0x7F, len(d)
    return d


def walk(d):
    out, i = [], 0
    while i < len(d):
        n = d[i]
        assert n >= 2 and i + n <= len(d), "kaputte Deskriptorkette bei %d" % i
        out.append(d[i:i + n]); i += n
    return out


def check_cfg(d, mps):
    parts = walk(d)
    assert struct.unpack_from("<H", d, 2)[0] == len(d)
    ifs = [p for p in parts if p[1] == 4]
    assert [p[2] for p in ifs] == [0, 1, 2] and d[4] == 3
    assert [p[8] for p in ifs] == [0, 5, 4] and d[0x3D] == 4   # iInterface: AC 0, DFU 5, MIDI 4
    ms_start = next(i for i, p in enumerate(parts) if p[1] == 4 and p[2] == 2)
    ms_len = sum(len(p) for p in parts[ms_start + 1:])   # MIDI 1.0: Header + Jacks + Std- und CS-Endpunkte
    hdr = parts[ms_start + 1]
    assert hdr[1] == 0x24 and hdr[2] == 1 and struct.unpack_from("<H", hdr, 5)[0] == ms_len, ms_len
    eps = [p for p in parts if p[1] == 5]
    assert [(e[2], e[3], struct.unpack_from("<H", e, 4)[0]) for e in eps] == [(0x01, 2, mps), (0x81, 2, mps)]


# (Adresse, Original-Bytes, neue Bytes, Zweck)
def patches():
    P = []
    P += [(a, "04f0c260", "02f0c360", "Zeiger HS-Config -> 0x1b0f0") for a in (0x15f56, 0x16298, 0x162f0)]
    P += [(a, "04f09960", "02f0a360", "Zeiger FS-Config -> 0x1b170") for a in (0x15f5e, 0x1628e, 0x162fa)]
    P += [(a, "396a", "f3a6", "Laenge 0x39 -> 0x7F") for a in
          (0x162b6, 0x162c6, 0x162d6, 0x162de, 0x16318, 0x16328, 0x16338, 0x16340)]
    P += [(0x1afc8, "01000000", "02000000", "XUD EP1 OUT: INT -> BUL"),
          (0x1afd0, "01000000", "02000000", "XUD EP1 IN: INT -> BUL"),
          (0x16710, "01f012d6", "d1a60090", "Klassenrequests If 0 nicht mehr an HID -> STALL"),
          (0x10646, "0df09fd1", "00680090", "HID-IN-Sender sendet nichts"),
          (0x1056e, "0cf019d1", "ed07ec07", "HID-OUT-Leser: Thread schlaeft (clre; waiteu)"),
          (0x10e68, "d1a6", "0068", "Moduswahl fn_10e34: Modus 1 (Werkstest) -> 0"),
          (0x10e6e, "0268", "0068", "Moduswahl fn_10e34: Modus 2 (LED-Test) -> 0")]
    for a in (0x1b2d8, 0x1b334):   # Geraete-Deskriptoren HS/FS: Klasse +4..6
        P.append((a, "1201000200000040cc1720110b0001020601", "12010002ef020140cc1720110b0001020601", "Geraeteklasse EF/02/01"))
    for a in (0x1b328, 0x1b390):   # Device-Qualifier: Klasse +4..6
        P.append((a, "0a060002000000400100", "0a060002ef0201400100", "Qualifier-Klasse EF/02/01"))
    old = b"Traktor Kontrol F1 HID".ljust(40, b"\0")
    new = b"Traktor Kontrol F1 MIDI".ljust(40, b"\0")
    P.append((0x1b43c, old.hex(), new.hex(), "String 4"))
    return P


HS_AT, FS_AT = 0x1b0f0, 0x1b170
REPORT_DESC_START = "0601ff0900a10109"   # erste Bytes des HID-Report-Deskriptors bei 0x1b0f0


def patch(core):
    t = bytearray(core)
    assert len(t) == 12118 * 4
    assert struct.unpack_from("<I", t, len(t) - 4)[0] == 0x50C0601E, "Pruefwort fehlt"
    assert t[HS_AT - BASE:HS_AT - BASE + 8].hex() == REPORT_DESC_START
    hs, fs = cfg(0x02, 512), cfg(0x07, 64)
    check_cfg(hs, 512); check_cfg(fs, 64)
    # Report-Deskriptor-Bereich 0x1b0f0..0x1b2d7 (0x1E8 B) wird frei; nur 0x1645e verweist darauf (GET_DESCRIPTOR 0x22)
    t[HS_AT - BASE:HS_AT - BASE + 0x7F] = hs
    t[FS_AT - BASE:FS_AT - BASE + 0x7F] = fs
    for a, o, n, why in patches():
        o, n = bytes.fromhex(o), bytes.fromhex(n)
        assert len(o) == len(n)
        cur = bytes(t[a - BASE:a - BASE + len(o)])
        assert cur == o, "%#x (%s): erwartet %s, gefunden %s" % (a, why, o.hex(), cur.hex())
        t[a - BASE:a - BASE + len(n)] = n
    return bytes(t)


def main(src, dst):
    core = open(src, "rb").read()
    h = hashlib.sha256(core).hexdigest()
    # Erwartet: core0.bin aus reference/f1_fw_000B_lesbar.bin (Offset 0x28, 12118 Woerter)
    tile0 = hashlib.sha256(core[:-4]).hexdigest()
    assert tile0 == TILE0_SHA256, \
        "core0.bin ist nicht NIs F1-Firmware 0x000B (tile0 SHA %s)" % tile0
    out = patch(core)
    with open(dst, "wb") as f:
        f.write(out)
    diff = sum(1 for a, b in zip(core, out) if a != b)
    print("Stufe 1: %d Byte geaendert, SHA-256 %s -> %s" % (diff, h[:16], hashlib.sha256(out).hexdigest()))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
