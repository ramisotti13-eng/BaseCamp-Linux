// The optional features' switches (core/features.py, Settings > Features): which are on, which key types
// belong to which feature, the toast when a key of a switched-off feature is pressed, and the short note an
// editor shows under such a key's type. Asked once at start (features.get, also on a phone: it holds no
// secrets) and kept up to date from features.changed. Without an answer (an older core) everything is on.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, toast } from "./ui.js";

let list = null;          // [{id, group, on, types, route, el, own, available, default}]
let groups = ["integrations", "light", "keys", "other"];
let loading = null;
const subs = new Set();

export const state = () => list;
export const groupIds = () => groups;
export function onChange(fn) { subs.add(fn); return () => subs.delete(fn); }
function notify() { subs.forEach((fn) => { try { fn(list); } catch (e) { console.error(e); } }); }

function take(r) {
  if (!r || !r.ok || !Array.isArray(r.features)) return false;
  list = r.features;
  if (Array.isArray(r.groups)) groups = r.groups;
  notify();
  return true;
}

/** Asks the core (again with `force`). */
export function load(force) {
  if (list && !force) return Promise.resolve(list);
  if (!loading) {
    loading = bc.call("features.get").then((r) => { loading = null; take(r); return list; },
      () => { loading = null; return list; });
  }
  return loading;
}

/** Is the feature on? Unknown features and an unknown state count as on. */
export function on(id) {
  if (!id || !list) return true;
  const f = list.find((x) => x.id === id);
  return f ? !!f.on : true;
}

/** The feature a key action or macro step type belongs to, or null. */
export function featureOfType(type) {
  if (!list) return null;
  const f = list.find((x) => Array.isArray(x.types) && x.types.includes(type));
  return f ? f.id : null;
}

export const typeOn = (type) => on(featureOfType(type));
export const label = (id) => t("feat_" + id);

/** Switch a feature (PC only). Returns the core's answer. */
export async function set(id, value) {
  const r = await bc.call("features.set", { feature: id, on: !!value });
  take(r);
  return r;
}

/** Under a key's type that belongs to a switched-off feature: "<feature> ist ausgeschaltet" and, at the
 *  PC, a link to Settings > Features. Null while the feature is on. */
export function offNote(type) {
  const fid = featureOfType(type);
  if (!fid || on(fid)) return null;
  return h("div", { class: "help syshint featoff", role: "note" },
    h("span", { class: "dot off", "aria-hidden": "true" }),
    h("span", null, t("feat_type_off", { name: label(fid) })),
    bc.remote ? null : h("a", { href: "#/settings/features", class: "syslink" }, t("feat_open_page")));
}

/** A type's name with "(ausgeschaltet)" when its feature is off. */
export function markOff(type, name) {
  return typeOn(type) ? name : t("feat_type_off_short", { name });
}

let started = false;
/** Called once by app.js: follows the core and says when a key of a switched-off feature was pressed. */
export function start() {
  if (started) return;
  started = true;
  bc.on("features.changed", (_t, p) => {
    if (!list || !p || !p.features) { load(true); return; }
    let known = true;
    for (const [id, value] of Object.entries(p.features)) {
      const f = list.find((x) => x.id === id);
      if (f) f.on = !!value; else known = false;
    }
    if (!known) load(true); else notify();
  });
  bc.on("features.blocked", (_t, p) => {
    const name = label((p && p.feature) || "?");
    toast(t("feat_blocked_toast", { name }), "err", bc.remote ? { ms: 6000 }
      : { ms: 8000, action: { label: t("feat_rail"), fn: () => { location.hash = "#/settings/features"; } } });
  });
}
