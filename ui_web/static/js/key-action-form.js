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
// repeat {every} (type "none" / every 0 clears them). `steps` (default on): the step list after the key's own
// action (js/step-list.js) with its run options; value() then carries actions (the edited list) and run ({} for
// the defaults). `states` (the DisplayPad's keys, virtual pads): "Several states" with 2 to 8 states; value()
// then carries states (false clears them, else all of them: states[0] only a name) and, while it is on, cleared
// double, hold, release and repeat. onToggle(on): told when that switch flips. statePicture {pick(n, current) ->
// Promise<path|null>, url(path) -> Promise<string|null>}: how a screen gives each state its picture row.
// `menu` (the DisplayPad's keys, virtual pads): {slots: [{idx, label}], ownKey, picture: {pick(current), url(path)}} offers
// the type "Menu" (popup) with the items editor of js/key-menu-form.js; value() then carries menu {items, place,
// close_on_choice, timeout_s} and a menu key has no double press, hold, release, repeat or states. Without it the
// type is not offered. `reloadTypes` (async () -> the parsed types, or null): behind the "Reload list" button of a plugin's
// value form (js/plugin-form.js); the screen asks displaypad.action_types again and keeps types current.
// value() -> {type, action, target?, double: {type, action, target?}, actions?}: what the
// DisplayPad's set_action takes; a page target is the page's id (or "new"), a double press's
// page target its name.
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
import { h, clear, toast } from "./ui.js";
import { statusLook } from "./status-look.js";
import { colorInput } from "./colorpicker.js";
import * as sys from "./system-check.js";
import * as features from "./features.js";
import { stepList, runOptions } from "./step-list.js";
import { menuForm } from "./key-menu-form.js";
import { pluginFormEditor } from "./plugin-form.js";

// Used when displaypad.action_types is not there (older core): the built-in types.
/** The ops of a "Media" key (core/media_keys.py OPS). */
export const MEDIA_OPS = ["play_pause", "next", "previous", "volume_up", "volume_down", "volume_mute"];

/** The ops of a "Window" key (core/platform/window_ops.py WINDOW_OPS). */
export const WINDOW_OPS = ["next_monitor", "maximize", "minimize", "close", "snap_left", "snap_right", "screenshot"];

export const FALLBACK_TYPES = [
  { id: "none", kind: "none" }, { id: "shell" }, { id: "url" }, { id: "folder", kind: "folder" }, { id: "app", kind: "file" },
  { id: "page", kind: "page" }, { id: "macro" }, { id: "keypress", placeholder_key: "dp_keypress_hint_short" },
  { id: "text", placeholder_key: "action_type_text_hint" }, { id: "set_key" },
  { id: "http", kind: "http" }, { id: "mqtt", kind: "mqtt" }, { id: "profile", kind: "profile" },
  { id: "spotify", kind: "spotify" }, { id: "openrgb", kind: "openrgb" }, { id: "scene", kind: "scene" },
  { id: "audio_output", kind: "audio_output" }, { id: "discord", kind: "discord" }, { id: "steam", kind: "steam" },
  { id: "sound", kind: "sound" }, { id: "sound_stop", kind: "sound_stop" },
  // The labels are looked up when the form is drawn (the strings are not loaded yet when this module is).
  { id: "media", kind: "select", get options() { return MEDIA_OPS.map((v) => ({ value: v, label: t("media_op_" + v) })); } },
  { id: "window", kind: "window" },
  { id: "timer", kind: "timer" }, { id: "stopwatch", kind: "none" }, { id: "counter", kind: "counter" },
  { id: "status", kind: "status" },
  { id: "clock", kind: "clock" },
  { id: "weather", kind: "weather" }, { id: "calendar", kind: "calendar" }, { id: "countdown", kind: "countdown" },
  { id: "pc_info", kind: "select", options: ["cpu", "ram", "disk", "net", "cpu_temp"].map((n) => ({ value: n, label: n === "cpu_temp" ? "TEMP" : n.toUpperCase() })) },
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
  // A plugin's old types: offered in the menu only on a key that already has one (makeTypeSelect).
  if (r && Array.isArray(r.legacy)) list = list.concat(r.legacy.filter((e) => e && e.id).map((e) => ({ ...e, plugin: true, legacy: true })));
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

/** The ops of a Discord key (core/discord_keys.py). `ptt` is offered only for a key's own action: its release (ptt_end)
 *  is stored with the key, which a step, a state, a menu item, a double press or a hold cannot carry. */
export const DISCORD_OPS = ["mute", "deafen", "ptt", "join", "leave"];
/** The release action a push to talk key stores. */
export const DISCORD_PTT_END = { type: "discord", action: '{"op":"ptt_end"}' };

/** A Discord key's fields (core/discord_keys.py): the op and, for join, the voice channel (from discord.channels).
 *  get() -> {value, ptt}: `ptt` tells the form to store the release action. */
export function discordEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  const own = opts.ownAction === true;
  let op = [...DISCORD_OPS, "ptt_end"].includes(v.op) ? v.op : "mute";
  let channel = typeof v.channel_id === "string" ? v.channel_id : "";
  let chName = typeof v.name === "string" ? v.name : "";
  const ops = DISCORD_OPS.filter((o) => o !== "ptt" || own || op === "ptt");
  if (op === "ptt_end") ops.push("ptt_end");           // the release a push to talk key stores, shown as it is
  const sel = h("select", { class: "field", id: labelId, "aria-label": t("action_type_discord") },
    ops.map((o) => h("option", { value: o }, t("dc_op_" + o))));
  sel.value = op;
  const chSel = h("select", { class: "field", "aria-label": t("dc_channel") });
  const chHelp = h("p", { class: "nethelp" });
  const rowCh = netLab("dc_channel", chSel);
  const pttHelp = h("p", { class: "nethelp" }, t("dc_ptt_hint"));
  async function fillChannels() {
    const r = await bc.call("discord.channels").catch(() => null);
    const guilds = r && r.ok && Array.isArray(r.guilds) ? r.guilds : null;
    clear(chSel);
    const found = [];
    for (const g of guilds || []) {
      const grp = h("optgroup", { label: g.name });
      for (const c of g.channels || []) { grp.append(h("option", { value: c.id }, g.name + " / " + c.name)); found.push(c); }
      chSel.append(grp);
    }
    if (channel && !found.some((c) => c.id === channel)) chSel.prepend(h("option", { value: channel }, chName || channel));
    if (!channel && found.length) { channel = found[0].id; chName = found[0].name; }
    chSel.value = channel || "";
    chHelp.textContent = guilds ? "" : t("dc_not_connected");
    chHelp.hidden = !!guilds;
  }
  function show() {
    rowCh.hidden = op !== "join";
    chHelp.hidden = op !== "join" || !chHelp.textContent;
    pttHelp.hidden = op !== "ptt";
  }
  sel.addEventListener("change", () => { op = sel.value; show(); if (op === "join") fillChannels().then(onInput); else onInput(); });
  chSel.addEventListener("change", () => {
    channel = chSel.value;
    const o = chSel.selectedOptions[0];
    chName = o ? o.textContent.split(" / ").slice(1).join(" / ") || o.textContent : "";
    onInput();
  });
  show();
  if (op === "join") fillChannels();
  return {
    el: h("div", { class: "neted" }, netLab("action_type_discord", sel), rowCh, chHelp, pttHelp),
    get: () => {
      const out = { op };
      if (op === "join" && channel) { out.channel_id = channel; if (chName) out.name = chName; }
      return { value: JSON.stringify(out), ptt: op === "ptt" };
    },
  };
}

/** The ops of a Steam key (core/steam_keys.py). */
export const STEAM_OPS = ["launch", "now"];

/** The cover of a launch key's game as a picture path of the DisplayPad library (steam.picture copies it
 *  there), or null: not a launch key, no game, or Steam has no cover. `value` is the key's action value. */
export async function steamCoverPath(value) {
  const v = parseObj(value);
  if (v.op !== "launch" || typeof v.app !== "string" || !v.app) return null;
  const r = await bc.call("steam.picture", { appid: v.app, kind: "cover" }).catch(() => null);
  return r && r.ok && typeof r.path === "string" ? r.path : null;
}

/** A Steam key's fields: what it does (start a game / show the one that runs) and the game, chosen by name
 *  from the installed ones (steam.games). `opts.onPicture(path)`, when given (a key editor, not a macro step),
 *  is called by "Use the cover". get() -> {value}: the JSON the core stores. */
export function steamEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  const op = h("select", { class: "field", id: labelId, "aria-label": t("steam_op") },
    STEAM_OPS.map((o) => h("option", { value: o }, t("steam_op_" + o))));
  op.value = STEAM_OPS.includes(v.op) ? v.op : "launch";
  let app = typeof v.app === "string" ? v.app : "";
  const game = h("select", { class: "field", "aria-label": t("steam_game") });
  const note = h("p", { class: "nethelp", hidden: true });
  const help = h("p", { class: "nethelp" });
  const cover = typeof opts.onPicture === "function"
    ? h("button", { class: "btn", type: "button", hidden: true, onclick: async () => {
      const path = await steamCoverPath(JSON.stringify({ op: "launch", app }));
      if (path) { note.hidden = true; opts.onPicture(path); } else { note.textContent = t("steam_cover_failed"); note.hidden = false; }
    } }, t("steam_use_cover")) : null;
  const rowGame = netLab("steam_game", game);
  function show() {
    const launch = op.value === "launch";
    rowGame.hidden = !launch;
    if (cover) cover.hidden = !launch || !app;
    help.textContent = t(launch ? "steam_help_launch" : "steam_help_now");
    if (!launch) note.hidden = true;
  }
  async function fill() {
    const r = await bc.call("steam.games").catch(() => null);
    const games = r && r.ok && Array.isArray(r.games) ? r.games : [];
    clear(game);
    for (const g of games) game.append(h("option", { value: g.appid }, g.name));
    if (app && !games.some((g) => g.appid === app)) {
      game.prepend(h("option", { value: app }, t("steam_game_missing", { name: app })));
    }
    if (!app && games.length) app = games[0].appid;
    game.value = app;
    if (!games.length && op.value === "launch") {
      note.textContent = r && r.ok && r.steam === false ? t("steam_not_installed") : t("steam_none_found");
      note.hidden = false;
    }
    show();
  }
  op.addEventListener("change", () => { show(); onInput(); });
  game.addEventListener("change", () => { app = game.value; show(); onInput(); });
  show();
  fill();
  return {
    el: h("div", { class: "neted" }, netLab("steam_op", op), rowGame, h("div", { class: "inline-row" }, cover), note, help),
    get: () => ({ value: JSON.stringify(op.value === "now" ? { op: "now" } : app ? { op: "launch", app } : { op: "launch" }) }),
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

/** The words of a livekeys error reply: its own string when there is one, else the core's text. */
function lkError(r) {
  const key = "lk_err_" + ((r && r.code) || "");
  const s = t(key);
  return s !== key ? s : String((r && r.error) || "");
}

/** A weather key (core/livekeys): the place is searched through the core (nothing is
 *  fetched until "Search" is pressed) and picked from a list; only its rounded coordinates are stored. The value is
 *  JSON {place, lat, lon, unit, minmax}. */
export function weatherEditor(value, onInput, labelId) {
  const v = parseObj(value);
  const cur = { place: typeof v.place === "string" ? v.place : "", lat: Number.isFinite(v.lat) ? v.lat : null,
    lon: Number.isFinite(v.lon) ? v.lon : null };
  const q = h("input", { class: "field", id: labelId, type: "text", value: cur.place ? cur.place.split(",")[0] : "", autocomplete: "off",
    spellcheck: "false", "aria-label": t("lk_place") });
  const go = h("button", { class: "btn", type: "button" }, t("lk_search"));
  const picked = h("p", { class: "nethelp lkpicked", "aria-live": "polite" });
  const list = h("div", { class: "lkplaces", role: "listbox", "aria-label": t("lk_place") });
  const msg = h("p", { class: "msg err", role: "alert", hidden: true });
  const unit = h("select", { class: "field", style: "max-width:7rem", "aria-label": t("lk_unit") },
    h("option", { value: "c" }, "\u00b0C"), h("option", { value: "f" }, "\u00b0F"));
  unit.value = v.unit === "f" ? "f" : "c";
  const mm = h("input", { type: "checkbox" });
  mm.checked = v.minmax === true;
  const showPicked = () => { picked.textContent = cur.place && cur.lat !== null ? cur.place : ""; picked.hidden = !picked.textContent; };
  const off = () => !features.typeOn("weather");
  go.disabled = off();
  async function search() {
    const query = q.value.trim();
    if (!query || off()) return;
    msg.hidden = true; clear(list); go.disabled = true;
    const r = await bc.call("livekeys.find_place", { query });
    go.disabled = off();
    if (!r || r.ok === false) { msg.textContent = lkError(r); msg.hidden = false; return; }
    const places = Array.isArray(r.places) ? r.places : [];
    if (!places.length) { msg.textContent = t("lk_no_place"); msg.hidden = false; return; }
    for (const p of places) {
      list.append(h("button", { class: "btn lkplace", type: "button", role: "option", onclick: () => {
        cur.place = p.label; cur.lat = p.lat; cur.lon = p.lon;
        clear(list); showPicked(); onInput();
      } }, p.label));
    }
  }
  go.addEventListener("click", search);
  q.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); search(); } });
  unit.addEventListener("change", onInput);
  mm.addEventListener("change", onInput);
  showPicked();
  return {
    el: h("div", { class: "neted" },
      netLab("lk_place", h("div", { class: "inline-row" }, q, go)), picked, msg, list,
      netLab("lk_unit", unit),
      h("label", { class: "check" }, mm, h("span", null, t("lk_minmax"))),
      features.offNote("weather")),
    get: () => ({ value: JSON.stringify({ place: cur.place, lat: cur.lat, lon: cur.lon, unit: unit.value, minmax: mm.checked }) }),
  };
}

/** A "next appointment" key: an ICS address or file (Google's secret address, Nextcloud, Outlook) and a name for
 *  the key. The address is a secret: it stays on this PC. A phone sees "<hidden>", cannot type one and sends the
 *  stored one back as it is. The value is JSON {source, name}. */
export function calendarEditor(value, onInput, labelId) {
  const v = parseObj(value);
  const phone = !!bc.remote;
  const src = h("input", { class: "field", id: labelId, type: phone ? "password" : "text", value: phone ? (v.source ? "\u2022\u2022\u2022\u2022\u2022\u2022" : "") : (v.source || ""),
    placeholder: "https://", autocomplete: "off", spellcheck: "false", readOnly: phone, "aria-label": t("lk_cal_source") });
  const name = h("input", { class: "field", type: "text", maxlength: 40, value: v.name || "", autocomplete: "off", "aria-label": t("lk_cal_name") });
  src.addEventListener("input", onInput);
  name.addEventListener("input", onInput);
  const row = [src];
  if (!phone) {
    row.push(h("button", { class: "btn", type: "button", onclick: async () => {
      const p = await bc.pickFile({ title: t("dp_insp_browse"), kind: "any" });
      if (p) { src.value = p; onInput(); }
    } }, t("dp_insp_browse")));
  }
  return {
    el: h("div", { class: "neted" },
      netLab("lk_cal_source", h("div", { class: "inline-row" }, ...row)),
      netLab("lk_cal_name", name),
      h("p", { class: "nethelp" }, phone ? t("lk_cal_phone") : t("lk_cal_help")),
      features.offNote("calendar")),
    get: () => ({ value: JSON.stringify({ source: phone ? (v.source || "") : src.value.trim(), name: name.value.trim() }) }),
  };
}

/** A countdown key: a date and time (the PC's zone), a short label and a sound. Its steps (the form's chain,
 *  called "At zero" for this type) run once at zero. The value is JSON {at, label, sound}. */
export function countdownEditor(value, onInput, labelId) {
  const v = parseObj(value);
  const at = h("input", { class: "field", id: labelId, type: "datetime-local", value: /^\d{4}-\d\d-\d\dT\d\d:\d\d/.test(v.at || "") ? v.at.slice(0, 16) : "",
    "aria-label": t("lk_at") });
  const label = h("input", { class: "field", type: "text", maxlength: 16, value: v.label || "", autocomplete: "off", "aria-label": t("lk_label") });
  const snd = h("input", { type: "checkbox" });
  snd.checked = v.sound === true;
  const past = h("p", { class: "msg err", role: "status", hidden: true }, t("lk_past"));
  const checkPast = () => { const ms = Date.parse(at.value); past.hidden = !(at.value && Number.isFinite(ms) && ms < Date.now()); };
  at.addEventListener("input", () => { checkPast(); onInput(); });
  checkPast();
  label.addEventListener("input", onInput);
  snd.addEventListener("change", onInput);
  return {
    el: h("div", { class: "neted" }, netLab("lk_at", at), past, netLab("lk_label", label),
      h("label", { class: "check" }, snd, h("span", null, t("lk_sound")))),
    get: () => ({ value: JSON.stringify({ at: at.value, label: label.value.trim().slice(0, 16), sound: snd.checked }) }),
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
  // The DisplayPad only: a page of the new profile to show on the pad afterwards (#125).
  const page = h("input", { class: "field", type: "text", maxlength: 64, spellcheck: "false", autocomplete: "off",
    "aria-label": t("profile_key_page"), placeholder: t("profile_key_page_ph"), value: typeof v.page === "string" ? v.page : "" });
  const pageRow = netLab("profile_key_page", page);
  const showPage = () => { pageRow.hidden = dev.value !== "displaypad"; };
  dev.addEventListener("change", showPage);
  page.addEventListener("input", () => onInput());
  showPage();
  fill();
  return {
    el: h("div", { class: "neted" },
      netLab("profile_key_device", dev), netLab("profile_key_profile", prof), pageRow,
      ...(opts.help === false ? [] : [h("p", { class: "nethelp" }, t("profile_key_help"))])),
    get: () => {
      const o = { device: dev.value, profile: want };
      const pg = page.value.trim();
      if (dev.value === "displaypad" && pg) o.page = pg;
      return { value: JSON.stringify(o) };
    },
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

/** A "Window" key's field (core/window_keys.py): one operation on the window in front, from a list. windowkeys.state
 *  says what this PC can do; an op it cannot do stays in the list, greyed, with the reason under the list when it
 *  is the picked one. A phone asks the PC, so the greying is the PC's. */
export function windowEditor(value, onInput, labelId) {
  let op = WINDOW_OPS.includes(String(value || "").trim()) ? String(value).trim() : WINDOW_OPS[0];
  let ops = {};
  const sel = h("select", { class: "field", id: labelId, "aria-label": t("action_type_window") },
    WINDOW_OPS.map((o) => h("option", { value: o }, t("wk_op_" + o))));
  sel.value = op;
  const why = h("p", { class: "nethelp", hidden: true });
  function draw() {
    for (const o of sel.options) {
      const reason = ops[o.value];
      o.disabled = !!reason && o.value !== op;
      o.title = reason ? t("wk_why_" + reason) : "";
    }
    const mine = ops[op];
    why.textContent = mine ? t("wk_why_" + mine) : "";
    why.hidden = !mine;
  }
  async function fill() {
    const r = await bc.call("windowkeys.state").catch(() => null);
    ops = r && r.ok && r.ops && typeof r.ops === "object" ? r.ops : {};
    draw();
  }
  sel.addEventListener("change", () => { op = sel.value; draw(); onInput(); });
  draw();
  fill();
  return { el: h("div", { class: "neted" }, sel, why), get: () => ({ value: sel.value }) };
}

/** The sound key's modes (core/sound_keys.py MODES). */
export const SOUND_MODES = ["play", "toggle", "restart"];

/** A "Sound" key's fields (core/sound_keys.py): a sound file from the PC's sounds folder (sounds.list; a new one is
 *  added from a file dialog on the PC, never from a phone), a way to listen, the volume, what a press does and
 *  whether it also goes into the virtual microphone. The value is {file, volume, mode, to_mic} as JSON, in that order. */
export function soundEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  let file = typeof v.file === "string" ? v.file : "";
  let volume = Number.isFinite(Number(v.volume)) ? Math.max(0, Math.min(100, Math.round(Number(v.volume)))) : 100;
  let mode = SOUND_MODES.includes(v.mode) ? v.mode : "play";
  let toMic = v.to_mic === true;
  let sounds = [];
  let state = null;
  let playing = false;
  const sel = h("select", { class: "field", id: labelId, "aria-label": t("snd_file"), style: "flex:1;min-width:12rem" });
  // nowrap, and the row may wrap: in a narrow column "Add a sound file..." broke onto three lines and Listen stuck out
  const listen = h("button", { class: "btn", type: "button", style: "white-space:nowrap" }, t("snd_preview"));
  const add = h("button", { class: "btn", type: "button", style: "white-space:nowrap" }, t("snd_add"));
  const out = h("output", null, String(volume));
  const vol = h("input", { type: "range", min: "0", max: "100", step: "1", value: String(volume), "aria-label": t("snd_volume") });
  const modeSel = h("select", { class: "field", "aria-label": t("snd_mode") },
    SOUND_MODES.map((m) => h("option", { value: m }, t("snd_mode_" + m))));
  modeSel.value = mode;
  const mic = h("input", { type: "checkbox" });
  mic.checked = toMic;
  const micNote = h("p", { class: "nethelp", hidden: true });
  const playerNote = h("p", { class: "nethelp", hidden: true }, t("snd_no_player"));
  const phoneNote = h("p", { class: "nethelp", hidden: true }, t("snd_phone_hint"));
  const isWav = () => /\.wav$/i.test(file);

  function draw() {
    const list = [];
    // say what the list is for: with no sound yet it was an empty box the width of its arrow
    if (!file) list.push(h("option", { value: "", disabled: true }, t(sounds.length ? "snd_pick" : "snd_none_yet")));
    for (const s of sounds) list.push(h("option", { value: s.file }, s.label));
    if (file && !sounds.some((s) => s.file === file)) list.push(h("option", { value: file }, t("snd_missing", { name: file })));
    clear(sel);
    sel.append(...list);
    sel.value = file || "";
    playerNote.hidden = !(state && state.available === false);
    listen.disabled = !file || !sounds.some((s) => s.file === file) || (state && state.available === false);
    // The microphone: only usable when the core has one (Linux: the Features switch; Windows: the cable).
    // A stored "also into the microphone" stays as it is; a key without one just plays to the output.
    const m = (state && state.mic) || {};
    const onWindows = m.name === "CABLE Input";
    let why = "", locked = false;
    if (state && !m.available) { why = t(onWindows ? "snd_mic_windows_hint" : "snd_mic_off_hint"); locked = true; }
    else if (state && !m.on) { why = t("snd_mic_off_hint"); locked = true; }
    else if (state && m.cable && file && !isWav()) why = t("snd_mic_wav_only");
    else if (state && m.cable && !bc.remote) why = t("snd_mic_windows_use");   // how the cable reaches Discord
    else if (state && m.on && !onWindows && !bc.remote) why = t("snd_mic_choose_hint");
    mic.disabled = locked;
    micNote.textContent = why;
    micNote.hidden = !why;
    add.hidden = !!bc.remote;
    phoneNote.hidden = !bc.remote;
  }
  async function fill() {
    const [l, st] = await Promise.all([bc.call("sounds.list").catch(() => null), bc.call("sounds.state").catch(() => null)]);
    sounds = l && l.ok && Array.isArray(l.sounds) ? l.sounds : [];
    state = st && st.ok ? st : null;
    draw();
  }
  sel.addEventListener("change", () => { file = sel.value; draw(); onInput(); });
  vol.addEventListener("input", () => { volume = Number(vol.value); out.textContent = String(volume); onInput(); });
  modeSel.addEventListener("change", () => { mode = modeSel.value; onInput(); });
  mic.addEventListener("change", () => { toMic = mic.checked; onInput(); });
  add.addEventListener("click", async () => {
    const p = await bc.pickFile({ title: t("snd_add"), kind: "sound" });
    if (!p) return;
    const r = await bc.call("sounds.import_file", { path: p }).catch(() => null);
    if (!r || !r.ok) {
      const code = r && r.code;
      toast(code === "too_large" || code === "bad_format" ? t("snd_" + code) : (r && r.error) || t("snd_bad_format"), "err");
      return;
    }
    file = r.file;
    await fill();
    onInput();
  });
  listen.addEventListener("click", async () => {
    if (playing) { await bc.call("sounds.stop_all").catch(() => null); return; }
    const r = await bc.call("sounds.preview", { file, volume }).catch(() => null);
    if (r && !r.ok) toast(r.error || t("snd_no_player"), "err");
  });
  const off = bc.on("sounds.playing", (_t, p) => {
    if (!wrap.isConnected) { if (wrap.dataset.seen) off(); return; }
    wrap.dataset.seen = "1";
    playing = !!(p && p.files && file && Object.prototype.hasOwnProperty.call(p.files, file));
    listen.textContent = t(playing ? "snd_stop_btn" : "snd_preview");
  });
  fill();
  const wrap = h("div", { class: "neted" },
    netLab("snd_file", h("div", { class: "inline-row", style: "flex-wrap:wrap" }, sel, add, listen)), phoneNote, playerNote,
    netLab("snd_volume", h("div", { class: "range-row" }, vol, out)),
    netLab("snd_mode", modeSel),
    h("label", { class: "check" }, mic, h("span", null, t("snd_to_mic"))), micNote);
  return {
    el: wrap,
    get: () => ({ value: JSON.stringify({ file, volume, mode, to_mic: toMic }) }),
  };
}

/** A "Stop sounds" key's field (core/sound_keys.py): all sounds, or one. The value is "all" or {file}. */
export function soundStopEditor(value, onInput, labelId, opts = {}) {
  const v = parseObj(value);
  let file = typeof v.file === "string" ? v.file : "";
  let sounds = [];
  const sel = h("select", { class: "field", id: labelId, "aria-label": t("snd_stop_all") });
  function draw() {
    const list = [h("option", { value: "" }, t("snd_stop_all"))];
    for (const s of sounds) list.push(h("option", { value: s.file }, s.label));
    if (file && !sounds.some((s) => s.file === file)) list.push(h("option", { value: file }, t("snd_missing", { name: file })));
    clear(sel);
    sel.append(...list);
    sel.value = file;
  }
  async function fill() {
    const l = await bc.call("sounds.list").catch(() => null);
    sounds = l && l.ok && Array.isArray(l.sounds) ? l.sounds : [];
    draw();
  }
  sel.addEventListener("change", () => { file = sel.value; onInput(); });
  draw();
  fill();
  return {
    el: h("div", { class: "neted" }, netLab("snd_file", sel)),
    get: () => ({ value: file ? JSON.stringify({ file }) : "all" }),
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

/** The value input for one action type. Returns {el, get()} where get() -> {value, target?}. */
export function makeValueEditor(ctx, typeId, val, target, onInput, labelId, dbl = false) {
  const { types, pages, newPage, onPicture } = ctx;
  const pageByRef = (r) => pages.find((p) => p.name === r || p.id === r);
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
  if (kind === "weather") return weatherEditor(val, onInput, labelId);
  if (kind === "calendar") return calendarEditor(val, onInput, labelId);
  if (kind === "countdown") return countdownEditor(val, onInput, labelId);
  if (kind === "http") return httpEditor(val, onInput, labelId);
  if (kind === "mqtt") return mqttEditor(val, onInput, labelId);
  if (kind === "profile") return profileEditor(val, onInput, labelId);
  if (kind === "openrgb") return openrgbEditor(val, onInput, labelId);
  if (kind === "scene") return sceneEditor(val, onInput, labelId);
  if (kind === "audio_output") return audioOutputEditor(val, onInput, labelId);
  if (kind === "window") return windowEditor(val, onInput, labelId);
  if (kind === "discord") return discordEditor(val, onInput, labelId, { ownAction: !dbl });
  if (kind === "steam") return steamEditor(val, onInput, labelId, { onPicture: dbl ? null : onPicture });
  if (kind === "set_state") return setStateEditor(val, onInput, labelId);
  if (kind === "sound") return soundEditor(val, onInput, labelId);
  if (kind === "sound_stop") return soundStopEditor(val, onInput, labelId);
  if (kind === "spotify") return spotifyEditor(val, onInput, labelId, { onPicture: dbl ? null : onPicture });
  if (kind === "pform" && e.form && Array.isArray(e.form.fields)) {
    const reload = ctx.reloadTypes ? async () => {
      const nt = await ctx.reloadTypes();
      const ne = (nt || []).find((x) => x.id === typeId);
      return ne && ne.form ? ne.form : null;
    } : null;
    return pluginFormEditor(e.form, val, onInput, labelId, { reload });
  }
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

/** The groups of the key type menu (4.2): label key and the types in their order. "none" stays on top
 *  without a group, the plugins' types come last in their own group, a type no group names goes to "More". */
export const TYPE_GROUPS = [
  ["dp_tg_basic", ["app", "url", "folder", "shell", "text", "keypress", "macro"]],
  ["dp_tg_media", ["media", "audio_output", "sound", "sound_stop", "spotify"]],
  ["dp_tg_display", ["clock", "pc_info", "weather", "calendar", "countdown", "timer", "stopwatch", "counter", "status"]],
  ["dp_tg_control", ["page", "popup", "profile", "set_state", "set_key", "window"]],
  ["dp_tg_services", ["discord", "steam", "obs", "scene", "http", "mqtt", "openrgb"]],
];

/** The children of a key type select: `none`, then an optgroup per TYPE_GROUPS entry, "More", the plugins' group.
 *  `list`: the catalogue entries to offer ({id, plugin}); `mkOpt(entry)` makes an option. */
export function groupedTypeOptions(list, mkOpt) {
  const out = [], used = new Set();
  const none = list.find((x) => x.id === "none" && !x.plugin);
  if (none) { out.push(mkOpt(none)); used.add(none); }
  const group = (labelKey, items) => { if (items.length) out.push(h("optgroup", { label: t(labelKey) }, items.map(mkOpt))); };
  for (const [labelKey, ids] of TYPE_GROUPS) {
    const items = ids.map((id) => list.find((x) => x.id === id && !x.plugin)).filter(Boolean);
    items.forEach((x) => used.add(x));
    group(labelKey, items);
  }
  group("dp_tg_other", list.filter((x) => !x.plugin && !used.has(x)));
  group("dp_plugins_group", list.filter((x) => x.plugin));
  return out;
}

export function makeTypeSelect(ctx, elId, current, onInput, labelText, { exclude = [] } = {}) {
  const types = ctx.types;
  const sel = h("select", { class: "field", id: elId });
  // A phone without the shell box cannot set a command (core/remote/policy.py): shell, app and
  // the plugins' types are left out of the menu (a key that has one keeps showing it).
  let offered = bc.remote && !bc.allowShell
    ? types.filter((x) => !x.plugin && x.id !== "shell" && x.id !== "app") : types;
  // A switched-off feature's types are left out (the key's own type stays, marked).
  offered = offered.filter((x) => x.plugin || x.id === current || (!x.off && features.typeOn(x.id)));
  // A plugin's old type (legacy) is offered only on a key that already has it.
  offered = offered.filter((x) => !x.legacy || x.id === current);
  offered = offered.filter((x) => x.id === current || !exclude.includes(x.id));
  groupedTypeOptions(offered, (x) => h("option", { value: x.id }, features.markOff(x.id, typeLabel(types, x.id)))).forEach((n) => sel.append(n));
  if (!types.some((x) => x.id === current)) sel.append(h("option", { value: current }, features.markOff(current, typeLabel(types, current))));
  sel.value = current;
  sel.addEventListener("change", onInput);
  sel.setAttribute("aria-label", labelText);
  return sel;
}

/** The value of a "set_state" key: which key of the page, which state (a number or the next one).
 *  The value is JSON {key, state} (core/key_steps.py parse_set_state); a key left on "this key" is not stored. */
function setStateEditor(value, onInput, labelId) {
  const o = parseObj(value);
  const keySel = h("select", { class: "field", id: labelId, "aria-label": t("action_type_set_state") });
  keySel.append(h("option", { value: "" }, "\u2013"));
  for (let i = 0; i < 12; i++) keySel.append(h("option", { value: String(i) }, String(i + 1)));
  keySel.value = Number.isInteger(o.key) ? String(o.key) : "";
  const stSel = h("select", { class: "field", "aria-label": t("dp_states_key") });
  for (let i = 0; i < 8; i++) stSel.append(h("option", { value: String(i) }, t("dp_state_n", { n: i + 1 })));
  stSel.append(h("option", { value: "next" }, t("dp_set_state_next")));
  stSel.value = o.state === "next" ? "next" : String(Number.isInteger(o.state) && o.state >= 0 && o.state < 8 ? o.state : 0);
  keySel.addEventListener("change", onInput); stSel.addEventListener("change", onInput);
  return {
    el: h("div", { class: "inline-row" }, keySel, stSel),
    get: () => {
      const out = { state: stSel.value === "next" ? "next" : Number(stSel.value) };
      if (keySel.value !== "") out.key = Number(keySel.value);
      return { value: JSON.stringify(out) };
    },
  };
}

export function actionForm({ types, value, onChange, pages = [], newPage = true, ids = {}, onPicture = null, triggers = false, onToggle = null, steps = true, states = false, statePicture = null, menu = null, reloadTypes = null }) {
  types = Array.isArray(types) && types.length ? types : FALLBACK_TYPES;
  const id = { ...DEFAULT_IDS, ...ids };
  const a = value && typeof value === "object" ? value : {};
  const d0 = a.double && typeof a.double === "object" ? a.double : {};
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

  const ctx = { get types() { return types; }, pages, newPage, onPicture, reloadTypes };
  const valueEditor = (...args) => makeValueEditor(ctx, ...args);
  // A menu only on the key's own type: not in a double press, hold, release, step or state.
  const typeSelect = (elId, current, onInput, label, opts) => makeTypeSelect(ctx, elId, current, onInput, label, opts || { exclude: ["popup"] });

  const st = { type: a.type || "none", value: a.action || "", target: a.target,
    dtype: d0.type || "none", dvalue: d0.action || "", dtarget: d0.target };
  let valEd, dblEd;
  const valHost = h("div"), dblHost = h("div");
  const typeSel = typeSelect(id.type, st.type, () => { st.type = typeSel.value; st.value = ""; st.target = undefined; buildVal(); layout(); chainTitle(); touch(); }, t("dp_on_press"),
    { exclude: menu ? [] : ["popup"] });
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

  // The items of a menu key: made when the type is first "Menu", kept while the type is changed back and forth.
  const menuHost = h("div", { class: "wide" });
  let menuEd = null, statesOn = false;
  const isPopup = () => !!menu && st.type === "popup";
  function ensureMenu() {
    if (menuEd || !menu) return;
    menuEd = menuForm(ctx, { menu: a.menu, slots: menu.slots || [], ownKey: menu.ownKey ?? null, picture: menu.picture || null, onChange: touch });
    menuHost.append(menuEd.el);
  }

  // Hold, release, repeat (the DisplayPad's keys): a type and value each, the hold's time, the repeat's pace.
  const trig = triggers ? triggerRows(a, typeSelect, valueEditor, touch) : null;
  // Two states (the DisplayPad's keys): the second state's action. While it is on, the double press, hold,
  // release and repeat are not offered (a toggle key has none).
  const dblCells = [
    h("div", null, h("label", { class: "lab", for: id.dtype }, t("dp_on_double_click").replace(/:$/, "")), dtypeSel, dhintHost),
    h("div", null, h("label", { class: "lab", for: id.dvalue }, t("dp_insp_value")), dblHost)];
  const stp = steps ? stepList(ctx, { steps: a.actions, onChange: touch }) : null;
  // A countdown key runs its chain once at zero, not on a press: the list says so.
  function chainTitle() { if (stp) stp.setTitle(st.type === "countdown" ? t("lk_at_zero") : null, st.type === "countdown" ? t("lk_at_zero_help") : null); }
  chainTitle();
  const run = steps ? runOptions(a.run, touch, stp) : null;
  const tog = states ? stateRows(a, ctx, stateExclude, statePicture, touch, (on) => {
    statesOn = on;
    layout();
    if (onToggle) onToggle(on);
  }) : null;
  // What a key of this type does not have: a menu has no double press, hold, release, repeat or states, and neither has a key with states.
  function layout() {
    const popup = isPopup();
    if (popup) ensureMenu();
    menuHost.hidden = !popup;
    for (const c of [...dblCells, ...(trig ? trig.cells : [])]) c.hidden = popup || statesOn;
    if (tog) { tog.cells[0].hidden = popup; tog.cells[1].hidden = popup || !statesOn; }
  }

  const el = h("div", { class: "actform", style: "display:contents" },
    h("div", null, h("label", { class: "lab", for: id.type }, t("dp_on_press")), typeSel, hintHost),
    h("div", null, h("label", { class: "lab", for: id.value }, t("dp_insp_value")), valHost),
    menuHost,
    stp ? stp.el : null,
    run ? run.el : null,
    tog ? tog.cells : null,
    dblCells,
    trig ? trig.cells : null);
  if (tog) tog.apply();
  layout();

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
    if (stp) { out.actions = stp.value(); out.run = run.value(); }
    if (trig) Object.assign(out, trig.read());
    // Push to talk: the key's release is the end of the talk; leaving push to talk takes it away again.
    const rel = out.release || a.release;
    if (st.type === "discord" && g.ptt === true) out.release = { ...DISCORD_PTT_END };
    else if (rel && rel.type === "discord" && parseObj(rel.action).op === "ptt_end") out.release = { type: "none", action: "" };
    if (isPopup() && menuEd) {
      // a menu key: its items, and nothing a second press or a state would need
      out.action = "";
      out.menu = menuEd.value();
      out.double = { type: "none", action: "" };
      if (trig) Object.assign(out, { hold: { type: "none", action: "" }, release: { type: "none", action: "" }, repeat: { every: 0 } });
      if (tog) out.states = false;
      return out;
    }
    if (tog) {
      out.states = tog.read();
      if (out.states) {
        // a toggle key has no double press, hold, release or repeat
        out.double = { type: "none", action: "" };
        if (trig) Object.assign(out, { hold: { type: "none", action: "" }, release: { type: "none", action: "" }, repeat: { every: 0 } });
      }
    }
    return out;
  }

  return { el, value: read };
}

/** The types a state may not have (core/devices/displaypad/pages.py STATE_FORBIDDEN): the live keys and the menu. */
const stateExclude = ["clock", "pc_info", "timer", "stopwatch", "counter", "status", "weather", "calendar", "countdown", "popup"];
const MAX_STATES = 8;

/** The states of a key (core/key_steps.py): the "Several states" switch with its help, then state 1 (the key's own
 *  action and picture, a name only) and the others, each with a name, an action, its own steps and its picture.
 *  `mode(on)` hides what a key with states does not have. The 4.1.2 toggle {type, action, image?} reads as two
 *  states. read() -> the list of states (states[0] only {name?}) while on, else false. */
function stateRows(a, ctx, exclude, statePicture, touch, mode) {
  let list = Array.isArray(a.states) && a.states.length >= 2 ? a.states : null;
  if (!list && a.toggle && typeof a.toggle === "object" && typeof a.toggle.type === "string") list = [{}, a.toggle];
  const stored = (list || []).filter((x) => x && typeof x === "object");
  const mk = (x, n) => {
    const o = { name: typeof x.name === "string" ? x.name : "", image: typeof x.image === "string" && x.image ? x.image : null };
    if (n > 0) { Object.assign(o, { type: x.type || "none", value: x.action || "", target: x.target });
      o.sl = stepList(ctx, { steps: x.actions, onChange: touch, idPrefix: "ins-st" + n + "-step" }); }
    return o;
  };
  const sts = stored.length >= 2 ? stored.map(mk) : [mk({}, 0), mk({}, 1)];
  let on = stored.length >= 2;
  const box = h("input", { type: "checkbox", id: "ins-states", role: "switch" });
  box.checked = on;
  const host = h("div", { class: "wide statelist" });
  const addBtn = h("button", { class: "btn", type: "button", onclick: () => { sts.push(mk({}, sts.length)); build(); touch(); } }, t("dp_state_add"));

  function stateRow(o, n) {
    // a visible field: as "plain" it looked like grey text, nobody saw it could be typed into
    const nameIn = h("input", { class: "field", type: "text", maxlength: 40, value: o.name, placeholder: t("dp_state_name_ph"), style: "flex:1;min-width:8rem",
      "aria-label": t("dp_state_name") + " " + t("dp_state_n", { n: n + 1 }) });
    nameIn.addEventListener("input", () => { o.name = nameIn.value; touch(); });
    const head = h("div", { class: "inline-row" }, h("strong", null, t("dp_state_n", { n: n + 1 })), nameIn,
      n >= 2 ? h("button", { class: "btn", type: "button", title: t("dp_state_remove"), "aria-label": t("dp_state_remove"),
        onclick: () => { sts.splice(n, 1); build(); touch(); } }, "\u00d7") : null);
    if (n === 0) return h("div", { class: "staterow" }, head, h("p", { class: "help", style: "margin:2px 0 0" }, t("dp_state_own")));
    let ed;
    const valHost = h("div");
    const sel = makeTypeSelect(ctx, "ins-st" + n + "-type", o.type, () => { o.type = sel.value; o.value = ""; o.target = undefined; buildVal(); touch(); },
      t("dp_insp_action"), { exclude });
    function buildVal() {
      clear(valHost);
      ed = makeValueEditor({ get types() { return ctx.types; }, get pages() { return ctx.pages; }, newPage: false, onPicture: null },
        o.type, o.value, o.target ?? o.value, () => { const g = ed.get(); o.value = g.value; o.target = g.target; touch(); }, "ins-st" + n + "-val", true);
      valHost.append(ed.el);
      o.get = () => ed.get();
    }
    buildVal();
    const parts = [head, h("div", { class: "grid2" },
      h("div", null, h("label", { class: "lab", for: "ins-st" + n + "-type" }, t("dp_on_press")), sel),
      h("div", null, h("span", { class: "lab" }, t("dp_insp_value")), valHost)), o.sl.el];
    if (statePicture) parts.push(pictureRow(o, n));
    return h("div", { class: "staterow" }, parts);
  }

  function pictureRow(o, n) {
    const thumb = h("div", { class: "thumb" });
    const show = async () => {
      clear(thumb);
      const url = o.image ? await statePicture.url(o.image) : null;
      if (url && thumb.isConnected) thumb.append(h("img", { src: url, alt: "" }));
    };
    const row = h("div", { class: "wide" }, h("span", { class: "lab" }, t("dp_state_image")),
      h("div", { class: "picrow" }, h("div", { class: "thumbcol" }, thumb), h("div", { class: "picbtns" },
        h("button", { class: "btn", type: "button", onclick: async () => {
          const p = await statePicture.pick(n, o.image);
          if (p) { o.image = p; touch(); show(); }
        } }, t("dp_insp_pick_image")),
        statePicture.library ? h("button", { class: "btn", type: "button", onclick: async () => {
          const p = await statePicture.library(n, o.image);
          if (p) { o.image = p; touch(); show(); }
        } }, t("dp_insp_from_library")) : null,
        statePicture.design ? h("button", { class: "btn", type: "button", onclick: async () => {
          const p = await statePicture.design(n, o.image);
          if (p) { o.image = p; touch(); show(); }
        } }, t("kd_open")) : null,
        h("button", { class: "btn", type: "button", onclick: () => { o.image = null; touch(); show(); } }, t("dp_insp_clear")))));
    queueMicrotask(show);
    return row;
  }

  function build() {
    clear(host);
    sts.forEach((o, n) => host.append(stateRow(o, n)));
    host.append(h("div", { class: "inline-row" }, addBtn));
    addBtn.disabled = sts.length >= MAX_STATES;
  }
  build();
  function apply() { host.hidden = !on; mode(on); }
  box.addEventListener("change", () => { on = box.checked; apply(); touch(); });
  const cells = [
    h("div", { class: "wide" }, h("label", { class: "check" }, box, h("span", null, t("dp_states_key"))),
      h("p", { class: "help", style: "margin:4px 0 0" }, t("dp_states_help"))),
    host,
  ];
  return {
    cells,
    apply,
    read: () => {
      if (!on) return false;
      return sts.map((o, n) => {
        const out = {};
        if (o.name) out.name = o.name;
        if (n === 0) return out;
        const g = o.get ? o.get() : { value: o.value };
        out.type = o.type; out.action = o.type === "none" ? "" : g.value;
        if (o.type === "page" && g.target !== undefined) out.target = g.target;
        const acts = o.sl.value();
        if (acts.length) out.actions = acts;
        if (o.image) out.image = o.image;
        return out;
      });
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
      h("div", { style: "margin-top:8px" }, h("label", { class: "lab", for: "ins-hms" }, t("dp_hold_ms")), ms)),   // above its field, as everywhere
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
