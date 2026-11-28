// The tablet dashboard: tiles in a grid, live. Used by the phone page (dashboard.html, a tablet
// beside the monitor) and by the PC (the Dashboard button of the virtual pads screen opens it
// over the window).
//
//   mountDashboard(host, {mode: "page" | "dialog", onClose}) -> {destroy()}
//
// The layout is an ordered list of tiles (core/dashboard/model.py), placed by a CSS grid: 6 columns
// on a wide tablet, 4 on a narrow one, 2 on a phone in portrait. A tile is 1x1, 2x1 or 2x2 cells.
// Edit mode moves a tile earlier or later, resizes it, removes it, and adds new ones; every change
// is saved at once (dashboard.set). Tiles: clock and date (the page's own clock), PC info, Now
// Playing (only with the plugin), and any virtual pad, pressable, live tiles included.
//
// While the page is open it tells the core so (dashboard.open with its client id, again every
// 5 seconds, dashboard.close when it goes or the tab is hidden): the core gathers PC info and
// Now Playing only then, and sends them as dashboard.sample and dashboard.media.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear, toast } from "./ui.js";
import { padGrid } from "./pad-grid.js";

const HEARTBEAT_MS = 5000;
const SIZES = ["1x1", "2x1", "2x2"];
const MAX_TILES = 24;
const locale = () => document.documentElement.lang || navigator.language || "en";

// Small icons drawn here (the symbols of index.html and remote.html are not on both pages).
const PATHS = {
  prev: ["M15 5l-7 7 7 7"], next: ["M9 5l7 7-7 7"], plus: ["M12 5v14M5 12h14"], x: ["M6 6l12 12M18 6L6 18"],
  edit: ["M4 20h4L19 9l-4-4L4 16z"], done: ["M5 12l5 5 9-10"], close: ["M6 6l12 12M18 6L6 18"],
  full: ["M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"], seconds: ["M12 7v5l3 2M12 3a9 9 0 100 18 9 9 0 000-18z"],
  play: ["M8 5v14l11-7z"], pause: ["M8 5v14M16 5v14"], skipnext: ["M6 5v14l9-7zM18 5v14"], skipprev: ["M18 5v14l-9-7zM6 5v14"],
};
const FILLED = new Set(["play", "skipnext", "skipprev"]);
const NS = "http://www.w3.org/2000/svg";

function svg(name) {
  const el = document.createElementNS(NS, "svg");
  el.setAttribute("viewBox", "0 0 24 24");
  el.setAttribute("aria-hidden", "true");
  for (const d of PATHS[name] || []) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", d);
    if (FILLED.has(name)) { p.setAttribute("fill", "currentColor"); p.setAttribute("stroke", "currentColor"); p.setAttribute("stroke-width", "1.5"); p.setAttribute("stroke-linejoin", "round"); }
    else { p.setAttribute("fill", "none"); p.setAttribute("stroke", "currentColor"); p.setAttribute("stroke-width", "2.2"); p.setAttribute("stroke-linecap", "round"); p.setAttribute("stroke-linejoin", "round"); }
    el.append(p);
  }
  return el;
}

function ibtn(name, label, onclick, cls = "") {
  return h("button", { class: "dib " + cls, type: "button", "aria-label": label, title: label, onclick }, svg(name));
}

function ensureCss() {
  if (document.querySelector('link[data-dash-css]')) return;
  if ([...document.styleSheets].some((s) => s.href && s.href.endsWith("css/dashboard.css"))) return;
  const link = h("link", { rel: "stylesheet", href: new URL("../css/dashboard.css", import.meta.url).href, "data-dash-css": "1" });
  document.head.append(link);
}

const offline = (r) => r && !r.ok && /fetch|network|load failed/i.test(String(r.error || ""));
const num = (v) => (typeof v === "number" && isFinite(v) ? v : null);
const pct = (v) => (num(v) == null ? "–" : Math.round(v) + " %");
const deg = (v) => (num(v) == null ? "" : Math.round(v) + " °C");

function newId(tiles, kind) {
  const have = new Set(tiles.map((x) => x.id));
  for (let i = 1; i < 1000; i++) { const id = `${kind.replace("_", "")}${i}`; if (!have.has(id)) return id; }
  return kind + Date.now();
}

// ── The tiles ───────────────────────────────────────────────────────────────
// Each returns {el, destroy?, sample?(p), media?(p)} and the pad tile also {pad: events}.

function clockTile(tile) {
  const time = h("div", { class: "dclock-time" });
  const date = h("div", { class: "dclock-date" });
  const draw = () => {
    const d = new Date();
    try {
      time.textContent = d.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit", second: tile.seconds ? "2-digit" : undefined, hour12: tile.hours === 12 });
      date.textContent = d.toLocaleDateString(locale(), { weekday: "long", day: "numeric", month: "long" });
    } catch (e) { time.textContent = d.toTimeString().slice(0, tile.seconds ? 8 : 5); date.textContent = d.toDateString(); }
  };
  draw();
  const timer = setInterval(draw, tile.seconds ? 1000 : 5000);
  return { el: h("div", { class: "dbody dclock" }, time, date), destroy: () => clearInterval(timer) };
}

function meterRow(label) {
  const fill = h("i");
  const val = h("span", { class: "dm-val" }, "–");
  const temp = h("span", { class: "dm-temp dim" });
  const row = h("div", { class: "dmeter" },
    h("span", { class: "dm-name" }, label),
    h("span", { class: "dm-bar", "aria-hidden": "true" }, fill), val, temp);
  return {
    el: row,
    set(value, tempText, valueText) {
      const v = num(value);
      fill.style.width = v == null ? "0%" : Math.max(0, Math.min(100, v)) + "%";
      fill.dataset.level = v == null ? "" : v >= 90 ? "hot" : v >= 70 ? "warm" : "";
      val.textContent = valueText || pct(value);
      temp.textContent = tempText || "";
    },
  };
}

function pcInfoTile(_tile, ctx) {
  const cpu = meterRow(t("dash_cpu")), gpu = meterRow(t("dash_gpu")), ram = meterRow(t("dash_ram"));
  const draw = (p) => {
    if (!p) return;
    cpu.set(p.cpu, deg(p.cpu_temp));
    gpu.el.hidden = num(p.gpu) == null && num(p.gpu_temp) == null;
    gpu.set(p.gpu, deg(p.gpu_temp), num(p.gpu) == null ? "" : null);
    const used = num(p.ram_used), total = num(p.ram_total);
    ram.set(p.ram, used != null && total != null ? `${used.toFixed(1)} / ${total.toFixed(1)} GB` : "");
  };
  draw(ctx.sample);
  return { el: h("div", { class: "dbody dpc" }, cpu.el, gpu.el, ram.el), sample: draw };
}

function nowPlayingTile(_tile, ctx) {
  const cover = h("img", { class: "dnp-cover", alt: "", hidden: true });
  const title = h("div", { class: "dnp-title" });
  const artist = h("div", { class: "dnp-artist dim" });
  const playBtn = ibtn("play", t("dash_play"), () => control("play_pause"), "dnp-play");
  const body = h("div", { class: "dbody dnp" },
    cover,
    h("div", { class: "dnp-text" }, title, artist),
    h("div", { class: "dnp-ctl" }, ibtn("skipprev", t("dash_prev"), () => control("previous")), playBtn, ibtn("skipnext", t("dash_next"), () => control("next"))));
  async function control(action) {
    const r = await bc.call("dashboard.media_control", { action });
    if (!r.ok) toast(r.error === "locked" ? t("remote_locked") : t("ui_error", { err: r.error }), "err");
  }
  function draw(m) {
    if (!ctx.plugin) { title.textContent = t("dash_no_plugin"); artist.textContent = ""; cover.hidden = true; body.classList.add("off"); return; }
    body.classList.remove("off");
    const playing = m && m.status === "Playing";
    title.textContent = m && m.title ? m.title : t("dash_nothing_playing");
    artist.textContent = m && m.artist ? m.artist : "";
    if (m && m.cover) { cover.src = m.cover; cover.hidden = false; } else { cover.removeAttribute("src"); cover.hidden = true; }
    body.classList.toggle("idle", !(m && m.title));
    const b = playBtn;
    b.replaceChildren(svg(playing ? "pause" : "play"));
    b.setAttribute("aria-label", playing ? t("dash_pause") : t("dash_play"));
    b.title = b.getAttribute("aria-label");
  }
  draw(ctx.media);
  return { el: body, media: draw };
}

function padTile(tile) {
  const holder = h("div", { class: "dpadholder" });
  const msg = h("p", { class: "dmsg dim", hidden: true });
  const el = h("div", { class: "dbody dpad" }, holder, msg);
  let grid = null, shape = "", token = 0;
  const vibrate = () => { try { if (navigator.vibrate) navigator.vibrate(15); } catch (e) { /* not here */ } };
  async function press(idx) {
    grid.pressed(idx);
    vibrate();
    const r = await bc.call("vpads.press", { pad: tile.pad, key: idx });
    if (r.ok) return;
    toast(r.error === "locked" ? t("remote_locked") : t("remote_press_failed", { err: r.error }), "err");
  }
  async function load() {
    const my = ++token;
    const r = await bc.call("vpads.keys", { pad: tile.pad });
    if (my !== token) return;
    if (!r.ok) {
      if (grid) { grid.destroy(); grid = null; shape = ""; }
      clear(holder);
      msg.textContent = /no such pad/i.test(String(r.error || "")) ? t("dash_pad_gone") : t("ui_error", { err: r.error });
      msg.hidden = false;
      return;
    }
    msg.hidden = true;
    const sh = `${r.rows}x${r.cols}`;
    if (!grid || sh !== shape) {
      if (grid) grid.destroy();
      shape = sh;
      grid = padGrid({ rows: r.rows, cols: r.cols, keys: r.keys || {}, onPress: press });
      clear(holder);
      holder.append(grid.el);
    } else grid.update(r.keys || {});
  }
  load();
  let timer = 0;
  const later = (ms) => { clearTimeout(timer); timer = setTimeout(load, ms); };
  return {
    el, destroy: () => { clearTimeout(timer); token++; if (grid) grid.destroy(); },
    pad(topic, p) {
      if (!p || p.pad !== tile.pad) return;
      if (topic === "vpads.changed") later(80);
      else if (topic === "vpads.page") later(30);
      else if (topic === "vpads.pressed" && grid) grid.pressed(p.key);
      else if (topic === "vpads.key_live" && grid) grid.live(p.key, p.text, p.state, p);
    },
    reload: load,
  };
}

const BUILD = { clock: clockTile, pc_info: pcInfoTile, now_playing: nowPlayingTile, pad: padTile };
const KIND_LABEL = { clock: "dash_kind_clock", pc_info: "dash_kind_pc_info", now_playing: "dash_kind_now_playing", pad: "dash_kind_pad" };

// ── The dashboard ───────────────────────────────────────────────────────────

export function mountDashboard(host, { mode = "page", onClose } = {}) {
  ensureCss();
  const clientId = "d" + Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
  const S = {
    tiles: [], plugin: false, sample: null, media: null, edit: false, loaded: false,
    parts: new Map(),           // tile id -> built tile
    pads: [],                   // for the pad chooser
    sheet: null, alive: true, saving: 0, offline: false,
  };
  let hb = 0;

  const grid = h("div", { class: "dgrid", "aria-live": "off" });
  const empty = h("p", { class: "dempty dim", hidden: true }, t("dash_empty"));
  const editBtn = h("button", { class: "dbtn", type: "button", onclick: () => setEdit(!S.edit) });
  const banner = h("p", { class: "dbanner", role: "alert", hidden: true }, t("remote_offline"));
  const fsOk = !!(document.fullscreenEnabled || document.webkitFullscreenEnabled);
  const fsBtn = fsOk && mode === "page" ? ibtn("full", t("remote_fullscreen"), toggleFullscreen, "dfs") : null;
  const bar = h("header", { class: "dbar" },
    mode === "page" ? h("img", { class: "dlogo", src: "img/logo_mark.png", alt: "" }) : null,
    h("h1", { class: "h" }, t("dash_title")),
    h("span", { class: "dspace" }),
    mode === "page" ? h("a", { class: "dbtn dlink", href: "/" }, t("remote_pads")) : null,
    mode === "page" ? h("a", { class: "dbtn dlink", href: "/app" }, t("remote_open_menu")) : null,
    editBtn, fsBtn,
    mode === "dialog" ? ibtn("close", t("dash_close"), () => onClose && onClose(), "dclose") : null);
  const root = h("div", { class: "dash " + mode }, bar, banner, h("main", { class: "dmain" }, grid, empty));
  clear(host);
  host.append(root);

  function toggleFullscreen() {
    const d = document.documentElement;
    try {
      if (document.fullscreenElement || document.webkitFullscreenElement) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
      else (d.requestFullscreen || d.webkitRequestFullscreen).call(d, { navigationUI: "hide" });
    } catch (e) { /* refused */ }
  }

  // ── layout ────────────────────────────────────────────────────────────────
  function paintEditBtn() {
    editBtn.replaceChildren(svg(S.edit ? "done" : "edit"), h("span", null, S.edit ? t("dash_done") : t("dash_edit")));
    editBtn.setAttribute("aria-pressed", S.edit ? "true" : "false");
  }

  function setEdit(on) {
    S.edit = on;
    root.classList.toggle("editing", on);
    closeSheet();
    paintEditBtn();
    render();
  }

  function render() {
    for (const part of S.parts.values()) { try { part.destroy && part.destroy(); } catch (e) { /* gone */ } }
    S.parts.clear();
    clear(grid);
    const ctx = { get sample() { return S.sample; }, get media() { return S.media; }, get plugin() { return S.plugin; } };
    S.tiles.forEach((tile, i) => {
      const part = BUILD[tile.kind](tile, ctx);
      S.parts.set(tile.id, part);
      const cell = h("section", { class: `dtile k-${tile.kind} s-${tile.size}`, "data-id": tile.id }, part.el);
      if (S.edit) cell.append(editOverlay(tile, i));
      grid.append(cell);
    });
    if (S.edit && S.tiles.length < MAX_TILES) {
      grid.append(h("button", { class: "dtile dadd s-1x1", type: "button", "aria-label": t("dash_add"), title: t("dash_add"), onclick: openSheet },
        svg("plus"), h("span", null, t("dash_add"))));
    }
    empty.hidden = S.edit || S.tiles.length > 0 || !S.loaded;
  }

  function editOverlay(tile, i) {
    const label = tile.kind === "pad" ? padName(tile.pad) : t(KIND_LABEL[tile.kind]);
    const row = h("div", { class: "dedit-row" },
      ibtn("prev", t("dash_move_earlier"), () => move(i, -1), "dmv"),
      h("button", { class: "dsize", type: "button", "aria-label": t("dash_size", { size: tile.size }), title: t("dash_size", { size: tile.size }),
        onclick: () => resize(i) }, tile.size.replace("x", "×")),
      ibtn("next", t("dash_move_later"), () => move(i, 1), "dmv"),
      ibtn("x", t("dash_remove"), () => remove(i), "drm"));
    const extra = [];
    if (tile.kind === "clock") {
      extra.push(h("div", { class: "dedit-row" },
        h("button", { class: "dsize", type: "button", "aria-label": t("dash_clock_hours"), title: t("dash_clock_hours"),
          onclick: () => change(i, { hours: tile.hours === 12 ? 24 : 12 }) }, tile.hours === 12 ? "12 h" : "24 h"),
        h("button", { class: "dsize" + (tile.seconds ? " on" : ""), type: "button", "aria-pressed": tile.seconds ? "true" : "false",
          "aria-label": t("dash_clock_seconds"), title: t("dash_clock_seconds"), onclick: () => change(i, { seconds: !tile.seconds }) }, svg("seconds"))));
    }
    return h("div", { class: "dedit" }, h("div", { class: "dedit-name h" }, label), row, extra);
  }

  const padName = (id) => { const p = S.pads.find((x) => x.id === id); return p ? p.name : t("dash_kind_pad"); };

  function move(i, step) {
    const j = i + step;
    if (j < 0 || j >= S.tiles.length) return;
    [S.tiles[i], S.tiles[j]] = [S.tiles[j], S.tiles[i]];
    commit();
  }
  function resize(i) {
    const tile = S.tiles[i];
    tile.size = SIZES[(SIZES.indexOf(tile.size) + 1) % SIZES.length];
    commit();
  }
  function change(i, fields) { Object.assign(S.tiles[i], fields); commit(); }
  function remove(i) { S.tiles.splice(i, 1); commit(); }

  async function commit() {
    render();
    const my = ++S.saving;
    const r = await bc.call("dashboard.set", { layout: { tiles: S.tiles } });
    if (my !== S.saving || !S.alive) return;
    if (!r.ok) { toast(t("dash_save_failed", { err: r.error }), "err"); await loadLayout(); }
  }

  async function loadLayout() {
    const r = await bc.call("dashboard.get");
    if (!S.alive) return;
    setOffline(offline(r));
    if (!r.ok) return;
    S.plugin = !!r.plugin;
    S.tiles = Array.isArray(r.layout && r.layout.tiles) ? r.layout.tiles : [];
    S.loaded = true;
    render();
  }

  function setOffline(on) { S.offline = on; banner.hidden = !on; }

  // ── adding a tile ─────────────────────────────────────────────────────────
  async function openSheet() {
    closeSheet();
    const r = await bc.call("vpads.list");
    if (r.ok) S.pads = Array.isArray(r.pads) ? r.pads : [];
    const items = [];
    for (const kind of ["clock", "pc_info", "now_playing"]) {
      if (kind === "now_playing" && !S.plugin) continue;
      items.push(h("button", { class: "dpick", type: "button", onclick: () => add(kind) }, t(KIND_LABEL[kind])));
    }
    const pads = S.pads.length
      ? S.pads.map((p) => h("button", { class: "dpick pad", type: "button", onclick: () => add("pad", p.id) }, p.name || t("remote_virtual_pad")))
      : [h("p", { class: "dim" }, t("dash_no_pads"))];
    const sheet = h("div", { class: "dsheet-back", onclick: (e) => { if (e.target === sheet) closeSheet(); } },
      h("div", { class: "dsheet", role: "dialog", "aria-label": t("dash_add") },
        h("h2", { class: "h" }, t("dash_add")), ...items,
        h("h3", { class: "dim" }, t("dash_pick_pad")), ...pads,
        h("button", { class: "dbtn", type: "button", onclick: closeSheet }, t("dash_close"))));
    S.sheet = sheet;
    root.append(sheet);
  }
  function closeSheet() { if (S.sheet) { S.sheet.remove(); S.sheet = null; } }

  function add(kind, pad) {
    closeSheet();
    if (S.tiles.length >= MAX_TILES) return;
    const tile = { id: newId(S.tiles, kind), kind, size: kind === "clock" ? "2x1" : "2x2" };
    if (kind === "clock") { tile.hours = 24; tile.seconds = false; }
    if (kind === "pad") tile.pad = pad;
    S.tiles.push(tile);
    commit();
  }

  // ── data ──────────────────────────────────────────────────────────────────
  function take(r) {
    if (!r || !r.ok) return;
    if (r.sample) S.sample = r.sample;
    if (r.media) S.media = r.media;
    if (typeof r.plugin === "boolean" && r.plugin !== S.plugin) { S.plugin = r.plugin; render(); }
  }
  async function lease() {
    const r = await bc.call("dashboard.open", { client: clientId });
    if (!S.alive) return;
    setOffline(offline(r));
    const had = { s: S.sample, m: S.media };
    take(r);
    if (S.sample !== had.s) for (const p of S.parts.values()) p.sample && p.sample(S.sample);
    if (S.media !== had.m) for (const p of S.parts.values()) p.media && p.media(S.media);
  }
  function startBeat() {
    clearInterval(hb);
    lease();
    hb = setInterval(lease, HEARTBEAT_MS);
  }
  function stopBeat() { clearInterval(hb); hb = 0; bc.call("dashboard.close", { client: clientId }); }

  const offs = [];
  offs.push(bc.on("dashboard.sample", (_t, p) => { S.sample = p; for (const x of S.parts.values()) x.sample && x.sample(p); }));
  offs.push(bc.on("dashboard.media", (_t, p) => { S.media = p; for (const x of S.parts.values()) x.media && x.media(p); }));
  offs.push(bc.on("dashboard.changed", async () => {
    // Our own save also announces itself: only a layout that differs is taken.
    const r = await bc.call("dashboard.get");
    if (!S.alive || !r.ok) return;
    if (JSON.stringify(r.layout.tiles) !== JSON.stringify(S.tiles) && !S.saving) { S.tiles = r.layout.tiles; S.plugin = !!r.plugin; render(); }
  }));
  offs.push(bc.on("vpads.*", (topic, p) => {
    for (const x of S.parts.values()) x.pad && x.pad(topic, p);
    if (topic === "vpads.changed" && S.edit) bc.call("vpads.list").then((r) => { if (r.ok && S.alive) S.pads = r.pads || []; });
  }));
  const onBack = () => { if (!S.alive) return; loadLayout(); startBeat(); for (const x of S.parts.values()) x.reload && x.reload(); };
  window.addEventListener("bc:reconnected", onBack);
  const onVis = () => { if (document.visibilityState === "visible") onBack(); else stopBeat(); };
  document.addEventListener("visibilitychange", onVis);
  const onHide = () => bc.call("dashboard.close", { client: clientId });
  window.addEventListener("pagehide", onHide);
  const onKey = (e) => { if (e.key === "Escape" && mode === "dialog") { if (S.sheet) closeSheet(); else if (onClose) onClose(); } };
  document.addEventListener("keydown", onKey);

  paintEditBtn();
  bc.call("vpads.list").then((r) => { if (r.ok && S.alive) { S.pads = r.pads || []; if (S.edit) render(); } });
  loadLayout().then(startBeat);

  return {
    destroy() {
      if (!S.alive) return;
      S.alive = false;
      clearInterval(hb);
      bc.call("dashboard.close", { client: clientId });
      for (const off of offs) off();
      window.removeEventListener("bc:reconnected", onBack);
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("pagehide", onHide);
      document.removeEventListener("keydown", onKey);
      for (const part of S.parts.values()) { try { part.destroy && part.destroy(); } catch (e) { /* gone */ } }
      S.parts.clear();
      clear(host);
    },
  };
}

/** The PC's Dashboard: over the whole window, closed with its button or Escape. */
export function openDashboardOverlay() {
  const layer = h("div", { class: "dash-overlay", role: "dialog", "aria-modal": "true" });
  document.body.append(layer);
  let view = null;
  const close = () => { if (view) view.destroy(); layer.remove(); };
  view = mountDashboard(layer, { mode: "dialog", onClose: close });
  return close;
}
