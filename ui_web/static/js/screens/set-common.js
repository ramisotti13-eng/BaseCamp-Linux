// Shared by the screens under the gear (Settings, Macros, OBS, Plugins, Remote access): the frame
// with its icon rail, a titled panel, and the wording of errors. These tabs have no device, so they
// sit together under the gear, the way the device pages keep their own rail.
import bc from "../bridge.js";
import { t } from "../i18n.js";
import { h, icon, clear } from "../ui.js";
import * as shell from "../shell-state.js";
import * as features from "../features.js";

// pc: only at the PC, left out on a phone (bc.remote): Companion's and Home Assistant's connections, the plugin installer,
// remote access, the system check (installing programs) and the Features page.
// feature: the tab of an optional feature (core/features.py), left out while it is switched off.
// The core entries first, then the optional ones (a short window shows the first ones without scrolling).
const TABS = [
  { id: "settings", href: "#/settings", icon: "gear", label: () => t("set_rail_general") },
  { id: "features", href: "#/settings/features", icon: "sliders", label: () => t("feat_rail"), pc: true },
  { id: "plugins", href: "#/settings/plugins", icon: "plug", label: () => t("dp_plugins_group"), pc: true },
  { id: "remote", href: "#/settings/remote", icon: "globe", label: () => t("rset_rail"), pc: true },
  { id: "system", href: "#/settings/system", icon: "wrench", label: () => t("sys_rail"), pc: true },
  // as the Features page: services, light, keys, other
  { id: "macros", href: "#/settings/macros", icon: "macro", label: () => t("macro_title") },
  { id: "obs", href: "#/settings/obs", icon: "obs", label: () => "OBS" },
  { id: "discord", href: "#/settings/discord", icon: "headset", label: () => "Discord", pc: true, feature: "discord" },
  { id: "companion", href: "#/settings/companion", icon: "keys", label: () => "Companion", pc: true, feature: "companion" },
  { id: "homeassistant", href: "#/settings/homeassistant", icon: "house", label: () => "Home Assistant", pc: true, feature: "homeassistant" },
  { id: "scenes", href: "#/settings/scenes", icon: "bulb", label: () => t("scn_rail"), feature: "scenes" },
  { id: "effects", href: "#/settings/effects", icon: "wave", label: () => t("fx_rail"), feature: "effects" },
  { id: "notify_keys", href: "#/settings/notify-keys", icon: "bolt", label: () => t("nk_rail"), feature: "notify_keys" },
  { id: "downloads", href: "#/settings/downloads", icon: "import", label: () => t("dl_rail"), pc: true, feature: "downloads" },
];

/** The number of plugin updates beside the Plugins tab, or null when there are none. */
function pluginBadge() {
  const n = shell.state.plugins;
  return n ? h("span", { class: "bdg inline", title: t(n === 1 ? "plugin_updates_one" : "plugin_updates_many", { n }) }, String(n)) : null;
}

/** Builds .devpage with the rail; returns {root, col, main}. `withList` adds the middle column. */
export function frame(el, active, withList) {
  clear(el);
  const rail = h("nav", { class: "rail", "aria-label": t("settings_title") },
    TABS.filter((tab) => !(tab.pc && bc.remote) && (!tab.feature || features.on(tab.feature) || tab.id === active)).map((tab) => h("a", { href: tab.href, class: tab.id === active ? "on" : "", "aria-current": tab.id === active ? "page" : null },
      icon(tab.icon), tab.label(),
      tab.id === "plugins" ? pluginBadge() : null)));
  // The count follows plugins.updates while the rail is up (#118: it was drawn once, so an update installed on this very
  // screen left the old number standing until the screen was opened again).
  const off = shell.onChange(() => {
    if (!rail.isConnected) { off(); return; }
    const link = rail.querySelector('a[href="#/settings/plugins"]');
    if (!link) return;
    link.querySelectorAll(".bdg").forEach((b) => b.remove());
    const b = pluginBadge();
    if (b) link.append(b);
  });
  const col = withList ? h("section", { class: "col" }) : null;
  const main = h("section", { class: "main setmain" });
  const root = h("div", { class: "devpage" + (withList ? "" : " nocol") }, rail, col, main);
  el.append(root);
  return { root, col, main };
}

/** A card with the blue bar and a title; the rest is its body. */
export function panel(title, ...kids) {
  return h("section", { class: "panel", "aria-label": title },
    h("div", { class: "head" }, h("span", { class: "acc" }), h("h2", { class: "t h", style: "margin:0;font-weight:400" }, title)),
    h("div", { class: "pbody" }, kids));
}

/** Gives an element an id (the search jumps to it). */
export function withId(id, el) { el.id = id; return el; }

export const errText = (r) => t("ui_error", { err: (r && r.error) || "?" });

/** The head of a list column: a blue bar and the title. */
export function colHead(title) {
  return h("div", { class: "head" }, h("span", { class: "acc" }), h("h2", { class: "t h", style: "margin:0;font-weight:400" }, title));
}

export function iconBtn(name, label, fn, disabled) {
  return h("button", { class: "iconbtn", type: "button", title: label, "aria-label": label, disabled, onclick: fn }, icon(name));
}
