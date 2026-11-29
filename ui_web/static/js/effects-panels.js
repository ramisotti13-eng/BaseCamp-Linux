// The body of the lighting effects page (core/lighting_effects.py): notifications make the lighting blink, the lighting
// follows the music. Only the devices' live writes; the Makalu is left out (its lighting command
// always saves to the mouse), the Everest 60 is too slow for the music; the Everest Max uses its live stream.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear, toast } from "./ui.js";
import { colorInput } from "./colorpicker.js";
import { rangeRow } from "./rgbkit.js";
import { panel, iconBtn, errText, withId } from "./screens/set-common.js";
import { ruleDevicePatch } from "./feature-pages.js";

const DEVS = ["everest_max", "everest60", "macropad", "displaypad", "openrgb"];
const MUSIC_DEVS = ["everest_max", "macropad", "displaypad", "openrgb"];
const DEV_NAMES = { everest_max: "Everest Max", everest60: "Everest 60", macropad: "MacroPad", displaypad: "DisplayPad" };
const devName = (d) => DEV_NAMES[d] || t("fx_dev_" + d);
const WHY = { "not connected": "fx_why_not_connected", "key effects are saved to the keyboard": "fx_why_key_effects",
  "no lighting saved": "fx_why_no_lighting", "the lighting is off already": "fx_why_off",
  "this effect has no brightness": "fx_why_no_brightness", "the backlight is off": "fx_why_backlight_off",
  "OpenRGB is not reachable": "fx_why_openrgb", "no stream": "fx_why_no_stream" };
const why = (r) => t(WHY[r] || "fx_why_other");
const KEY_FX = ["off", "spectrum", "spectrum_center", "bass", "wave", "ripple", "sparks", "hue"];
const copy = (x) => JSON.parse(JSON.stringify(x));

// `scope` is the caller's makeScope(); `opts.device` limits the body to one device (its own page).
export async function mountEffects(main, scope, opts = {}) {
  const device = opts.device || null;
  const me = scope;
  const S = { settings: null, status: null, devices: null, sources: null, names: {} };
  let devicesAt = 0;
  const notifyHost = h("div", { id: "fx-notify-body" });
  const musicHost = h("div", { id: "fx-music-body" });
  main.append(withId("fx-notify", panel(t("fx_notify_title"), notifyHost)),
    withId("fx-music", panel(t("fx_music_title"), musicHost)));

  const check = (label, checked, fn, attrs = {}) => {
    const box = h("input", { type: "checkbox", checked, ...attrs });
    box.addEventListener("change", () => fn(box.checked));
    return h("label", { class: "check" }, box, h("span", null, label));
  };

  async function save(patch) {
    const r = await bc.call("lighting_effects.set", patch);
    if (!me.alive) return false;
    if (!r.ok) { toast(errText(r), "err"); return false; }
    S.settings = r.settings; S.status = r.status; if (r.devices) S.devices = r.devices;
    draw();
    toast(t("settings_saved"), "ok");
    return true;
  }
  const saveRules = (rules) => save({ notify: { rules } });

  function chip(text, warn, on) {
    return h("div", { class: "status", role: "status", style: "margin-top:12px" },
      h("span", { class: "chip" + (warn ? " warn" : "") },
        h("span", { class: "dot " + (on ? "ok" : warn ? "bad" : "off"), "aria-hidden": "true" }), text));
  }

  function deviceLines(wanted) {
    const st = (S.status && S.status.devices) || {};
    return wanted.map((d) => {
      const x = st[d] || {};
      return x.state === "skipped" ? h("div", { class: "help" }, devName(d) + ": " + t("fx_state_left", { why: why(x.reason) })) : null;
    }).filter(Boolean);
  }

  // ── notifications ────────────────────────────────────────────────────────
  function ruleCard(rules, i) {
    const r = rules[i];
    const label = t("fx_rule_n", { n: i + 1 });
    const app = h("input", { class: "field", type: "text", list: "fx-seen-apps", autocomplete: "off", spellcheck: "false",
      maxlength: 100, value: r.app, placeholder: t("fx_app_ph"), "aria-label": label + ": " + t("fx_app") });
    app.addEventListener("change", () => { const n = copy(rules); n[i].app = app.value.trim(); saveRules(n); });
    const color = colorInput({ class: "colorin", value: r.color, "aria-label": label + ": " + t("fx_color") });
    color.addEventListener("change", () => { const n = copy(rules); n[i].color = color.value; saveRules(n); });
    const pattern = h("select", { class: "field", "aria-label": label + ": " + t("fx_pattern") },
      ["blink2", "pulse3"].map((p) => h("option", { value: p }, t("fx_pattern_" + p))));
    pattern.value = r.pattern;
    pattern.addEventListener("change", () => { const n = copy(rules); n[i].pattern = pattern.value; saveRules(n); });
    const urgency = h("select", { class: "field", "aria-label": label + ": " + t("fx_urgency") },
      ["any", "critical"].map((u) => h("option", { value: u }, t("fx_urgency_" + u))));
    urgency.value = r.urgency;
    urgency.addEventListener("change", () => { const n = copy(rules); n[i].urgency = urgency.value; saveRules(n); });
    const devs = h("div", { class: "checks", role: "group", "aria-label": label + ": " + t("fx_devices"),
      style: "display:flex;flex-wrap:wrap;column-gap:22px" },
      DEVS.map((d) => check(devName(d), !!r.devices[d], (v) => { const n = copy(rules); n[i].devices[d] = v; saveRules(n); })));
    const testBtn = h("button", { class: "btn", type: "button" }, t("fx_test"));
    testBtn.addEventListener("click", async () => {
      const res = await bc.call("lighting_effects.test", { rule: i });
      if (!me.alive) return;
      if (!res.ok) toast(res.code === "locked" ? t("fx_test_locked") : errText(res), "err");
    });
    const del = iconBtn("trash", t("fx_rule_delete"), () => { const n = copy(rules); n.splice(i, 1); saveRules(n); });
    return h("div", { class: "fx-rule", style: "border-top:1px solid var(--line);padding:12px 0;margin-top:8px" },
      h("div", { style: "display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end" },
        h("div", { style: "flex:1 1 180px;min-width:0" }, h("span", { class: "lab" }, t("fx_app")), app),
        h("div", null, h("span", { class: "lab" }, t("fx_color")), color),
        h("div", { style: "flex:1 1 160px;min-width:0" }, h("span", { class: "lab" }, t("fx_pattern")), pattern),
        h("div", { style: "flex:1 1 160px;min-width:0" }, h("span", { class: "lab" }, t("fx_urgency")), urgency),
        del),
      devs, h("div", { class: "actions", style: "margin-top:6px" }, testBtn));
  }

  // A device page: one compact row per rule, the rule editor stays under All devices.
  function ruleRow(rules, i) {
    const r = rules[i];
    const swatch = h("span", { class: "fx-swatch", "aria-hidden": "true",
      style: "display:inline-block;width:16px;height:16px;border-radius:50%;border:1px solid var(--line);flex:none" });
    swatch.style.background = r.color;
    const box = check(t("dfp_rule_blinks", { name: devName(device) }), !!(r.devices || {})[device],
      (v) => saveRules(ruleDevicePatch(rules, i, device, v)));
    return h("div", { class: "fx-rule", style: "border-top:1px solid var(--line);padding:10px 0;margin-top:8px" },
      h("div", { style: "display:flex;flex-wrap:wrap;gap:10px;align-items:center" },
        h("span", { class: "lab", style: "margin:0" }, t("fx_rule_n", { n: i + 1 })),
        h("span", null, r.app === "*" ? t("fx_any_app") : r.app || t("fx_no_app")), swatch, box));
  }

  function drawNotify() {
    clear(notifyHost);
    const n = S.settings.notify, st = (S.status && S.status.notify) || {};
    const on = n.enabled;
    const parts = [];
    if (on) {
      const w = st.watcher || "off";
      parts.push(chip(t("fx_watch_" + w), w === "refused" || w === "unavailable" || w === "unsupported", w === "watching"));
    }
    const quiet = n.quiet;
    const from = h("input", { class: "field", type: "time", id: "fx-quiet-from", value: quiet.from, "aria-label": t("fx_quiet_from") });
    const to = h("input", { class: "field", type: "time", id: "fx-quiet-to", value: quiet.to, "aria-label": t("fx_quiet_to") });
    from.addEventListener("change", () => save({ notify: { quiet: { from: from.value } } }));
    to.addEventListener("change", () => save({ notify: { quiet: { to: to.value } } }));
    const seen = (st.seen || []);
    const rules = n.rules || [];
    // The head both pages share: Do not disturb and the quiet hours.
    const head = [h("div", { class: "checks", style: "margin-top:12px" },
        check(t("fx_dnd"), n.dnd, (v) => save({ notify: { dnd: v } })),
        check(t("fx_quiet"), quiet.enabled, (v) => save({ notify: { quiet: { enabled: v } } }))),
      quiet.enabled ? h("div", { class: "grid2" },
        h("div", null, h("label", { class: "lab", for: "fx-quiet-from" }, t("fx_quiet_from")), from),
        h("div", null, h("label", { class: "lab", for: "fx-quiet-to" }, t("fx_quiet_to")), to)) : null,
      h("div", { class: "lab", style: "margin-top:16px" }, t("fx_rules")),
      rules.length ? null : h("p", { class: "help", id: "fx-no-rules" }, t("fx_rules_none"))];
    // Only the rules and the foot differ: the rule editor lives under All devices.
    let middle, foot;
    if (device) {
      middle = [rules.map((_r, i) => ruleRow(rules, i)), h("p", { class: "help" }, t("dfp_rules_edit"))];
      foot = [deviceLines([device])];
    } else {
      const list = h("datalist", { id: "fx-seen-apps" }, h("option", { value: "*" }, t("fx_any_app")), seen.map((a) => h("option", { value: a })));
      const addBtn = h("button", { class: "btn", type: "button", id: "fx-rule-add", disabled: rules.length >= 20 }, t("fx_rule_add"));
      addBtn.addEventListener("click", () => saveRules(copy(rules).concat([{ app: seen[0] || "", color: "#ff8800", pattern: "blink2", urgency: "any",
        devices: { everest_max: true, everest60: true, macropad: true, displaypad: false, openrgb: false } }])));
      middle = [rules.map((_r, i) => ruleCard(rules, i)), list, h("div", { class: "actions" }, addBtn),
        seen.length ? h("p", { class: "help", id: "fx-seen" }, t("fx_seen", { apps: seen.join(", ") })) : h("p", { class: "help", id: "fx-seen" }, t("fx_seen_none"))];
      foot = [h("p", { class: "help" }, t("fx_notify_devices_note")), deviceLines(DEVS)];
    }
    const body = h("div", { id: "fx-notify-settings", style: on ? "" : "opacity:.55" }, head, middle, foot);
    for (const x of body.querySelectorAll("input,select,button")) x.disabled = x.disabled || !on;
    notifyHost.append(h("p", { class: "help", style: "margin:14px 0" }, t("fx_notify_help")),
      check(t("fx_notify_enable"), on, (v) => save({ notify: { enabled: v } }), { id: "fx-notify-on" }), ...parts, body);
  }

  // ── music ────────────────────────────────────────────────────────────────
  async function loadSources() {
    const r = await bc.call("lighting_effects.sources");
    if (!me.alive) return;
    S.sources = r && r.ok ? r.sources || [] : null;
    for (const x of S.sources || []) S.names[x.name] = srcLabel(x);
    draw();
  }

  // An output's description is "Monitor of <name>": the group already says it.
  const srcLabel = (x) => (x.kind === "monitor" ? (x.description || "").replace(/^Monitor of /, "") : x.description) || x.name;

  function sourceSelect(m) {
    const list = S.sources || [];
    const opt = (x) => h("option", { value: x.name }, srcLabel(x));
    const outs = list.filter((x) => x.kind === "monitor"), ins = list.filter((x) => x.kind === "input");
    const known = !!S.sources;
    const gone = m.source && known && !list.some((x) => x.name === m.source);
    const unknown = m.source && !known;
    const sel = h("select", { class: "field", id: "fx-music-source" },
      h("option", { value: "" }, t("fx_source_default")),
      outs.length ? h("optgroup", { label: t("fx_source_outputs") }, outs.map(opt)) : null,
      ins.length ? h("optgroup", { label: t("fx_source_inputs") }, ins.map(opt)) : null,
      gone ? h("option", { value: m.source }, t("fx_source_gone", { name: S.names[m.source] || m.source })) : null,
      unknown ? h("option", { value: m.source }, m.source) : null);
    sel.value = m.source || "";
    sel.addEventListener("change", () => save({ music: { source: sel.value } }));
    const rescan = h("button", { class: "btn", type: "button", id: "fx-music-rescan" }, t("fx_source_rescan"));
    rescan.addEventListener("click", loadSources);
    return h("div", null, h("label", { class: "lab", for: "fx-music-source" }, t("fx_source")),
      h("div", { style: "display:flex;gap:8px;align-items:center" }, h("div", { style: "flex:1 1 0;min-width:0" }, sel), rescan));
  }

  function drawMusic() {
    clear(musicHost);
    if (device && !MUSIC_DEVS.includes(device)) {
      musicHost.append(h("p", { class: "help", id: "fx-music-not-here", style: "margin:14px 0" }, t("dfp_music_not_here", { name: devName(device) })));
      return;
    }
    const keysHere = !device || device === "everest_max";
    const m = S.settings.music, st = (S.status && S.status.music) || {};
    const on = m.enabled;
    const parts = [];
    if (on) {
      const s = st.state || "off";
      parts.push(chip(t("fx_music_" + s, { tool: st.tool || "parec" }), s === "no_tool" || s === "failed", s === "playing"));
    }
    const mode = h("select", { class: "field", id: "fx-music-mode" },
      ["brightness", "color"].map((x) => h("option", { value: x }, t("fx_mode_" + x))));
    mode.value = m.mode;
    mode.addEventListener("change", () => save({ music: { mode: mode.value } }));
    const sens = rangeRow("fx-music-sens", m.sensitivity, { min: 1, max: 100, step: 1, fmt: (v) => String(v),
      onChange: (v) => save({ music: { sensitivity: v } }) });
    const keys = m.keys || "off";
    const dev = (S.devices && S.devices.everest_max) || ((S.status && S.status.devices) || {}).everest_max || {};
    const noStream = dev.music === false && dev.reason_music === "no stream";
    const keySel = h("select", { class: "field", id: "fx-music-keys" },
      KEY_FX.map((x) => h("option", { value: x }, t("fx_keys_" + x))));
    keySel.value = keys;
    // A key effect does nothing while the Everest Max is unticked: choosing one ticks it.
    keySel.addEventListener("change", () => { const v = keySel.value;
      save({ music: { keys: v, ...(v === "off" ? {} : { devices: { everest_max: true } }) } }); });
    // "off" stays choosable without a stream (a saved effect can be set back).
    if (noStream) for (const o of keySel.options) if (o.value !== "off") o.disabled = true;
    const ring = check(device ? t("fx_ring_vu") + " (" + devName(device) + ")" : t("fx_ring_vu"), !!m.ring_vu, (v) => save({ music: { ring_vu: v } }), { id: "fx-music-ring" });
    const ringBox = ring.querySelector("input");
    if (keys === "off") ringBox.disabled = true;
    if (st.source_missing) parts.push(chip(t("fx_source_missing"), true, false));
    const colors = m.mode === "color" || (keysHere && keys !== "off" && keys !== "hue") ? (() => {
      const q = colorInput({ class: "colorin", value: m.color_quiet, id: "fx-color-quiet", "aria-label": t("fx_color_quiet") });
      const l = colorInput({ class: "colorin", value: m.color_loud, id: "fx-color-loud", "aria-label": t("fx_color_loud") });
      q.addEventListener("change", () => save({ music: { color_quiet: q.value } }));
      l.addEventListener("change", () => save({ music: { color_loud: l.value } }));
      return h("div", { class: "grid2" },
        h("div", null, h("span", { class: "lab" }, t("fx_color_quiet")), q),
        h("div", null, h("span", { class: "lab" }, t("fx_color_loud")), l));
    })() : null;
    const devs = device
      ? h("div", { class: "checks", id: "fx-music-devices", style: "margin-top:12px" },
        check(t("dfp_takes_part", { name: devName(device) }), !!m.devices[device], (v) => save({ music: { devices: { [device]: v } } })))
      : h("div", { class: "checks", id: "fx-music-devices", style: "margin-top:12px" },
        h("span", { class: "lab" }, t("fx_devices")),
        MUSIC_DEVS.map((d) => check(devName(d), !!m.devices[d], (v) => save({ music: { devices: { [d]: v } } }))));
    const body = h("div", { id: "fx-music-settings", style: on ? "" : "opacity:.55" },
      keysHere ? h("div", { class: "grid2", style: "margin-top:12px" }, sourceSelect(m),
        h("div", null, h("label", { class: "lab", for: "fx-music-keys" }, t("fx_keys")), keySel))
        : h("div", { style: "margin-top:12px" }, sourceSelect(m)),
      keysHere ? h("p", { class: "help" }, noStream ? t("fx_keys_help") + " (" + why(dev.reason_music) + ")" : t("fx_keys_help")) : null,
      h("label", { class: "lab", for: "fx-music-mode", style: "margin-top:12px" }, t("fx_mode")), mode,
      h("label", { class: "lab", for: "fx-music-sens", style: "margin-top:12px" }, t("fx_sensitivity")), sens.el,
      h("div", { class: "help", style: "display:flex;justify-content:space-between;margin-top:0" },
        h("span", null, t("fx_sens_low")), h("span", null, t("fx_sens_high"))),
      colors,
      keysHere ? h("div", { class: "checks", style: "margin-top:12px" }, ring,
        keys === "off" ? h("span", { class: "help", id: "fx-music-ring-hint" }, t("fx_ring_vu_hint")) : null) : null,
      devs,
      device ? null : h("p", { class: "help" }, t("fx_music_devices_note")),
      m.mode === "color" && m.devices.displaypad && (!device || device === "displaypad") ? h("p", { class: "help" }, t("fx_music_displaypad_color")) : null,
      deviceLines(device ? [device] : MUSIC_DEVS));
    for (const x of body.querySelectorAll("input,select,button")) x.disabled = x.disabled || !on;
    musicHost.append(h("p", { class: "help", style: "margin:14px 0" }, t("fx_music_help")),
      check(t("fx_music_enable"), on, (v) => save({ music: { enabled: v } }), { id: "fx-music-on" }), ...parts, body);
  }

  function draw() {
    if (!S.settings) return;
    drawNotify();
    drawMusic();
  }

  // A state event (a blink, a new app name) does not redraw under a text field being typed in.
  // The same for an open select, a colour or a slider: a redraw would close or drop it; it waits for focusout.
  const busy = () => { const a = document.activeElement;
    return !!a && main.contains(a) && (a.type === "text" || a.tagName === "SELECT" || a.type === "color" || a.type === "range"); };
  let deferred = false;
  main.addEventListener("focusout", () => setTimeout(() => { if (me.alive && deferred && !busy()) { deferred = false; draw(); } }, 0));
  // The devices (the Everest Max's stream) change with a replug: a state event brings them, or they are asked again (at most every 2 s).
  async function refreshDevices() {
    if (Date.now() - devicesAt < 2000) return;
    devicesAt = Date.now();
    const g = await bc.call("lighting_effects.get");
    if (!me.alive || !g.ok || !g.devices) return;
    S.devices = g.devices;
    if (busy()) deferred = true; else draw();
  }
  scope.on("lighting_effects.state", (_t, p) => { if (p && p.status && S.settings) {
    S.status = p.status;
    if (p.devices) { S.devices = p.devices; devicesAt = Date.now(); } else refreshDevices();
    if (busy()) deferred = true; else draw(); } });
  scope.on("lighting_effects.changed", (_t, p) => { if (p && p.settings) { S.settings = p.settings; draw(); } });

  const r = await bc.call("lighting_effects.get");
  if (!me.alive) return;
  if (!r.ok) { main.prepend(h("p", { class: "msg err" }, errText(r))); return; }
  S.settings = r.settings; S.status = r.status; S.devices = r.devices || null; devicesAt = Date.now();
  draw();
  loadSources();
}
