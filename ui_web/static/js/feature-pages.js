// The device pages of the optional features (light effects, session lighting, Companion): which page
// belongs to which feature and which devices, and who may open it. Pure and without imports, so a test can
// load it in node. The rail items that show them are in feature-rail.js.

/** In rail order. `need`: "menu" pages a phone with the menu right may open too, "pc" only the PC.
 *  `gear`: the page under Settings the same feature lives on (for the way back). */
export const FEATURE_PAGES = [
  { id: "effects", feature: "effects", icon: "wave", labelKey: "fx_rail",
    devices: ["everest_max", "everest60", "macropad", "displaypad"], need: "menu", gear: "#/settings/effects" },
  { id: "session", feature: "session_lighting", icon: "bulb-off", labelKey: "dfp_session_rail",
    devices: ["everest_max", "everest60", "makalu", "macropad", "displaypad"], need: "pc", gear: "#/settings" },
  { id: "companion", feature: "companion", icon: "monitor", labelKey: "comp_title",
    devices: ["displaypad"], need: "pc", gear: "#/settings/companion" },
];

/** The pages of `device` whose feature is on (`isOn(feature)`) and that `allowed(page)` lets through. */
export function pagesFor(device, isOn, allowed) {
  return FEATURE_PAGES.filter((p) => p.devices.includes(device) && isOn(p.feature) && allowed(p));
}

// The same rule as routeAllowed in app.js (a page there has need "pc" or "menu"); change both together.
/** The PC may open every page; a phone only the "menu" pages, and only with the menu right. */
export function pageAllowed(page, remote, rights) {
  return !remote || (page.need === "menu" && rights === "menu");
}

/** A copy of the notification rules with only `device` of rule `i` set to `value`; the input stays as it is. */
export function ruleDevicePatch(rules, i, device, value) {
  const out = JSON.parse(JSON.stringify(rules));
  out[i].devices = { ...(out[i].devices || {}), [device]: value };
  return out;
}
