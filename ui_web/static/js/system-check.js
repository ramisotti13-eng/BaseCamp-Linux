// The system check (core/system_check.py): which outside programs are missing, the one start window,
// the hint under a key's action type, the toast when a key lacks its program, and the job toasts.
// Nothing here runs on a phone: system.* is pc_only (core/remote/policy.py).
//
// The start window comes at most once per start, after the window is shown, never on a key editing
// page, and only for what the core puts in `prompt` (missing and needed by something set up, not
// dismissed). "Später" keeps it away for 7 days, "Nicht mehr fragen" for good; Escape is "Später".
// With the feature "system_check" switched off (Settings > Features) there is no start window, no hint
// under a key and no toast; Settings > System still shows the report.
// On Windows the core checks other things (core/platform/syscheck_items.py): the window shows only
// notices there ("hid", "mountain") with Later and Don't ask again, and a key of a function that comes
// later says "not available yet on Windows" (missing tool "later").
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, toast, modal } from "./ui.js";
import * as shell from "./shell-state.js";
import * as features from "./features.js";

let report = null;
let loading = null;
const subs = new Set();

export const state = () => report;
export function onChange(fn) { subs.add(fn); return () => subs.delete(fn); }
function set(r) {
  report = r;
  subs.forEach((fn) => { try { fn(r); } catch (e) { console.error(e); } });
}

/** The last report, asked once (or again with `force`). Null on a phone. */
export function load(force) {
  if (bc.remote) return Promise.resolve(null);
  if (report && !force) return Promise.resolve(report);
  if (!loading) {
    loading = bc.call("system.check").then((r) => { loading = null; if (r && r.ok) set(r); return report; },
      () => { loading = null; return report; });
  }
  return loading;
}

export const toolRow = (id) => (report && Array.isArray(report.tools) ? report.tools.find((x) => x.id === id) : null);
export const toolName = (id) => { const r = toolRow(id); return r ? r.name : id; };
export const featureLabel = (f) => t("sys_feat_" + f);
export const jobRunning = () => !!(report && report.job && report.job.state === "running");
/** A job of Mountain's Base Camp (Windows: stop it, give it back). */
export const isMountainJob = (job) => !!(job && (job.kind === "mountain_stop" || job.kind === "mountain_restore"));

/** The feature of a key action, as core/system_check.py feature_of() says. */
export function featureOf(type, value) {
  const v = String(value || "").trim();
  if (type === "now_playing" || type === "spotify") return type;
  if (type === "openrgb" && v) return type;
  if (!v) return null;
  if (type === "keypress" || type === "text") return type;
  if (type === "url" || type === "folder") return "open";
  if (type === "status") {
    let kind = v;
    if (v.startsWith("{")) { try { kind = String((JSON.parse(v) || {}).kind || ""); } catch (_e) { kind = ""; } }
    if (kind === "mic_mute" || kind === "speaker_mute") return "status_audio";
    if (kind === "caps_lock" || kind === "num_lock") return "status_lock";
  }
  return null;
}

/** The ids of the tools a key action lacks. */
export function missingFor(type, value) {
  const f = featureOf(type, value);
  const m = f && report && report.missing ? report.missing[f] : null;
  return Array.isArray(m) ? m : [];
}

/** Under a key's action type: "needs xdotool, not installed" and a small install link. Null when
 *  nothing is missing. The action stays selectable. */
export function hint(type, value) {
  if (!features.on("system_check")) return null;
  const miss = missingFor(type, value);
  if (!miss.length) return null;
  const id = miss[0];
  if (id === "later") {        // a function this system does not have yet (Windows until W2)
    return h("div", { class: "help syshint", role: "note" },
      h("span", { class: "dot bad", "aria-hidden": "true" }),
      h("span", null, t("sys_later")),
      h("a", { href: "#/settings/system", class: "syslink" }, t("sys_hint_details")));
  }
  const row = toolRow(id);
  const can = !!(row && row.can_install) && !jobRunning();
  const server = !!(row && row.missing_what === "server");
  return h("div", { class: "help syshint", role: "note" },
    h("span", { class: "dot bad", "aria-hidden": "true" }),
    h("span", null, server ? t("sys_hint_server") : t("sys_hint_needs", { tool: toolName(id) })),
    h("a", { href: "#/settings/system", class: "syslink",
      onclick: can ? (e) => { e.preventDefault(); install([id]); } : null }, can ? t("sys_install") : t("sys_hint_details")));
}

/** The wording of a refused system.* command. */
export function errText(r) {
  switch (r && r.code) {
    case "immutable": return t("sys_err_immutable");
    case "no_pkexec": return t("sys_no_pkexec");
    case "unknown_distro": return t("sys_unknown_distro");
    case "no_package_manager": return t("sys_unknown_distro");
    case "busy": return t("sys_err_busy");
    case "no_daemon": return t("sys_daemon_missing");
    case "no_package": return t("sys_err_no_package");
    case "demo": return t("sys_mountain_err_demo");
    default: return t("ui_error", { err: (r && r.error) || "?" });
  }
}

async function run(cmd, params) {
  const r = await bc.call(cmd, params || {});
  if (!r || !r.ok) { toast(errText(r), "err"); return r; }
  if (r.nothing) load(true);
  return r;
}
export const install = (ids) => run("system.install", { tools: ids });
export const installRule = () => run("system.install_udev_rule");
export const setupDaemon = () => run("system.setup_daemon");
/** Windows: stop Mountain's Base Camp, or give it back. Each asks Windows for administrator rights
 *  (the UAC prompt, in an elevated helper of the core); the outcome comes as system.job. */
export const mountainStop = () => run("system.mountain_stop");
export const mountainRestore = () => run("system.mountain_restore");

/** Copy `text` to the clipboard (the page may not have the clipboard API in the window). */
export async function copy(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) { await navigator.clipboard.writeText(text); return true; }
  } catch (_e) { /* the fallback below */ }
  const ta = h("textarea", { style: "position:fixed;left:-9999px;top:0", readonly: true });
  ta.value = text;
  document.body.append(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (_e) { ok = false; }
  ta.remove();
  return ok;
}

/** A command to copy: the text, selectable, and a Copy button. */
export function commandBox(cmd) {
  const btn = h("button", { class: "btn", type: "button", onclick: async () => {
    toast(t((await copy(cmd)) ? "sys_copied" : "sys_copy_failed"), "ok");
  } }, t("sys_copy"));
  return h("div", { class: "syscmd" }, h("code", null, cmd), btn);
}

// ── the start window ─────────────────────────────────────────────────────────

// Pages where a key or a macro is being edited: the window waits until the user leaves them.
const QUIET = /^(displaypad\/(keys|pads)|macropad\/keys|everest_max\/(keys|macro)|makalu\/(buttons|macro)|settings\/macros)$/;
const here = () => location.hash.replace(/^#\/?/, "");

// Notices of the system itself (Windows: the device library, Mountain's service): nothing to install.
const NOTICES = ["hid", "mountain"];

/** The lines of the window: [{id, name, text}] for the ids in `ids`. */
function lines(r, ids) {
  return ids.map((id) => {
    if (id === "hid") return { id, name: "hidapi", text: t("sys_win_hid") };
    if (id === "mountain") return { id, name: "Mountain Base Camp", text: t("sys_win_mountain") };
    if (id === "udev") return { id, name: "99-mountain.rules", text: t(r.udev && r.udev.status === "outdated" ? "sys_win_udev_outdated" : "sys_win_udev_missing") };
    const row = (r.tools || []).find((x) => x.id === id) || { name: id, needed_by: [] };
    return { id, name: row.name, text: row.name + ": " + (row.needed_by || []).map(featureLabel).join(", ") };
  });
}

/** The commands to copy when the app cannot install them itself. */
function commands(r, ids) {
  const out = [];
  for (const id of ids) {
    if (NOTICES.includes(id)) continue;
    const cmd = id === "udev" ? (r.udev && !r.udev.can_install ? r.udev.command : null)
      : (((r.tools || []).find((x) => x.id === id) || {}).can_install ? null : ((r.tools || []).find((x) => x.id === id) || {}).command);
    if (cmd && !out.includes(cmd)) out.push(cmd);
  }
  return out;
}

/** The one window: what is missing, what each is for, Installieren / Später / Nicht mehr fragen.
 *  `preview`: the development check (?check=syscheck), which changes nothing when closed. */
export function showWindow(r, ids, preview) {
  const rows = lines(r, ids);
  const cmds = commands(r, ids);
  // Only notices (Windows): no install button, no password, no command; Later and Don't ask again.
  const onlyNotes = ids.every((id) => NOTICES.includes(id));
  const can = !cmds.length && !ids.some((id) => NOTICES.includes(id));
  const body = h("div", { class: "syswin" },
    onlyNotes ? null : h("p", null, t("sys_win_intro")),
    h("ul", { class: "syslist" }, rows.map((x) => h("li", null, x.text))),
    can ? h("p", { class: "help" }, t("sys_win_password"))
      : cmds.length ? h("div", null, h("p", { class: "help" }, t("sys_win_copy_hint")), cmds.map(commandBox)) : null);
  modal({
    title: t(onlyNotes ? "sys_win_note_title" : "sys_win_title"),
    body,
    buttons: (close) => [
      h("button", { class: "btn", type: "button", onclick: () => close("never") }, t("sys_win_never")),
      h("button", { class: "btn", type: "button", onclick: () => close("later") }, t("sys_win_later")),
      can ? h("button", { class: "btn primary", type: "button", onclick: () => close("install") }, t("sys_install")) : null,
    ],
    onClose: (result) => {
      if (preview) return;
      if (result === "install") install(ids);
      else bc.call("system.dismiss", { tools: ids, mode: result === "never" ? "never" : "later" });
    },
  });
  const first = document.querySelector(".syswin") && document.querySelector(".syswin").closest(".dialog");
  const b = first && (first.querySelector(".btn.primary") || first.querySelector(".actions .btn:last-child"));
  if (b) b.focus();
}

let asked = false;
let timer = null;
function schedule(ms) {
  if (asked || timer) return;
  timer = setTimeout(ask, ms);
}
async function ask() {
  timer = null;
  if (asked || !shell.state.visible) return;           // shell.onChange calls again when shown
  if (!features.on("system_check")) return;            // switched off: asked again only after a switch on
  if (QUIET.test(here())) return;                       // hashchange calls again
  if (document.querySelector(".scrim")) { schedule(5000); return; }
  asked = true;
  const r = await bc.call("system.check", { startup: true });
  if (!r || !r.ok) return;
  set(r);
  if (Array.isArray(r.prompt) && r.prompt.length) showWindow(r, r.prompt);
}

/** The development check: the window with what is missing and needed now, whatever was dismissed. */
export async function preview() {
  const r = await load(true);
  if (!r) return;
  const ids = (r.tools || []).filter((x) => !x.present && x.needed_by && x.needed_by.length).map((x) => x.id);
  if (r.udev && r.udev.status !== "current") ids.push("udev");
  for (const id of NOTICES) if (r[id] && r[id].notice) ids.push(id);
  if (ids.length) showWindow(r, ids, true);
}

// ── events ───────────────────────────────────────────────────────────────────

/** The reason of a failed Mountain job, in words where there are some. */
function mountainReason(p) {
  switch (p.code) {
    case "processes_left": case "still_running": return t("sys_mountain_err_left");
    case "timeout": return t("sys_mountain_err_timeout");
    case "no_service": return t("sys_mountain_err_no_service");
    default: return p.message ? p.code + " (" + p.message + ")" : p.code || "?";
  }
}

function mountainToast(p) {
  const stop = p.kind === "mountain_stop";
  if (p.state === "running") { toast(t("sys_mountain_job_running"), "ok", { ms: 8000 }); return; }
  if (p.state === "cancelled") { toast(t("sys_mountain_cancelled"), "err", { ms: 8000 }); return; }
  if (p.state === "failed") {
    toast(t(stop ? "sys_mountain_stop_failed" : "sys_mountain_restore_failed", { err: mountainReason(p) }), "err", { ms: 10000 });
    return;
  }
  toast(t(stop ? "sys_mountain_stopped" : "sys_mountain_restored"), "ok", { ms: 8000 });
}

function jobToast(p) {
  if (!p || !p.state) return;
  if (isMountainJob(p)) { mountainToast(p); return; }
  if (p.state === "running") { toast(t("sys_job_running"), "ok", { ms: 8000 }); return; }
  if (p.state === "cancelled") { toast(t("sys_job_cancelled"), "err"); return; }
  if (p.state === "failed") { toast(t("sys_job_failed", { err: p.message || p.code || "?" }), "err", { ms: 10000 }); return; }
  const tools = p.tools || [];
  if (p.kind === "daemon") toast(t("sys_job_daemon_done"), "ok", { ms: 8000 });
  else if (tools.includes("udev")) toast(t("sys_udev_replug"), "ok", { ms: 12000 });
  else toast(t("sys_job_done"), "ok");
}

let started = false;
/** Called once by app.js on the PC: follows the core and asks once for the start window. */
export function start() {
  if (bc.remote || started) return;
  started = true;
  bc.on("system.changed", (_t, p) => { if (p && Array.isArray(p.tools)) set({ ...p, ok: true, prompt: [] }); });
  bc.on("system.job", (_t, p) => {
    if (report) set({ ...report, job: p });
    jobToast(p);
  });
  // A key whose program is missing: the core says it once per tool and run.
  bc.on("system.tool_missing", (_t, p) => {
    if (!features.on("system_check")) return;
    const opts = { ms: 8000, action: { label: t("sys_toast_open"), fn: () => { location.hash = "#/settings/system"; } } };
    // A function this system does not have yet (Windows until W2): no program to name.
    if (p && p.later) { toast(t("sys_toast_later", { feature: featureLabel(p.feature) }), "err", opts); return; }
    toast(t("sys_toast_missing", { tool: (p && p.name) || "?" }), "err", opts);
  });
  const kick = () => schedule(1500);
  shell.onChange(kick);
  window.addEventListener("hashchange", kick);
  kick();
  load();
}
