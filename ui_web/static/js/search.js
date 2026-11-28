// The search in the top bar (B9): finds pages and settings by label, in the language of the
// interface and in the other one, and jumps there. The index is search-index.js.
//
// An icon button in the top bar (#searchbtn) opens a small box under it; on a phone the same
// box opens from an entry of the drawer (app.js: openSearch). Ctrl+K opens it on the PC, the
// arrows and Enter pick a result, Escape closes it.
//
// Rights and devices: a route the phone may not open is not listed (routeAllowed). A device that
// is not plugged in keeps its results, greyed, with "not connected": the page opens anyway and
// shows its own note, and the settings can still be looked at.
import { STRINGS } from "./strings.js";
import { t, currentLang } from "./i18n.js";
import * as devices from "./devices.js";
import { h, clear } from "./ui.js";
import { INDEX } from "./search-index.js";
import * as features from "./features.js";

let deps = null;          // {matchRoute, routeAllowed, phone}, from app.js (no import back: app.js imports this file)
let box = null;           // the open box: {root, input, list, items, active, opener}
let jumpToken = 0;

/** Lower case, no accents, "ß" as "ss": "Größe" is found by "grosse". */
export function fold(s) {
  return String(s || "").toLowerCase().replace(/ß/g, "ss").normalize("NFD").replace(/[̀-ͯ]/g, "");
}

/** The text of `key` in the other language than the interface's (the bundled strings). */
function otherText(key) {
  const e = STRINGS[key];
  if (!e) return "";
  return currentLang() === "de" ? e[0] : e[1];
}

/** The device an entry belongs to: {id, name} or null (home, quick, settings). */
function deviceOf(route) {
  const hit = deps.matchRoute(route);
  if (!hit) return null;
  const tab = typeof hit.route.tab === "function" ? hit.route.tab(hit.match) : hit.route.tab;
  const d = tab ? devices.byId(tab) : null;
  return d ? { id: d.id, name: d.name } : null;
}

/** Pages that work with the device unplugged (profiles are files, virtual pads are software). */
const WITHOUT_DEVICE = /(?:^|\/)(?:profile|pads)$/;

/** Every entry the person may open, with its texts. Built when the box opens (the language may have changed). */
export function entries() {
  const out = [];
  const pageLabel = new Map();   // route -> label of its page entry
  for (const e of INDEX) if (!e.el && !pageLabel.has(e.route)) pageLabel.set(e.route, t(e.key));
  for (const e of INDEX) {
    const hit = deps.matchRoute(e.route);
    if (!hit || !deps.routeAllowed(hit.route)) continue;
    if (e.pc && deps.phone()) continue;   // no such place on a phone (pcOnly in the screen)
    // A switched-off feature's places are not there (Settings > Features).
    if (!features.on(e.feature) || !features.on(hit.route.feature)) continue;
    const dev = deviceOf(e.route);
    const label = t(e.key);
    const keys = [e.key, ...(e.keywords || [])];
    const own = keys.map((k) => t(k));
    const other = keys.map(otherText).filter(Boolean);
    const where = [];
    if (dev) where.push(dev.name);
    else if (hit.route.gear) where.push(t("shell_settings"));
    if (e.el && pageLabel.get(e.route) && pageLabel.get(e.route) !== label) where.push(pageLabel.get(e.route));
    out.push({
      e, label, where: [...new Set(where)].join(" · "),
      off: !!(dev && !devices.isPresent(dev.id) && !WITHOUT_DEVICE.test(e.route)),
      own: own.map(fold), other: other.map(fold), dev: fold(dev ? dev.name : ""),
    });
  }
  return out;
}

/** How well one word fits an entry: lower is better, null when it does not occur. */
function rank(it, w) {
  let best = null;
  const take = (n) => { if (best === null || n < best) best = n; };
  it.own.forEach((s, k) => {
    if (s === w) take(0);
    else if (s.startsWith(w)) take(k === 0 ? 1 : 3);
    else if (s.split(WORDS).some((x) => x.startsWith(w))) take(k === 0 ? 2 : 4);
    else if (s.includes(w)) take(k === 0 ? 5 : 6);
  });
  for (const s of it.other) {
    if (s.startsWith(w) || s.split(WORDS).some((x) => x.startsWith(w))) take(7);
    else if (s.includes(w)) take(8);
  }
  if (best === null && it.dev.includes(w)) take(9);
  return best;
}
const WORDS = /[\s\-_/]+/;

/** The entries that fit `query` (every word of it must occur), best first. */
export function find(list, query) {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const scored = [];
  list.forEach((it, i) => {
    let total = 0;
    for (const w of words) {
      const r = rank(it, w);
      if (r === null) return;
      total += r;
    }
    scored.push([total, i, it]);
  });
  scored.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  return scored.map((x) => x[2]);
}

// ── the box ────────────────────────────────────────────────────────────────

function paint() {
  const b = box;
  clear(b.list);
  const q = b.input.value;
  b.items = find(b.all, q).slice(0, 12);
  if (b.active >= b.items.length) b.active = 0;
  if (!q.trim()) { b.list.append(h("li", { class: "sb-note", role: "presentation" }, t("search_hint"))); b.input.removeAttribute("aria-activedescendant"); return; }
  if (!b.items.length) { b.list.append(h("li", { class: "sb-note", role: "presentation" }, t("search_none"))); b.input.removeAttribute("aria-activedescendant"); return; }
  b.items.forEach((it, i) => {
    const li = h("li", { id: "sb-r" + i, role: "option", class: "sb-item" + (it.off ? " off" : "") + (i === b.active ? " on" : ""),
      "aria-selected": i === b.active ? "true" : "false", onmousemove: () => { if (b.active !== i) { b.active = i; mark(); } },
      onclick: () => pick(it) },
      h("span", { class: "sb-label" }, it.label),
      it.where ? h("span", { class: "sb-where" }, it.where) : null,
      it.off ? h("span", { class: "sb-off" }, t("search_not_connected")) : null);
    b.list.append(li);
  });
  b.input.setAttribute("aria-activedescendant", "sb-r" + b.active);
}

function mark() {
  box.list.querySelectorAll(".sb-item").forEach((li, i) => {
    li.classList.toggle("on", i === box.active);
    li.setAttribute("aria-selected", i === box.active ? "true" : "false");
    if (i === box.active) li.scrollIntoView({ block: "nearest" });
  });
  box.input.setAttribute("aria-activedescendant", "sb-r" + box.active);
}

export function closeSearch() {
  if (!box) return;
  const { root, opener } = box;
  box = null;
  root.remove();
  document.removeEventListener("mousedown", onOutside, true);
  const btn = document.getElementById("searchbtn");
  if (btn) btn.setAttribute("aria-expanded", "false");
  if (opener && opener.isConnected && opener.offsetParent !== null) opener.focus({ preventScroll: true });
}

function onOutside(e) {
  if (!box) return;
  if (box.root.contains(e.target) || e.target.closest("#searchbtn, .navsearch")) return;
  closeSearch();
}

export function openSearch() {
  if (!deps) return;
  if (box) { box.input.focus(); return; }
  const input = h("input", { class: "sb-input", type: "search", id: "sb-input", autocomplete: "off", spellcheck: "false",
    placeholder: t("search_placeholder"), "aria-label": t("search_placeholder"), role: "combobox",
    "aria-expanded": "true", "aria-controls": "sb-list", enterkeyhint: "go" });
  const list = h("ul", { class: "sb-list", id: "sb-list", role: "listbox", "aria-label": t("search_placeholder") });
  const root = h("div", { class: "searchbox", role: "dialog", "aria-label": t("search_placeholder") }, input, list);
  box = { root, input, list, all: entries(), items: [], active: 0, opener: document.activeElement };
  document.body.append(root);
  document.addEventListener("mousedown", onOutside, true);
  const btn = document.getElementById("searchbtn");
  if (btn) btn.setAttribute("aria-expanded", "true");
  input.addEventListener("input", () => { box.active = 0; paint(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeSearch(); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const n = box.items.length;
      if (n) { box.active = (box.active + (e.key === "ArrowDown" ? 1 : n - 1)) % n; mark(); }
    } else if (e.key === "Enter") {
      e.preventDefault();
      const it = box.items[box.active];
      if (it) pick(it);
    }
  });
  paint();
  input.focus();
}

export function toggleSearch() { if (box) closeSearch(); else openSearch(); }

// ── the jump ───────────────────────────────────────────────────────────────

function pick(it) {
  closeSearch();
  const target = "#/" + it.e.route;
  const my = ++jumpToken;
  if (location.hash !== target) location.hash = target;
  if (it.e.el) reveal(it.e.el, target, my);
  else { const v = document.getElementById("view"); if (v) v.scrollTop = 0; }
}

/** Wait (up to 3 s) for the screen to draw the element, show its tab if hidden, scroll to it and light it up for two seconds. */
function reveal(id, target, my) {
  const t0 = Date.now();
  let seenAt = 0;
  const step = () => {
    if (my !== jumpToken || location.hash !== target) return;
    const el = document.getElementById(id);
    if (el && el.isConnected) {
      // Screens redraw while they load: wait until the element has stood for a moment.
      if (!seenAt) seenAt = Date.now();
      if (Date.now() - seenAt >= 300) return light(el);
    } else seenAt = 0;
    if (Date.now() - t0 < 3000) setTimeout(step, 100);
  };
  setTimeout(step, 150);
}

function light(el) {
  const pane = el.closest("[data-tabpanel]");
  if (pane && pane.hidden) { const b = document.querySelector(`[data-tab="${pane.dataset.tabpanel}"]`); if (b) b.click(); }
  el.scrollIntoView({ block: "center", behavior: "auto" });
  el.classList.remove("searchglow"); void el.offsetWidth; el.classList.add("searchglow");
  setTimeout(() => el.classList.remove("searchglow"), 2000);
}

/** Called once by app.js with its route helpers. Ctrl+K (Cmd+K) opens the box on any screen. */
export function initSearch(d) {
  deps = d;
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && String(e.key).toLowerCase() === "k") { e.preventDefault(); toggleSearch(); }
  });
}
