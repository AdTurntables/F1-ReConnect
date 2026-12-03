/* Re:Edit – grafischer MIDI-Editor für den Traktor Kontrol F1 (Firmware Stufe 4).
   Läuft im Browser gegen den lokalen Server reedit.py (Prüfen, Firmware erzeugen, Flashen). */
"use strict";

/* ============================================================ Gerät: Elemente (Maße in mm, Gehäuse 120 × 294) */
const COLS = [18, 46, 74, 102];
const ROW_X = [15.5, 37.75, 60, 82.25, 104.5];
const LED_COL = {
  sync: "#ff9a2e", quant: "#ff9a2e", capture: "#ff9a2e", shift: "#6fc8ff", reverse: "#ff4d5e", type: "#ff4d5e",
  size: "#ff4d5e", browse: "#8a95ff", stop: "#ff6a3d"
};
const ELEMENTS = [];
(function defineElements() {
  for (let i = 0; i < 4; i++) ELEMENTS.push({ id: "knob" + (i + 1), kind: "knob", ana: i, label: "Knopf " + (i + 1), x: COLS[i], y: 30.5 });
  for (let i = 0; i < 4; i++) ELEMENTS.push({ id: "fader" + (i + 1), kind: "fader", ana: 4 + i, label: "Fader " + (i + 1), x: COLS[i], y: 51, len: 52 });
  [["sync", "SYNC", 28], ["quant", "QUANT", 29], ["capture", "CAPTURE", 30]].forEach(([id, t, s], i) =>
    ELEMENTS.push({ id, kind: "button", slot: s, label: t, x: ROW_X[i], y: 122.5, w: 17, h: 6.6, col: LED_COL[id] }));
  ELEMENTS.push({ id: "display", kind: "display", label: "Anzeige", x: ROW_X[3], y: 122.5 });
  ELEMENTS.push({ id: "encoder", kind: "encoder", slot: 21, label: "Encoder", x: ROW_X[4], y: 123.3 });
  [["shift", "SHIFT", 16], ["reverse", "REVERSE", 17], ["type", "TYPE", 18], ["size", "SIZE", 19], ["browse", "BROWSE", 20]].forEach(([id, t, s], i) =>
    ELEMENTS.push({ id, kind: "button", slot: s, label: t, x: ROW_X[i], y: 138.5, w: 17, h: 6.6, col: LED_COL[id] }));
  for (let i = 0; i < 16; i++) {
    const r = Math.floor(i / 4), c = i % 4;
    ELEMENTS.push({ id: "pad" + (i + 1), kind: "pad", slot: i, label: "Pad " + (i + 1), x: COLS[c], y: 162 + r * 25, w: 24, h: 22 });
  }
  for (let i = 0; i < 4; i++) ELEMENTS.push({ id: "stop" + (i + 1), kind: "button", stop: true, slot: 24 + i, label: "Stop " + (i + 1), x: COLS[i], y: 258.5, w: 22, h: 6.4, col: LED_COL.stop });
})();
const EL = Object.fromEntries(ELEMENTS.map(e => [e.id, e]));
const ANALOG_KEYS = ["knob1", "knob2", "knob3", "knob4", "fader1", "fader2", "fader3", "fader4"];
const KIND_NAME = { pad: "Pad (RGB, nicht anschlagdynamisch)", button: "Taste", knob: "Drehknopf (endlich, 0–127)", fader: "Fader (0–127)", encoder: "Encoder (endlos) mit Drucktaste", display: "7-Segment-Anzeige (2 Ziffern)" };
const ICONS = {
  pad: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2" fill="currentColor"/></svg>',
  button: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="8" width="18" height="8" rx="2"/><path d="M8 12h8"/></svg>',
  knob: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="8"/><path d="M12 12 7 7"/></svg>',
  fader: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3v18"/><rect x="7" y="10" width="10" height="5" rx="1.2" fill="currentColor"/></svg>',
  encoder: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="7"/><path d="M12 2a10 10 0 0 1 10 10M12 22A10 10 0 0 1 2 12"/></svg>',
  display: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 9v6M12 9h3v3h-3v3h3"/></svg>',
  global: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/></svg>'
};

/* ============================================================ Palette wie Firmware (f1midi.c) */
const HUES = [[127, 0, 0], [127, 24, 0], [127, 56, 0], [127, 90, 0], [127, 127, 0], [64, 127, 0], [0, 127, 0], [0, 127, 48],
  [0, 127, 127], [0, 64, 127], [0, 0, 127], [40, 0, 127], [80, 0, 127], [127, 0, 127], [127, 0, 56], [127, 127, 127]];
const HUE_NAMES = ["Rot", "Rotorange", "Orange", "Bernstein", "Gelb", "Limette", "Grün", "Frühling", "Cyan", "Himmelblau", "Blau", "Indigo", "Violett", "Magenta", "Pink", "Weiß"];
function padRGB(v) {               /* -> [r,g,b] 0..127 */
  v &= 127;
  if (!v) return [0, 0, 0];
  const h = HUES[v & 15], l = (v >> 4) + 1;
  return h.map(c => (c * l) >> 3);
}
function ledCss(rgb, base = [87, 91, 100]) {
  const k = x => Math.min(255, Math.round(Math.pow(x / 127, 0.85) * 255));
  const [r, g, b] = rgb.map(k);
  const a = Math.max(r, g, b) / 255;
  return `rgb(${Math.round(base[0] * (1 - a) + r)},${Math.round(base[1] * (1 - a) + g)},${Math.round(base[2] * (1 - a) + b)})`;
}
function mixHex(hex, v) {          /* einfarbige LED, Helligkeit 0..127 */
  const n = parseInt(hex.slice(1), 16), c = [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  const a = Math.pow(Math.max(0, Math.min(127, v)) / 127, 0.55);
  const base = [95, 99, 108];
  return `rgb(${c.map((x, i) => Math.round(base[i] * (1 - a) + x * a)).join(",")})`;
}

/* ============================================================ Zustand */
const S = {
  map: null, def: null, sel: null, layer: 0, bank: 0, mode: "einfach", vorlagen: [], status: null,
  live: { ana: {}, pressed: new Set(), enc: 0, act: new Set() }, midi: null, dirty: false, imF1: null, warnedUnknown: false
};
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const noteName = n => NOTE_NAMES[n % 12] + (Math.floor(n / 12) - 2);
const store = {
  get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* privat */ } }
};
function toast(t, ms = 2400) {
  const el = $("#toast");
  el.textContent = t; el.classList.add("show");
  clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("show"), ms);
}
async function api(path, opt = {}) {
  opt.headers = Object.assign({ "X-ReEdit": "1" }, opt.headers || {});
  const r = await fetch(path, opt);
  return r;
}
async function apiJson(path, body) {
  const r = await api(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({ fehler: "Antwort unlesbar" }));
  if (!r.ok && !j.fehler) j.fehler = "HTTP " + r.status;
  return j;
}

/* ============================================================ Zugriff auf die Belegung */
/* Pads in Bank 2..4 (Pad-Baenke an) kommen aus S.map.baenke, sonst S.map.tasten */
const isPad = id => /^pad\d+$/.test(id);
function banksOn() { return !!S.map.pad_baenke; }
function viewBank() { return banksOn() ? S.bank : 0; }
function btn(id, bank = viewBank()) { return bank && isPad(id) ? S.map.baenke[bank - 1][id] : S.map.tasten[id]; }
function btnEntry(id, l = S.layer) { return btn(id).ebene[l]; }
function anaEntry(id, l = S.layer) { return S.map.regler[id].ebene[l]; }
function encEntry(l = S.layer) { return S.map.encoder.ebene[l]; }
function shiftOn() { return !!S.map.shift_umschalter; }
function effLayer() { return shiftOn() ? S.layer : 0; }

function entryLabel(e, analog = false) {
  if (!e || e.typ === "aus") return "–";
  const ch = e.kanal !== 1 ? "·" + e.kanal : "";
  if (e.typ === "note") return noteName(e.nummer) + ch;
  if (e.typ === "cc") return "CC" + e.nummer + ch;
  if (e.typ === "pc") return "PC" + e.nummer + ch;
  return "?";
}
function entryLong(e) {
  if (!e || e.typ === "aus") return "nichts";
  const ch = " · Kanal " + e.kanal;
  if (e.typ === "note") return "Note " + e.nummer + " (" + noteName(e.nummer) + ")" + ch;
  if (e.typ === "cc") return "CC " + e.nummer + ch;
  return "Programmwechsel " + e.nummer + ch;
}

function changed(rerenderInsp = true) {
  S.dirty = true;
  store.set("reedit.map", JSON.stringify(S.map));
  renderDevice();
  if (rerenderInsp) renderInsp();
}

/* Doppelte Belegungen je Ebene */
function conflicts() {
  const out = [], keys = {};
  const L = shiftOn() ? [0, 1] : [0];
  for (const l of L) {
    const add = (k, who) => { if (!k) return; (keys[l + "|" + k] = keys[l + "|" + k] || []).push(who); };
    for (const id of Object.keys(S.map.tasten)) {
      if (shiftOn() && id === "shift") continue;
      const e = btn(id).ebene[l];
      if (e.typ !== "aus") add(e.typ + ":" + e.kanal + ":" + e.nummer, id);
    }
    for (const id of ANALOG_KEYS) { const e = S.map.regler[id].ebene[l]; if (e.typ !== "aus") add("cc:" + e.kanal + ":" + e.nummer, id); }
    const e = S.map.encoder.ebene[l];
    if (e.typ !== "aus") add("cc:" + e.kanal + ":" + e.nummer, "encoder");
  }
  for (const [k, who] of Object.entries(keys)) if (who.length > 1) {
    const [l, typ, ch, nr] = k.split(/[|:]/);
    out.push({ layer: +l, who, text: `${typ === "note" ? "Note " + nr : typ.toUpperCase() + " " + nr} Kanal ${ch}${shiftOn() ? (l === "1" ? " (SHIFT)" : " (Normal)") : ""}: ${who.map(w => (EL[w] || EL[w.replace("enc_push", "encoder")] || { label: w }).label).join(", ")}` });
  }
  return out;
}
function conflictIds() {
  const s = new Set();
  for (const c of conflicts()) if (!shiftOn() || c.layer === S.layer) c.who.forEach(w => s.add(w === "enc_push" ? "encoder" : w));
  return s;
}

/* ============================================================ SVG zeichnen */
function renderDevice() {
  if (!S.map) return;
  const showMap = $("#showMap").checked, showLed = $("#showLed").checked;
  const L = effLayer(), local = !!S.map.lokale_leds, warn = conflictIds();
  const live = S.live;
  let s = `
  <defs>
    <linearGradient id="gBody" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a4d55"/><stop offset=".5" stop-color="#3e4148"/><stop offset="1" stop-color="#363940"/></linearGradient>
    <linearGradient id="gEdge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8a8e97"/><stop offset="1" stop-color="#2c2e33"/></linearGradient>
    <radialGradient id="gKnob" cx=".4" cy=".35" r=".75"><stop offset="0" stop-color="#7c8089"/><stop offset=".7" stop-color="#4a4d55"/><stop offset="1" stop-color="#383a40"/></radialGradient>
    <linearGradient id="gCap" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d9dbe0"/><stop offset=".45" stop-color="#a8acb4"/><stop offset=".55" stop-color="#8c9099"/><stop offset="1" stop-color="#c4c7cd"/></linearGradient>
    <linearGradient id="gPadGloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".16"/><stop offset=".35" stop-color="#fff" stop-opacity=".03"/><stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient>
    <filter id="fGlow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="1.6"/></filter>
  </defs>
  <rect x="-1.2" y="-1.2" width="122.4" height="296.4" rx="5.2" fill="url(#gEdge)"/>
  <rect x="0" y="0" width="120" height="294" rx="4.2" fill="url(#gBody)"/>
  <rect x="0" y="0" width="120" height="14.5" rx="4.2" fill="#2d2f35"/><rect x="0" y="8" width="120" height="6.5" fill="#2d2f35"/>
  <circle cx="9" cy="7.3" r="2.3" fill="none" stroke="#e9eaee" stroke-width=".7"/><circle cx="9" cy="7.3" r=".9" fill="#e9eaee"/>
  <text x="12.7" y="9.1" font-family="Arial Black, Arial, sans-serif" font-weight="900" font-size="5" fill="#e9eaee" letter-spacing=".35">TRAKTOR</text>
  <rect x="104" y="3.6" width="10" height="7.4" rx=".6" fill="none" stroke="#e9eaee" stroke-width=".55"/>
  <rect x="106" y="5.2" width="1.6" height="4.2" fill="#e9eaee"/><rect x="109.6" y="5.2" width="1.6" height="4.2" fill="#e9eaee"/><path d="M107.6 5.2 109.6 9.4" stroke="#e9eaee" stroke-width=".9"/>
  <line x1="5" y1="114.5" x2="115" y2="114.5" stroke="#5c5f67" stroke-width=".35"/>
  <line x1="5" y1="150" x2="115" y2="150" stroke="#5c5f67" stroke-width=".35"/>
  <rect x="0" y="270" width="120" height="24" fill="#2d2f35"/><rect x="0" y="270" width="120" height="0.4" fill="#5c5f67"/>
  <text x="8" y="284.5" font-family="Arial, sans-serif" font-weight="700" font-size="5.2" fill="#e9eaee" letter-spacing=".5">KONTROL F1</text>`;
  /* SHIFT-Ebene sichtbar machen */
  if (L === 1) s += `<rect x="70" y="279.2" width="44" height="7" rx="3.5" fill="rgba(111,200,255,.16)" stroke="#6fc8ff" stroke-width=".35"/><text x="92" y="284" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" font-size="3" fill="#9fdcff">SHIFT-EBENE</text>`;

  for (const el of ELEMENTS) {
    const cls = ["el"];
    if (S.sel === el.id || (S.sel === "enc_push" && el.id === "encoder")) cls.push("sel");
    if (live.act.has(el.id)) cls.push("act");
    if (warn.has(el.id)) cls.push("warn");
    s += `<g class="${cls.join(" ")}" data-id="${el.id}">` + drawEl(el, L, showMap, showLed, local) + `</g>`;
  }
  $("#device").innerHTML = s;
}

function warnMark(x, y) {
  return `<g class="warnmark"><circle cx="${x}" cy="${y}" r="1.7" fill="#ffcc4d"/><text x="${x}" y="${y + 1.05}" text-anchor="middle" font-size="2.6" font-weight="800" fill="#222" font-family="Arial">!</text></g>`;
}

function drawEl(el, L, showMap, showLed, local) {
  const live = S.live;
  if (el.kind === "knob") {
    const e = anaEntry(el.id, L), v = live.ana[el.ana] ?? 0.5;
    const a = (-135 + v * 270) * Math.PI / 180, r = 6.3;
    let ticks = "";
    for (let i = 0; i <= 10; i++) {
      const t = (-135 + i * 27) * Math.PI / 180;
      ticks += `<line x1="${el.x + Math.sin(t) * 7.6}" y1="${el.y - Math.cos(t) * 7.6}" x2="${el.x + Math.sin(t) * 8.5}" y2="${el.y - Math.cos(t) * 8.5}" stroke="#9a9ea6" stroke-width=".35"/>`;
    }
    return `<rect class="hit" x="${el.x - 11}" y="${el.y - 10}" width="22" height="${showMap ? 23 : 20}"/>
      <circle class="glow" cx="${el.x}" cy="${el.y}" r="${r + 1.6}" fill="rgba(255,122,26,.18)"/>${ticks}
      <circle cx="${el.x}" cy="${el.y}" r="${r}" fill="#26282d" stroke="#18191c" stroke-width=".3"/>
      <circle cx="${el.x}" cy="${el.y}" r="${r - .5}" fill="url(#gKnob)" stroke="#5d6068" stroke-width=".3" stroke-dasharray=".5 .45"/>
      <circle cx="${el.x}" cy="${el.y}" r="${r - 2.1}" fill="#43464d" stroke="#686c74" stroke-width=".2"/>
      <line x1="${el.x + Math.sin(a) * 1.2}" y1="${el.y - Math.cos(a) * 1.2}" x2="${el.x + Math.sin(a) * (r - .8)}" y2="${el.y - Math.cos(a) * (r - .8)}" stroke="#f2f3f5" stroke-width=".85" stroke-linecap="round"/>
      <circle class="outline" cx="${el.x}" cy="${el.y}" r="${r + 1.2}"/>
      ${showMap ? `<text class="maplbl ${e.typ === "aus" ? "off" : ""}" x="${el.x}" y="${el.y + 11.2}">${esc(entryLabel(e))}</text>` : `<text class="printlbl" x="${el.x}" y="${el.y + 10.8}">FILTER</text>`}
      ${warnMark(el.x + 6, el.y - 6)}`;
  }
  if (el.kind === "fader") {
    const e = anaEntry(el.id, L), v = live.ana[el.ana] ?? (0.35 + 0.1 * (el.ana % 3));
    const y0 = el.y, y1 = el.y + el.len, cy = y1 - v * el.len;
    let ticks = "";
    for (let i = 0; i <= 10; i++) { const ty = y0 + i * el.len / 10; ticks += `<line x1="${el.x - 6}" y1="${ty}" x2="${el.x - (i % 5 ? 4.6 : 3.8)}" y2="${ty}" stroke="#9a9ea6" stroke-width=".3"/>`; }
    return `<rect class="hit" x="${el.x - 9}" y="${y0 - 4}" width="18" height="${el.len + (showMap ? 14 : 10)}"/>
      <rect class="glow" x="${el.x - 8}" y="${y0 - 4}" width="16" height="${el.len + 8}" rx="2" fill="rgba(255,122,26,.12)"/>${ticks}
      <rect x="${el.x - 1.3}" y="${y0}" width="2.6" height="${el.len}" rx="1.3" fill="#1c1d21" stroke="#5c5f67" stroke-width=".3"/>
      <rect x="${el.x - 5.3}" y="${cy - 3.4}" width="10.6" height="6.8" rx=".9" fill="#0d0e10"/>
      <rect x="${el.x - 5}" y="${cy - 3.1}" width="10" height="6.2" rx=".8" fill="url(#gCap)"/>
      <line x1="${el.x - 5}" y1="${cy}" x2="${el.x + 5}" y2="${cy}" stroke="#1b1c20" stroke-width=".55"/>
      <rect class="outline" x="${el.x - 7.5}" y="${y0 - 3.5}" width="15" height="${el.len + 7}" rx="1.5"/>
      <text class="printlbl" x="${el.x}" y="${y1 + 5}">${el.ana - 3}</text>
      ${showMap ? `<text class="maplbl ${e.typ === "aus" ? "off" : ""}" x="${el.x}" y="${y1 + 8.6}">${esc(entryLabel(e))}</text>` : ""}
      ${warnMark(el.x + 6.5, y0 - 2)}`;
  }
  if (el.kind === "display") {
    return `<rect class="hit" x="${el.x - 9.5}" y="${el.y - 5.5}" width="19" height="11"/>
      <rect x="${el.x - 8.5}" y="${el.y - 4.8}" width="17" height="9.6" rx="1" fill="#070708" stroke="#2f3137" stroke-width=".3"/>
      ${seg7(el.x - 5.6, el.y - 3.3, showLed, banksOn() ? 0x7C : 0x40)}${seg7(el.x + .6, el.y - 3.3, showLed, banksOn() ? DIGITS[viewBank() + 1] : 0x40)}
      <rect class="outline" x="${el.x - 9.3}" y="${el.y - 5.6}" width="18.6" height="11.2" rx="1.4"/>`;
  }
  if (el.kind === "encoder") {
    const e = encEntry(L), p = btnEntry("enc_push", L), a = S.live.enc * Math.PI / 180;
    let knurl = "";
    for (let i = 0; i < 24; i++) { const t = i * 15 * Math.PI / 180 + a; knurl += `<line x1="${el.x + Math.cos(t) * 4.6}" y1="${el.y + Math.sin(t) * 4.6}" x2="${el.x + Math.cos(t) * 5.5}" y2="${el.y + Math.sin(t) * 5.5}" stroke="#62666e" stroke-width=".45"/>`; }
    const pressed = S.live.pressed.has("enc_push");
    return `<rect class="hit" x="${el.x - 8.5}" y="${el.y - 7.5}" width="17" height="${showMap ? 20 : 15}"/>
      <circle class="glow" cx="${el.x}" cy="${el.y}" r="7.6" fill="rgba(255,122,26,.18)"/>
      <circle cx="${el.x}" cy="${el.y}" r="5.8" fill="#2c2e33" stroke="#18191c" stroke-width=".3"/>${knurl}
      <circle cx="${el.x}" cy="${el.y}" r="4.3" fill="${pressed ? "#3a3d45" : "url(#gKnob)"}" stroke="#44474e" stroke-width=".25"/>
      <circle cx="${el.x + Math.sin(a) * 2.8}" cy="${el.y - Math.cos(a) * 2.8}" r=".45" fill="#9aa0aa"/>
      <circle class="outline" cx="${el.x}" cy="${el.y}" r="6.9"/>
      ${showMap ? `<text class="maplbl ${e.typ === "aus" ? "off" : ""}" x="${el.x}" y="${el.y + 9.6}">${esc(entryLabel(e))}</text>
      <text class="maplbl ${p.typ === "aus" ? "off" : ""}" x="${el.x}" y="${el.y + 12.2}" style="font-size:1.75px">⏎ ${esc(entryLabel(p))}</text>` : ""}
      ${warnMark(el.x + 5.5, el.y - 5.5)}`;
  }
  /* Tasten und Pads: Lichtzustand */
  const t = btn(el.id), e = t.ebene[L];
  const pressed = S.live.pressed.has(el.id);
  const isShiftMod = shiftOn() && el.id === "shift";
  let on = pressed;
  if (isShiftMod && L === 1) on = true;
  if (el.kind === "pad") {
    let fill = "#575b64", glow = "";
    if (showLed) {
      let rgb;
      if (local) rgb = padRGB(on ? t.led_an : t.led_aus);
      else rgb = on ? [127, 127, 127] : [0, 0, 24];          /* ohne lokales Licht: Leerlauf-Muster der Firmware */
      fill = ledCss(rgb);
      if (Math.max(...rgb) > 30) glow = `<rect x="${el.x - el.w / 2}" y="${el.y - el.h / 2}" width="${el.w}" height="${el.h}" rx="2.2" fill="${fill}" filter="url(#fGlow)" opacity=".55"/>`;
    }
    const tg = e.umschalter && e.typ !== "aus";
    return `<rect class="hit" x="${el.x - el.w / 2 - 1.5}" y="${el.y - el.h / 2 - 1.2}" width="${el.w + 3}" height="${el.h + 2.4}"/>${glow}
      <rect x="${el.x - el.w / 2}" y="${el.y - el.h / 2}" width="${el.w}" height="${el.h}" rx="2.2" fill="#202125"/>
      <rect x="${el.x - el.w / 2 + .5}" y="${el.y - el.h / 2 + .5}" width="${el.w - 1}" height="${el.h - 1}" rx="1.8" fill="${fill}"/>
      <rect x="${el.x - el.w / 2 + .5}" y="${el.y - el.h / 2 + .5}" width="${el.w - 1}" height="${el.h - 1}" rx="1.8" fill="url(#gPadGloss)"/>
      <rect class="outline" x="${el.x - el.w / 2 - .8}" y="${el.y - el.h / 2 - .8}" width="${el.w + 1.6}" height="${el.h + 1.6}" rx="2.8"/>
      ${showMap ? `<rect x="${el.x - 8}" y="${el.y + 4.6}" width="16" height="4.4" rx="2.2" fill="rgba(0,0,0,.55)"/>
      <text class="maplbl ${e.typ === "aus" ? "off" : ""}" x="${el.x}" y="${el.y + 7.55}">${esc(entryLabel(e))}${tg ? " ⇄" : ""}</text>` : ""}
      ${warnMark(el.x + el.w / 2 - 1.8, el.y - el.h / 2 + 1.8)}`;
  }
  /* Taste */
  let fill = "#5f636c", txt = "#eef0f3";
  if (showLed) {
    const lvl = local ? (on ? t.led_an : t.led_aus) : (on ? 127 : 0);
    if (el.id !== "enc_push") { fill = mixHex(el.col, lvl * 0.85); txt = lvl > 60 ? "#121212" : "#eef0f3"; }
  }
  const tg = e.umschalter && e.typ !== "aus";
  const lbl = isShiftMod ? "⇧ Ebene" : entryLabel(e) + (tg ? " ⇄" : "");
  const x0 = el.x - el.w / 2, y0 = el.y - el.h / 2;
  let body = `<rect class="hit" x="${x0 - 1.4}" y="${y0 - 1.3}" width="${el.w + 2.8}" height="${el.h + (showMap ? 7.2 : 2.6)}"/>
    <rect class="glow" x="${x0 - 1.4}" y="${y0 - 1.4}" width="${el.w + 2.8}" height="${el.h + 2.8}" rx="2" fill="rgba(255,122,26,.18)"/>
    <rect x="${x0}" y="${y0}" width="${el.w}" height="${el.h}" rx="1.1" fill="#202125"/>
    <rect x="${x0 + .35}" y="${y0 + .35}" width="${el.w - .7}" height="${el.h - .7}" rx=".9" fill="${fill}"/>`;
  if (el.stop) {
    body += `<rect x="${el.x - 7.5}" y="${y0 + 1.6}" width="5" height="1.2" rx=".4" fill="rgba(0,0,0,.35)"/><rect x="${el.x + 2.5}" y="${y0 + 1.6}" width="5" height="1.2" rx=".4" fill="rgba(0,0,0,.35)"/>
      <path d="M${el.x - 1.1} ${y0 + 3.9}h2.2v-2.2h-2.2z" fill="${txt}" opacity=".8"/>`;
  } else {
    body += `<text class="btnlbl" x="${el.x}" y="${el.y + .72}" fill="${txt}">${el.label}</text>`;
  }
  body += `<rect class="outline" x="${x0 - .8}" y="${y0 - .8}" width="${el.w + 1.6}" height="${el.h + 1.6}" rx="1.6"/>`;
  if (showMap) body += `<text class="maplbl ${e.typ === "aus" && !isShiftMod ? "off" : ""}" x="${el.x}" y="${el.y + el.h / 2 + 3.4}">${esc(lbl)}</text>`;
  return body + warnMark(x0 + el.w - .6, y0 + .4);
}

const DIGITS = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F];
function seg7(x, y, lit, bits = 0x40) {   /* Segmente a..g = Bit 0..6; Standard "-" wie das Leerlauf-Muster */
  const off = "#1d0f0e", on = lit ? "#ff3b2f" : "#2a1513";
  const w = 4.2, h = 6.6, t = .75;
  const c = i => (bits >> i) & 1 ? on : off;
  const seg = (x1, y1, x2, y2, col) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${col}" stroke-width="${t}" stroke-linecap="round"/>`;
  return seg(x + .5, y, x + w - .5, y, c(0)) + seg(x + w, y + .5, x + w, y + h / 2 - .5, c(1)) + seg(x + w, y + h / 2 + .5, x + w, y + h - .5, c(2)) +
    seg(x + .5, y + h, x + w - .5, y + h, c(3)) + seg(x, y + h / 2 + .5, x, y + h - .5, c(4)) + seg(x, y + .5, x, y + h / 2 - .5, c(5)) +
    seg(x + .5, y + h / 2, x + w - .5, y + h / 2, c(6));
}

/* ============================================================ Inspektor */
function seg(name, options, value, small = true) {
  return `<div class="seg ${small ? "small" : ""}" data-seg="${name}">` + options.map(([v, t]) =>
    `<button data-v="${v}" class="${String(v) === String(value) ? "on" : ""}">${t}</button>`).join("") + `</div>`;
}
function chanSelect(name, value) {
  let o = "";
  for (let i = 1; i <= 16; i++) o += `<option value="${i}" ${i === value ? "selected" : ""}>Kanal ${i}</option>`;
  return `<select data-f="${name}">${o}</select>`;
}
function num(name, value, min = 0, max = 127) {
  return `<input type="number" data-f="${name}" min="${min}" max="${max}" value="${value}">`;
}
function expert() { return S.mode === "experte"; }

function renderInsp() {
  const box = $("#insp");
  if (!S.map) { box.innerHTML = '<p class="empty">Lade …</p>'; return; }
  const el = S.sel && (EL[S.sel] || (S.sel === "enc_push" ? EL.encoder : null));
  if (!el) box.innerHTML = globalPanel();
  else box.innerHTML = elementPanel(el);
  bindInsp();
}

function head(icon, title, sub, extra = "") {
  return `<div class="insp-head"><div class="ico">${ICONS[icon]}</div><div style="flex:1;min-width:0"><h2>${esc(title)}</h2><div class="kind">${esc(sub)}</div></div>${extra}</div>`;
}
function layerTabs() {
  if (!shiftOn()) return expert() ? `<p class="help" style="margin:-6px 0 12px">Zweite Ebene: unter Übersicht „SHIFT als Umschalter“ einschalten.</p>` : "";
  return `<div class="layer-tabs">${seg("layer", [[0, "Normal"], [1, "Mit SHIFT gedrückt"]], S.layer)}</div>`;
}

function elementPanel(el) {
  const back = `<button class="btn ghost" data-act="back" style="padding:4px 10px">Übersicht</button>`;
  if (el.kind === "display") {
    return head("display", "Anzeige", KIND_NAME.display, back) + `
      <div class="card"><h3>So funktioniert sie</h3>
      <p class="help" style="margin:0">Die Anzeige zeigt eine Zahl 0–99, die die Software per CC schickt
        (jetzt: <b>Kanal ${S.map.anzeige.kanal}, CC ${S.map.anzeige.cc}</b>; Wert 100–127 = leer). Nach dem Einschalten steht dort „--“.</p></div>` +
      (expert() ? specialCard() : `<p class="help">Kanal und CC lassen sich in der Experten-Ebene ändern.</p>`);
  }
  if (el.kind === "knob" || el.kind === "fader") return analogPanel(el, back);
  if (el.kind === "encoder") return encoderPanel(el, back);
  return buttonPanel(el, el.id, back);
}

function buttonPanel(el, id, back, embedded = false, title = "Sendet") {
  const t = btn(id), L = effLayer(), e = t.ebene[L];
  const isShiftMod = shiftOn() && id === "shift";
  let h = embedded ? "" : head(el.kind === "pad" ? "pad" : "button", el.label + (el.kind === "pad" && banksOn() ? " · Bank " + (viewBank() + 1) : ""),
    (KIND_NAME[el.kind] || "Taste") + (el.kind === "pad" && banksOn() ? " – Bank oben links wählen" : ""), back) + layerTabs();
  if (isShiftMod) {
    return h + `<div class="card"><h3>SHIFT</h3><p class="help" style="margin:0">SHIFT ist als <b>Umschalter</b> eingestellt: Solange sie gedrückt ist,
      senden alle anderen Elemente ihre Belegung der Ebene „Mit SHIFT“. Sie sendet selbst nichts.</p>
      <div class="row"><button class="btn" data-act="shift-off">SHIFT wieder als normale Taste</button></div></div>` + ledCard(el, id);
  }
  h += `<div class="card"><h3>${title} ${shiftOn() ? `<span class="pill ${L ? "acc" : ""}">${L ? "mit SHIFT" : "normal"}</span>` : ""}</h3>
    ${seg("typ", [["note", "Note"], ["cc", "CC"], ["pc", "Programm"], ["aus", "Nichts"]], e.typ)}`;
  if (e.typ !== "aus") {
    h += `<div class="row"><label>${e.typ === "note" ? "Note" : e.typ === "cc" ? "Controller" : "Programm"}</label>
      <div class="field">${num("nummer", e.nummer)}${e.typ === "note" ? `<span class="note" id="noteName">${noteName(e.nummer)}</span>` : ""}</div></div>
      <div class="row"><label>MIDI-Kanal</label>${chanSelect("kanal", e.kanal)}</div>`;
  }
  h += `</div>`;
  if (e.typ !== "aus" && e.typ !== "pc") {
    h += `<div class="card"><h3>Verhalten</h3>${seg("umschalter", [["false", "Taster"], ["true", "Umschalter"]], String(!!e.umschalter))}
      <p class="help">${e.umschalter ? "Erster Druck = an, zweiter Druck = aus. Loslassen sendet nichts." : "Drücken = an, Loslassen = aus."}</p>`;
    if (expert()) {
      h += `<div class="row"><label>${e.typ === "note" ? "Velocity an" : "Wert an"}</label><div class="grow field"><input type="range" data-f="an" min="0" max="127" value="${e.an}">${num("an", e.an)}</div></div>
        <div class="row"><label>${e.typ === "note" ? "Velocity aus" : "Wert aus"}</label><div class="grow field"><input type="range" data-f="aus" min="0" max="127" value="${e.aus}">${num("aus", e.aus)}</div></div>
        ${e.typ === "note" ? '<p class="help">Aus wird als Note Off mit dieser Velocity gesendet.</p>' : ""}`;
    }
    h += `</div>`;
  } else if (e.typ === "pc" && expert()) {
    h += `<div class="card"><h3>Verhalten</h3><p class="help" style="margin:0">Programmwechsel wird beim Drücken gesendet, beim Loslassen nichts.</p></div>`;
  }
  if (!embedded) {
    h += ledCard(el, id);
    if (el.kind === "pad") {
      h += `<div class="card"><h3>Schnell</h3>
        <div class="row" style="flex-wrap:wrap"><button class="btn" data-act="pads-seq">Auf alle Pads übertragen (fortlaufend)</button>
        ${expert() ? `<button class="btn" data-act="pads-led">Licht auf alle Pads</button>` : ""}</div>
        <p class="help">Übernimmt Typ, Kanal${expert() ? ", Werte" : ""} und Verhalten. Pad 1 bekommt die Nummer ${e.typ === "aus" ? "–" : Math.max(0, e.nummer - el.slot)}, die übrigen fortlaufend (Reihe für Reihe).</p></div>`;
    }
    if (expert() && shiftOn()) h += `<div class="card"><h3>Ebenen</h3><div class="row"><button class="btn" data-act="copy-layer">Diese Ebene auf die andere kopieren</button></div></div>`;
  }
  return h;
}

function ledCard(el, id) {
  const t = btn(id);
  if (id === "enc_push") return "";
  if (!S.map.lokale_leds) {
    return `<div class="card"><h3>Licht</h3><p class="help" style="margin:0">Die Taste leuchtet nur, wenn die Software (z. B. djay) Licht schickt:
      dieselbe ${entryLabel(t.ebene[0]).startsWith("CC") ? "CC" : "Note"} zurück an den F1.</p>
      <div class="row"><button class="btn" data-act="local-on">Tasten selbst leuchten lassen</button></div></div>`;
  }
  if (el.kind === "pad") {
    return `<div class="card"><h3>Licht <span class="pill">leuchtet selbst</span></h3>
      ${colorPicker("led_aus", "Nicht gedrückt", t.led_aus)}${colorPicker("led_an", (t.ebene[0].umschalter ? "Eingeschaltet" : "Gedrückt"), t.led_an)}
      <p class="help">Schickt die Software Licht für diese Taste, gilt das, bis du sie wieder drückst.</p></div>`;
  }
  return `<div class="card"><h3>Licht <span class="pill">leuchtet selbst</span></h3>
    <div class="row"><label>Nicht gedrückt</label><div class="grow field"><input type="range" data-f="led_aus" min="0" max="127" value="${t.led_aus}"><span class="pill">${t.led_aus}</span></div></div>
    <div class="row"><label>${t.ebene[0].umschalter ? "Eingeschaltet" : "Gedrückt"}</label><div class="grow field"><input type="range" data-f="led_an" min="0" max="127" value="${t.led_an}"><span class="pill">${t.led_an}</span></div></div></div>`;
}

function colorPicker(field, title, v) {
  const hue = v ? (v & 15) : -1, lvl = v ? (v >> 4) + 1 : 8;
  let sw = `<div class="sw-c off ${v === 0 ? "on" : ""}" data-col="${field}" data-hue="-1" title="Aus"></div>`;
  for (let i = 0; i < 16; i++) {
    const c = ledCss(padRGB(16 * 7 + i));
    sw += `<div class="sw-c ${hue === i ? "on" : ""}" data-col="${field}" data-hue="${i}" title="${HUE_NAMES[i]}" style="background:${c}"></div>`;
  }
  return `<div class="row top"><label>${title}</label><div class="grow">
      <div class="colorrow"><div class="colorprev" style="background:${ledCss(padRGB(v))}"></div>
      <div class="grow"><input type="range" data-lvl="${field}" min="1" max="8" value="${lvl}" ${v ? "" : "disabled"} title="Helligkeit"></div>
      <span class="pill">${v ? HUE_NAMES[hue] + " " + lvl + "/8" : "aus"}</span></div>
      <div class="swatches" style="margin-top:8px;grid-template-columns:repeat(9,1fr)">${sw}</div></div></div>`;
}

function analogPanel(el, back) {
  const e = anaEntry(el.id, effLayer());
  let h = head(el.kind, el.label, KIND_NAME[el.kind], back) + layerTabs();
  h += `<div class="card"><h3>Sendet ${shiftOn() ? `<span class="pill ${effLayer() ? "acc" : ""}">${effLayer() ? "mit SHIFT" : "normal"}</span>` : ""}</h3>
    ${seg("atyp", [["cc", "Controller (CC)"], ["aus", "Nichts"]], e.typ)}`;
  if (e.typ !== "aus") {
    h += `<div class="row"><label>Controller</label>${num("nummer", e.nummer)}</div>
      <div class="row"><label>MIDI-Kanal</label>${chanSelect("kanal", e.kanal)}</div>`;
  }
  h += `</div>`;
  if (e.typ !== "aus" && expert()) {
    h += `<div class="card"><h3>Bereich</h3>
      <div class="row"><label>${el.kind === "fader" ? "Unten" : "Links"}</label><div class="grow field"><input type="range" data-f="min" min="0" max="127" value="${e.min}">${num("min", e.min)}</div></div>
      <div class="row"><label>${el.kind === "fader" ? "Oben" : "Rechts"}</label><div class="grow field"><input type="range" data-f="max" min="0" max="127" value="${e.max}">${num("max", e.max)}</div></div>
      <div class="row"><button class="btn" data-act="invert">Umkehren</button><span class="help" style="margin:0">Unten größer als oben = umgekehrte Richtung.</span></div></div>`;
    if (shiftOn()) h += `<div class="card"><h3>Ebenen</h3><div class="row"><button class="btn" data-act="copy-layer">Diese Ebene auf die andere kopieren</button></div></div>`;
  } else if (e.typ !== "aus") {
    h += `<p class="help">Wertebereich 0–127. Begrenzen oder umkehren: Experten-Ebene.</p>`;
  }
  return h;
}

function encoderPanel(el, back) {
  const e = encEntry(effLayer());
  let h = head("encoder", "Encoder", KIND_NAME.encoder, back) + layerTabs();
  h += `<div class="card"><h3>Drehen ${shiftOn() ? `<span class="pill ${effLayer() ? "acc" : ""}">${effLayer() ? "mit SHIFT" : "normal"}</span>` : ""}</h3>
    ${seg("etyp", [["cc", "Controller (CC)"], ["aus", "Nichts"]], e.typ)}`;
  if (e.typ !== "aus") {
    h += `<div class="row"><label>Controller</label>${num("nummer", e.nummer)}</div>
      <div class="row"><label>MIDI-Kanal</label>${chanSelect("kanal", e.kanal)}</div>
      <div class="row top"><label>Art</label><div class="grow">${seg("modus", [["relativ", "Relativ"], ["relativ64", "Relativ 64"], ["absolut", "Absolut"]], e.modus)}
      <p class="help">${{ relativ: "Rechts 1…7, links 127…121 (Zweierkomplement). Für Traktor, Ableton „Relative (2's Comp.)“, djay.",
        relativ64: "Rechts 65…71, links 63…57 (Mitte 64). Für Software mit „Relative (Binary Offset)“.",
        absolut: "Zählt selbst 0…127 und sendet den Wert – wie ein Knopf ohne Anschlag. Startet bei 0." }[e.modus]}</p></div></div>`;
  }
  h += `</div>`;
  if (banksOn()) h += `<div class="card"><h3>Mit SHIFT drehen</h3><p class="help" style="margin:0">Pad-Bänke sind an:
    SHIFT gedrückt halten und drehen wechselt die Pad-Bank 1–4 (Anzeige „b1“–„b4“). Der Encoder sendet dabei nichts.
    Gewechselt wird nur, solange kein Pad gedrückt ist.</p></div>`;
  h += `<div data-push="1">` + buttonPanel(EL.encoder, "enc_push", "", true, "Drücken sendet") + `</div>`;
  return h;
}

function globalPanel() {
  const fl = S.status;
  let h = head("global", S.map.name || "Ohne Namen", "Belegung · " + (S.dirty ? "geändert" : "gespeichert im Browser"));
  h += `<div class="card"><h3>Name</h3><input type="text" data-g="name" maxlength="23" value="${esc(S.map.name || "")}" placeholder="z. B. Live-Set Clubabend">
    <p class="help">Steht später im F1 (bis 23 Zeichen, nur ASCII).</p></div>`;
  if (S.imF1) {
    const same = JSON.stringify(canon(S.imF1.belegung)) === JSON.stringify(canon(S.map));
    h += `<div class="card"><h3>Im F1 ${same ? '<span class="pill acc">gleich</span>' : '<span class="pill warn">anders</span>'}</h3>
      <p class="help" style="margin:0">„${esc(S.imF1.belegung.name || "Ohne Namen")}“ – ${S.imF1.zeit ? "Stand " + esc(S.imF1.zeit.replace("T", " ").slice(0, 16)) : ""}.
      ${same ? "Der Editor zeigt genau diese Belegung." : "Der Editor zeigt eine andere Belegung als im F1 – der Live-Test passt dann nicht."}</p>
      ${same ? "" : '<div class="row"><button class="btn" data-act="load-imf1">Belegung aus dem F1 übernehmen</button></div>'}</div>`;
  }
  h += `<div class="card"><h3>Grundfunktionen</h3>
    <div class="row"><label class="toggle"><input type="checkbox" data-g="shift_umschalter" ${shiftOn() ? "checked" : ""}><span class="sw"></span><span><b style="color:var(--text)">SHIFT als Umschalter</b><br><span class="help" style="margin:0">Mit gedrückter SHIFT-Taste gilt eine zweite Belegung für alle Elemente.</span></span></label></div>
    <div class="row"><label class="toggle"><input type="checkbox" data-g="pad_baenke" ${banksOn() ? "checked" : ""}><span class="sw"></span><span><b style="color:var(--text)">Pad-Bänke (SHIFT + Encoder)</b><br><span class="help" style="margin:0">Vier Bänke für die 16 Pads, jede mit eigenen Noten/CCs und Farben. Am F1: SHIFT halten und Encoder drehen, die Anzeige zeigt „b1“–„b4“.</span></span></label></div>
    <div class="row"><label class="toggle"><input type="checkbox" data-g="lokale_leds" ${S.map.lokale_leds ? "checked" : ""}><span class="sw"></span><span><b style="color:var(--text)">Tasten leuchten selbst</b><br><span class="help" style="margin:0">Licht beim Drücken bzw. im Umschalt-Zustand – auch ohne Software-Rückmeldung.</span></span></label></div></div>`;
  h += `<div class="card"><h3>Vorlagen</h3><div class="tpl">` + S.vorlagen.filter(v => v.belegung).map((v, i) =>
    `<button data-tpl="${i}"><b>${esc(v.name)}</b><span>${esc(v.beschreibung || "")}</span></button>`).join("") + `</div></div>`;
  const cf = conflicts();
  if (cf.length) h += `<div class="card"><h3>Doppelt belegt <span class="pill warn">${cf.length}</span></h3><ul class="warnlist">${cf.map(c => `<li>${esc(c.text)}</li>`).join("")}</ul>
    <p class="help">Erlaubt, aber meist ein Versehen: Die Software kann diese Elemente nicht unterscheiden.</p></div>`;
  if (expert()) {
    h += specialCard();
    h += overviewCard();
    h += `<div class="card"><h3>Tabelle im Image <span class="pill">0x1681C · 432 Byte</span></h3><div class="hex" id="hexView">…</div></div>`;
  }
  if (fl) {
    h += `<div class="card"><h3>System</h3>
      <div class="row"><label>Basis</label><span class="help" style="margin:0">${fl.basis ? "✓ " : "✗ "}${esc(fl.basis_info)}</span></div>
      <div class="row"><label>Flashen</label><span class="help" style="margin:0">${fl.flashen ? "✓ möglich (" + esc(fl.flashen_info || "") + ")" : esc(fl.flashen_grund)}</span></div>
      ${fl.datenordner ? `<div class="row"><label>Datenordner</label><span class="help" style="margin:0"><code>${esc(fl.datenordner)}</code></span></div>` : ""}
      ${fl.basis ? "" : '<div class="row"><button class="btn" data-act="basis">Basis-Firmware einrichten …</button></div>'}</div>`;
  }
  return h;
}

function specialCard() {
  const a = S.map.anzeige, d = S.map.dump;
  return `<div class="card"><h3>Rückmeldung & Sonderfunktionen</h3>
    <div class="row"><label>Anzeige 0–99</label><div class="field">${chanSelectG("anzeige.kanal", a.kanal)} CC ${numG("anzeige.cc", a.cc)}</div></div>
    <div class="row"><label>LED roh (1–80)</label><div class="field">${chanSelectG("roh_led_kanal", S.map.roh_led_kanal)}</div></div>
    <div class="row"><label>Zustand senden</label><div class="field">${chanSelectG("dump.kanal", d.kanal)} CC ${numG("dump.cc", d.cc)}</div></div>
    <p class="help">Licht vom Host: Dieselbe Note bzw. derselbe CC, den eine Taste (Ebene Normal) sendet, steuert ihr Licht (Pads: Wert = Farbe, 16 Farbtöne × 8 Stufen).
      Sonst: CC n auf dem Roh-Kanal setzt LED-Byte n direkt. „Zustand senden“ lässt den F1 alle Regler und gedrückten Tasten neu melden.</p></div>`;
}
function chanSelectG(path, v) { let o = ""; for (let i = 1; i <= 16; i++) o += `<option value="${i}" ${i === v ? "selected" : ""}>Kanal ${i}</option>`; return `<select data-gp="${path}">${o}</select>`; }
function numG(path, v) { return `<input type="number" data-gp="${path}" min="0" max="127" value="${v}">`; }

function overviewCard() {
  const L = effLayer();
  let rows = "";
  const typ = e => e.typ === "aus" ? "–" : e.typ === "note" ? "Note" : e.typ.toUpperCase();
  const add = (id, label, e, extra = "") => rows += `<tr data-goto="${id}" class="${S.sel === id ? "sel" : ""}"><td>${esc(label)}</td><td>${typ(e)}</td><td>${e.typ === "aus" ? "" : e.nummer + (e.typ === "note" ? " <span style='color:var(--dim)'>" + noteName(e.nummer) + "</span>" : "")}</td><td>${e.typ === "aus" ? "" : e.kanal}</td><td>${extra}</td></tr>`;
  for (const el of ELEMENTS) {
    if (el.kind === "knob" || el.kind === "fader") { const e = anaEntry(el.id, L); add(el.id, el.label, e, e.typ === "aus" ? "" : e.min + "–" + e.max); }
    else if (el.kind === "encoder") { const e = encEntry(L); add("encoder", "Encoder drehen", e, e.modus); const p = btnEntry("enc_push", L); add("enc_push", "Encoder drücken", p, p.umschalter ? "Umschalter" : ""); }
    else if (el.kind !== "display") { const e = btnEntry(el.id, L); add(el.id, el.label, e, shiftOn() && el.id === "shift" ? "Ebenen-Umschalter" : (e.umschalter ? "Umschalter" : "")); }
  }
  return `<div class="card"><h3>Übersicht ${shiftOn() ? `<span class="pill ${L ? "acc" : ""}">${L ? "mit SHIFT" : "normal"}</span>` : ""}</h3>
    <div style="max-height:340px;overflow:auto"><table class="ov"><thead><tr><th>Element</th><th>Typ</th><th>Nr.</th><th>Kanal</th><th></th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
}

/* ---- Ereignisse im Inspektor */
function curTarget() {
  if (!S.sel) return null;
  const L = effLayer();
  if (S.sel === "encoder") return { kind: "enc", e: encEntry(L) };
  if (ANALOG_KEYS.includes(S.sel)) return { kind: "ana", e: anaEntry(S.sel, L) };
  if (S.map.tasten[S.sel]) return { kind: "btn", e: btnEntry(S.sel, L), t: btn(S.sel) };
  return null;
}
function clamp(v, lo, hi) { v = parseInt(v, 10); if (isNaN(v)) v = lo; return Math.max(lo, Math.min(hi, v)); }

function bindInsp() {
  const box = $("#insp");
  box.querySelectorAll("[data-seg]").forEach(sg => sg.querySelectorAll("button").forEach(b => b.onclick = () => {
    const name = sg.dataset.seg, v = b.dataset.v;
    if (name === "layer") { setLayer(+v); return; }
    let tg = curTarget();
    if (sg.closest("[data-push]")) tg = { kind: "btn", e: btnEntry("enc_push", effLayer()), t: btn("enc_push") };
    if (!tg) return;
    if (name === "typ" || name === "atyp" || name === "etyp") {
      const old = tg.e.typ;
      tg.e.typ = v;
      if (old === "aus" && v !== "aus" && tg.e.nummer === undefined) tg.e.nummer = 0;
    } else if (name === "umschalter") tg.e.umschalter = v === "true";
    else if (name === "modus") tg.e.modus = v;
    changed();
  }));
  /* Felder des gewählten Elements (Encoder-Drücken-Karte hat eigene Ziele) */
  box.querySelectorAll("[data-f]").forEach(inp => {
    const ev = inp.type === "range" ? "input" : "change";
    inp.addEventListener(ev, () => {
      let tg = curTarget();
      if (inp.closest("[data-push]")) tg = { kind: "btn", e: btnEntry("enc_push", effLayer()), t: btn("enc_push") };
      if (!tg) return;
      const f = inp.dataset.f;
      if (f === "led_aus" || f === "led_an") { tg.t[f] = clamp(inp.value, 0, 127); changed(inp.type !== "range"); if (inp.type === "range") { inp.nextElementSibling.textContent = tg.t[f]; } return; }
      if (f === "kanal") tg.e.kanal = clamp(inp.value, 1, 16);
      else tg.e[f] = clamp(inp.value, 0, 127);
      if (inp.type === "range") {             /* Schieber + Zahl synchron, ohne Neuaufbau beim Ziehen */
        const twin = inp.parentElement.querySelector('input[type=number][data-f="' + f + '"]');
        if (twin) twin.value = tg.e[f];
        changed(false);
      } else changed();
    });
    if (inp.dataset.f === "nummer" && inp.type === "number") inp.addEventListener("input", () => {
      const n = $("#noteName"); if (n) n.textContent = noteName(clamp(inp.value, 0, 127));
    });
  });
  box.querySelectorAll("[data-col]").forEach(sw => sw.onclick = () => {
    const tg = curTarget(); if (!tg || !tg.t) return;
    const f = sw.dataset.col, hue = +sw.dataset.hue;
    if (hue < 0) tg.t[f] = 0;
    else { const lvl = tg.t[f] ? (tg.t[f] >> 4) + 1 : 8; tg.t[f] = 16 * (lvl - 1) + hue; }
    changed();
  });
  box.querySelectorAll("[data-lvl]").forEach(r => r.addEventListener("input", () => {
    const tg = curTarget(); if (!tg || !tg.t) return;
    const f = r.dataset.lvl, v = tg.t[f]; if (!v) return;
    tg.t[f] = 16 * (clamp(r.value, 1, 8) - 1) + (v & 15);
    const row = r.closest(".row");
    row.querySelector(".colorprev").style.background = ledCss(padRGB(tg.t[f]));
    row.querySelector(".pill").textContent = HUE_NAMES[tg.t[f] & 15] + " " + r.value + "/8";
    changed(false);
  }));
  box.querySelectorAll("[data-g]").forEach(inp => inp.addEventListener("change", () => {
    const g = inp.dataset.g;
    if (inp.type === "checkbox") {
      S.map[g] = inp.checked;
      if (g === "shift_umschalter" && !inp.checked) setLayer(0, false);
      if (g === "shift_umschalter" && inp.checked) toast("SHIFT schaltet jetzt die zweite Ebene. Oben links auf „Mit SHIFT“ wechseln, um sie zu belegen.", 4200);
    } else S.map[g] = inp.value.replace(/[^\x20-\x7e]/g, "").slice(0, 23);
    changed();
    updateLayerSeg();
  }));
  box.querySelectorAll("[data-gp]").forEach(inp => inp.addEventListener("change", () => {
    const [a, b] = inp.dataset.gp.split(".");
    const v = clamp(inp.value, inp.tagName === "SELECT" ? 1 : 0, inp.tagName === "SELECT" ? 16 : 127);
    if (b) S.map[a][b] = v; else S.map[a] = v;
    changed();
  }));
  box.querySelectorAll("[data-tpl]").forEach(b => b.onclick = () => {
    const v = S.vorlagen.filter(x => x.belegung)[+b.dataset.tpl];
    confirmDlg("Vorlage laden?", `„${esc(v.name)}“ ersetzt die aktuelle Belegung.`, "Laden").then(ok => {
      if (!ok) return;
      loadMapping(structuredClone(v.belegung)); toast("Vorlage geladen: " + v.name);
    });
  });
  box.querySelectorAll("[data-goto]").forEach(tr => tr.onclick = () => select(tr.dataset.goto === "enc_push" ? "enc_push" : tr.dataset.goto));
  box.querySelectorAll("[data-act]").forEach(b => b.onclick = () => action(b.dataset.act));
  if ($("#hexView")) refreshHex();
}

function canon(m) {                   /* Vergleich ohne Beschreibung o. Ä. */
  const { name, shift_umschalter, lokale_leds, anzeige, roh_led_kanal, dump, tasten, regler, encoder } = m;
  return { name, shift_umschalter, lokale_leds, anzeige, roh_led_kanal, dump, tasten, regler, encoder };
}

function action(a) {
  const L = effLayer();
  if (a === "back") return select(null);
  if (a === "basis") return openBase();
  if (a === "load-imf1") { loadMapping(structuredClone(S.imF1.belegung)); return toast("Belegung aus dem F1 übernommen: " + (S.imF1.belegung.name || "")); }
  if (a === "local-on") { S.map.lokale_leds = true; changed(); return toast("Tasten leuchten jetzt selbst. Farbe bzw. Helligkeit je Taste einstellbar."); }
  if (a === "shift-off") { S.map.shift_umschalter = false; setLayer(0, false); changed(); updateLayerSeg(); return; }
  if (a === "invert") { const e = anaEntry(S.sel, L); [e.min, e.max] = [e.max, e.min]; return changed(); }
  if (a === "copy-layer") {
    const o = 1 - L;
    if (S.sel === "encoder") { S.map.encoder.ebene[o] = structuredClone(encEntry(L)); S.map.tasten.enc_push.ebene[o] = structuredClone(btnEntry("enc_push", L)); }
    else if (ANALOG_KEYS.includes(S.sel)) S.map.regler[S.sel].ebene[o] = structuredClone(anaEntry(S.sel, L));
    else S.map.tasten[S.sel].ebene[o] = structuredClone(btnEntry(S.sel, L));
    changed(); return toast("Auf Ebene „" + (o ? "Mit SHIFT" : "Normal") + "“ kopiert.");
  }
  if (a === "pads-seq") {
    const src = btnEntry(S.sel, L), base = Math.max(0, src.nummer - EL[S.sel].slot);
    for (let i = 0; i < 16; i++) {
      const e = btn("pad" + (i + 1)).ebene[L];
      Object.assign(e, structuredClone(src));
      e.nummer = Math.min(127, base + i);
    }
    changed(); return toast("Alle 16 Pads: " + entryLabel(btnEntry("pad1", L)) + " … " + entryLabel(btnEntry("pad16", L)));
  }
  if (a === "pads-led") {
    const t = btn(S.sel);
    for (let i = 0; i < 16; i++) { const p = btn("pad" + (i + 1)); p.led_aus = t.led_aus; p.led_an = t.led_an; }
    changed(); return toast("Licht auf alle Pads übertragen.");
  }
}

async function refreshHex() {
  const j = await apiJson("/api/pruefen", S.map);
  const box = $("#hexView"); if (!box) return;
  if (!j.ok) { box.textContent = "Ungültig: " + (j.fehler || "?"); return; }
  const b = j.tabelle.match(/../g);
  let out = "";
  for (let i = 0; i < b.length; i += 16) out += (0x1681C + i).toString(16).toUpperCase().padStart(5, "0") + "  " + b.slice(i, i + 16).join(" ") + "\n";
  box.textContent = out;
}

/* ============================================================ Auswahl / Ebene / Modus */
function select(id) {
  S.sel = id === "enc_push" ? "encoder" : id;
  renderDevice(); renderInsp();
  $("#stageHint").classList.toggle("hidden", !!id);
}
function setLayer(l, render = true) {
  S.layer = shiftOn() ? l : 0;
  updateLayerSeg();
  $("#stage").classList.toggle("shift-view", S.layer === 1);
  if (render) { renderDevice(); renderInsp(); }
}
function updateBankSeg() {
  const on = !!(S.map && banksOn());
  $("#bankSeg").classList.toggle("hidden", !on); $("#bankLbl").classList.toggle("hidden", !on);
  $("#bankSeg").querySelectorAll("button").forEach(b => b.classList.toggle("on", +b.dataset.bank === viewBank()));
}
function setBank(b, render = true) {
  S.bank = Math.max(0, Math.min(3, b)); updateBankSeg();
  if (render) { renderDevice(); renderInsp(); }
}
function updateLayerSeg() {
  updateBankSeg();
  const sg = $("#layerSeg");
  sg.querySelectorAll("button").forEach(b => { b.classList.toggle("on", +b.dataset.layer === S.layer); b.disabled = !shiftOn() && +b.dataset.layer === 1; });
  sg.title = shiftOn() ? "" : "Zweite Ebene: in der Übersicht „SHIFT als Umschalter“ einschalten";
}
function setMode(m) {
  S.mode = m; store.set("reedit.mode", m);
  $("#modeSeg").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.mode === m));
  $("#monitor").classList.toggle("collapsed", m !== "experte" || !S.midi);
  renderInsp();
}
function loadMapping(m) {
  S.map = mergeDefault(m); S.dirty = true;
  store.set("reedit.map", JSON.stringify(m));
  if (!shiftOn()) S.layer = 0;
  updateLayerSeg(); renderDevice(); renderInsp();
}

/* Wurde der F1 inzwischen anders beschrieben (anderes Fenster, Kommandozeile)? Ohne ungespeicherte Änderungen
   übernimmt der Editor die neue Belegung, sonst nur ein Hinweis. */
async function checkImF1() {
  const r = await api("/api/im_f1");
  if (!r.ok) return;
  const d = await r.json();
  if (!d || !d.belegung) return;
  d.belegung = mergeDefault(d.belegung);
  if (S.imF1 && S.imF1.sha256 && S.imF1.sha256 === d.sha256) return;
  const same = S.imF1 && JSON.stringify(canon(S.imF1.belegung)) === JSON.stringify(canon(d.belegung));
  S.imF1 = d;
  if (same) return;
  if (!S.dirty) {
    loadMapping(structuredClone(d.belegung)); S.dirty = false; renderInsp();
    toast("Im F1 steckt jetzt „" + (d.belegung.name || "Ohne Namen") + "“ – der Editor zeigt diese Belegung.", 5000);
  } else {
    renderInsp();
    toast("Im F1 steckt jetzt eine andere Belegung („" + (d.belegung.name || "") + "“). Übernehmen: Übersicht → „Im F1“.", 7000);
  }
}

/* ============================================================ Dateien */
function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
const fileBase = () => (S.map.name || "Belegung").replace(/[^A-Za-z0-9_-]+/g, "_").replace(/^_|_$/g, "") || "Belegung";

async function saveJson() {
  const j = await apiJson("/api/pruefen", S.map);
  if (!j.ok) return toast("Nicht gespeichert: " + j.fehler, 5000);
  download(new Blob([JSON.stringify(S.map, null, 1)], { type: "application/json" }), fileBase() + ".reedit.json");
  S.dirty = false; renderInsp();
}
async function makeImage() {
  const r = await api("/api/image", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(S.map) });
  if (!r.ok) { const j = await r.json().catch(() => ({})); return toast("Keine Firmware erzeugt: " + (j.fehler || r.status), 6000); }
  const blob = await r.blob();
  download(blob, "ReEdit_" + fileBase() + ".bin");
  toast("Firmware-Datei erzeugt (SHA " + (r.headers.get("X-SHA256") || "").slice(0, 12) + "…). Flashen: f1dfu download … oder hier „In den F1 schreiben“.", 6000);
}
async function openFile(f) {
  if (/\.bin$/i.test(f.name)) {
    const r = await api("/api/lesen", { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: await f.arrayBuffer() });
    const j = await r.json();
    if (!j.ok) return toast(j.fehler || "Nicht lesbar", 5000);
    loadMapping(j.belegung); return toast("Belegung aus Firmware gelesen: " + (j.belegung.name || f.name));
  }
  let m;
  try { m = JSON.parse(await f.text()); } catch (e) { return toast("Keine gültige JSON-Datei.", 4000); }
  const full = mergeDefault(m);
  const j = await apiJson("/api/pruefen", full);
  if (!j.ok) return toast("Belegung ungültig: " + j.fehler, 6000);
  loadMapping(full); toast("Geöffnet: " + (full.name || f.name));
}
function mergeDefault(m) {             /* fehlende Teile mit der Standardbelegung auffüllen */
  const d = structuredClone(S.def);
  const out = Object.assign(d, m);
  out.tasten = Object.assign(structuredClone(S.def.tasten), m.tasten || {});
  out.regler = Object.assign(structuredClone(S.def.regler), m.regler || {});
  out.encoder = m.encoder || structuredClone(S.def.encoder);
  out.baenke = Array.isArray(m.baenke) && m.baenke.length === 3 ? m.baenke : structuredClone(S.def.baenke);
  return out;
}

/* ============================================================ Dialoge */
function confirmDlg(title, html, yes = "OK") {
  const d = $("#dlgConfirm");
  $("#cfTitle").textContent = title; $("#cfBody").innerHTML = html; $("#cfYes").textContent = yes;
  d.showModal();
  return new Promise(res => {
    $("#cfYes").onclick = () => { d.close(); res(true); };
    $("#cfNo").onclick = () => { d.close(); res(false); };
    d.oncancel = () => res(false);
  });
}

const FLASH_STEPS = ["Datei pruefen", "F1 suchen", "In den DFU-Modus wechseln", "Firmware schreiben", "Neustart und Kontrolle", "Fertig"];
const FLASH_TXT = ["Datei prüfen", "F1 suchen", "In den Update-Modus wechseln", "Firmware schreiben", "Neustart und Kontrolle", "Fertig"];
async function openFlash() {
  const d = $("#dlgFlash"), body = $("#flashBody"), foot = $("#flashFoot");
  d.querySelector("h2").textContent = "In den F1 schreiben";
  S.status = await apiJson("/api/status");
  const st = S.status;
  const chk = await apiJson("/api/pruefen", S.map);
  const cf = conflicts();
  let h = `<p>Belegung <b>„${esc(S.map.name || "Ohne Namen")}“</b>${S.map.shift_umschalter ? " · SHIFT-Ebene" : ""}${S.map.lokale_leds ? " · Tasten leuchten selbst" : ""}</p>`;
  if (!chk.ok) h += `<div class="msg err">Belegung ungültig: ${esc(chk.fehler)}</div>`;
  if (!st.basis) h += `<div class="msg err">${esc(st.basis_info)}</div>`;
  if (st.flashen && st.flashen_experimentell) h += `<div class="msg warn">Experimentell: Flashen ${st.plattform === "darwin" ? "auf dem Mac" : "auf diesem System"} (${esc(st.flashen_info || "libusb")}) ist am Gerät noch nicht getestet. Sicherer Weg: Firmware-Datei erzeugen und unter Windows schreiben.</div>`;
  if (cf.length) h += `<div class="msg warn">${cf.length} doppelte Belegung(en) – siehe Übersicht. Schreiben geht trotzdem.</div>`;
  foot.innerHTML = "";
  const close = `<button class="btn ghost" id="flClose">Schließen</button>`;
  if (!st.flashen) {
    h += `<div class="msg warn">${esc(st.flashen_grund)}</div>
      <p class="help">Die Firmware-Datei kannst du hier erzeugen und dann auf einem Rechner schreiben, auf dem Re:Edit flashen kann (Windows mit NI-Treiber; Mac mit Re:Edit, experimentell): „Öffnen“ → Datei → „In den F1 schreiben“, oder mit <code>f1dfu download DATEI --schreiben-freigegeben</code>.</p>`;
    foot.innerHTML = close + (st.basis ? "" : `<button class="btn" id="flBase">Basis-Firmware einrichten …</button>`) +
      `<button class="btn primary" id="flImg" ${chk.ok && st.basis ? "" : "disabled"}>Firmware-Datei erzeugen</button>`;
    body.innerHTML = h; d.showModal();
    $("#flClose").onclick = () => d.close();
    if ($("#flBase")) $("#flBase").onclick = () => { d.close(); openBase(); };
    if ($("#flImg")) $("#flImg").onclick = () => { d.close(); makeImage(); };
    return;
  }
  h += `<ul class="steps" id="flSteps">${FLASH_TXT.map(t => `<li><span class="st"></span>${t}</li>`).join("")}</ul>
    <div class="msg warn">Vorher Traktor und den Controller Editor beenden. F1 während des Schreibens nicht abziehen (etwa 30–60 s).</div>
    <label class="check"><input type="checkbox" id="flOk"><span>Ich weiß, dass die Firmware des F1 neu geschrieben wird. Zurück zum NI-Original geht jederzeit (docs/ANLEITUNG_FLASHEN.md, Abschnitt 6).</span></label>
    <div class="flashlog hidden" id="flLog"></div><div id="flRes"></div>`;
  body.innerHTML = h;
  foot.innerHTML = close + (st.basis ? "" : `<button class="btn" id="flBase">Basis-Firmware einrichten …</button>`) +
    `<button class="btn primary" id="flGo" disabled>Jetzt schreiben</button>`;
  d.showModal();
  $("#flClose").onclick = () => d.close();
  if ($("#flBase")) $("#flBase").onclick = () => { d.close(); openBase(); };
  $("#flOk").onchange = e => { $("#flGo").disabled = !(e.target.checked && chk.ok && st.basis); };
  $("#flGo").onclick = startFlash;
}
async function startFlash() {
  $("#flGo").disabled = true; $("#flOk").disabled = true; $("#flClose").disabled = true;
  $("#flLog").classList.remove("hidden");
  const j = await apiJson("/api/flash", { bestaetigt: true, belegung: S.map });
  if (!j.ok) { $("#flRes").innerHTML = `<div class="msg err">${esc(j.fehler || "Start fehlgeschlagen")}</div>`; $("#flClose").disabled = false; return; }
  const poll = async () => {
    const s = await apiJson("/api/flash/status");
    $("#flLog").textContent = s.log.join("\n"); $("#flLog").scrollTop = 1e9;
    const idx = FLASH_STEPS.indexOf(s.step);
    $("#flSteps").querySelectorAll("li").forEach((li, i) => {
      li.className = i < idx || (s.state === "fertig" && i <= idx) ? "done" : i === idx ? (s.state === "fehler" ? "bad" : "doing") : "";
    });
    if (s.state === "laeuft") return setTimeout(poll, 900);
    $("#flClose").disabled = false;
    $("#flRes").innerHTML = s.state === "fertig"
      ? `<div class="msg ok">Fertig – die Belegung ist im F1. Er meldet sich gleich wieder als MIDI-Gerät.</div>`
      : `<div class="msg err">Nicht fertig geworden. Das Protokoll oben zeigt, wo. Der F1 lässt sich immer über den Update-Modus neu beschreiben.</div>`;
    if (s.state === "fertig") { S.dirty = false; S.imF1 = { belegung: structuredClone(S.map), zeit: new Date().toISOString() }; renderInsp(); }
  };
  poll();
}

const READ_STEPS = ["F1 suchen", "In den DFU-Modus wechseln", "Firmware lesen", "Neustart", "Fertig"];
const READ_TXT = ["F1 suchen", "In den Update-Modus wechseln", "Belegung lesen", "Neustart", "Fertig"];
async function openRead() {
  const d = $("#dlgFlash"), body = $("#flashBody"), foot = $("#flashFoot");
  d.querySelector("h2").textContent = "Belegung vom F1 lesen";
  body.innerHTML = `<p>Re:Edit liest die Belegung, die gerade im F1 steckt, und zeigt sie im Editor an.
      <b>Es wird nichts geschrieben</b>, der F1 startet dafür zweimal kurz neu (etwa 30 s).</p>
    <ul class="steps" id="flSteps">${READ_TXT.map(t => `<li><span class="st"></span>${t}</li>`).join("")}</ul>
    <div class="msg warn">Traktor und den Controller Editor vorher beenden. ${S.dirty ? "Deine ungespeicherten Änderungen im Editor werden danach ersetzt." : ""}</div>
    <div class="flashlog hidden" id="flLog"></div><div id="flRes"></div>`;
  foot.innerHTML = `<button class="btn ghost" id="flClose">Abbrechen</button><button class="btn primary" id="flGo">Jetzt lesen</button>`;
  d.showModal();
  $("#flClose").onclick = () => d.close();
  $("#flGo").onclick = async () => {
    $("#flGo").disabled = true; $("#flClose").disabled = true; $("#flLog").classList.remove("hidden");
    const j = await apiJson("/api/geraet_lesen", {});
    if (!j.ok) { $("#flRes").innerHTML = `<div class="msg err">${esc(j.fehler || "Start fehlgeschlagen")}</div>`; $("#flClose").disabled = false; return; }
    const poll = async () => {
      const s = await apiJson("/api/flash/status");
      $("#flLog").textContent = s.log.join("\n"); $("#flLog").scrollTop = 1e9;
      const idx = READ_STEPS.indexOf(s.step);
      $("#flSteps").querySelectorAll("li").forEach((li, i) => {
        li.className = i < idx || (s.state === "fertig" && i <= idx) ? "done" : i === idx ? (s.state === "fehler" ? "bad" : "doing") : "";
      });
      if (s.state === "laeuft") return setTimeout(poll, 900);
      $("#flClose").disabled = false; $("#flClose").textContent = "Schließen";
      if (s.state === "fertig" && s.belegung) {
        S.imF1 = { belegung: structuredClone(s.belegung), zeit: new Date().toISOString() };
        loadMapping(s.belegung); S.dirty = false; renderInsp();
        $("#flRes").innerHTML = `<div class="msg ok">Gelesen: „${esc(s.belegung.name || "Ohne Namen")}“ – der Editor zeigt jetzt genau, was im F1 ist.</div>`;
      } else {
        $("#flRes").innerHTML = `<div class="msg err">Nicht gelesen. Das Protokoll oben zeigt, warum.</div>`;
      }
    };
    poll();
  };
}

/* ============================================================ Basis-Firmware einrichten */
/* Die Basis (Re:Connect F1 Stufe 4) entsteht beim Nutzer aus NIs Device Updater + Patch-Datei. Re:Edit sucht ihn beim
   Start selbst (Downloads, Schreibtisch, neben dem Programm); sonst wählt man die Datei hier aus. */
function updateSubtitle() {
  const st = S.status || {};
  $("#subtitle").textContent = "Traktor Kontrol F1 · Firmware Stufe 4" +
    (!st.basis ? " · Basis-Firmware fehlt" : !st.flashen ? " · Flashen hier nicht möglich" : st.flashen_experimentell ? " · Flashen experimentell" : "");
  $("#btnRead").classList.toggle("hidden", !st.flashen);
}
async function refreshStatus() {
  S.status = await apiJson("/api/status");
  updateSubtitle();
  if (!S.sel) renderInsp();
  return S.status;
}
async function checkBase() {
  let st = S.status;
  if (st.basis_suche === "sucht") {
    toast("Basis-Firmware wird aus NIs Device Updater eingerichtet …", 4000);
    for (let i = 0; i < 240 && st.basis_suche === "sucht"; i++) {
      await new Promise(r => setTimeout(r, 1000));
      st = await refreshStatus();
    }
  }
  if (st.basis) return toast(st.basis_meldung || "Basis-Firmware ist eingerichtet.", 5000);
  openBase();
}
function openBase() {
  const d = $("#dlgBase"), body = $("#baseBody"), foot = $("#baseFoot");
  const st = S.status || {};
  const mb = Math.round((st.max_upload || 314572800) / 1048576);
  body.innerHTML = `<p>Re:Edit baut seine Firmware aus <b>NIs eigener Firmware</b> für den F1. Die steckt im kostenlosen
      <b>Traktor Kontrol F1 Device Updater 1.7.0</b> von Native Instruments für Windows (<code>DeviceUpdater_170_PC.zip</code>).
      Die ZIP-Datei funktioniert auch auf dem Mac – sie wird nur gelesen, nicht ausgeführt.</p>
    <ol class="help" style="margin:6px 0 10px 18px;padding:0">
      <li>Device Updater 1.7.0 für Windows bei Native Instruments herunterladen (Seite „Traktor Kontrol F1 – Updates“).</li>
      <li>Die ZIP-Datei (oder die darin enthaltene <code>DeviceUpdater.exe</code>) hier auswählen.</li>
    </ol>
    <p class="help">Re:Edit prüft NIs Firmware (SHA-256), wendet die eigenen Änderungen an und legt das Ergebnis im Datenordner ab:
      <code>${esc(st.datenordner || "")}</code>. Die ausgewählte Datei wird nicht dauerhaft gespeichert. Höchstens ${mb} MB.</p>
    ${st.basis_meldung && !st.basis ? `<div class="msg warn">${esc(st.basis_meldung)}</div>` : ""}
    <div id="baseRes"></div>`;
  foot.innerHTML = `<button class="btn ghost" id="baseClose">Später</button><button class="btn primary" id="basePick">Datei auswählen …</button>`;
  d.showModal();
  $("#baseClose").onclick = () => d.close();
  $("#basePick").onclick = () => $("#baseIn").click();
  $("#baseIn").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) uploadBase(f, mb); };
}
async function uploadBase(f, mb) {
  const res = $("#baseRes");
  if (f.size > mb * 1048576) { res.innerHTML = `<div class="msg err">Datei zu groß (${Math.round(f.size / 1048576)} MB). Erwartet wird NIs Device Updater.</div>`; return; }
  $("#basePick").disabled = true; $("#baseClose").disabled = true;
  res.innerHTML = `<div class="msg">„${esc(f.name)}“ wird geprüft …</div>`;
  let j;
  try {
    const r = await api("/api/basis", { method: "POST", headers: { "Content-Type": "application/octet-stream", "X-Dateiname": encodeURIComponent(f.name).slice(0, 120) }, body: f });
    j = await r.json().catch(() => ({ ok: false, fehler: "HTTP " + r.status }));
  } catch (e) { j = { ok: false, fehler: e.message }; }
  $("#basePick").disabled = false; $("#baseClose").disabled = false;
  if (!j.ok) { res.innerHTML = `<div class="msg err">Nicht eingerichtet: ${esc(j.fehler || "unbekannter Fehler")}</div>`; return; }
  res.innerHTML = `<div class="msg ok">Fertig: ${esc(j.basis_info || "Basis-Firmware eingerichtet")}.</div>`;
  $("#baseClose").textContent = "Schließen"; $("#basePick").classList.add("hidden");
  await refreshStatus();
  toast("Basis-Firmware eingerichtet – Firmware-Datei und Schreiben sind jetzt möglich.", 5000);
}

/* ============================================================ Live-Test (Web MIDI) */
async function connectMidi() {
  if (!navigator.requestMIDIAccess) return toast("Dieser Browser kann kein Web MIDI. Bitte Chrome oder Edge verwenden.", 5000);
  try {
    const acc = await navigator.requestMIDIAccess({ sysex: false });
    S.midi = acc;
    const attach = () => {
      let found = [];
      acc.inputs.forEach(inp => {
        inp.onmidimessage = null;
        if (/kontrol\s*f1|traktor/i.test(inp.name)) { inp.onmidimessage = onMidi; found.push(inp.name); }
      });
      const chip = $("#midiChip");
      if (found.length) { chip.classList.add("live"); chip.classList.remove("nof1"); $("#midiTxt").textContent = "F1 live"; $("#monTxt").textContent = "Verbunden: " + found.join(", "); }
      else {
        chip.classList.remove("live"); chip.classList.add("nof1"); $("#midiTxt").textContent = "Kein F1 – erneut suchen";
        const all = []; acc.inputs.forEach(i => all.push(i.name));
        $("#monTxt").textContent = "Kein F1 gefunden. MIDI-Eingänge: " + (all.join(", ") || "keine");
      }
    };
    acc.onstatechange = attach; attach();
    $("#monitor").classList.remove("collapsed");
    $("#btnMidi").textContent = "Neu suchen";
  } catch (e) { toast("MIDI nicht erlaubt: " + e.message, 5000); }
}
function logMidi(txt, who) {
  const box = $("#mlog");
  const t = new Date().toTimeString().slice(0, 8);
  const div = document.createElement("div");
  div.innerHTML = `<span class="t">${t}</span>  ${esc(txt)}${who ? `  <span class="who">→ ${esc(who)}</span>` : ""}`;
  box.appendChild(div);
  while (box.childNodes.length > 300) box.firstChild.remove();
  box.scrollTop = 1e9;
}
let rafPending = false;
function liveRender() { if (rafPending) return; rafPending = true; requestAnimationFrame(() => { rafPending = false; renderDevice(); }); }
function onMidi(ev) {
  const [st, d1, d2 = 0] = ev.data;
  const typ = st >> 4, ch = (st & 15) + 1;
  let kind = null, val = d2, on = false;
  if (typ === 9) { kind = "note"; on = d2 > 0; }
  else if (typ === 8) { kind = "note"; on = false; }
  else if (typ === 11) kind = "cc";
  else if (typ === 12) { kind = "pc"; on = true; }
  else return;
  const txt = (kind === "note" ? (on ? "Note an " : "Note aus") + " " + d1 + " " + noteName(d1) + " vel " + d2 : kind === "cc" ? "CC " + d1 + " = " + d2 : "Programm " + d1) + " · Kanal " + ch;
  const hits = [];
  const match = e => e.typ === kind && e.kanal === ch && e.nummer === d1;
  for (const l of shiftOn() ? [0, 1] : [0]) {
    for (const [id, t] of Object.entries(S.map.tasten)) if (!(shiftOn() && id === "shift") && match(t.ebene[l])) hits.push([id, l, "btn", t.ebene[l], undefined, 0]);
    if (banksOn()) S.map.baenke.forEach((bank, b) => Object.entries(bank).forEach(([id, t]) => {
      if (match(t.ebene[l])) { hits.push([id, l, "btn", t.ebene[l], undefined, b + 1]); }
    }));
    ANALOG_KEYS.forEach((id, i) => { const e = S.map.regler[id].ebene[l]; if (kind === "cc" && match(e)) hits.push([id, l, "ana", e, i]); });
    const e = S.map.encoder.ebene[l]; if (kind === "cc" && match(e)) hits.push(["encoder", l, "enc", e]);
  }
  /* gleiches Element auf beiden Ebenen gleich belegt: nur einmal (bevorzugt die sichtbare Ebene) */
  const seen = new Map();
  for (const h of hits) if (!seen.has(h[0]) || h[1] === effLayer()) seen.set(h[0], h);
  const both = new Set(hits.filter(h => hits.some(o => o[0] === h[0] && o[1] !== h[1])).map(h => h[0]));
  hits.length = 0; seen.forEach(h => hits.push(h));
  for (const [id, l, k, e, i, b] of hits) {
    const vid = id === "enc_push" ? "encoder" : id;
    if (banksOn() && isPad(id) && b !== S.bank) setBank(b, false);   /* Ansicht folgt der Bank am Gerät */
    S.live.act.add(vid); setTimeout(() => { S.live.act.delete(vid); liveRender(); }, 260);
    if (k === "ana") { const lo = e.min, hi = e.max; S.live.ana[i] = hi === lo ? 0.5 : Math.max(0, Math.min(1, (val - lo) / (hi - lo))); }
    else if (k === "enc") {
      let d = e.modus === "relativ64" ? val - 64 : e.modus === "relativ" ? (val > 63 ? val - 128 : val) : 0;
      if (e.modus === "absolut") S.live.enc = val / 127 * 300; else S.live.enc += d * 12;
    } else if (k === "btn") {
      const isOn = e.typ === "cc" ? val === e.an : on;
      if (e.umschalter) { if (isOn) S.live.pressed.add(id); else S.live.pressed.delete(id); }
      else if (e.typ === "pc") { S.live.pressed.add(id); setTimeout(() => { S.live.pressed.delete(id); liveRender(); }, 200); }
      else if (isOn) S.live.pressed.add(id); else S.live.pressed.delete(id);
    }
  }
  /* SHIFT als Umschalter sendet nichts – Ebene am Gerät ist dann nicht sichtbar */
  if (!hits.length && !(kind === "note" && !on)) {
    logMidi(txt, "passt zu keinem Element dieser Belegung");
    if (!S.warnedUnknown) {
      S.warnedUnknown = true;
      toast("Der F1 sendet etwas, das in der angezeigten Belegung nicht vorkommt. Steckt im F1 eine andere Belegung? → „Vom F1 lesen“ oder Übersicht → „Im F1“.", 8000);
    }
    return;
  }
  logMidi(txt, hits.map(h => (EL[h[0]] || { label: "Encoder drücken" }).label + (banksOn() && isPad(h[0]) ? " (Bank " + (h[5] + 1) + ")" : "") +
    (shiftOn() && !both.has(h[0]) ? (h[1] ? " (SHIFT)" : " (normal)") : "")).join(", "));
  liveRender();
}

/* ============================================================ Start */
async function init() {
  $("#device").addEventListener("click", ev => {
    const g = ev.target.closest(".el");
    select(g ? (S.sel === g.dataset.id ? g.dataset.id : g.dataset.id) : null);
  });
  $("#modeSeg").querySelectorAll("button").forEach(b => b.onclick = () => setMode(b.dataset.mode));
  $("#layerSeg").querySelectorAll("button").forEach(b => b.onclick = () => { if (!b.disabled) setLayer(+b.dataset.layer); });
  $("#bankSeg").querySelectorAll("button").forEach(b => b.onclick = () => setBank(+b.dataset.bank));
  $("#showMap").onchange = () => { store.set("reedit.showMap", $("#showMap").checked ? "1" : "0"); renderDevice(); };
  $("#showLed").onchange = () => { store.set("reedit.showLed", $("#showLed").checked ? "1" : "0"); renderDevice(); };
  $("#btnSave").onclick = saveJson;
  $("#btnImage").onclick = makeImage;
  $("#btnFlash").onclick = openFlash;
  $("#btnOpen").onclick = () => $("#fileIn").click();
  $("#btnRead").onclick = openRead;
  $("#fileIn").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) openFile(f); };
  $("#btnMidi").onclick = connectMidi;
  $("#btnMon").onclick = () => $("#monitor").classList.toggle("collapsed");
  $("#midiChip").onclick = connectMidi;
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !document.querySelector("dialog[open]")) select(null);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); saveJson(); }
  });
  if (store.get("reedit.showMap") === "0") $("#showMap").checked = false;
  if (store.get("reedit.showLed") === "0") $("#showLed").checked = false;

  const [def, vor, st] = await Promise.all([apiJson("/api/default"), apiJson("/api/vorlagen"), apiJson("/api/status")]);
  S.def = def; S.vorlagen = Array.isArray(vor) ? vor : []; S.status = st;
  const imf = await apiJson("/api/im_f1");
  S.imF1 = imf && imf.belegung ? imf : null;
  $("#btnRead").classList.toggle("hidden", !st.flashen);
  let m = null;
  try { m = JSON.parse(store.get("reedit.map") || "null"); } catch (e) { m = null; }
  if (m) {
    const j = await apiJson("/api/pruefen", m);
    if (!j.ok) m = null;
  }
  S.map = mergeDefault(m || (S.imF1 ? structuredClone(S.imF1.belegung) : structuredClone(def)));
  if (S.imF1) S.imF1.belegung = mergeDefault(S.imF1.belegung);
  S.dirty = false;
  updateSubtitle();
  if (!st.basis) checkBase();
  /* Lebenszeichen: im eigenen Fenster beendet sich Re:Edit, wenn das Fenster zu ist */
  const ping = () => { fetch("/api/ping", { headers: { "X-ReEdit": "1" } }).catch(() => {}); checkImF1().catch(() => {}); };
  ping(); setInterval(ping, 5000);
  updateLayerSeg();
  setMode(store.get("reedit.mode") === "experte" ? "experte" : "einfach");
  renderDevice();
}
init();
