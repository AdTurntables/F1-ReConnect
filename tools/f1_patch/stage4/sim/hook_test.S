/* xsim-Harness fuer die Haken (hooks.S): ruft einen Haken wie NIs Aufrufer auf, mit vorgegebenen
   r4-r10 und fremdem dp/cp, und haelt fest, was danach in den Registern steht.
   Proben-Bereich (feste Adressen, im Testprogramm frei):
     IN   0x1E000: [0]=fn [1..4]=r0..r3 [5..11]=r4..r10
     IN2  0x1E030: [0]=dp fuer den Aufruf [1]=cp fuer den Aufruf
     OUT  0x1E040: [0..6]=r4..r10 danach [7]=r0 [8]=dp [9]=cp [10]=sp vorher [11]=sp nachher
                   [12..14]=r1..r3 danach
     SAV  0x1E0E0: [0]=echtes dp [1]=echtes cp
     ORIG 0x1E080: [0]=sp beim Original [1]=dp beim Original [2..5]=r0..r3 [6]=Anzahl [7]=lr-Pruefung */
    .text

    .globl call_hook
    .align 2
    .cc_top call_hook.function, call_hook
call_hook:
    entsp 10
    stw r4, sp[1]
    stw r5, sp[2]
    stw r6, sp[3]
    stw r7, sp[4]
    stw r8, sp[5]
    stw r9, sp[6]
    stw r10, sp[7]
    ldc r0, 0xf070
    shl r0, r0, 1
    ldaw r11, dp[0]
    stw r11, r0[0]
    ldaw r11, cp[0]
    stw r11, r0[1]
    ldc r0, 0xf020
    shl r0, r0, 1
    ldaw r11, sp[0]
    stw r11, r0[10]
    ldc r0, 0xf000
    shl r0, r0, 1
    ldw r4, r0[5]
    ldw r5, r0[6]
    ldw r6, r0[7]
    ldw r7, r0[8]
    ldw r8, r0[9]
    ldw r9, r0[10]
    ldw r10, r0[11]
    ldw r1, r0[2]
    ldw r2, r0[3]
    ldw r3, r0[4]
    ldc r11, 0xf018
    shl r11, r11, 1
    ldw r11, r11[0]
    set dp, r11
    ldc r11, 0xf018
    shl r11, r11, 1
    ldw r11, r11[1]
    set cp, r11
    ldw r11, r0[0]
    ldw r0, r0[1]
    bla r11
    ldc r11, 0xf038
    shl r11, r11, 1
    stw r1, r11[0]
    stw r2, r11[1]
    stw r3, r11[2]
    ldc r11, 0xf020
    shl r11, r11, 1
    stw r0, r11[7]
    stw r4, r11[0]
    stw r5, r11[1]
    stw r6, r11[2]
    stw r7, r11[3]
    stw r8, r11[4]
    stw r9, r11[5]
    stw r10, r11[6]
    add r0, r11, 0
    ldaw r11, dp[0]
    stw r11, r0[8]
    ldaw r11, cp[0]
    stw r11, r0[9]
    ldaw r11, sp[0]
    stw r11, r0[11]
    ldc r0, 0xf070
    shl r0, r0, 1
    ldw r11, r0[0]
    set dp, r11
    ldw r11, r0[1]
    set cp, r11
    ldw r4, sp[1]
    ldw r5, sp[2]
    ldw r6, sp[3]
    ldw r7, sp[4]
    ldw r8, sp[5]
    ldw r9, sp[6]
    ldw r10, sp[7]
    ldc r0, 0xf020
    shl r0, r0, 1
    ldw r0, r0[7]
    retsp 10
    .cc_bottom call_hook.function
    .globl call_hook.nstackwords
    .set call_hook.nstackwords, 64
    .globl call_hook.maxcores
    .set call_hook.maxcores, 2
    .globl call_hook.maxtimers
    .set call_hook.maxtimers, 1
    .globl call_hook.maxchanends
    .set call_hook.maxchanends, 0

/* Attrappe fuer NIs 0x167a4 (Original des RX-Hakens im DFU-Modus): gibt 0x66 zurueck, laesst r4-r10 in Ruhe.
   Kein entsp: so wird genau der sp festgehalten, mit dem der Haken das Original aufruft;
   sp[0] ist wie bei NI der freie Slot des Aufrufers (dort voruebergehend r4). */
    .globl ni_orig_rx
    .align 2
    .cc_top ni_orig_rx.function, ni_orig_rx
ni_orig_rx:
    stw r4, sp[0]
    add r4, r0, 0
    ldc r0, 0xf040
    shl r0, r0, 1
    ldaw r11, sp[0]
    stw r11, r0[0]
    ldaw r11, dp[0]
    stw r11, r0[1]
    stw r4, r0[2]
    stw r1, r0[3]
    stw r2, r0[4]
    stw r3, r0[5]
    ldw r11, r0[6]
    add r11, r11, 1
    stw r11, r0[6]
    ldw r4, sp[0]
    ldc r0, 0x66
    retsp 0
    .cc_bottom ni_orig_rx.function
    .globl ni_orig_rx.nstackwords
    .set ni_orig_rx.nstackwords, 0
    .globl ni_orig_rx.maxcores
    .set ni_orig_rx.maxcores, 1
    .globl ni_orig_rx.maxtimers
    .set ni_orig_rx.maxtimers, 0
    .globl ni_orig_rx.maxchanends
    .set ni_orig_rx.maxchanends, 0

/* int gate_probe(void): f1_gate so aufrufen wie der Eingabe-Thread (NI-dp 0x1aee4 aktiv), Ergebnis r1.
   Fuer Aufrufe aus einer Attrappe heraus (verschachtelt), ohne die IN/OUT-Bereiche von call_hook. */
    .globl gate_probe
    .align 2
    .cc_top gate_probe.function, gate_probe
gate_probe:
    entsp 2
    ldaw r11, dp[0]
    stw r11, sp[1]
    ldc r11, 0xd772
    shl r11, r11, 1
    set dp, r11
    bl f1_gate
    ldw r11, sp[1]
    set dp, r11
    add r0, r1, 0
    retsp 2
    .cc_bottom gate_probe.function
    .globl gate_probe.nstackwords
    .set gate_probe.nstackwords, 2
    .globl gate_probe.maxcores
    .set gate_probe.maxcores, 1
    .globl gate_probe.maxtimers
    .set gate_probe.maxtimers, 0
    .globl gate_probe.maxchanends
    .set gate_probe.maxchanends, 0

/* int test_spawn(void *sp_top): Schreiber-Thread (nur im Test, NICHT im Blob) mit eigenem Stack starten,
   pc = writer_thread, dp/cp wie der Aufrufer. 1 = gestartet. */
    .globl test_spawn
    .align 2
    .cc_top test_spawn.function, test_spawn
test_spawn:
    getr r2, 4
    bf r2, .Lts_fail
    ldap r11, writer_thread
    init t[r2]:pc, r11
    init t[r2]:sp, r0
    ldaw r11, dp[0]
    init t[r2]:dp, r11
    ldaw r11, cp[0]
    init t[r2]:cp, r11
    start t[r2]
    mkmsk r0, 1
    retsp 0
.Lts_fail:
    ldc r0, 0
    retsp 0
    .cc_bottom test_spawn.function
    .globl test_spawn.nstackwords
    .set test_spawn.nstackwords, 0
    .globl test_spawn.maxcores
    .set test_spawn.maxcores, 2
    .globl test_spawn.maxtimers
    .set test_spawn.maxtimers, 0
    .globl test_spawn.maxchanends
    .set test_spawn.maxchanends, 0

    .align 2
    .cc_top writer_thread.function, writer_thread
writer_thread:
    entsp 1
    bl writer_c
    freet
    .cc_bottom writer_thread.function
