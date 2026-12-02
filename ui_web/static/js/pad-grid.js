// A pad as a grid of square key tiles: the phone page's DisplayPad and virtual pads.
//
//   padGrid({rows, cols, keys, onPress, onEdit, onHold, keyImage}) -> {el, update(keys), pressed(idx), failed(idx), flash(idx, look), live(idx, text, state), progress(idx, fraction, active)}
//
// keys: {idx: {image, text, text_style, rev}}, idx = row * 8 + col whatever the grid's size (the
// virtual pads' numbering; the caller maps the real DisplayPad's 0..11 onto it). `text` is a
// string styled by `text_style` (virtual pads) or the DisplayPad's text object {text, pos, font,
// size_pt, ...}. A changed `rev` fetches the same picture again (a live frame of a widget).
// onPress(idx) runs on a tap; onEdit(idx), when given, runs on a tap instead (editing, step 2).
// onHold(idx), when given, runs on a right click or a touch held 500 ms (and the click after it is
// swallowed); the grid then has class "holdable". Without it the tiles behave as before.
// keyImage(path) -> Promise of a URL; bc.image(path, 256) without it.
// A live key carries live: {text, state, ...} (vpads.keys) and is updated by live(idx, text, state,
// extra) from the event vpads.key_live. A timer, stopwatch or counter has state idle|running|paused|
// done (a key that turns done flashes for ten seconds); a status key has extra {kind, image}; a clock
// and a PC info key have extra {kind: "clock"|"pc_info", sub, style | pct} and are drawn by live-look.js.
// A plugin's frame has extra {kind: "frame", frame: "data:image/png;base64,..."} and fills the tile.
// A key picture that is a .gif plays (an animated GIF from bc.image).
// A pop-up menu that is open (menuKeys() below turns the pad's keys into its view): the menu key is
// {menuClose: true} (an X, class "menuclose"), every key without an item {dark: true} (class "dark",
// no picture), the items keys of their own with image, text and live.
// progress(idx, fraction, active) puts the progress ring of a key on its tile (fraction 0..1, null = the
// length is unknown: the whole ring) and takes it off when active is false (the events vpads.key_progress
// and displaypad.key_progress carry {fraction, active}; a step list and a sound share the one ring).
//
// flash(idx, {color, image, ms}) is a notification rule's flash (the events vpads.key_flash and
// displaypad.key_flash): a coloured overlay that blinks (500 ms on, 500 ms off) or the picture `image`
// (a data URL) over the tile, for `ms` milliseconds; a newer call on the same tile replaces it.
//
// The tiles fill the grid's box (the box sets container-type: size): as large as fit in its
// width and its height, so they stay square in portrait and in landscape.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear } from "./ui.js";
import { TEXT_DEFAULT, textLayer } from "./key-text.js";
import { statusLook } from "./status-look.js";
import { liveLook } from "./live-look.js";
import { holdState, HOLD_MS } from "./hold.js";
import { setRing } from "./sound-ring.js";

export const GRID_COLS = 8;
const FLASH_MS = 10000;

/** A notification rule's flash on a tile's `face` element: see flash() in the head comment. Returns a function
 *  that takes it off at once (it also goes by itself after look.ms), or null when look is not a colour or a picture. */
export function showFlash(face, look) {
  if (!face || !look || typeof look !== "object") return null;
  const ms = Math.max(500, Math.min(60000, Number(look.ms) || 5000));
  const ov = h("span", { class: "nflash", "aria-hidden": "true" });
  ov.style.cssText = "position:absolute;inset:0;pointer-events:none;z-index:3;border-radius:inherit;overflow:hidden";
  if (typeof look.image === "string" && look.image.startsWith("data:image/")) {
    const im = h("img", { alt: "", draggable: "false", src: look.image });
    im.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover";
    ov.append(im);
  } else if (typeof look.color === "string" && /^#[0-9a-fA-F]{6}$/.test(look.color)) {
    ov.style.background = look.color;
    const calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!calm && ov.animate) {
      ov.animate([{ opacity: 1 }, { opacity: 1, offset: 0.5 }, { opacity: 0, offset: 0.5001 }, { opacity: 0 }],
        { duration: 1000, iterations: Infinity });
    }
  } else return null;
  face.querySelectorAll(":scope > .nflash").forEach((old) => old.remove());
  face.append(ov);
  const timer = setTimeout(() => ov.remove(), ms);
  return () => { clearTimeout(timer); ov.remove(); };
}

/** Font size of a live text in container widths: as large as the text allows (monospace digits). */
export function liveSize(text) {
  return Math.max(8, Math.min(30, Math.floor(150 / Math.max(1, String(text).length))));
}

/** The keys of a pad while a pop-up menu is open on it (`menu` as displaypad.keys / vpads.keys tell it:
 *  {key, slots: {"<idx>": {item, type, text, image | shown, live?}}}): the menu key becomes {menuClose: true},
 *  each slot {image, text, live, rev}, every other key of `all` (the grid's key indices, see gridIndices) {dark: true}.
 *  `map` turns a device's key index into the grid's (the DisplayPad's 0..11 onto row * 8 + col); `rev` gives a slot's
 *  picture version (a live frame fetched again). `keys` is only read for nothing: the page is not seen. */
export function menuKeys(keys, menu, map = (i) => i, all = null, rev = () => 0) {
  if (!menu || typeof menu !== "object") return keys;
  const out = {};
  const slots = menu.slots && typeof menu.slots === "object" ? menu.slots : {};
  const mk = map(Number(menu.key));
  for (const idx of all || Object.keys(keys || {}).map(Number)) out[idx] = { dark: true };
  for (const [k, s] of Object.entries(slots)) {
    if (!s || typeof s !== "object") continue;
    const gi = map(Number(k));
    out[gi] = { image: s.shown || s.image || "", text: s.text || null, live: s.live && typeof s.live === "object" ? s.live : null, rev: rev(Number(k)) };
  }
  out[mk] = { menuClose: true };
  return out;
}

/** Every key index of a rows x cols grid (row * 8 + col). */
export function gridIndices(rows, cols) {
  const out = [];
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) out.push(r * GRID_COLS + c);
  return out;
}

function textOf(key) {
  if (!key) return null;
  if (key.text && typeof key.text === "object") return key.text.text ? key.text : null;
  if (typeof key.text === "string" && key.text.trim()) {
    const style = key.text_style && typeof key.text_style === "object" ? key.text_style : {};
    return { ...TEXT_DEFAULT, ...style, text: key.text };
  }
  return null;
}

export function padGrid({ rows, cols, keys, onPress, onEdit, onHold, keyImage }) {
  rows = Math.max(1, rows | 0);
  cols = Math.max(1, cols | 0);
  // A GIF key picture plays: the tile gets the animated GIF, not its first frame.
  const fetchImage = keyImage || ((path) => bc.image(path, 256, /\.gif$/i.test(path)));
  const el = h("div", { class: "padgrid" + (onHold ? " holdable" : ""), role: "group", style: `--rows:${rows};--cols:${cols}` });
  const tiles = new Map();          // idx -> {btn, face, img, src, rev, label, want}

  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const idx = r * GRID_COLS + c;
      const img = h("img", { alt: "", draggable: "false", hidden: true });
      const face = h("span", { class: "face" }, img);
      const btn = h("button", { class: "tile empty", type: "button", "data-idx": String(idx) }, face);
      let st = null, timer = 0, opened = false;      // a touch's hold state, its timer, onHold already called
      btn.addEventListener("click", () => {
        if (st) {                          // a touch: a hold or a slid finger presses nothing
          const r = st.up();
          st = null; opened = false;
          if (r !== "press") return;
        }
        if (onEdit) onEdit(idx);
        else if (onPress) onPress(idx);
      });
      // The tile goes down under the finger at once; the press itself is the click.
      btn.addEventListener("pointerdown", (e) => {
        btn.classList.add("down");
        clearTimeout(timer); st = null; opened = false;
        if (!onHold || e.pointerType === "mouse") return;
        st = holdState();
        const at = performance.now();
        st.down(e.clientX, e.clientY, at);
        // The time it was armed for, not the clock: a timer that fires a hair early must not lose the hold.
        timer = setTimeout(() => {
          if (st && !opened && st.fired(at + HOLD_MS)) { opened = true; onHold(idx); }
        }, HOLD_MS);
      });
      btn.addEventListener("pointermove", (e) => { if (st) st.move(e.clientX, e.clientY); });
      for (const ev of ["pointerup", "pointercancel", "pointerleave"]) btn.addEventListener(ev, () => btn.classList.remove("down"));
      for (const ev of ["pointerup", "pointercancel"]) btn.addEventListener(ev, () => {
        clearTimeout(timer);
        if (ev === "pointercancel") { st = null; opened = false; }   // the page scrolled: no click follows
      });
      btn.addEventListener("animationend", () => btn.classList.remove("hit"));
      btn.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        if (!onHold) return;
        if (st) {                          // a touch hold: the click after the finger lifts is no press
          if (opened) return;              // the timer already opened it (Android sends both)
          opened = true;
          clearTimeout(timer);
          st.markHeld();
        }
        onHold(idx);                       // a mouse right click or the menu key: always opens
      });
      tiles.set(idx, { btn, face, img, src: null, rev: null, text: null, want: 0, live: null, flashTimer: 0, stopHold: () => { clearTimeout(timer); st = null; } });
      el.append(btn);
    }
  }

  function setKey(idx, key) {
    const tile = tiles.get(idx);
    if (!tile) return;
    // A pop-up menu is open: a key without an item is dark, the menu key an X (see menuKeys).
    const dark = !!(key && key.dark), close = !!(key && key.menuClose);
    tile.btn.classList.toggle("dark", dark);
    tile.btn.classList.toggle("menuclose", close);
    if (dark || close) {
      tile.btn.classList.add("empty");
      tile.btn.setAttribute("aria-label", close ? t("dp_menu_close") : "");
      setLive(idx, null, null, false, null);
      const old = tile.face.querySelector(".keytext");
      if (old) old.remove();
      tile.text = null;
      if (tile.src !== null) { tile.src = null; tile.rev = null; tile.want++; tile.img.hidden = true; tile.img.removeAttribute("src"); }
      return;
    }
    // shown: the picture of the state a key with states is in (else its own)
    const path = key && typeof key.shown === "string" && key.shown ? key.shown : key && typeof key.image === "string" && key.image ? key.image : null;
    const rev = key && key.rev != null ? key.rev : null;
    const cfg = textOf(key);
    const label = (cfg && cfg.text) || t("remote_key", { n: tileNumber(idx) });
    tile.btn.setAttribute("aria-label", label);
    const lv = key && key.live && typeof key.live === "object" ? key.live : null;
    tile.btn.classList.toggle("empty", !path && !cfg && !lv);
    setLive(idx, lv ? lv.text : null, lv ? lv.state : null, false, lv);
    const textKey = cfg ? JSON.stringify(cfg) : null;
    if (textKey !== tile.text) {
      tile.text = textKey;
      const old = tile.face.querySelector(".keytext");
      if (old) old.remove();
      const layer = textLayer(cfg);
      if (layer) tile.face.append(layer);
    }
    if (path === tile.src && rev === tile.rev) return;
    tile.src = path; tile.rev = rev;
    const want = ++tile.want;            // a later picture wins over a slower earlier one
    if (!path) { tile.img.hidden = true; tile.img.removeAttribute("src"); return; }
    fetchImage(path).then((url) => {
      if (want !== tile.want) return;
      if (url) { tile.img.src = url; tile.img.hidden = false; }
      else { tile.img.hidden = true; tile.img.removeAttribute("src"); }
    }, () => {});
  }

  /** The live text of a timer, stopwatch or counter key (null clears it). A status key comes with
   *  extra = {kind, image}: its look (ring, symbol, label) or the user's picture for the state. */
  function setLive(idx, text, state, flash = true, extra = null) {
    const tile = tiles.get(Number(idx));
    if (!tile) return;
    const was = tile.live;
    if (text == null) {
      if (was) {
        tile.live = null;
        for (const old of tile.face.querySelectorAll(".livetext, .statuslook")) old.remove();
        stopFlash(tile);
      }
      return;
    }
    if (extra && extra.kind === "frame") { setFrame(tile, extra.frame); return; }
    if (extra && (extra.kind === "clock" || extra.kind === "pc_info" || extra.kind === "spotify")) { setDrawn(tile, text, state, extra); return; }
    if (extra && extra.kind !== undefined) { setStatus(tile, text, state, extra); return; }
    let span = tile.face.querySelector(".livetext");
    if (!span) { span = h("span", { class: "livetext", "aria-hidden": "true" }); tile.face.append(span); }
    span.textContent = text;
    span.dataset.state = state || "idle";
    span.style.fontSize = liveSize(text) + "cqw";
    tile.btn.classList.remove("empty");
    tile.btn.setAttribute("aria-label", text);
    tile.live = { text, state };
    if (state === "done" && flash && !(was && was.state === "done")) {
      stopFlash(tile);
      tile.btn.classList.add("flashing");
      tile.flashTimer = setTimeout(() => stopFlash(tile), FLASH_MS);
    } else if (state !== "done") stopFlash(tile);
  }

  /** A plugin's picture for the key (a PNG data URL, or an animated GIF for a weather key, in vpads.key_live, kind "frame"). */
  function setFrame(tile, url) {
    if (typeof url !== "string" || !/^data:image\/(png|gif);base64,/.test(url)) return;
    tile.btn.classList.remove("empty");
    if (tile.live && tile.live.frame === url) return;
    tile.live = { text: "", state: "", frame: url };
    stopFlash(tile);
    for (const old of tile.face.querySelectorAll(".livetext, .statuslook")) old.remove();
    const box = h("span", { class: "statuslook", "aria-hidden": "true" });
    box.style.cssText = "position:absolute;inset:0;display:block;pointer-events:none";
    const im = h("img", { alt: "", draggable: "false", src: url });
    im.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover";
    box.append(im);
    tile.face.append(box);
  }

  /** A clock, PC info or song info key: drawn by live-look.js, redrawn only when what it shows changed. */
  function setDrawn(tile, text, state, extra) {
    const sig = [extra.kind, extra.style || "", text, extra.sub || "", extra.pct ?? "", state || "", extra.cover || ""].join("|");
    tile.btn.classList.remove("empty");
    tile.btn.setAttribute("aria-label", extra.kind === "clock" ? text : extra.kind === "spotify" ? text + (extra.sub ? ", " + extra.sub : "") : (extra.sub ? extra.sub + " " : "") + text);
    if (tile.live && tile.live.sig === sig) return;
    tile.live = { text, state, sig };
    stopFlash(tile);
    for (const old of tile.face.querySelectorAll(".livetext, .statuslook")) old.remove();
    const box = h("span", { class: "statuslook", "aria-hidden": "true" });
    box.style.cssText = "position:absolute;inset:0;display:block;pointer-events:none";
    const look = liveLook(extra, text, state);
    if (look) box.append(look);
    tile.face.append(box);
  }

  function setStatus(tile, text, state, extra) {
    const st = state || "unavailable";
    const sig = [extra.kind, st, text, extra.image || ""].join("|");
    tile.btn.classList.remove("empty");
    const word = st === "on" ? t("status_on") : st === "off" ? t("status_off") : t("status_unavailable");
    tile.btn.setAttribute("aria-label", text + ", " + word);
    tile.btn.dataset.status = st;
    if (tile.live && tile.live.sig === sig) return;
    tile.live = { text, state, sig };
    stopFlash(tile);
    for (const old of tile.face.querySelectorAll(".livetext, .statuslook")) old.remove();
    const box = h("span", { class: "statuslook", "aria-hidden": "true" });
    box.style.cssText = "position:absolute;inset:0;display:block;pointer-events:none";
    box.append(statusLook(extra.kind, st, text));
    tile.face.append(box);
    if (extra.image && (st === "on" || st === "off")) {
      const want = ++tile.want;
      fetchImage(extra.image).then((url) => {
        if (!url || want !== tile.want || !box.isConnected) return;
        const im = h("img", { alt: "", draggable: "false", src: url });
        im.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover";
        box.replaceChildren(im);
      }, () => {});
    }
  }

  function stopFlash(tile) {
    clearTimeout(tile.flashTimer);
    tile.btn.classList.remove("flashing");
  }

  function tileNumber(idx) {
    return Math.floor(idx / GRID_COLS) * cols + (idx % GRID_COLS) + 1;
  }

  function update(next) {
    const all = next && typeof next === "object" ? next : {};
    syncMenu(all);
    for (const idx of tiles.keys()) setKey(idx, all[idx] || all[String(idx)] || null);
  }

  function pressed(idx) {
    const tile = tiles.get(Number(idx));
    if (!tile) return;
    const b = tile.btn;
    b.classList.remove("hit");
    void b.offsetWidth;               // restart the flash
    b.classList.add("hit");
  }

  /** A key's HTTP request or MQTT publish failed: the tile flashes red. */
  function failed(idx) {
    const tile = tiles.get(Number(idx));
    if (!tile) return;
    const b = tile.btn;
    b.classList.remove("err");
    void b.offsetWidth;
    b.classList.add("err");
  }

  /** A notification rule's flash: see the head comment. */
  function flash(idx, look) {
    const tile = tiles.get(Number(idx));
    if (!tile) return;
    stopNotify(tile);
    tile.notify = showFlash(tile.face, look);
  }
  function stopNotify(tile) {
    if (tile.notify) { tile.notify(); tile.notify = null; }
  }

  /** THE ring of a key (a running step list or a playing sound, the core says which): see sound-ring.js. */
  // While a pop-up menu is open (a tile is dark or the menu's X) the page's rings are not shown: the tiles
  // are the menu's, not the keys'. They are kept and put back when the menu closes.
  const rings = new Map();           // idx -> {fraction} of a ring that is on
  let menuOpen = false;
  function progress(idx, fraction, active) {
    const tile = tiles.get(Number(idx));
    if (!tile) return;
    if (active) rings.set(Number(idx), { fraction }); else rings.delete(Number(idx));
    if (menuOpen && active) return;
    setRing(tile.face, fraction, !!active);
  }
  function syncMenu(all) {
    const open = Object.values(all).some((k) => k && (k.dark || k.menuClose));
    if (open === menuOpen) return;
    menuOpen = open;
    for (const [idx, r] of rings) {
      const tile = tiles.get(idx);
      if (tile) setRing(tile.face, r.fraction, !open);
    }
  }

  update(keys);
  return { el, update, pressed, failed, flash, progress, live: (idx, text, state, extra) => setLive(idx, text, state, true, extra),
    destroy: () => { for (const tile of tiles.values()) { clearTimeout(tile.flashTimer); stopNotify(tile); tile.stopHold(); } clear(el); } };
}
