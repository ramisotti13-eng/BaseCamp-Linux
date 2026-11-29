// The action part of a key inspector: the type menu, the value field (or picker), the target
// page, the double press, and the key's "also on press" chain kept as it is. Moved out of the
// DisplayPad key screen (dp-keys.js) so the virtual pads (vp-pads.js) edit keys the same way.
//
//   actionForm({types, value, onChange, pages, newPage, ids}) -> {el, value()}
//
// types: the parsed displaypad.action_types (parseTypes). value: the key's action dict
// {type, action, target?, double?, actions?}. onChange() runs on every edit. pages: [{id, name}]
// for a "page" action; newPage (default true) offers "+ New page" in that menu. ids: the
// element ids of the four fields (the DisplayPad's by default). onPicture(path): given by a key editor, so a
// Spotify key can offer the Base Camp pack's picture for its op in one click (it sets the key's picture).
// triggers (the DisplayPad's keys): also a hold action with its time, a release action and
// "repeat while held"; value() then carries hold {type, action, ms}, release {type, action} and
// repeat {every} (type "none" / every 0 clears them). They also offer "two states" (a toggle key): value() then
// carries toggle {type, action, image?} (false clears it; the image is the stored one, a key editor sets its own)
// and, while it is on, cleared double, hold, release and repeat. onToggle(on): told when that switch flips.
// value() -> {type, action, target?, double: {type, action, target?}, actions?}: what the
// DisplayPad's set_action takes; a page target is the page's id (or "new"), a double press's
// page target its name; `actions` (the chain) comes back unchanged.
//
// `el` holds the four cells (type, value, double type, double value) as `display: contents`,
// so they sit in the caller's two-column grid (.grid2) as its own cells.
//
// Under a type whose outside program is missing (xdotool for keypress and text, xdg-open for url
// and folder ...) a short line says so, with an install link (js/system-check.js). The type stays
// selectable.
//
// The types of a switched-off feature (Settings > Features, js/features.js) are not offered. A key that
// has one keeps it: the menu shows it as "<type> (ausgeschaltet)" and a line under it links to the page.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear } from "./ui.js";
import { statusLook } from "./status-look.js";
import { colorInput } from "./colorpicker.js";
import * as sys from "./system-check.js";
import * as features from "./features.js";

// Used when displaypad.action_types is not there (older core): the built-in types.
/** The ops of a "Media" key (core/media_keys.py OPS). */
export const MEDIA_OPS = ["play_pause", "next", "previous", "volume_up", "volume_down", "volume_mute"];

export const FALLBACK_TYPES = [
  { id: "none", kind: "none" }, { id: "shell" }, { id: "url" }, { id: "folder", kind: "folder" }, { id: "app", kind: "file" },
  { id: "page", kind: "page" }, { id: "macro" }, { id: "keypress", placeholder_key: "dp_keypress_hint_short" },
  { id: "text", placeholder_key: "action_type_text_hint" }, { id: "set_key" },
  { id: "http", kind: "http" }, { id: "mqtt", kind: "mqtt" }, { id: "profile", kind: "profile" },
  { id: "spotify", kind: "spotify" }, { id: "openrgb", kind: "openrgb" }, { id: "scene", kind: "scene" },
  { id: "audio_output", kind: "audio_output" },
  // The labels are looked up when the form is drawn (the strings are not loaded yet when this module is).
  { id: "media", kind: "select", get options() { return MEDIA_OPS.map((v) => ({ value: v, label: t("media_op_" + v) })); } },
  { id: "timer", kind: "timer" }, { id: "stopwatch", kind: "none" }, { id: "counter", kind: "counter" },
  { id: "status", kind: "status" },
  { id: "clock", kind: "clock" },
  { id: "pc_info", kind: "select", options: ["cpu", "ram", "disk", "net"].map((n) => ({ value: n, label: n.toUpperCase() })) },
];

/** The kinds of a status key (core/status_keys.py), with the short label drawn on the key. */
export const STATUS_KINDS = [["mic_mute", "MIC"], ["speaker_mute", "SPK"], ["caps_lock", "CAPS"],
  ["num_lock", "NUM"], ["obs_record", "REC"], ["obs_stream", "LIVE"]];

const DEFAULT_IDS = { type: "ins-type", value: "ins-val", dtype: "ins-dtype", dvalue: "ins-dval" };

/** Tolerant parse of displaypad.action_types: an array or {types|action_types|entries: [...]}. The types of a
 *  switched-off feature (`off`) come along marked off: a key that has one keeps its own value editor. */
export function parseTypes(r) {
  let list = r && r.ok ? (r.types || r.action_types || r.entries || r.result) : null;
  if (!Array.isArray(list) || !list.length) return FALLBACK_TYPES;
  const out = [];
  if (r && Array.isArray(r.off)) list = list.concat(r.off.filter((e) => e && e.id).map((e) => ({ ...e, off: true })));
  let plugin = false;
  for (const e of list) {
    if (Array.isArray(e)) { out.push({ id: e[0], label: e[1], plugin }); continue; }   // [id, label] pairs
    if (!e || typeof e !== "object") continue;
    if (e.id === "_separator" || e.separator) { plugin = true; continue; }
    out.push({ ...e, plugin: !e.off && (plugin || !!e.plugin) });
  }
  return out.length ? out : FALLBACK_TYPES;
}

export function typeLabel(types, id) {
  const e = types.find((x) => x.id === id);
  if (e && e.label) return e.label;
  const key = (e && (e.label_key || e.labelKey)) || "action_type_" + id;
  const s = t(key);
  return s === key ? (id === "obs" ? "OBS" : id) : s;
}

/** A clock key's options: face, 24h/12h, seconds. The value is "digital,24h" or e.g.
 *  "analog,12h,seconds" (core/devices/displaypad/live.py parse_clock). Returns {el, get()}. */
function clockEditor(value, onInput, labelId) {
  const toks = new Set(String(value || "").toLowerCase().split(/[,;\s]+/).filter(Boolean));
  const face = h("select", { class: "field", id: labelId, "aria-label": t("dp_clock_face") },
    h("option", { value: "digital" }, t("dp_clock_digital")), h("option", { value: "analog" }, t("dp_clock_analog")));
  const hours = h("select", { class: "field", "aria-label": t("dp_clock_hours") },
    h("option", { value: "24h" }, t("dp_clock_24h")), h("option", { value: "12h" }, t("dp_clock_12h")));
  const secs = h("input", { type: "checkbox" });
  face.value = toks.has("analog") ? "analog" : "digital";
  hours.value = toks.has("12h") || toks.has("12") ? "12h" : "24h";
  secs.checked = toks.has("seconds") || toks.has("sec");
  const sync = () => { hours.disabled = face.value === "analog"; };   // a face has no AM/PM
  for (const c of [face, hours, secs]) c.addEventListener("change", () => { sync(); onInput(); });
  sync();
  return {
    el: h("div", { class: "inline-row clockrow", style: "align-items:center;flex-wrap:wrap" }, face, hours,
      h("label", { class: "check", style: "margin:0" }, secs, h("span", null, t("dp_clock_seconds")))),
    get: () => ({ value: [face.value, hours.value].concat(secs.checked ? ["seconds"] : []).join(",") }),
  };
}

/** A timer key's length (hours, minutes, seconds; 1 s to 24 h) and its sound. The value is
 *  "<seconds>[,sound]" (core/timer_keys.py parse_timer). Returns {el, get()}. */
function timerEditor(value, onInput, labelId) {
  const toks = String(value || "").split(/[,;]/).map((x) => x.trim());
  let total = parseInt(toks[0], 10);
  if (!(total > 0)) total = 60;
  total = Math.min(total, 86400);
  const num = (val, max, label, id) => h("input", { class: "field", type: "number", min: 0, max, value: val, id,
    style: "max-width:5.5rem", "aria-label": label });
  const hh = num(Math.floor(total / 3600), 24, t("dp_timer_hours"), labelId);
  const mm = num(Math.floor(total / 60) % 60, 59, t("dp_timer_minutes"));
  const ss = num(total % 60, 59, t("dp_timer_seconds"));
  const snd = h("input", { type: "checkbox" });
  snd.checked = toks.slice(1).some((x) => x.toLowerCase() === "sound");
  const secs = () => {
    const n = (i) => Math.max(0, parseInt(i.value, 10) || 0);
    return Math.max(1, Math.min(86400, n(hh) * 3600 + n(mm) * 60 + n(ss)));
  };
  for (const c of [hh, mm, ss, snd]) c.addEventListener(c === snd ? "change" : "input", onInput);
  const unit = (key, ctl) => netLab(key, ctl);
  return {
    el: h("div", { class: "neted" },
      h("div", { class: "inline-row", style: "align-items:center;flex-wrap:wrap" }, unit("dp_timer_hours", hh), unit("dp_timer_minutes", mm), unit("dp_timer_seconds", ss)),
      h("label", { class: "check" }, snd, h("span", null, t("dp_timer_sound"))),
      h("p", { class: "nethelp" }, t("dp_timer_hint"))),
    get: () => ({ value: String(secs()) + (snd.checked ? ",sound" : "") }),
  };
}

/** A counter key's step and start value; the value is "<step>,<start>". */
function counterEditor(value, onInput, labelId) {
  const toks = String(value || "").split(/[,;]/).map((x) => x.trim());
  const int = (s, d) => { const n = parseInt(s, 10); return Number.isFinite(n) ? n : d; };
  const step = h("input", { class: "field", type: "number", value: int(toks[0], 1), id: labelId, style: "max-width:6rem", "aria-label": t("dp_counter_step") });
  const start = h("input", { class: "field", type: "number", value: int(toks[1], 0), style: "max-width:6rem", "aria-label": t("dp_counter_start") });
  for (const c of [step, start]) c.addEventListener("input", onInput);
  const unit = (key, ctl) => netLab(key, ctl);
  return {
    el: h("div", { class: "neted" },
      h("div", { class: "inline-row", style: "align-items:center;flex-wrap:wrap" }, unit("dp_counter_step", step), unit("dp_counter_start", start)),
      h("p", { class: "nethelp" }, t("dp_counter_hint"))),
    get: () => ({ value: int(step.value, 1) + "," + int(start.value, 0) }),
  };
}

/** A status key: what it shows (six kinds) and, optionally, the user's own pictures for on and off.
 *  The value is the kind, or {"kind", "on", "off"} JSON when a picture is set. Returns {el, get()}. */
function statusEditor(value, onInput, labelId) {
  let o = {};
  const txt = String(value || "").trim();
  if (txt.startsWith("{")) { try { o = JSON.parse(txt) || {}; } catch (_e) { o = {}; } } else o = { kind: txt };
  const pics = { on: typeof o.on === "string" ? o.on : "", off: typeof o.off === "string" ? o.off : "" };
  const kindName = { mic_mute: t("status_kind_mic_mute"), speaker_mute: t("status_kind_speaker_mute"),
    caps_lock: t("status_kind_caps_lock"), num_lock: t("status_kind_num_lock"),
    obs_record: t("status_kind_obs_record"), obs_stream: t("status_kind_obs_stream") };
  const sideName = { on: t("status_picture_on"), off: t("status_picture_off") };
  const sel = h("select", { class: "field", id: labelId, "aria-label": t("status_kind") },
    ...STATUS_KINDS.map(([k]) => h("option", { value: k }, kindName[k])));
  sel.value = STATUS_KINDS.some(([k]) => k === o.kind) ? o.kind : "mic_mute";
  const label = () => (STATUS_KINDS.find(([k]) => k === sel.value) || ["", ""])[1];
  const preview = h("span", { class: "statusprev", style: "position:relative;display:block;width:64px;height:64px;border-radius:8px;overflow:hidden;flex:none" });
  const rows = h("div", { class: "statuspics" });
  const name = (p) => (p ? String(p).split(/[\\/]/).pop() : t("status_picture_default"));
  function draw() {
    clear(preview);
    preview.append(statusLook(sel.value, "on", label()));
    clear(rows);
    for (const side of ["on", "off"]) {
      const file = name(pics[side]);
      const lab = h("span", { class: "spl" }, h("span", { class: "sps" }, sideName[side]), h("span", { class: "spf", title: file }, file));
      const pick = h("button", { class: "btn", type: "button", onclick: async () => {
        const p = await bc.pickFile({ title: t("dp_insp_pick_image"), kind: "image" });
        if (p) { pics[side] = p; draw(); onInput(); }
      } }, t("dp_insp_pick_image"));
      const parts = [lab, pick];
      if (pics[side]) parts.push(h("button", { class: "btn", type: "button", onclick: () => { pics[side] = ""; draw(); onInput(); } }, t("dp_insp_clear")));
      rows.append(h("div", { class: "statuspic" }, ...parts));
    }
  }
  sel.addEventListener("change", () => { draw(); onInput(); });
  draw();
  return {
    el: h("div", { class: "neted" },
      h("div", { class: "inline-row", style: "align-items:center" }, preview, sel), rows,
      h("p", { class: "nethelp" }, t("status_hint"))),
    get: () => ({ value: pics.on || pics.off ? JSON.stringify({ kind: sel.value, on: pics.on, off: pics.off }) : sel.value }),
  };
}

/** Parse an action value that is a JSON object ("" or anything else gives {}). */
function parseObj(value) {
  try { const o = JSON.parse(value || "{}"); return o && typeof o === "object" && !Array.isArray(o) ? o : {}; } catch (_e) { return {}; }
}

const netLab = (key, ctl) => h("div", { class: "netfield" }, h("span", { class: "lab" }, t(key)), ctl);

/** An HTTP request key's fields (core/net_actions.py): method, address, body, headers. The value is
 *  the JSON the core stores. A phone's "<hidden>" headers are kept as they are and sent back. */
export function httpEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  const METHODS = ["GET", "POST", "PUT", "DELETE"];
  const method = h("select", { class: "field", id: labelId, style: "max-width:7rem", "aria-label": t("net_method") },
    METHODS.map((m) => h("option", { value: m }, m)));
  method.value = METHODS.includes(String(v.method || "").toUpperCase()) ? String(v.method).toUpperCase() : "GET";
  const url = h("input", { class: "field", type: "text", value: v.url || "", placeholder: "https://", autocomplete: "off", spellcheck: "false", "aria-label": t("net_url") });
  const body = h("textarea", { class: "field netarea", rows: 3, spellcheck: "false", "aria-label": t("net_body") });
  body.value = v.body || "";
  const headers = h("textarea", { class: "field netarea", rows: 3, spellcheck: "false", autocomplete: "off", placeholder: t("net_headers_ph"), "aria-label": t("net_headers") });
  headers.value = v.headers || "";
  for (const c of [method, url, body, headers]) c.addEventListener(c === method ? "change" : "input", onInput);
  return {
    el: h("div", { class: "neted" },
      netLab("net_url", h("div", { class: "inline-row" }, method, url)),
      netLab("net_body", body), netLab("net_headers", headers), ...(opts.help === false ? [] : [h("p", { class: "nethelp" }, t("net_http_help"))])),
    get: () => ({ value: JSON.stringify({ method: method.value, url: url.value.trim(), body: body.value, headers: headers.value }) }),
  };
}

/** An MQTT publish key's fields: broker, port, optional login, topic, message, retain. */
export function mqttEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  const text = (val, extra) => h("input", { class: "field", type: "text", value: val || "", autocomplete: "off", spellcheck: "false", ...extra });
  const host = text(v.host, { id: labelId, placeholder: "broker.local", "aria-label": t("net_host") });
  const port = h("input", { class: "field", type: "number", min: 1, max: 65535, value: v.port || 1883, style: "max-width:6.5rem", "aria-label": t("net_port") });
  const user = text(v.user, { "aria-label": t("net_user") });
  const pass = h("input", { class: "field", type: "password", value: v.password || "", autocomplete: "new-password", "aria-label": t("net_password") });
  const topic = text(v.topic, { placeholder: "home/light/set", "aria-label": t("net_topic") });
  const payload = text(v.payload, { "aria-label": t("net_payload") });
  const retain = h("input", { type: "checkbox" });
  retain.checked = !!v.retain;
  for (const c of [host, port, user, pass, topic, payload, retain]) c.addEventListener(c === retain ? "change" : "input", onInput);
  return {
    el: h("div", { class: "neted" },
      netLab("net_host", h("div", { class: "inline-row" }, host, port)),
      netLab("net_user", user), netLab("net_password", pass), netLab("net_topic", topic), netLab("net_payload", payload),
      h("label", { class: "check" }, retain, h("span", null, t("net_retain"))),
      ...(opts.help === false ? [] : [h("p", { class: "nethelp" }, t("net_mqtt_help"))])),
    get: () => ({ value: JSON.stringify({ host: host.value.trim(), port: parseInt(port.value, 10) || 1883, user: user.value,
      password: pass.value, topic: topic.value, payload: payload.value, retain: retain.checked }) }),
  };
}

/** The devices that have profiles (core/profiles.py DEVICES) and their names. */
export const PROFILE_DEVICES = [["displaypad", "DisplayPad"], ["everest_max", "Everest Max"], ["makalu", "Makalu"]];

/** A "Switch profile" key's fields (core/profile_keys.py): a device and one of its profiles, or its next or
 *  previous one. The value is the JSON the core stores. The profiles come from profiles.names (ids and names
 *  only, so a phone with pad rights may ask too); one that no longer exists stays in the menu, marked, so
 *  the key can be seen and changed. If the names cannot be had, next, previous and the stored profile
 *  are offered. */
export function profileEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  const dev = h("select", { class: "field", id: labelId, "aria-label": t("profile_key_device") },
    PROFILE_DEVICES.map(([id, name]) => h("option", { value: id }, name)));
  dev.value = PROFILE_DEVICES.some(([id]) => id === v.device) ? v.device : PROFILE_DEVICES[0][0];
  const prof = h("select", { class: "field", "aria-label": t("profile_key_profile") });
  let want = typeof v.profile === "string" ? v.profile : "";
  let seq = 0;
  async function fill() {
    const mine = ++seq;
    const r = await bc.call("profiles.names", { device: dev.value }).catch(() => null);
    if (mine !== seq) return;                                   // the device was changed meanwhile
    const rows = r && r.ok && Array.isArray(r.profiles) ? r.profiles : null;
    const list = [];
    if (!want) list.push(h("option", { value: "", disabled: true }, "–"));
    list.push(h("option", { value: "@next" }, t("profile_key_next")), h("option", { value: "@previous" }, t("profile_key_previous")));
    for (const p of rows || []) list.push(h("option", { value: p.id }, p.name));
    const known = want === "@next" || want === "@previous" || (rows || []).some((p) => p.id === want);
    if (want && !known) list.push(h("option", { value: want }, rows ? t("profile_key_missing", { name: want }) : want));
    clear(prof);
    prof.append(...list);
    prof.value = want || "";
  }
  dev.addEventListener("change", () => { want = ""; fill(); onInput(); });
  prof.addEventListener("change", () => { want = prof.value; onInput(); });
  fill();
  return {
    el: h("div", { class: "neted" },
      netLab("profile_key_device", dev), netLab("profile_key_profile", prof),
      ...(opts.help === false ? [] : [h("p", { class: "nethelp" }, t("profile_key_help"))])),
    get: () => ({ value: JSON.stringify({ device: dev.value, profile: want }) }),
  };
}

/** A "Scene" key's field (core/scene_keys.py): one of the scenes, by id (so a rename keeps the key). The names
 *  come from scenes.names (ids and names only, so a phone with pad rights may ask too). A scene that no longer
 *  exists stays in the menu, marked, so the key can be seen and changed. */
export function sceneEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  const sel = h("select", { class: "field", id: labelId, "aria-label": t("scene_key_scene") });
  let want = typeof v.scene === "string" ? v.scene : "";
  async function fill() {
    const r = await bc.call("scenes.names").catch(() => null);
    const rows = r && r.ok && Array.isArray(r.scenes) ? r.scenes : null;
    const list = [];
    if (!want) list.push(h("option", { value: "", disabled: true }, "–"));
    for (const s of rows || []) list.push(h("option", { value: s.id }, s.name));
    if (want && !(rows || []).some((s) => s.id === want)) list.push(h("option", { value: want }, rows ? t("scene_key_missing", { name: want }) : want));
    clear(sel);
    sel.append(...list);
    sel.value = want || "";
    help.hidden = !!(rows && rows.length);
  }
  const help = h("p", { class: "nethelp" }, t("scene_key_none"));
  sel.addEventListener("change", () => { want = sel.value; onInput(); });
  fill();
  return {
    el: h("div", { class: "neted" }, netLab("scene_key_scene", sel), help,
      ...(opts.help === false ? [] : [h("p", { class: "nethelp" }, t("scene_key_help"))])),
    get: () => ({ value: JSON.stringify({ scene: want }) }),
  };
}

/** A "Sound output" key's fields (core/audio_keys.py): switch to one output, or go to the next of several (none
 *  ticked: all). The outputs come from audiokeys.outputs (names only, so a phone with pad rights may ask too). An
 *  output that is not plugged in stays in the list, marked, so the key can be seen and changed. */
export function audioOutputEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  let mode = v.mode === "cycle" ? "cycle" : "set";
  let one = typeof v.output === "string" ? v.output : "";
  let oneLabel = typeof v.label === "string" ? v.label : "";
  let many = Array.isArray(v.outputs) ? v.outputs.filter((o) => typeof o === "string") : [];
  let rows = [];
  const modeSel = h("select", { class: "field", id: labelId, "aria-label": t("audio_key_mode") },
    h("option", { value: "set" }, t("audio_key_mode_set")), h("option", { value: "cycle" }, t("audio_key_mode_cycle")));
  modeSel.value = mode;
  const outSel = h("select", { class: "field", "aria-label": t("audio_key_output") });
  const checks = h("div", { class: "checks" });
  const oneBox = netLab("audio_key_output", outSel);
  const manyBox = h("div", { class: "netfield" }, h("span", { class: "lab" }, t("audio_key_outputs")), checks);
  const note = h("p", { class: "nethelp" });
  function show() {
    oneBox.hidden = mode !== "set";
    manyBox.hidden = mode !== "cycle";
  }
  function draw() {
    const list = [];
    if (!one) list.push(h("option", { value: "", disabled: true }, "–"));
    for (const o of rows) list.push(h("option", { value: o.id }, o.label));
    if (one && !rows.some((o) => o.id === one)) list.push(h("option", { value: one }, t("audio_key_missing", { name: oneLabel || one })));
    clear(outSel);
    outSel.append(...list);
    outSel.value = one || "";
    clear(checks);
    const ids = rows.map((o) => o.id).concat(many.filter((m) => !rows.some((o) => o.id === m)));
    for (const id of ids) {
      const o = rows.find((r) => r.id === id);
      const box = h("input", { type: "checkbox" });
      box.checked = many.includes(id);
      box.addEventListener("change", () => {
        many = box.checked ? many.concat([id]) : many.filter((m) => m !== id);
        onInput();
      });
      checks.append(h("label", { class: "check" }, box, h("span", null, o ? o.label : t("audio_key_missing", { name: id }))));
    }
  }
  async function fill() {
    const r = await bc.call("audiokeys.outputs").catch(() => null);
    rows = r && r.ok && Array.isArray(r.outputs) ? r.outputs : [];
    note.textContent = r && r.ok && r.available === false ? t("audio_key_windows") : rows.length ? "" : t("audio_key_none");
    note.hidden = !note.textContent;
    draw();
  }
  modeSel.addEventListener("change", () => { mode = modeSel.value; show(); onInput(); });
  outSel.addEventListener("change", () => {
    one = outSel.value;
    const o = rows.find((r) => r.id === one);
    oneLabel = o ? o.label : oneLabel;
    onInput();
  });
  show();
  fill();
  return {
    el: h("div", { class: "neted" }, netLab("audio_key_mode", modeSel), oneBox, manyBox, note,
      ...(opts.help === false ? [] : [h("p", { class: "nethelp" }, t("audio_key_help"))])),
    get: () => ({ value: JSON.stringify(mode === "cycle" ? { mode, outputs: many } : { mode, output: one, label: oneLabel }) }),
  };
}

/** The ops of a Spotify key (core/spotify_keys.py). */
export const SPOTIFY_OPS = ["play_pause", "previous", "next", "play_uri", "song_info", "volume_up", "volume_down", "volume_mute", "volume_set"];

/** The pictures of Mountain's Base Camp category "Spotify", by op: [number, name] pairs of the file names
 *  (01_PlayPause.png, 06_play_uri.png, ...). They are the user's own, installed through the icon packs
 *  (core/basecamp_icons.py, pack "Spotify"); nothing of them is shipped here. */
export const SPOTIFY_PACK = "Spotify";
export const SPOTIFY_PACK_FILES = {
  play_pause: [["01", "playpause"]], previous: [["02", "previous"]], next: [["03", "next"]],
  play_uri: [["06", "play_uri"], ["07", "playlist_start"]], song_info: [["12", "song_info"]],
  volume_up: [["13", "volume_plus"]], volume_down: [["14", "volume_down"]],
  volume_mute: [["15", "volum_mute"], ["15", "volume_mute"]], volume_set: [["16", "volume_set"]],
};

/** The installed pack pictures that fit `op`, from displaypad.library's entries: [{path, name}]. */
export function spotifyPackPictures(entries, op) {
  const want = SPOTIFY_PACK_FILES[op] || [];
  const out = [];
  for (const [num, stem] of want) {
    for (const e of Array.isArray(entries) ? entries : []) {
      if (!e || e.pack !== SPOTIFY_PACK || typeof e.path !== "string" || out.some((o) => o.path === e.path)) continue;
      const n = String(e.name || "").toLowerCase();
      if (n === num + "_" + stem || n === stem) out.push({ path: e.path, name: e.name });
    }
  }
  return out;
}

/** A Spotify key's fields (core/spotify_keys.py): the op, and its address, step or level. The value is the
 *  JSON the core stores. `opts.onPicture(path)`, when given (a key editor, not a macro step), is called by
 *  the one-click buttons that offer the Base Camp pack's picture for the op, when that pack is installed. */
export function spotifyEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  const op = h("select", { class: "field", id: labelId, "aria-label": t("spotify_op") },
    SPOTIFY_OPS.map((o) => h("option", { value: o }, t("spotify_op_" + o))));
  op.value = SPOTIFY_OPS.includes(v.op) ? v.op : "play_pause";
  const uri = h("input", { class: "field", type: "text", value: typeof v.uri === "string" ? v.uri : "", placeholder: t("spotify_uri_ph"),
    autocomplete: "off", spellcheck: "false", "aria-label": t("spotify_uri") });
  const num = (val, def, lo, hi, key) => h("input", { class: "field", type: "number", min: lo, max: hi, step: 1,
    value: val !== undefined && val !== "" && Number.isFinite(Number(val)) ? String(val) : String(def), "aria-label": t(key), style: "max-width:7rem" });
  const step = num(v.step, 5, 1, 100, "spotify_step");
  const level = num(v.level, 50, 0, 100, "spotify_level");
  const rowUri = netLab("spotify_uri", uri), rowStep = netLab("spotify_step", step), rowLevel = netLab("spotify_level", level);
  const pics = h("div", { class: "inline-row spotifypics", hidden: true });
  let entries = null, seq = 0;
  async function drawPics() {
    const mine = ++seq;
    pics.replaceChildren();
    pics.hidden = true;
    if (typeof opts.onPicture !== "function") return;
    if (entries === null) {
      const r = await bc.call("displaypad.library").catch(() => null);
      entries = r && r.ok && Array.isArray(r.entries) ? r.entries : [];
    }
    if (mine !== seq) return;
    const found = spotifyPackPictures(entries, op.value);
    for (const p of found) {
      pics.append(h("button", { class: "btn", type: "button", title: p.name, onclick: () => opts.onPicture(p.path) },
        found.length > 1 ? t("spotify_pack_picture_named", { name: p.name }) : t("spotify_pack_picture")));
    }
    pics.hidden = !found.length;
  }
  function show() {
    rowUri.hidden = op.value !== "play_uri";
    rowStep.hidden = op.value !== "volume_up" && op.value !== "volume_down";
    rowLevel.hidden = op.value !== "volume_set";
  }
  op.addEventListener("change", () => { show(); drawPics(); onInput(); });
  for (const c of [uri, step, level]) c.addEventListener("input", onInput);
  show();
  drawPics();
  return {
    el: h("div", { class: "neted" }, netLab("spotify_op", op), rowUri, rowStep, rowLevel, pics,
      ...(opts.help === false ? [] : [h("p", { class: "nethelp" }, t("spotify_help"))])),
    get: () => {
      const o = { op: op.value };
      if (op.value === "play_uri") o.uri = uri.value.trim();
      if (op.value === "volume_up" || op.value === "volume_down") o.step = Math.max(1, Math.min(100, parseInt(step.value, 10) || 5));
      if (op.value === "volume_set") { const n = parseInt(level.value, 10); o.level = Math.max(0, Math.min(100, Number.isNaN(n) ? 50 : n)); }
      return { value: JSON.stringify(o) };
    },
  };
}

/** The ops of an OpenRGB key (core/openrgb/keys.py). */
export const OPENRGB_OPS = ["load_profile", "cycle_profiles", "set_color", "set_mode", "off", "on"];

const hexOf = (v) => (typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v) ? v.toLowerCase() : "#ff0000");

/** An OpenRGB key's fields (core/openrgb/keys.py): the op and what it needs. The value is the JSON the
 *  core stores. "Load from OpenRGB" asks the core for the server's profiles, devices, zones and modes
 *  (openrgb.inventory, read only) and fills the lists; until then, and when OpenRGB cannot be reached,
 *  every list holds the stored value, which stays. */
export function openrgbEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  const tg = v.target && typeof v.target === "object" ? v.target : {};
  const st = {
    profile: typeof v.profile === "string" ? v.profile : "",
    profiles: Array.isArray(v.profiles) ? v.profiles.filter((x) => typeof x === "string") : [],
    targetDevice: v.target === "all" || v.target === undefined ? "" : (typeof tg.device === "string" ? tg.device : ""),
    targetIndex: Number.isInteger(tg.index) ? tg.index : null,
    zone: typeof tg.zone === "string" ? tg.zone : "",
    device: typeof v.device === "string" ? v.device : "",
    index: Number.isInteger(v.index) ? v.index : null,
    mode: typeof v.mode === "string" ? v.mode : "",
    color: hexOf(v.color),
    useColor: typeof v.color === "string" && v.op === "set_mode",
  };
  let inv = null;                                              // the last inventory, or null
  const sel = (aria, id) => h("select", { class: "field", "aria-label": t(aria), ...(id ? { id } : {}) });
  const op = sel("orgb_op", labelId);
  op.append(...OPENRGB_OPS.map((o) => h("option", { value: o }, t("orgb_op_" + o))));
  op.value = OPENRGB_OPS.includes(v.op) ? v.op : "load_profile";
  const profile = sel("orgb_profile");
  const profiles = h("textarea", { class: "field", rows: 3, "aria-label": t("orgb_profiles"), spellcheck: "false" });
  profiles.value = st.profiles.join("\n");
  const addProfile = sel("orgb_add_profile");
  const target = sel("orgb_target");
  const zone = sel("orgb_zone");
  const device = sel("orgb_device");
  const mode = sel("orgb_mode");
  const color = colorInput({ class: "colorin", value: st.color, "aria-label": t("orgb_color") });
  const useColor = h("input", { type: "checkbox", "aria-label": t("orgb_use_color") });
  useColor.checked = st.useColor;
  const color2 = colorInput({ class: "colorin", value: st.color, "aria-label": t("orgb_color") });
  const status = h("div", { class: "help", role: "status", hidden: true });
  const loadBtn = h("button", { class: "btn", type: "button" }, t("orgb_load"));

  /** Fills a select: `items` [{value, label}], the stored `want` kept (marked) when it is not among them. */
  function fill(el, items, want, lead) {
    el.replaceChildren();
    if (lead) el.append(h("option", { value: "" }, lead));
    for (const it of items) el.append(h("option", { value: it.value }, it.label));
    if (want && !items.some((it) => it.value === want)) el.append(h("option", { value: want }, inv ? t("orgb_saved", { name: want }) : want));
    el.value = want || (lead ? "" : (items[0] ? items[0].value : ""));
  }
  const devItems = () => (inv ? inv.devices : []).map((d) => ({ value: d.name, label: d.name }));
  const devOf = (name) => (inv ? inv.devices.find((d) => d.name === name) : null);
  const names = (list) => (list || []).map((x) => ({ value: x, label: x }));

  function drawTarget() {
    fill(target, devItems(), st.targetDevice, t("orgb_target_all"));
    const d = devOf(target.value);
    fill(zone, d ? d.zones.map((z) => ({ value: z.name, label: z.name })) : [], target.value ? st.zone : "", t("orgb_zone_all"));
    zone.hidden = !target.value;
  }
  function drawDevice() {
    fill(device, devItems(), st.device);
    const d = devOf(device.value);
    fill(mode, names(d ? d.modes : []), st.mode);
  }
  function drawLists() {
    fill(profile, names(inv ? inv.profiles : []), st.profile);
    fill(addProfile, names(inv ? inv.profiles : []), "", t("orgb_add_profile"));
    drawTarget();
    drawDevice();
  }
  function rows() {
    const o = op.value;
    const show = (el, on) => { el.hidden = !on; };
    show(rProfile, o === "load_profile");
    show(rProfiles, o === "cycle_profiles");
    show(rColor, o === "set_color");
    show(rTarget, o === "set_color" || o === "off" || o === "on");
    show(rDevice, o === "set_mode");
    show(rMode, o === "set_mode");
    show(rModeColor, o === "set_mode");
    color2.hidden = !useColor.checked;
  }

  const rProfile = netLab("orgb_profile", profile);
  const rProfiles = netLab("orgb_profiles", h("div", { class: "stack-s" }, profiles, addProfile));
  const rColor = netLab("orgb_color", color);
  const rTarget = h("div", { class: "netfield" }, h("span", { class: "lab" }, t("orgb_target")), target, zone);
  const rDevice = netLab("orgb_device", device);
  const rMode = netLab("orgb_mode", mode);
  const rModeColor = h("div", { class: "netfield inline-row" }, h("label", { class: "chk" }, useColor, h("span", null, t("orgb_use_color"))), color2);

  async function load() {
    loadBtn.disabled = true;
    status.hidden = false;
    status.classList.remove("warn");
    status.textContent = t("orgb_loading");
    const r = await bc.call("openrgb.inventory").catch(() => null);
    loadBtn.disabled = false;
    if (!r || !r.ok) {
      status.classList.add("warn");
      status.textContent = t("orgb_failed", { err: (r && r.error) || "?" });
      return;
    }
    inv = { profiles: Array.isArray(r.profiles) ? r.profiles : [], devices: Array.isArray(r.devices) ? r.devices : [] };
    drawLists();
    status.textContent = t("orgb_loaded", { devices: inv.devices.length, profiles: inv.profiles.length })
      + (r.profiles_supported === false ? " " + t("orgb_no_profiles") : "");
  }

  loadBtn.addEventListener("click", load);
  op.addEventListener("change", () => { rows(); onInput(); });
  profile.addEventListener("change", () => { st.profile = profile.value; onInput(); });
  profiles.addEventListener("input", () => { st.profiles = profiles.value.split("\n").map((x) => x.trim()).filter(Boolean); onInput(); });
  addProfile.addEventListener("change", () => {
    if (!addProfile.value) return;
    profiles.value = (profiles.value.trim() ? profiles.value.replace(/\s+$/, "") + "\n" : "") + addProfile.value;
    addProfile.value = "";
    profiles.dispatchEvent(new Event("input"));
  });
  target.addEventListener("change", () => {
    st.targetDevice = target.value;
    st.zone = "";
    const d = devOf(target.value);
    st.targetIndex = d ? d.index : null;
    drawTarget();
    onInput();
  });
  zone.addEventListener("change", () => { st.zone = zone.value; onInput(); });
  device.addEventListener("change", () => {
    st.device = device.value;
    st.mode = "";
    const d = devOf(device.value);
    st.index = d ? d.index : null;
    drawDevice();
    st.mode = mode.value;
    onInput();
  });
  mode.addEventListener("change", () => { st.mode = mode.value; onInput(); });
  color.addEventListener("input", () => { st.color = color.value; onInput(); });
  color2.addEventListener("input", () => { st.color = color2.value; onInput(); });
  useColor.addEventListener("change", () => { color2.hidden = !useColor.checked; onInput(); });
  drawLists();
  rows();
  return {
    el: h("div", { class: "neted" }, netLab("orgb_op", op), rProfile, rProfiles, rColor, rTarget, rDevice, rMode, rModeColor,
      h("div", { class: "inline-row" }, loadBtn), status,
      ...(opts.help === false ? [] : [h("p", { class: "nethelp" }, t("orgb_help"))])),
    get: () => {
      const o = { op: op.value };
      const tgt = () => {
        if (!target.value) return "all";
        const x = { device: target.value };
        if (st.targetIndex !== null) x.index = st.targetIndex;
        if (zone.value) x.zone = zone.value;
        return x;
      };
      if (o.op === "load_profile") o.profile = profile.value;
      else if (o.op === "cycle_profiles") o.profiles = st.profiles;
      else if (o.op === "set_color") { o.color = color.value; o.target = tgt(); }
      else if (o.op === "set_mode") {
        o.device = device.value;
        if (st.index !== null) o.index = st.index;
        o.mode = mode.value;
        if (useColor.checked) o.color = color2.value;
      } else o.target = tgt();
      return { value: JSON.stringify(o) };
    },
  };
}

function optionList(e) {
  return (e.options || []).map((o) => (typeof o === "object" ? { value: String(o.value ?? o.id), label: String(o.label ?? o.value ?? o.id) } : { value: String(o), label: String(o) }));
}

export function actionForm({ types, value, onChange, pages = [], newPage = true, ids = {}, onPicture = null, triggers = false, onToggle = null }) {
  types = Array.isArray(types) && types.length ? types : FALLBACK_TYPES;
  const id = { ...DEFAULT_IDS, ...ids };
  const a = value && typeof value === "object" ? value : {};
  const d0 = a.double && typeof a.double === "object" ? a.double : {};
  const chain = Array.isArray(a.actions) && a.actions.length ? a.actions.map((x) => ({ ...x })) : null;
  const hintHost = h("div", { class: "syshints" }), dhintHost = h("div", { class: "syshints" });
  // An empty value counts as set while editing: the hint shows as soon as the type is picked.
  const hintFor = (type, value) => features.offNote(type) || sys.hint(type, value || (type === "status" ? "mic_mute" : "x"));
  function drawHints() {
    clear(hintHost); clear(dhintHost);
    const a = hintFor(st.type, st.value), b = hintFor(st.dtype, st.dvalue);
    if (a) hintHost.append(a);
    if (b) dhintHost.append(b);
  }
  const touch = () => { drawHints(); if (onChange) onChange(); };
  // A page by its name, or by its id (what the menu hands back before the key is saved).
  const pageByName = (n) => pages.find((p) => p.name === n);
  const pageByRef = (r) => pages.find((p) => p.name === r || p.id === r);

  /** The value input for one action type. Returns {el, get()} where get() -> {value, target?}. */
  function valueEditor(typeId, val, target, onInput, labelId, dbl = false) {
    const e = types.find((x) => x.id === typeId) || { id: typeId };
    let kind = e.kind || e.value_kind || "text";
    if (typeId === "none" || kind === "none") {
      const i = h("input", { class: "field plain", id: labelId, disabled: true, placeholder: "–", "aria-label": t("dp_insp_value") });
      return { el: i, get: () => ({ value: "" }) };
    }
    if (kind === "page") {
      const sel = h("select", { class: "field", id: labelId });
      for (const p of pages) sel.append(h("option", { value: String(p.id) }, p.name));
      if (newPage) sel.append(h("option", { value: "new" }, t("dp_new_page")));
      // A stored target first (an id on a virtual pad, page 0 included; a name on the DisplayPad), else the value.
      const known = (r) => r !== undefined && r !== null && r !== "" && r !== "new";
      const cur = (known(target) && pageByRef(target)) || pageByRef(val);
      sel.value = cur ? String(cur.id) : newPage ? "new" : String((pages[0] || {}).id ?? "");
      sel.addEventListener("change", onInput);
      return {
        el: sel,
        get: () => {
          if (sel.value === "new") return { value: t("dp_page_name_title"), target: "new" };
          const p = pages.find((x) => String(x.id) === sel.value);
          return { value: p ? p.name : "", target: p ? p.id : "new" };
        },
      };
    }
    if (kind === "clock") return clockEditor(val, onInput, labelId);
    if (kind === "timer") return timerEditor(val, onInput, labelId);
    if (kind === "counter") return counterEditor(val, onInput, labelId);
    if (kind === "status") return statusEditor(val, onInput, labelId);
    if (kind === "http") return httpEditor(val, onInput, labelId);
    if (kind === "mqtt") return mqttEditor(val, onInput, labelId);
    if (kind === "profile") return profileEditor(val, onInput, labelId);
    if (kind === "openrgb") return openrgbEditor(val, onInput, labelId);
    if (kind === "scene") return sceneEditor(val, onInput, labelId);
    if (kind === "audio_output") return audioOutputEditor(val, onInput, labelId);
    if (kind === "spotify") return spotifyEditor(val, onInput, labelId, { onPicture: dbl ? null : onPicture });
    if (kind === "select" || (e.options && e.options.length)) {
      const opts = optionList(e);
      const sel = h("select", { class: "field", id: labelId }, opts.map((o) => h("option", { value: o.value }, o.label)));
      if (val && !opts.some((o) => o.value === val)) sel.prepend(h("option", { value: val }, val));
      sel.value = val || (opts[0] ? opts[0].value : "");
      sel.addEventListener("change", onInput);
      return { el: sel, get: () => ({ value: sel.value }) };
    }
    const ph = e.placeholder || (e.placeholder_key ? t(e.placeholder_key) : "");
    const inp = h("input", { class: "field", id: labelId, type: "text", value: val || "", placeholder: ph, autocomplete: "off", spellcheck: "false" });
    inp.addEventListener("input", onInput);
    // A phone cannot browse the PC's files: the path is typed there.
    if (["file", "folder", "path"].includes(kind) && !bc.remote) {
      const b = h("button", { class: "btn", type: "button", onclick: async () => {
        const p = await bc.pickFile({ title: t("dp_insp_browse"), kind: "any" });
        if (p) { inp.value = p; onInput(); }
      } }, t("dp_insp_browse"));
      return { el: h("div", { class: "inline-row" }, inp, b), get: () => ({ value: inp.value }) };
    }
    return { el: inp, get: () => ({ value: inp.value }) };
  }

  function typeSelect(elId, current, onInput, labelText) {
    const sel = h("select", { class: "field", id: elId });
    // A phone without the shell box cannot set a command (core/remote/policy.py): shell, app and
    // the plugins' types are left out of the menu (a key that has one keeps showing it).
    let offered = bc.remote && !bc.allowShell
      ? types.filter((x) => !x.plugin && x.id !== "shell" && x.id !== "app") : types;
    // A switched-off feature's types are left out (the key's own type stays, marked).
    offered = offered.filter((x) => x.plugin || x.id === current || (!x.off && features.typeOn(x.id)));
    const base = offered.filter((x) => !x.plugin), plug = offered.filter((x) => x.plugin);
    const opt = (x) => h("option", { value: x.id }, features.markOff(x.id, typeLabel(types, x.id)));
    base.forEach((x) => sel.append(opt(x)));
    if (plug.length) sel.append(h("optgroup", { label: t("dp_plugins_group") }, plug.map(opt)));
    if (!types.some((x) => x.id === current)) sel.append(h("option", { value: current }, features.markOff(current, typeLabel(types, current))));
    sel.value = current;
    sel.addEventListener("change", onInput);
    sel.setAttribute("aria-label", labelText);
    return sel;
  }

  const st = { type: a.type || "none", value: a.action || "", target: a.target,
    dtype: d0.type || "none", dvalue: d0.action || "", dtarget: d0.target };
  let valEd, dblEd;
  const valHost = h("div"), dblHost = h("div");
  const typeSel = typeSelect(id.type, st.type, () => { st.type = typeSel.value; st.value = ""; st.target = undefined; buildVal(); touch(); }, t("dp_insp_action"));
  const dtypeSel = typeSelect(id.dtype, st.dtype, () => { st.dtype = dtypeSel.value; st.dvalue = ""; st.dtarget = undefined; buildDbl(); touch(); }, t("dp_on_double_click"));
  function buildVal() {
    clear(valHost);
    valEd = valueEditor(st.type, st.value, st.target, () => { const g = valEd.get(); st.value = g.value; st.target = g.target; touch(); }, id.value);
    valHost.append(valEd.el);
  }
  function buildDbl() {
    clear(dblHost);
    // The double press's page: its stored target (an id survives a rename), else its value.
    dblEd = valueEditor(st.dtype, st.dvalue, st.dtarget ?? st.dvalue, () => { const g = dblEd.get(); st.dvalue = g.value; st.dtarget = g.target; touch(); }, id.dvalue, true);
    dblHost.append(dblEd.el);
  }
  buildVal(); buildDbl();

  // Hold, release, repeat (the DisplayPad's keys): a type and value each, the hold's time, the repeat's pace.
  const trig = triggers ? triggerRows(a, typeSelect, valueEditor, touch) : null;
  // Two states (the DisplayPad's keys): the second state's action. While it is on, the double press, hold,
  // release and repeat are not offered (a toggle key has none).
  const dblCells = [
    h("div", null, h("label", { class: "lab", for: id.dtype }, t("dp_on_double_click").replace(/:$/, "")), dtypeSel, dhintHost),
    h("div", null, h("label", { class: "lab", for: id.dvalue }, t("dp_insp_value")), dblHost)];
  const tog = triggers ? toggleRows(a, typeSelect, valueEditor, touch, (on) => {
    for (const c of [...dblCells, ...(trig ? trig.cells : [])]) c.hidden = on;
    if (onToggle) onToggle(on);
  }) : null;

  const el = h("div", { class: "actform", style: "display:contents" },
    h("div", null, h("label", { class: "lab", for: id.type }, t("dp_insp_action")), typeSel, hintHost),
    h("div", null, h("label", { class: "lab", for: id.value }, t("dp_insp_value")), valHost),
    tog ? tog.cells : null,
    dblCells,
    trig ? trig.cells : null);
  if (tog) tog.apply();

  // The report may come after the form is built, and changes after an installation.
  drawHints();
  sys.load().then(drawHints);
  let seen = false;
  const off = sys.onChange(() => {
    if (hintHost.isConnected) seen = true;
    else if (seen) { off(); return; }
    drawHints();
  });

  function read() {
    const g = valEd.get(), dg = dblEd.get();
    const out = { type: st.type, action: g.value };
    if (st.type === "page" && g.target !== undefined) out.target = g.target;
    const dbl = { type: st.dtype, action: dg.value };
    if (st.dtype === "page") { const p = pageByName(dg.value); if (p) dbl.target = p.name; }
    out.double = st.dtype === "none" ? { type: "none", action: "" } : dbl;
    if (chain) out.actions = chain.map((x) => ({ ...x }));
    if (trig) Object.assign(out, trig.read());
    if (tog) {
      out.toggle = tog.read();
      if (out.toggle) {
        // a toggle key has no double press, hold, release or repeat
        out.double = { type: "none", action: "" };
        if (trig) Object.assign(out, { hold: { type: "none", action: "" }, release: { type: "none", action: "" }, repeat: { every: 0 } });
      }
    }
    return out;
  }

  return { el, value: read };
}

/** The "two states" cells of a key (core/devices/displaypad/pages.py, get_toggle_action): the switch with its
 *  help, and the second state's action (any type but "page"). `mode(on)` hides what a toggle key does not have.
 *  read() -> {type, action, image?} while on (image: the stored second picture), else false. */
function toggleRows(a, typeSelect, valueEditor, touch, mode) {
  const t0 = a.toggle && typeof a.toggle === "object" && typeof a.toggle.type === "string" ? a.toggle : null;
  const own = t0 && t0.type !== "page";
  const st = { on: !!t0, type: own ? t0.type : "none", value: own ? t0.action || "" : "" };
  let ed;
  const host = h("div");
  const typeSel = typeSelect("ins-ttype", st.type, () => { st.type = typeSel.value; st.value = ""; build(); touch(); }, t("dp_toggle_action"));
  // No page switch as the second action (it would need the page target bookkeeping).
  for (const o of [...typeSel.querySelectorAll('option[value="page"]')]) o.remove();
  function build() { clear(host); ed = valueEditor(st.type, st.value, st.value, () => { st.value = ed.get().value; touch(); }, "ins-tval", true); host.append(ed.el); }
  build();
  const box = h("input", { type: "checkbox", id: "ins-toggle" });
  box.checked = st.on;
  const rowType = h("div", null, h("label", { class: "lab", for: "ins-ttype" }, t("dp_toggle_action")), typeSel);
  const rowVal = h("div", null, h("label", { class: "lab", for: "ins-tval" }, t("dp_insp_value")), host);
  function apply() { rowType.hidden = rowVal.hidden = !st.on; mode(st.on); }
  box.addEventListener("change", () => { st.on = box.checked; apply(); touch(); });
  const cells = [
    h("div", { class: "wide" }, h("label", { class: "check" }, box, h("span", null, t("dp_toggle_key"))),
      h("p", { class: "help", style: "margin:4px 0 0" }, t("dp_toggle_help"))),
    rowType, rowVal,
  ];
  return {
    cells,
    apply,
    read: () => {
      if (!st.on) return false;
      const out = { type: st.type, action: st.type === "none" ? "" : ed.get().value };
      if (t0 && typeof t0.image === "string" && t0.image) out.image = t0.image;
      return out;
    },
  };
}

/** The hold, release and repeat cells of a key (core/devices/displaypad/pages.py): a type menu and a value for the
 *  action held long, its time in ms (250 to 3000), the same for letting go, and "repeat while held" with its pace.
 *  A hold and a repeat exclude each other (held long is the hold action): ticking one clears the other. */
function triggerRows(a, typeSelect, valueEditor, touch) {
  const h0 = a.hold && typeof a.hold === "object" ? a.hold : {};
  const r0 = a.release && typeof a.release === "object" ? a.release : {};
  const st = { htype: h0.type || "none", hvalue: h0.action || "", hms: Number(h0.ms) || 500,
    rtype: r0.type || "none", rvalue: r0.action || "", every: Number((a.repeat || {}).every) || 0 };
  let hEd, rEd;
  const hHost = h("div"), rHost = h("div");
  const htypeSel = typeSelect("ins-htype", st.htype, () => { st.htype = htypeSel.value; st.hvalue = ""; buildH(); if (st.htype !== "none") setRepeat(0); touch(); }, t("dp_on_hold"));
  const rtypeSel = typeSelect("ins-rtype", st.rtype, () => { st.rtype = rtypeSel.value; st.rvalue = ""; buildR(); touch(); }, t("dp_on_release"));
  function buildH() { clear(hHost); hEd = valueEditor(st.htype, st.hvalue, st.hvalue, () => { st.hvalue = hEd.get().value; touch(); }, "ins-hval", true); hHost.append(hEd.el); }
  function buildR() { clear(rHost); rEd = valueEditor(st.rtype, st.rvalue, st.rvalue, () => { st.rvalue = rEd.get().value; touch(); }, "ins-rval", true); rHost.append(rEd.el); }
  buildH(); buildR();
  const ms = h("input", { class: "field plain", id: "ins-hms", type: "number", min: 250, max: 3000, step: 50, value: st.hms, "aria-label": t("dp_hold_ms") });
  ms.addEventListener("input", () => { st.hms = Number(ms.value) || 500; touch(); });
  const rep = h("input", { type: "checkbox", id: "ins-repeat" });
  rep.checked = st.every > 0;
  const every = h("input", { class: "field plain", id: "ins-every", type: "number", min: 50, max: 2000, step: 50, value: st.every || 150, "aria-label": t("dp_repeat_every") });
  function setRepeat(n) { st.every = n; rep.checked = n > 0; every.disabled = !(n > 0); }
  setRepeat(st.every);
  rep.addEventListener("change", () => {
    setRepeat(rep.checked ? (Number(every.value) || 150) : 0);
    if (rep.checked && st.htype !== "none") { st.htype = "none"; htypeSel.value = "none"; st.hvalue = ""; buildH(); }
    touch();
  });
  every.addEventListener("input", () => { if (rep.checked) st.every = Number(every.value) || 150; touch(); });
  const cells = [
    h("div", null, h("label", { class: "lab", for: "ins-htype" }, t("dp_on_hold")), htypeSel),
    h("div", null, h("label", { class: "lab", for: "ins-hval" }, t("dp_insp_value")), hHost,
      h("div", { class: "inline-row", style: "margin-top:6px" }, h("label", { class: "lab", for: "ins-hms", style: "margin:0" }, t("dp_hold_ms")), ms)),
    h("div", null, h("label", { class: "lab", for: "ins-rtype" }, t("dp_on_release")), rtypeSel),
    h("div", null, h("label", { class: "lab", for: "ins-rval" }, t("dp_insp_value")), rHost),
    h("div", null, h("label", { class: "check" }, rep, h("span", null, t("dp_repeat_held")))),
    h("div", null, h("label", { class: "lab", for: "ins-every" }, t("dp_repeat_every")), every),
  ];
  return {
    cells,
    read: () => ({
      hold: st.htype === "none" ? { type: "none", action: "" } : { type: st.htype, action: hEd.get().value, ms: Math.max(250, Math.min(3000, st.hms)) },
      release: st.rtype === "none" ? { type: "none", action: "" } : { type: st.rtype, action: rEd.get().value },
      repeat: { every: st.every > 0 ? Math.max(50, Math.min(2000, st.every)) : 0 },
    }),
  };
}
