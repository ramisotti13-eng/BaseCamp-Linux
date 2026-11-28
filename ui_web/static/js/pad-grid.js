// A pad as a grid of square key tiles: the phone page's DisplayPad and virtual pads.
//
//   padGrid({rows, cols, keys, onPress, onEdit, onHold, keyImage}) -> {el, update(keys), pressed(idx), failed(idx), live(idx, text, state)}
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

export const GRID_COLS = 8;
const FLASH_MS = 10000;

/** Font size of a live text in container widths: as large as the text allows (monospace digits). */
export function liveSize(text) {
  return Math.max(8, Math.min(30, Math.floor(150 / Math.max(1, String(text).length))));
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
    const path = key && typeof key.image === "string" && key.image ? key.image : null;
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

  /** A plugin's picture for the key (a PNG data URL in vpads.key_live, kind "frame"). */
  function setFrame(tile, url) {
    if (typeof url !== "string" || !url.startsWith("data:image/png;base64,")) return;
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

  update(keys);
  return { el, update, pressed, failed, live: (idx, text, state, extra) => setLive(idx, text, state, true, extra),
    destroy: () => { for (const tile of tiles.values()) { clearTimeout(tile.flashTimer); tile.stopHold(); } clear(el); } };
}
