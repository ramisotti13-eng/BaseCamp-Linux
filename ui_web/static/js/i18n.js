// t(key, params): strings come from the core (i18n.strings); the English text
// bundled in strings.js is the fallback, so the page reads right without a core.
import bc from "./bridge.js";
import { STRINGS } from "./strings.js";

let dict = {};
let lang = "en";
// The product's name on this system (core/brand.py): the strings say "Alpenglow" (TEXT_NAME), the Windows
// name; Linux has its own (brand.LINUX_NAME). From the core (i18n.strings "app"), or, on a page that cannot ask it, from the page's
// <meta name="application-name">, which the server writes with this system's name (devserver.serve_static).
const TEXT_NAME = "Alpenglow";
let app = (() => {
  try { const m = document.querySelector('meta[name="application-name"]'); return (m && m.content) || TEXT_NAME; } catch (e) { return TEXT_NAME; }
})();

/** The product's name on this system. */
export function appName() { return app; }

/** `s` with this system's product name in place of the strings' "Alpenglow". */
export function named(s) { return app === TEXT_NAME || typeof s !== "string" ? s : s.split(TEXT_NAME).join(app); }

function retitle() {
  if (app !== TEXT_NAME && document.title.includes(TEXT_NAME)) document.title = named(document.title);
}

function fmt(s, params) {
  if (!params) return s;
  return s.replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m));
}

export function t(key, params) {
  let s = dict[key];
  if (typeof s !== "string") {
    const e = STRINGS[key];
    s = e ? named(e[0]) : key;
  }
  return fmt(s, params);
}

export function currentLang() { return lang; }

/** Load the current language's dictionary. Tolerant: {strings:{..}}, {lang, strings}, or the dict itself. */
export async function load() {
  const r = await bc.call("i18n.strings");
  if (r && r.ok) {
    const d = r.strings && typeof r.strings === "object" ? r.strings : r.result && typeof r.result === "object" ? r.result : r;
    const next = {};
    for (const [k, v] of Object.entries(d)) if (typeof v === "string" && k !== "ok") next[k] = v;
    dict = next;
    lang = r.lang || r.language || r.code || lang;
    if (typeof r.app === "string" && r.app) app = r.app;
  }
  document.documentElement.lang = lang;
  retitle();
}

/** The bundled strings (strings.js) in `code`: German for "de", else English. For a page that
 *  cannot ask the core (the phone page: i18n.strings is not on its allowlist). */
export function useBundled(code) {
  lang = code === "de" ? "de" : "en";
  const col = lang === "de" ? 1 : 0;
  const next = {};
  for (const [k, v] of Object.entries(STRINGS)) if (Array.isArray(v) && typeof v[col] === "string") next[k] = named(v[col]);
  dict = next;
  document.documentElement.lang = lang;
  retitle();
}

/** {code: name} and the current code, from i18n.languages (tolerant). */
export async function languages() {
  const r = await bc.call("i18n.languages");
  if (!r || !r.ok) return { list: {}, current: lang };
  let list = r.languages || r.result || {};
  if (Array.isArray(list)) {
    const o = {};
    for (const x of list) { if (typeof x === "string") o[x] = x; else if (x && x.code) o[x.code] = x.name || x.code; }
    list = o;
  }
  return { list, current: r.current || r.lang || r.language || lang };
}
