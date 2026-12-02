// The pinned cards of the home page (core/home_pins.py): DisplayPad pages and virtual pads as live key grids
// you can press, on the PC's home and on the phone's menu (one module for both).
//
//   pinCards({ compact, onOpen }) -> { el, refresh(), dispose() }
//
// compact: the phone (smaller tiles, no drag handle, "move up / down" buttons instead). onOpen(pin): the title
// is a link; the caller goes to the page or pad. dispose() ends every subscription and timer.
//
// A card of a DisplayPad page shows the page's stored pictures; the page on the pad is live (its frames come
// as displaypad.key_frame) and a click on a key presses it as a phone's tap (displaypad.press_key remote).
// The card of another page covers its grid with "Show on the pad" (displaypad.switch_page) and presses
// nothing. While the DisplayPad is not connected its cards are dimmed and inert. A virtual pad's card shows its
// current page and presses like the pad's own screen (vpads.press).
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, icon, toast } from "./ui.js";
import { padGrid, GRID_COLS, menuKeys, gridIndices } from "./pad-grid.js";

const DP_ROWS = 2, DP_COLS = 6, DP_KEYS = 12;
const dpIdx = (i) => Math.floor(i / DP_COLS) * GRID_COLS + (i % DP_COLS);
const dpKey = (idx) => Math.floor(idx / GRID_COLS) * DP_COLS + (idx % GRID_COLS);

export function pinCards({ compact = false, onOpen = null } = {}) {
  const el = h("div", { class: "pincards" + (compact ? " compact" : ""), hidden: true });
  const cards = new Map();            // pin id -> {pin, el, grid, frames}
  const timers = new Map();
  const offs = [];
  let alive = true;
  let order = [];

  function soon(key, fn, ms) {
    clearTimeout(timers.get(key));
    timers.set(key, setTimeout(() => { timers.delete(key); if (alive) fn(); }, ms));
  }

  // ── what a card shows ────────────────────────────────────────────────────
  async function loadKeys(card) {
    const pin = card.pin;
    if (pin.kind === "dp") {
      const r = await bc.call("displaypad.keys", { page: pin.page });
      if (!r.ok) return null;
      const keys = {};
      for (const k of Array.isArray(r.keys) ? r.keys : []) {
        if (!k || !(k.idx >= 0 && k.idx < DP_KEYS)) continue;
        keys[dpIdx(k.idx)] = { image: k.shown || k.image || "", text: k.text || null, rev: card.frames[k.idx] || 0 };
      }
      return r.menu ? menuKeys(keys, r.menu, dpIdx, gridIndices(DP_ROWS, DP_COLS).filter((g) => g % GRID_COLS < DP_COLS), (k) => card.frames[k] || 0) : keys;
    }
    const r = await bc.call("vpads.keys", { pad: pin.pad });
    if (!r.ok) return null;
    return r.menu ? menuKeys(r.keys || {}, r.menu, (i) => i, gridIndices(r.rows, r.cols)) : r.keys || {};
  }

  async function fill(card) {
    const keys = await loadKeys(card);
    if (!alive || !card.el.isConnected && !card.building) return;
    if (!keys) return;
    if (card.grid) card.grid.update(keys);
    else {
      const pin = card.pin;
      card.grid = padGrid({ rows: pin.rows, cols: pin.cols, keys, onPress: (idx) => press(card, idx) });
      card.body.prepend(card.grid.el);
    }
  }

  async function press(card, idx) {
    const pin = card.pin;
    if (pin.kind === "dp" && (!pin.on_pad || !pin.present)) return;
    card.grid.pressed(idx);
    const reply = pin.kind === "dp"
      ? await bc.call("displaypad.press_key", { key: dpKey(idx), remote: true })
      : await bc.call("vpads.press", { pad: pin.pad, key: idx });
    if (reply.ok) return;
    if (reply.error === "locked") toast(t("remote_locked"), "err");
    else toast(t("remote_press_failed", { err: reply.error }), "err");
  }

  // ── a card ───────────────────────────────────────────────────────────────
  function build(pin) {
    const card = { pin, frames: {}, grid: null, building: true };
    const title = onOpen
      ? h("a", { class: "pctitle h", href: "#", onclick: (e) => { e.preventDefault(); onOpen(card.pin); } }, pin.name)
      : h("span", { class: "pctitle h" }, pin.name);
    const eyebrow = h("span", { class: "pceyebrow" }, pin.kind === "dp" ? t("remote_displaypad") : t("home_type_vpads_short"));
    const unpin = h("button", { class: "iconbtn pcunpin", type: "button", title: t("pin_unpin") + ": " + pin.name,
      "aria-label": t("pin_unpin") + ": " + pin.name, onclick: () => unpinCard(card.pin) }, icon("close"));
    const tools = [];
    if (compact) {
      tools.push(h("button", { class: "iconbtn", type: "button", title: t("pin_move_up"), "aria-label": t("pin_move_up") + ": " + pin.name, onclick: () => move(card.pin.id, -1) }, icon("up")),
        h("button", { class: "iconbtn", type: "button", title: t("pin_move_down"), "aria-label": t("pin_move_down") + ": " + pin.name, onclick: () => move(card.pin.id, 1) }, icon("down")));
    } else {
      const handle = h("button", { class: "iconbtn pchandle", type: "button", draggable: "true", title: t("pin_drag"), "aria-label": t("pin_drag") + ": " + pin.name }, icon("menu"));
      handle.addEventListener("dragstart", (e) => { try { e.dataTransfer.setData("text/plain", card.pin.id); e.dataTransfer.effectAllowed = "move"; } catch (_e) { /* not here */ } card.el.classList.add("dragging"); });
      handle.addEventListener("dragend", () => card.el.classList.remove("dragging"));
      handle.addEventListener("keydown", (e) => {
        if (!e.altKey || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
        e.preventDefault();
        move(card.pin.id, e.key === "ArrowLeft" ? -1 : 1, true);
      });
      tools.push(handle);
    }
    const body = h("div", { class: "pcbody" });
    const cover = h("button", { class: "btn pcshow", type: "button", hidden: true,
      onclick: () => bc.call("displaypad.switch_page", { page: card.pin.page }).then((r) => { if (!r.ok) toast(t("ui_error", { err: r.error }), "err"); }) }, t("pin_show_on_pad"));
    const note = h("p", { class: "pcnote", hidden: true, role: "status" }, t("pin_dp_absent"));
    body.append(cover, note);
    const head = h("div", { class: "pchead" }, h("div", { class: "pctxt" }, eyebrow, title), h("div", { class: "pctools" }, ...tools, unpin));
    card.el = h("section", { class: "pincard", "aria-label": pin.name, "data-pin": pin.id }, head, body);
    card.body = body; card.cover = cover; card.note = note; card.title = title;
    card.el.addEventListener("dragover", (e) => { if (!compact) { e.preventDefault(); card.el.classList.add("over"); } });
    card.el.addEventListener("dragleave", () => card.el.classList.remove("over"));
    card.el.addEventListener("drop", (e) => {
      card.el.classList.remove("over");
      if (compact) return;
      e.preventDefault();
      let from = "";
      try { from = e.dataTransfer.getData("text/plain"); } catch (_e) { /* not here */ }
      dropOn(from, card.pin.id);
    });
    return card;
  }

  /** The state of a card that can change without new keys: on the pad or not, the pad there or not. */
  function decorate(card) {
    const pin = card.pin;
    const dp = pin.kind === "dp";
    card.el.classList.toggle("absent", dp && !pin.present);
    card.el.classList.toggle("notonpad", dp && pin.present && !pin.on_pad);
    card.cover.hidden = !(dp && pin.present && !pin.on_pad);
    card.note.hidden = !(dp && !pin.present);
    card.title.textContent = pin.name;
    if (card.grid) card.grid.el.toggleAttribute("inert", dp && !(pin.present && pin.on_pad));
  }

  // ── the list ─────────────────────────────────────────────────────────────
  async function refresh() {
    const r = await bc.call("home.pins");
    if (!alive) return;
    const pins = r.ok && Array.isArray(r.pins) ? r.pins : [];
    order = pins.map((p) => p.id);
    for (const [id, card] of [...cards]) if (!order.includes(id)) { card.el.remove(); cards.delete(id); }
    for (const pin of pins) {
      let card = cards.get(pin.id);
      const shape = pin.rows + "x" + pin.cols;
      if (card && card.shape !== shape) { card.el.remove(); cards.delete(pin.id); card = null; }
      if (!card) { card = build(pin); card.shape = shape; cards.set(pin.id, card); }
      const pageChanged = card.pin.page !== pin.page || card.pin.on_pad !== pin.on_pad;
      card.pin = pin;
      el.append(card.el);                   // moves it into place, in the order of the list
      decorate(card);
      if (!card.grid || pageChanged) fill(card).then(() => { card.building = false; decorate(card); });
    }
    el.hidden = !pins.length;
  }

  async function saveOrder(ids) {
    const r = await bc.call("home.set_order", { order: ids });
    if (!r.ok) toast(t("ui_error", { err: r.error }), "err");
  }

  function move(id, step, keepFocus = false) {
    const i = order.indexOf(id), j = i + step;
    if (i < 0 || j < 0 || j >= order.length) return;
    const next = order.slice();
    next.splice(i, 1);
    next.splice(j, 0, id);
    order = next;
    for (const x of order) { const c = cards.get(x); if (c) el.append(c.el); }
    if (keepFocus) { const c = cards.get(id); const hd = c && c.el.querySelector(".pchandle"); if (hd) hd.focus(); }
    saveOrder(order);
  }

  function dropOn(from, to) {
    if (!from || from === to || !order.includes(from) || !order.includes(to)) return;
    const next = order.filter((x) => x !== from);
    next.splice(next.indexOf(to), 0, from);
    order = next;
    for (const x of order) { const c = cards.get(x); if (c) el.append(c.el); }
    saveOrder(order);
  }

  async function unpinCard(pin) {
    const r = pin.kind === "dp"
      ? await bc.call("displaypad.set_home", { page: pin.page, on: false })
      : await bc.call("vpads.set_home", { pad: pin.pad, on: false });
    if (!r.ok) toast(t("ui_error", { err: r.error }), "err");
    else refresh();
  }

  // ── following the PC ─────────────────────────────────────────────────────
  const padOf = (p) => { for (const c of cards.values()) if (c.pin.kind === "vp" && p && c.pin.pad === p.pad) return c; return null; };
  const onPadCard = () => { for (const c of cards.values()) if (c.pin.kind === "dp" && c.pin.on_pad) return c; return null; };

  for (const topic of ["home.changed", "displaypad.pages_changed", "displaypad.page_switched", "displaypad.device_connected",
    "displaypad.device_disconnected", "vpads.changed"]) {
    offs.push(bc.on(topic, () => soon("refresh", refresh, 80)));
  }
  offs.push(bc.on("displaypad.key_frame", (_t, p) => {
    const c = onPadCard();
    if (!c || !p || !(p.idx >= 0 && p.idx < DP_KEYS)) return;
    c.frames[p.idx] = (c.frames[p.idx] || 0) + 1;
    soon("frame", () => { const cc = onPadCard(); if (cc) fill(cc); }, 120);
  }));
  for (const topic of ["displaypad.key_changed", "displaypad.key_state"]) {
    offs.push(bc.on(topic, () => soon("keys", () => { const c = onPadCard(); if (c) fill(c); }, 120)));
  }
  offs.push(bc.on("vpads.key_live", (_t, p) => { const c = padOf(p); if (c && c.grid) c.grid.live(p.key, p.text, p.state, p); }));
  offs.push(bc.on("vpads.pressed", (_t, p) => { const c = padOf(p); if (c && c.grid) c.grid.pressed(p.key); }));
  offs.push(bc.on("vpads.key_error", (_t, p) => { const c = padOf(p); if (c && c.grid) c.grid.failed(p.key); }));
  // A notification rule's flash (core/notify_keys.py).
  offs.push(bc.on("vpads.key_flash", (_t, p) => { const c = padOf(p); if (c && c.grid) c.grid.flash(p.key, p); }));
  offs.push(bc.on("displaypad.key_flash", (_t, p) => {
    const c = onPadCard();
    if (c && c.grid && p && p.idx >= 0 && p.idx < DP_KEYS && p.page === c.pin.page) c.grid.flash(dpIdx(p.idx), p);
  }));
  offs.push(bc.on("vpads.page", (_t, p) => { const c = padOf(p); if (c) fill(c); }));

  refresh();
  return {
    el,
    refresh,
    dispose() {
      alive = false;
      offs.splice(0).forEach((off) => { try { off(); } catch (_e) { /* gone */ } });
      timers.forEach(clearTimeout);
      timers.clear();
    },
  };
}
