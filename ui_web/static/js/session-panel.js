// The body of the session lighting panel (core/session_lighting.py): dim or switch off while locked or idle.
// Shared by Settings > General (all devices) and the device pages (`opts.device` limits it to one device).
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear, toast } from "./ui.js";
import { rangeRow } from "./rgbkit.js";
import { errText } from "./screens/set-common.js";

const SL_DEVS = ["everest_max", "everest60", "makalu", "macropad", "displaypad", "openrgb"];
const DEV_NAMES = { everest_max: "Everest Max", everest60: "Everest 60", makalu: "Makalu", macropad: "MacroPad", displaypad: "DisplayPad" };
const SL_WHY = { "not connected": "sl_why_not_connected", "key effects are saved to the keyboard": "sl_why_key_effects",
  "this effect has no brightness": "sl_why_no_brightness", "the lighting is off already": "sl_why_off",
  "no custom colours saved": "sl_why_no_colours" };

const check = (label, checked, fn) => {
  const box = h("input", { type: "checkbox", checked });
  box.addEventListener("change", () => fn(box.checked, box));
  return h("label", { class: "check" }, box, h("span", null, label));
};

// `scope` is the caller's makeScope(). Returns the host element and the loader (call it when the panel is shown).
export function sessionLighting(scope, opts = {}) {
  const device = opts.device || null;
  const devs = device ? [device] : SL_DEVS;
  const slHost = h("div", { id: "sl-body" });
  const SL = { settings: null, status: null };
  const slWhy = (why) => t(SL_WHY[why] || "sl_why_other");
  async function slSave(patch) {
    const r = await bc.call("session_lighting.set", patch);
    if (!scope.alive) return;
    if (!r.ok) { toast(errText(r), "err"); return; }
    SL.settings = r.settings; SL.status = r.status;
    drawSL();
    toast(t("settings_saved"), "ok");
  }
  function slModeSelect(id, mode, onPick) {
    const sel = h("select", { class: "field", id, "aria-label": t("sl_title") },
      ["nothing", "dim", "off"].map((m) => h("option", { value: m }, t("sl_mode_" + m))));
    sel.value = mode;
    sel.addEventListener("change", () => onPick(sel.value));
    return sel;
  }
  function slPercent(id, pct, onPick) {
    const r = rangeRow(id, pct, { min: 5, max: 90, step: 5, fmt: (v) => t("sl_percent", { pct: v }), onChange: onPick });
    return h("div", { style: "margin-top:10px" }, r.el);
  }
  // The label of a device: its plain name on a device page, the long list label in the gear page.
  // Only the backlight of the DisplayPad is dimmed, so its box says so.
  const devLabel = (d) => (device && d !== "displaypad" ? (DEV_NAMES[d] || t("sl_dev_" + d)) : t("sl_dev_" + d));
  function drawSL() {
    clear(slHost);
    const st = SL.settings, status = SL.status || {};
    if (!st) return;
    const on = st.enabled;
    const notes = [];
    const lockOk = status.lock_watching !== false;
    const idleOk = status.idle_available !== false;
    const lock = h("div", { style: "margin-top:16px" },
      h("label", { class: "lab", for: "sl-lock-mode" }, t("sl_lock")),
      slModeSelect("sl-lock-mode", st.lock.mode, (mode) => slSave({ lock: { mode } })),
      st.lock.mode === "dim" ? slPercent("sl-lock-pct", st.lock.percent, (percent) => slSave({ lock: { percent } })) : null);
    const minutes = h("input", { type: "number", class: "field", id: "sl-idle-min", min: 0, max: 1440, value: st.idle.minutes,
      "aria-label": t("sl_minutes"), disabled: !idleOk });
    minutes.addEventListener("change", () => slSave({ idle: { minutes: Number(minutes.value) || 0 } }));
    const idle = h("div", { style: "margin-top:16px" },
      h("label", { class: "lab", for: "sl-idle-mode" }, t("sl_idle")),
      (() => { const m = slModeSelect("sl-idle-mode", st.idle.mode, (mode) => slSave({ idle: { mode } })); m.disabled = !idleOk; return m; })(),
      h("label", { class: "lab", for: "sl-idle-min", style: "margin-top:10px" }, t("sl_minutes")), minutes,
      st.idle.mode === "dim" ? slPercent("sl-idle-pct", st.idle.percent, (percent) => slSave({ idle: { percent } })) : null);
    if (on && !lockOk && st.lock.mode !== "nothing") notes.push(h("p", { class: "msg err", id: "sl-lock-missing" }, t("sl_lock_missing")));
    if (!idleOk) notes.push(h("p", { class: "help", id: "sl-idle-missing" }, t("sl_idle_missing")));
    const box = h("div", { class: "checks", id: "sl-devices", style: "margin-top:16px" },
      device ? null : h("span", { class: "lab" }, t("sl_devices")),
      devs.map((d) => check(device ? t("dfp_takes_part", { name: devLabel(d) }) : devLabel(d), !!st.devices[d], (v) => slSave({ devices: { [d]: v } }))),
      device === "makalu" ? h("p", { class: "help", id: "sl-makalu-flash" }, t("dfp_makalu_flash")) : null);
    const lines = devs.map((d) => {
      const x = (status.devices || {})[d] || {};
      if (x.state === "dimmed") return h("div", { class: "help" }, devLabel(d) + ": " + t("sl_state_dimmed"));
      if (x.state === "skipped") return h("div", { class: "help" }, devLabel(d) + ": " + t("sl_state_left", { why: slWhy(x.reason) }));
      return null;
    }).filter(Boolean);
    const body = h("div", { id: "sl-settings", style: on ? "" : "opacity:.55" }, lock, idle, notes, box, lines.length && on ? h("div", { id: "sl-state", style: "margin-top:12px" }, lines) : null);
    for (const el of body.querySelectorAll("input,select")) el.disabled = el.disabled || !on;
    slHost.append(h("p", { class: "help", style: "margin:14px 0" }, t("sl_hint")),
      check(t("sl_enable"), on, (v) => slSave({ enabled: v })), body);
  }
  async function load() {
    const r = await bc.call("session_lighting.get");
    if (!scope.alive || !r.ok) return;
    SL.settings = r.settings; SL.status = r.status;
    drawSL();
  }
  // Every set publishes the settings: a redraw waits while a field of the panel is being used.
  const busy = () => { const a = document.activeElement;
    return !!a && slHost.contains(a) && (a.type === "text" || a.type === "number" || a.tagName === "SELECT" || a.type === "range"); };
  let deferred = false;
  slHost.addEventListener("focusout", () => setTimeout(() => { if (scope.alive && deferred && !busy()) { deferred = false; drawSL(); } }, 0));
  scope.on("session_lighting.changed", (_t, p) => { if (p && p.settings && SL.settings) { SL.settings = p.settings; if (busy()) deferred = true; else drawSL(); } });
  scope.on("session_lighting.state", (_t, p) => { if (p && p.status && SL.settings) { SL.status = p.status; drawSL(); } });
  return { host: slHost, load };
}
