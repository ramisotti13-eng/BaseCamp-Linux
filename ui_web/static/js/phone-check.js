// The phone layout check: every screen once, at the width the window has, with what went wrong.
//
// Opened as index.html?mock&phone=menu&check=phone (or the remote demo's /app?check=phone) in a
// window of 390 x 844 or 844 x 390 (Chrome's device view, Playwright). Each path of PATHS is
// shown for a moment; errors (window errors, rejected promises, console.error) and elements that
// stick out of the screen sideways (not inside something that scrolls sideways) are written down.
// The result is window.__phoneCheck = {done, width, results: [{path, errors, overflow}]} and a
// short report in the page's title. tools/test_web_static.py checks that PATHS covers every route
// of app.js.
import { ROUTES } from "./app.js";
import { openSearch, closeSearch } from "./search.js";

/** One path per route of app.js. */
export const PATHS = [
  "home", "quick", "displaypad/profile", "displaypad/keys", "displaypad/settings", "displaypad/pads",
  "makalu/profile", "makalu/buttons", "makalu/lighting", "makalu/macro", "makalu/settings",
  "everest_max/rgb", "everest_max/profile", "everest_max/keys", "everest_max/macro", "everest_max/display",
  "everest_max/settings", "everest60/rgb", "everest60/settings", "macropad/keys", "macropad/rgb",
  "device/unknown", "settings", "settings/macros", "settings/obs", "settings/scenes", "settings/effects", "settings/notify-keys", "settings/companion", "settings/homeassistant", "settings/discord", "settings/downloads", "settings/plugins", "settings/remote", "settings/system",
  "settings/features",
];

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

function scrollsSideways(el) {
  for (let p = el.parentElement; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
    const o = getComputedStyle(p).overflowX;
    if (o === "auto" || o === "scroll" || o === "hidden") return true;
  }
  return false;
}

function describe(el) {
  return el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + (el.className && typeof el.className === "string"
    ? "." + el.className.trim().split(/\s+/).slice(0, 3).join(".") : "");
}

function overflowing() {
  const w = document.documentElement.clientWidth;
  const out = [];
  for (const el of document.querySelectorAll("#view *, .topbar *, .searchbox *")) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || r.right <= w + 1) continue;
    if (getComputedStyle(el).position === "fixed" || scrollsSideways(el)) continue;
    out.push(describe(el) + " " + Math.round(r.right) + "px");
    if (out.length >= 6) break;
  }
  return out;
}

export async function run(ms = 1500) {
  const errors = [];
  const origError = console.error;
  console.error = (...a) => { errors.push(a.map(String).join(" ").slice(0, 300)); origError.apply(console, a); };
  window.addEventListener("error", (e) => errors.push(String(e.message || e)));
  window.addEventListener("unhandledrejection", (e) => errors.push("rejected: " + String(e.reason && (e.reason.message || e.reason))));
  const results = [];
  window.__phoneCheck = { done: false, width: window.innerWidth, results };
  for (const path of PATHS) {
    errors.length = 0;
    location.hash = "#/" + path;
    await wait(ms);
    results.push({ path, errors: errors.slice(), overflow: overflowing() });
  }
  // The search box with a few results (js/search.js).
  errors.length = 0;
  location.hash = "#/home";
  await wait(300);
  openSearch();
  const box = document.getElementById("sb-input");
  if (box) { box.value = "e"; box.dispatchEvent(new Event("input")); }
  await wait(300);
  results.push({ path: "(search box)", errors: errors.slice(), overflow: overflowing() });
  closeSearch();
  console.error = origError;
  window.__phoneCheck.done = true;
  const bad = results.filter((r) => r.errors.length || r.overflow.length);
  document.title = "phone check: " + (bad.length ? bad.length + " screen(s) with findings" : "all clean");
  return window.__phoneCheck;
}

/** Every route has a path here (for the static test and a quick look in the console). */
export function covered() {
  return ROUTES.every((r) => PATHS.some((p) => r.re.test(p)));
}
