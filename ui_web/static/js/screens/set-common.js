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
const TABS = [
  { id: "settings", href: "#/settings", icon: "gear", label: () => t("set_rail_general") },
  { id: "features", href: "#/settings/features", icon: "sliders", label: () => t("feat_rail"), pc: true },
  { id: "macros", href: "#/settings/macros", icon: "macro", label: () => t("macro_title") },
  { id: "obs", href: "#/settings/obs", icon: "obs", label: () => "OBS" },
  { id: "scenes", href: "#/settings/scenes", icon: "bulb", label: () => t("scn_rail"), feature: "scenes" },
  { id: "effects", href: "#/settings/effects", icon: "wave", label: () => t("fx_rail"), feature: "effects" },
  { id: "companion", href: "#/settings/companion", icon: "keys", label: () => "Companion", pc: true, feature: "companion" },
  { id: "homeassistant", href: "#/settings/homeassistant", icon: "house", label: () => "Home Assistant", pc: true, feature: "homeassistant" },
  { id: "plugins", href: "#/settings/plugins", icon: "plug", label: () => t("dp_plugins_group"), pc: true },
  { id: "remote", href: "#/settings/remote", icon: "globe", label: () => t("rset_rail"), pc: true },
  { id: "system", href: "#/settings/system", icon: "wrench", label: () => t("sys_rail"), pc: true },
];

/** Builds .devpage with the rail; returns {root, col, main}. `withList` adds the middle column. */
export function frame(el, active, withList) {
  clear(el);
  const rail = h("nav", { class: "rail", "aria-label": t("settings_title") },
    TABS.filter((tab) => !(tab.pc && bc.remote) && (!tab.feature || features.on(tab.feature) || tab.id === active)).map((tab) => h("a", { href: tab.href, class: tab.id === active ? "on" : "", "aria-current": tab.id === active ? "page" : null },
      icon(tab.icon), tab.label(),
      tab.id === "plugins" && shell.state.plugins ? h("span", { class: "bdg inline", title: t(shell.state.plugins === 1 ? "plugin_updates_one" : "plugin_updates_many", { n: shell.state.plugins }) }, String(shell.state.plugins)) : null)));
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
