"""Erzeugt hooks.S (XS1-Assembler fuer xas) fuer den F1-Stufe-2/3-Blob. Eine Anweisung je Zeile.

  python3 gen_hooks.py f1layout.h hooks.S

Haken-Muster (TX- und RX-Haken, nur Ziel/Stack verschieden; der TX-Haken hat keinen F1_ORIG-Zweig):
  Eintritt (NI-Thread, NI-sp = S0, NI-dp/cp, lr = Ruecksprung):
    stw r4, sp[0]          S0[0] ist der freie Slot des Aufrufers (dort legt ein Aufgerufener lr ab)
    ldaw r4, sp[0]         r4 = S0
    sp := eigener Stack    (Wort an Literal), entsp 8: lr liegt danach in eigenem_top[0]
    r0-r3, r5, r6 sichern, r5/r6 = NI-dp/cp, dp/cp := Blob (_dp/_cp)
    bl f1_xx_c             C haelt r4-r10 nach ABI
  Austritt normal: dp/cp zurueck, r5/r6 zurueck, r11 = lr, sp := S0, r4 := S0[0], bau r11
  Austritt F1_ORIG (-2): wie oben, aber r0-r3 = Original-Argumente, sp = S0, r4 = Original, dann
    bl <NI-Original> auf dem Original-Stack (gleiche Stacktiefe wie ohne Haken) und danach mit dessen
    r0 ueber das in eigenem_top[0] gesicherte lr zurueck.
Gate f1_gate (Eingabe-Thread, 0x10fb4): siehe gen(); nur r1/r11, kein Stack.
Keine neuen Hardware-Ressourcen (kein getr/freer/Thread/Timer/Lock, verify_s2.py prueft das).
Interrupts werden nirgends gesperrt (in diesen Threads gibt es keine ISR, siehe STUFE2_3.md in der Git-Historie bis Commit bdc4748).
"""
import re
import sys


def read_layout(path):
    vals = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\s*#define\s+(\w+)\s+(.+?)\s*(/\*.*)?$", line)
        if not m:
            continue
        expr = m.group(2).rstrip("u")
        try:
            vals[m.group(1)] = int(eval(re.sub(r"\b([A-Z_][A-Z0-9_]*)\b", lambda x: str(vals[x.group(1)]), expr)))
        except Exception:
            pass
    return vals


def gen(L):
    out = []
    e = out.extend

    def func(name):
        e(["    .globl %s" % name, "    .align 2", "    .type %s, @function" % name,
           "    .cc_top %s.function, %s" % (name, name), "%s:" % name])

    def endf(name, words=0):
        e(["    .cc_bottom %s.function" % name,
           "    .globl %s.nstackwords" % name, "    .set %s.nstackwords, %d" % (name, words),
           "    .globl %s.maxcores" % name, "    .set %s.maxcores, 1" % name,
           "    .globl %s.maxtimers" % name, "    .set %s.maxtimers, 0" % name,
           "    .globl %s.maxchanends" % name, "    .set %s.maxchanends, 0" % name, ""])

    def lit(label):
        e(["    ldap r11, %s" % label, "    ldw r11, r11[0]"])

    e(["/* erzeugt von gen_hooks.py - nicht von Hand aendern */",
       "/* Haken: 0x10646 bl 0x17188 -> f1_tx_hook ; 0x1056e bl 0x167a4 -> f1_rx_hook ;",
       "         0x10fb4 ldw r1,dp[0x412] -> bl f1_gate (Eingabe-Thread) */",
       "    .text", "    .align 4",
       "    .globl f1_boot_word",
       "f1_boot_word:", "    .word 0                 /* 0 nach jedem Laden des Images, 1 nach Init */",
       "    .globl f1_gate_flags",
       "f1_gate_flags:", "    .word 0                 /* busy: TX-Haken sendet (setzt das Gate, loescht der TX-Haken) */",
       "    .word 0                 /* pending: Aenderung waehrend busy -> nachsenden */",
       "lit_stack_tx:", "    .word 0x%x" % L["F1_STACK_TX_TOP"],
       "lit_stack_rx:", "    .word 0x%x" % L["F1_STACK_RX_TOP"], ""])

    for name, c_fn, orig, lit_label in (
            ("f1_tx_hook", "f1_tx_c", None, "lit_stack_tx"),
            ("f1_rx_hook", "f1_rx_c", "ni_orig_rx", "lit_stack_rx")):
        tag = name.split("_")[1]
        func(name)
        e(["    stw r4, sp[0]",
           "    ldaw r4, sp[0]"])
        lit(lit_label)
        e(["    set sp, r11",
           "    entsp 8",
           "    stw r0, sp[1]", "    stw r1, sp[2]", "    stw r2, sp[3]", "    stw r3, sp[4]",
           "    stw r5, sp[5]", "    stw r6, sp[6]",
           "    ldaw r11, dp[0]", "    add r5, r11, 0", "    ldaw r11, cp[0]", "    add r6, r11, 0",
           "    ldap r11, _dp", "    set dp, r11",
           "    ldap r11, _cp", "    set cp, r11",
           "    bl %s" % c_fn,
           "    set dp, r5", "    set cp, r6",
           "    ldw r5, sp[5]", "    ldw r6, sp[6]"])
        if orig:
            e(["    add r11, r0, 2",                 # r0 == -2 (F1_ORIG) -> r11 == 0
               "    bf r11, .L%s_orig" % tag])
        e(["    ldw r11, sp[8]",
           "    set sp, r4",
           "    ldw r4, sp[0]",
           "    bau r11"])
        if orig:
            e([".L%s_orig:" % tag,
               "    ldw r0, sp[1]", "    ldw r1, sp[2]", "    ldw r2, sp[3]", "    ldw r3, sp[4]",
               "    set sp, r4",
               "    ldw r4, sp[0]",
               "    bl %s" % orig])
            lit(lit_label)
            e(["    ldw r11, r11[0]",
               "    bau r11"])
        endf(name)

    # Gate im Eingabe-Thread (fn_10e74) an 0x10fb4 statt `ldw r1, dp[0x412]`; NI-dp ist aktiv.
    # Benutzt NUR r1 und r11 (beide an 0x10fb4 tot bzw. Ergebnis), kein sp, kein Speicher ausser
    # dp[0x412] (lesen) und f1_gate_flags. Rueckgabe in r1: != 0 -> NI fuehrt den Handshake 0x10fba aus.
    #   busy == 0:  r1 = dp[0x412]; ist r1 == 0, aber pending != 0, wird r1 = 1 (nachsenden).
    #               r1 != 0 -> busy := r1 (Gate belegt den Sender VOR dem Handshake), pending := 0, r1 := 1
    #   busy != 0:  dp[0x412] != 0 -> pending := != 0 (Adresse), r1 := 0 (kein Handshake, kein Blockieren)
    func("f1_gate")
    e(["    ldap r11, f1_gate_flags",
       "    ldw r1, r11[0]",
       "    bt r1, .Lgate_busy",
       "    ldw r1, dp[0x%x]" % L["NI_SEND_FLAG_DP"],
       "    bt r1, .Lgate_claim",
       "    ldw r1, r11[1]",
       "    bf r1, .Lgate_ret",
       ".Lgate_claim:",
       "    stw r1, r11[0]",
       "    ldc r1, 0",
       "    stw r1, r11[1]",
       "    mkmsk r1, 1",
       ".Lgate_ret:",
       "    retsp 0",
       ".Lgate_busy:",
       "    ldw r1, dp[0x%x]" % L["NI_SEND_FLAG_DP"],
       "    bf r1, .Lgate_ret",
       "    stw r11, r11[1]",
       "    ldc r1, 0",
       "    retsp 0"])
    endf("f1_gate")

    func("f1_boot_ptr"); e(["    ldap r11, f1_boot_word", "    add r0, r11, 0", "    retsp 0"]); endf("f1_boot_ptr")
    func("f1_gate_ptr"); e(["    ldap r11, f1_gate_flags", "    add r0, r11, 0", "    retsp 0"]); endf("f1_gate_ptr")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    L = read_layout(sys.argv[1])
    open(sys.argv[2], "w", newline="\n").write(gen(L))
