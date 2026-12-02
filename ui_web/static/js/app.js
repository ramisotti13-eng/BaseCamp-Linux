// Shell: top bar, window controls, hash router. Screens are modules exporting mount(el, ctx) / unmount().
import bc from "./bridge.js";
import * as i18n from "./i18n.js";
import { t } from "./i18n.js";
import * as devices from "./devices.js";
import * as safety from "./makalu-safety.js";
import { h, icon, clear, toast } from "./ui.js";
import * as shell from "./shell-state.js";
import { openHistory } from "./update-history.js";
import { startToasts as startProfileToasts } from "./profiles-page.js";
import { initSearch, openSearch } from "./search.js";
import * as syscheck from "./system-check.js";
import * as features from "./features.js";
import { FEATURE_PAGES } from "./feature-pages.js";
import { startWindowResize, filled } from "./window-resize.js";
import { startWindowDrag } from "./window-drag.js";

// `need` says who may open a route on a paired phone (bc.remote): "pads" every phone, "menu" only with
// the box "Phones may use the whole menu", "pc" never (the page says "Only at the PC"). Default "menu".
// `feature`: the page of an optional feature (core/features.py); while it is off the page says so.
// The device pages of the optional features: one route per device and page of FEATURE_PAGES.
const TAB = { everest_max: "everest_max", everest60: "everest60", macropad: "macropad", displaypad: "displaypad", makalu: "makalu67" };
const FEATURE_ROUTES = FEATURE_PAGES.flatMap((p) => p.devices.map((d) => (
  { re: new RegExp("^" + d + "/" + p.id + "$"), tab: TAB[d], need: p.need, feature: p.feature, load: () => import("./screens/dev-feature.js") })));

export const ROUTES = [
  { re: /^home$/, tab: null, home: true, load: () => import("./screens/home.js") },
  { re: /^quick$/, tab: null, quick: true, load: () => import("./screens/quick.js") },
  { re: /^displaypad\/profile$/, tab: "displaypad", load: () => import("./screens/dp-profiles.js") },
  { re: /^displaypad\/keys$/, tab: "displaypad", need: "pads", load: () => import("./screens/dp-keys.js") },
  { re: /^displaypad\/settings$/, tab: "displaypad", need: "pads", load: () => import("./screens/dp-settings.js") },
  { re: /^displaypad\/pads(?:\/(p[0-9a-f]{8}))?$/, tab: "displaypad", need: "pads", load: () => import("./screens/vp-pads.js") },   // a pad from the home card
  { re: /^makalu\/profile$/, tab: "makalu67", load: () => import("./screens/mk-profiles.js") },
  { re: /^makalu\/buttons$/, tab: "makalu67", load: () => import("./screens/mk-buttons.js") },
  { re: /^makalu\/lighting$/, tab: "makalu67", load: () => import("./screens/mk-lighting.js") },
  { re: /^makalu\/macro$/, tab: "makalu67", load: () => import("./screens/mk-macros.js") },
  { re: /^makalu\/settings$/, tab: "makalu67", load: () => import("./screens/mk-settings.js") },
  // UI-3: Everest Max
  { re: /^everest_max(?:\/rgb)?$/, tab: "everest_max", load: () => import("./screens/em-rgb.js") },
  { re: /^everest_max\/profile$/, tab: "everest_max", load: () => import("./screens/em-profiles.js") },
  { re: /^everest_max\/keys$/, tab: "everest_max", load: () => import("./screens/em-keys.js") },
  { re: /^everest_max\/macro$/, tab: "everest_max", load: () => import("./screens/em-macros.js") },
  { re: /^everest_max\/display$/, tab: "everest_max", load: () => import("./screens/em-display.js") },
  { re: /^everest_max\/settings$/, tab: "everest_max", load: () => import("./screens/em-settings.js") },
  // UI-4: Everest 60 and MacroPad
  { re: /^everest60\/rgb$/, tab: "everest60", load: () => import("./screens/e60-rgb.js") },
  { re: /^everest60\/settings$/, tab: "everest60", load: () => import("./screens/e60-settings.js") },
  { re: /^macropad\/keys$/, tab: "macropad", load: () => import("./screens/mp-keys.js") },
  { re: /^macropad\/rgb$/, tab: "macropad", load: () => import("./screens/mp-rgb.js") },
  ...FEATURE_ROUTES,
  { re: /^device\/([a-z0-9_]+)$/, tab: (m) => m[1], load: () => import("./screens/placeholder.js") },
  // UI-5: the gear opens Settings; Macros, OBS, Plugins and Remote access have no device and are its tabs.
  { re: /^settings$/, tab: null, gear: true, load: () => import("./screens/set-settings.js") },
  { re: /^settings\/macros$/, tab: null, gear: true, load: () => import("./screens/set-macros.js") },
  { re: /^settings\/obs$/, tab: null, gear: true, load: () => import("./screens/set-obs.js") },
  { re: /^settings\/scenes$/, tab: null, gear: true, feature: "scenes", load: () => import("./screens/set-scenes.js") },
  { re: /^settings\/effects$/, tab: null, gear: true, feature: "effects", load: () => import("./screens/set-effects.js") },
  { re: /^settings\/notify-keys$/, tab: null, gear: true, need: "menu", feature: "notify_keys", load: () => import("./screens/set-notify-keys.js") },
  { re: /^settings\/companion$/, tab: null, gear: true, need: "pc", feature: "companion", load: () => import("./screens/set-companion.js") },
  { re: /^settings\/homeassistant$/, tab: null, gear: true, need: "pc", feature: "homeassistant", load: () => import("./screens/set-homeassistant.js") },
  { re: /^settings\/discord$/, tab: null, gear: true, need: "pc", feature: "discord", load: () => import("./screens/set-discord.js") },
  { re: /^settings\/features$/, tab: null, gear: true, need: "pc", load: () => import("./screens/set-features.js") },
  { re: /^settings\/downloads$/, tab: null, gear: true, need: "pc", feature: "downloads", load: () => import("./screens/set-downloads.js") },
  { re: /^settings\/plugins$/, tab: null, gear: true, need: "pc", load: () => import("./screens/set-plugins.js") },
  { re: /^settings\/remote$/, tab: null, gear: true, need: "pc", load: () => import("./screens/set-remote.js") },
  { re: /^settings\/system$/, tab: null, gear: true, need: "pc", load: () => import("./screens/set-system.js") },
];

// The same rule as pageAllowed in feature-pages.js (the rail items of the device pages); change both together.
/** May this phone open `route`? (Always true on the PC.) */
export function routeAllowed(route) {
  if (!bc.remote) return true;
  const need = route.need || "menu";
  if (need === "pc") return false;
  return need === "pads" || bc.rights === "menu";
}

/** Where a phone with pads rights lands instead of home: the DisplayPad, or its virtual pads. */
function padsHome() { return devices.isPresent("displaypad") ? "#/displaypad/keys" : "#/displaypad/pads"; }

/** A page this phone may not open: "Only at the PC", or the box it needs. */
function refused(route) {
  const pc = route.need === "pc";
  return h("div", { class: "soon phone-refused" },
    h("div", null,
      h("h1", { class: "h" }, t(pc ? "phone_only_pc" : "phone_needs_menu")),
      h("p", null, t(pc ? "phone_only_pc_hint" : "phone_needs_menu_hint")),
      h("a", { class: "btn primary", href: bc.rights === "menu" ? "#/home" : padsHome() }, t("phone_back"))));
}

/** The page of a switched-off feature: what it is, and the way to switch it on (at the PC). */
function featureOff(route) {
  const row = (features.state() || []).find((f) => f.id === route.feature);
  if (row && row.later) {
    return h("div", { class: "soon phone-refused" },
      h("div", null,
        h("h1", { class: "h" }, t("feat_page_off", { name: features.label(route.feature) })),
        h("p", null, t("feat_later"))));
  }
  return h("div", { class: "soon phone-refused" },
    h("div", null,
      h("h1", { class: "h" }, t("feat_page_off", { name: features.label(route.feature) })),
      h("p", null, t("feat_" + route.feature + "_desc")),
      bc.remote ? null : h("a", { class: "btn primary", href: "#/settings/features" }, t("feat_open_page"))));
}

const view = document.getElementById("view");
/** The narrow layout of css/phone.css. */
const NARROW = window.matchMedia("(max-width: 760px), (pointer: coarse) and (max-height: 480px) and (max-width: 1000px)");
let current = null;   // {mod, route, match}
let token = 0;

function path() {
  const p = location.hash.replace(/^#\/?/, "");
  return p || "home";
}

function matchRoute(p) {
  for (const r of ROUTES) {
    const m = p.match(r.re);
    if (m) return { route: r, match: m };
  }
  return null;
}

async function navigate() {
  const my = ++token;
  const hit = matchRoute(path());
  if (!hit) { location.replace("#/home"); return; }
  if (bc.remote && hit.route.home && bc.rights !== "menu") { location.replace(padsHome()); return; }
  if (current && current.mod.unmount) { try { current.mod.unmount(); } catch (e) { console.error(e); } }
  current = null;
  clear(view);
  document.body.classList.remove("drawer");
  if (!routeAllowed(hit.route)) {
    current = { mod: {}, ...hit };
    renderNav();
    view.append(refused(hit.route));
    return;
  }
  if (hit.route.feature && !features.on(hit.route.feature)) {
    current = { mod: {}, ...hit };
    renderNav();
    if (hit.route.gear) {
      // Under the gear the settings rail stays, as on every other settings page.
      let common = null;
      try { common = await import("./screens/set-common.js"); } catch (e) { console.error(e); }
      if (my !== token) return;
      if (common) { common.frame(view, path().split("/")[1], false).main.append(featureOff(hit.route)); return; }
    }
    view.append(featureOff(hit.route));
    return;
  }
  let mod;
  try { mod = await hit.route.load(); } catch (e) { console.error(e); view.append(h("div", { class: "soon" }, String(e))); return; }
  if (my !== token) return;
  current = { mod, ...hit };
  renderNav();
  try {
    await mod.mount(view, { path: path(), params: hit.match.slice(1), id: hit.match[1], gear: !!hit.route.gear });
  } catch (e) {
    console.error(e);
    view.append(h("div", { class: "soon" }, h("p", null, String((e && e.message) || e))));
  }
  view.focus({ preventScroll: true });
  // The rail of a short window scrolls (a column on the desktop, a row of tabs on a phone): the page's own tab in sight.
  const onTab = view.querySelector(".rail a.on");
  if (onTab) onTab.scrollIntoView({ block: "nearest", inline: "center" });
  focusPending();
}

// The update toast opens Settings at its Update panel.
let focusId = null;
function focusPending() {
  if (!focusId) return;
  const el = document.getElementById(focusId);
  if (!el) return;
  // On a tab that is not shown (the settings' tabs): show that tab first.
  const pane = el.closest("[data-tabpanel]");
  if (pane && pane.hidden) { const b = document.querySelector(`[data-tab="${pane.dataset.tabpanel}"]`); if (b) b.click(); }
  el.scrollIntoView({ block: "start" }); focusId = null;
  // A short glow, so the eye finds the place it was sent to.
  el.classList.remove("focusglow"); void el.offsetWidth; el.classList.add("focusglow");
  setTimeout(() => el.classList.remove("focusglow"), 1600);
}
function openSettingsAt(id) {
  focusId = id;
  if (path() === "settings") focusPending();
  else location.hash = "#/settings";
}
function openUpdate() { openSettingsAt("settings-update"); }
// A screen asks for a place on the Settings screen (the photo hint on the drawings).
shell.onChange((st) => { if (st.focus) { const id = st.focus; st.focus = null; openSettingsAt(id); } });

const PAGE_ROUTES = { home: "#/home", settings: "#/settings", macros: "#/settings/macros", obs: "#/settings/obs", plugins: "#/settings/plugins", features: "#/settings/features" };
function pageRoute(id) {
  if (PAGE_ROUTES[id]) return PAGE_ROUTES[id];
  const d = devices.byId(id);
  return d ? d.route : null;
}

// ── top bar ────────────────────────────────────────────────────────────────

function renderNav() {
  const route = current && current.route;
  const tab = route ? (typeof route.tab === "function" ? route.tab(current.match) : route.tab) : null;
  const nav = document.getElementById("nav");
  nav.setAttribute("aria-label", t("shell_devices"));
  clear(nav);
  const padsOnly = bc.remote && bc.rights !== "menu";
  // The search entry of the drawer (hidden on a wide window: the top bar has the icon button).
  nav.append(h("button", { type: "button", class: "navsearch", onclick: () => { toggleDrawer(false); openSearch(); } }, icon("search"), t("search_label")));
  let curName = route && route.home ? t("shell_home") : route && route.gear ? t("shell_settings") : route && route.quick ? t("qa_nav") : "";
  // Quick access sits right after Home (the logo); a phone with the pads only has no such page.
  if (!padsOnly) nav.append(h("a", { href: "#/quick", class: route && route.quick ? "on" : "", "aria-current": route && route.quick ? "page" : null }, t("qa_nav")));
  for (const d of devices.DEVICES) {
    // A phone with pads rights sees the DisplayPad (with the virtual pads) only.
    if (padsOnly ? d.id !== "displaypad" : !devices.inTopBar(d.id) && d.id !== tab) continue;   // present devices only, like Base Camp
    nav.append(h("a", { href: devices.tabRoute(d), class: d.id === tab ? "on" : "", "aria-current": d.id === tab ? "page" : null }, d.name));
    if (d.id === tab) curName = d.name;
  }
  // The drawer of the narrow layout (css: max-width 760px) also holds Settings and, on a phone, the
  // way back to the pressing page; on a wide window these entries stay hidden.
  if (!padsOnly) {
    nav.append(h("span", { class: "navx", hidden: true },
      h("a", { href: "#/settings", class: route && route.gear ? "on" : "" }, t("shell_settings"))));
  }
  if (bc.remote) nav.append(h("span", { class: "navx", hidden: true }, h("a", { href: "/" }, t("phone_pads_page"))));
  if (bc.remote && features.on("dashboard")) nav.append(h("span", { class: "navx", hidden: true }, h("a", { href: "/dashboard" }, t("dash_title"))));
  const cur = document.getElementById("curname");
  if (cur) cur.textContent = curName;
  const brand = document.getElementById("brand");
  brand.classList.toggle("on", !!(route && route.home));
  brand.setAttribute("aria-label", t("shell_home"));
  const gear = document.getElementById("gear");
  if (gear) gear.classList.toggle("on", !!(route && route.gear));
  renderGearBadge();
}

function toggleDrawer(open) {
  const on = open === undefined ? !document.body.classList.contains("drawer") : !!open;
  document.body.classList.toggle("drawer", on);
  const b = document.getElementById("menubtn");
  if (b) b.setAttribute("aria-expanded", on ? "true" : "false");
}

// The gear carries what wants attention: the plugin update count, or a dot for an update of the application.
function renderGearBadge() {
  const gear = document.getElementById("gear");
  if (!gear) return;
  const { update, plugins } = shell.state;
  gear.querySelectorAll(".bdg").forEach((b) => b.remove());
  const parts = [t("shell_settings")];
  if (update) parts.push(t("ui_update_short", { ver: update.version }));
  if (plugins) parts.push(t(plugins === 1 ? "plugin_updates_one" : "plugin_updates_many", { n: plugins }));
  gear.title = parts.join(" - ");
  gear.setAttribute("aria-label", gear.title);
  if (plugins) gear.append(h("span", { class: "bdg", "aria-hidden": "true" }, String(plugins)));
  else if (update) gear.append(h("span", { class: "bdg dot", "aria-hidden": "true" }));
}

// ── update and plugin-update notices ───────────────────────────────────────

let announcedUpdate = null;   // version the toast has been shown for
let waitingPlugins = false;   // an announcement waits for the window to come back
let announcedPlugins = 0;     // the count the toast was shown for (the same count is not said again)

function announceUpdate() {
  const u = shell.state.update;
  if (!u || announcedUpdate === u.version) return;
  if (!shell.state.visible) return;   // said when the window is back
  announcedUpdate = u.version;
  toast(t("shell_update_toast", { ver: u.version }), "ok", { ms: 15000, action: { label: t("shell_update_open"), fn: openUpdate } });
}

function announcePlugins() {
  const n = shell.state.plugins;
  if (!n) { waitingPlugins = false; announcedPlugins = 0; return; }
  if (!shell.state.visible) { waitingPlugins = true; return; }
  waitingPlugins = false;
  if (n === announcedPlugins) return;
  announcedPlugins = n;
  toast(t(n === 1 ? "plugin_updates_one" : "plugin_updates_many", { n }), "ok",
    { ms: 8000, action: { label: t("plugin_updates_show"), fn: () => { location.hash = "#/settings/plugins"; } } });
}

// After an update: once, "Updated to X" with the way to its notes. Shown when
// the window is up (a start in the tray waits), and only then marked as seen.
let updatedTo = null;
function announceUpdated() {
  if (!updatedTo || !shell.state.visible) return;
  const ver = updatedTo;
  updatedTo = null;
  toast(t("upd_updated_toast", { ver }), "ok", { ms: 15000, action: { label: t("upd_whats_new"), fn: () => openHistory({ focus: ver }) } });
  bc.call("update.seen");
}

async function initShell() {
  shell.onChange(() => renderGearBadge());
  // A phone: updates, plugin updates and the window stay on the PC.
  if (bc.remote) return;
  bc.on("update.available", (_t, p) => { if (p && p.version) { shell.set({ update: p }); announceUpdate(); } });
  bc.on("plugins.updates", (_t, p) => {
    const n = Number((p && p.count) || 0);
    shell.set({ plugins: n });
    if (p && p.announce) announcePlugins();
  });
  bc.on("ui.visible", (_t, p) => {
    const visible = !!(p && p.visible);
    shell.set({ visible });
    // A moment after the window is drawn, so the message lands on the screen (gui: 600 ms).
    if (visible) setTimeout(() => { if (waitingPlugins) announcePlugins(); announceUpdate(); announceUpdated(); }, 600);
  });
  // Pages from the control socket (`basecamp --ctl '{"cmd":"page",...}'`).
  bc.on("ui.page", (_t, p) => { const r = p && pageRoute(p.page); if (r) location.hash = r; });
  // What happened before the page was there (a start in the tray): ask for the state.
  const [sh, up, pl] = await Promise.all([bc.call("shell.state"), bc.call("update.status"), bc.call("plugins.updates")]);
  if (sh.ok) shell.set({ visible: !!sh.visible });
  if (up.ok && up.update) shell.set({ update: up.update });
  if (pl.ok) shell.set({ plugins: Number(pl.count || 0) });
  announceUpdate();
  const wn = await bc.call("update.whats_new");
  if (wn.ok && wn.show) { updatedTo = wn.version; announceUpdated(); }
  // Missing programs: at most one window per start, once the window is shown (js/system-check.js).
  syscheck.start();
}

function renderWindowControls() {
  const win = document.getElementById("win");
  clear(win);
  const btn = (id, ic, label, fn) => h("button", { id, type: "button", "aria-label": label, title: label, onclick: fn }, icon(ic));
  // A phone has no window to minimise, maximise or close, and with pads rights no Settings.
  win.append(btn("searchbtn", "search", t("search_button"), () => openSearch()));
  if (bc.remote) {
    if (bc.rights === "menu") win.append(btn("gear", "gear", t("shell_settings"), () => { location.hash = "#/settings"; }));
  } else {
    win.append(
      btn("gear", "gear", t("shell_settings"), () => { location.hash = "#/settings"; }),
      btn("win-min", "min", t("shell_minimize"), () => bc.win.minimize()),
      btn("win-max", "max", t("shell_maximize"), () => bc.win.toggleMaximize(filled())),
      btn("win-close", "close", t("shell_close"), () => bc.win.close()),
    );
  }
  // The narrow layout's menu button (hidden on a wide window, css: max-width 760px). Beside .win,
  // whose buttons are always shown.
  const old = document.getElementById("menubtn");
  if (old) old.remove();
  document.getElementById("topbar").append(h("button", { id: "menubtn", type: "button", hidden: true,
    "aria-label": t("phone_menu"), title: t("phone_menu"), "aria-expanded": "false", "aria-controls": "nav",
    onclick: () => toggleDrawer() }, icon("menu")));
}

async function start() {
  await bc.ready;
  if (bc.remote) {
    document.body.classList.add("remote");
    // Not paired any more (removed on the PC): the pairing page.
    window.addEventListener("bc:unpaired", () => { location.href = "/"; });
    // The PC changed the box for the whole menu or the shell box (bridge.js): the top bar, the
    // drawer, the gear and the screen follow without a reload.
    window.addEventListener("bc:rights", () => { renderWindowControls(); navigate(); });
    window.addEventListener("bc:upload-failed", (e) => toast(t("phone_upload_failed", { err: e.detail || "?" }), "err"));
  }
  await Promise.all([i18n.load(), devices.init(), devices.initPhotos(), features.load()]);
  // A switch moved (on the Features page, on a feature's own page, on another window): a page under the
  // gear is drawn again (its tabs and panels follow), and so is a feature's own page. The Features page
  // draws itself.
  features.start();
  features.onChange(() => {
    if (!current || /^settings\/features$/.test(path())) return;
    if (current.route.gear || current.route.feature || current.route.quick) navigate();
  });
  document.getElementById("brand").addEventListener("click", () => { location.hash = "#/home"; });
  document.getElementById("nav").addEventListener("click", (e) => { if (e.target.closest("a")) toggleDrawer(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && document.body.classList.contains("drawer")) toggleDrawer(false); });
  renderWindowControls();
  startWindowResize();   // the frameless window gets edges to drag (#123)
  startWindowDrag();     // the top bar moves it by the pointer's distance (#131)
  initSearch({ matchRoute, routeAllowed, phone: () => !!bc.remote });   // the box and Ctrl+K (js/search.js)
  startProfileToasts();   // "<name> is now the active ... profile", migration notes
  safety.start();   // the left-button confirmation can come up on any screen
  devices.onChange(() => renderNav());
  // The language changed: the strings are new, so redraw the bar and the screen.
  bc.on("i18n.changed", async () => { await i18n.load(); renderWindowControls(); renderGearBadge(); navigate(); });
  window.addEventListener("hashchange", navigate);
  await navigate();
  // The phone layout check (js/phone-check.js): ?check=phone, for development only.
  if (new URLSearchParams(location.search).get("check") === "phone") import("./phone-check.js").then((m) => m.run());
  // The start window of the system check as it would look (?check=syscheck), for development only.
  if (new URLSearchParams(location.search).get("check") === "syscheck" && !bc.remote) setTimeout(() => syscheck.preview(), 800);
  initShell().catch((e) => console.error("shell state", e));
}

start().catch((e) => {
  console.error(e);
  view.append(h("div", { class: "soon" }, h("p", null, String(e))));
});
