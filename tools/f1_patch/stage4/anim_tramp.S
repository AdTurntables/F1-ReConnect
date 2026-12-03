/* anim_tramp.S - Einstieg in den Animations-Blob (Stufe 4, liegt bei F1_ANIM_ADDR im Tabellenbereich).
   Aufruf aus dem Haupt-Blob (f1glue.c, cp = Haupt-Blob) mit r0 = led, r1 = t. Schaltet cp auf den eigenen
   Konstantenbereich (_cp dieses Blobs), ruft f1m_anim_impl (anim.c) und stellt cp wieder her.
   Benutzt nur r11 und den eigenen Stackrahmen; dp wird nicht gebraucht (anim.c hat keine veraenderlichen Daten). */
    .text
    .align 2
    .globl f1m_anim
    .type f1m_anim, @function
    .cc_top f1m_anim.function, f1m_anim
f1m_anim:
    entsp 2
    ldaw r11, cp[0]
    stw r11, sp[1]
    ldap r11, _cp
    set cp, r11
    bl f1m_anim_impl
    ldw r11, sp[1]
    set cp, r11
    retsp 2
    .cc_bottom f1m_anim.function
    .globl f1m_anim.nstackwords
    .set f1m_anim.nstackwords, 2 + f1m_anim_impl.nstackwords
    .globl f1m_anim.maxcores
    .set f1m_anim.maxcores, 1
    .globl f1m_anim.maxtimers
    .set f1m_anim.maxtimers, 0
    .globl f1m_anim.maxchanends
    .set f1m_anim.maxchanends, 0
