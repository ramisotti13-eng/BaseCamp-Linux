// Scenes: named sets of lighting (and profiles) for all devices, applied at once, and the schedule
// that applies them at a time or at sunrise and sunset (core/scenes). The list is on the left, the
// editor and the schedule are on the right. A device left on "unchanged" is not touched.
import bc from "../bridge.js";
import { t } from "../i18n.js";
import * as devices from "../devices.js";
import { h, icon, clear, toast, makeScope, confirmDialog, promptDialog } from "../ui.js";
import { colorInput } from "../colorpicker.js";
import { frame, panel, colHead, iconBtn, errText, withId } from "./set-common.js";

// [scene key, shown name, the id devices.js knows it by]
const DEVS = [
  ["everest_max", "Everest Max", "everest_max"], ["everest60", "Everest 60", "everest60"],
  ["makalu", "Makalu 67", "makalu67"], ["macropad", "MacroPad", "macropad"], ["displaypad", "DisplayPad", "displaypad"],
];
const PROFILE_DEVS = ["everest_max", "makalu", "displaypad"];
const DAYS = [0, 1, 2, 3, 4, 5, 6];

let scope = null;

const copy = (x) => JSON.parse(JSON.stringify(x));
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** The scene as the editor works on it. */
function draftOf(s) {
  return { id: s.id, name: s.name || "", devices: copy(s.devices || {}), openrgb: s.openrgb ? copy(s.openrgb) : null };
}

const modeText = (m) => t("scn_mode_" + m);

export async function mount(el) {
  scope = makeScope();
  const me = scope;
  const fr = frame(el, "scenes", true);
  const S = {
    scenes: [], sel: null, base: null, draft: null, sched: { catchup: false, entries: [] }, schedBase: null,
    loc: { lat: null, lon: null }, next: [], needsLoc: [], pending: null, profiles: {},
  };
  const statusHost = h("div", { class: "status", role: "status" });
  const editorHost = h("div");
  const schedHost = h("div");
  fr.main.append(statusHost, editorHost, schedHost);

  const sceneName = (id) => { const s = S.scenes.find((x) => x.id === id); return s ? s.name : id; };
  const editorDirty = () => !!S.draft && !same(S.draft, S.base);
  const schedDirty = () => !same(schedState(), S.schedBase);
  const schedState = () => ({ catchup: S.sched.catchup, entries: S.sched.entries, lat: locText(S.loc.lat), lon: locText(S.loc.lon) });
  const locText = (v) => (v == null || v === "" ? "" : String(v).replace(",", "."));

  async function profilesOf(dev) {
    if (S.profiles[dev]) return S.profiles[dev];
    const r = await bc.call("profiles.names", { device: dev });
    S.profiles[dev] = r && r.ok && Array.isArray(r.profiles) ? r.profiles : [];
    return S.profiles[dev];
  }

  async function load(keepSel) {
    const r = await bc.call("scenes.list");
    if (!me.alive) return;
    if (!r.ok) { clear(statusHost); statusHost.append(h("span", { class: "chip warn" }, errText(r))); return; }
    S.scenes = r.scenes || [];
    S.sched = { catchup: !!(r.schedule && r.schedule.catchup), entries: copy((r.schedule && r.schedule.entries) || []) };
    S.loc = r.location || { lat: null, lon: null };
    S.next = r.next || [];
    S.needsLoc = r.needs_location || [];
    S.pending = r.pending || null;
    S.schedBase = copy(schedState());
    if (!keepSel || !S.scenes.some((s) => s.id === S.sel)) S.sel = S.scenes.length ? S.scenes[0].id : null;
    const cur = S.scenes.find((s) => s.id === S.sel);
    if (!editorDirty() || !cur || (S.base && S.base.id !== S.sel)) {
      S.base = cur ? draftOf(cur) : null;
      S.draft = cur ? copy(S.base) : null;
    }
    renderAll();
  }

  function renderAll() { renderStatus(); renderList(); renderEditor(); renderSchedule(); }

  function renderStatus() {
    clear(statusHost);
    if (S.pending) statusHost.append(h("span", { class: "chip warn" }, t("scn_pending", { name: sceneName(S.pending) })));
  }

  // ── the list ──────────────────────────────────────────────────────────────
  async function pick(id) {
    if (id === S.sel) return;
    if (editorDirty() && !(await confirmDialog({ title: t("scn_title"), message: t("scn_discard"), okLabel: t("scn_discard_ok") }))) return;
    S.sel = id;
    const s = S.scenes.find((x) => x.id === id);
    S.base = s ? draftOf(s) : null;
    S.draft = s ? copy(S.base) : null;
    renderAll();
  }

  async function newScene() {
    const name = await promptDialog({ title: t("scn_new"), label: t("scn_name") });
    if (!name) return;
    const r = await bc.call("scenes.create", { name });
    if (!r.ok) return toast(errText(r), "err");
    S.sel = r.scene.id; S.base = null; S.draft = null;
    await load(true);
    S.base = draftOf(r.scene); S.draft = copy(S.base);
    renderAll();
  }

  async function duplicate(id) {
    const r = await bc.call("scenes.duplicate", { scene: id });
    if (!r.ok) return toast(errText(r), "err");
    S.sel = r.scene.id; S.base = null; S.draft = null;
    await load(true);
    S.base = draftOf(r.scene); S.draft = copy(S.base);
    renderAll();
  }

  async function remove(id) {
    const s = S.scenes.find((x) => x.id === id);
    if (!s || !(await confirmDialog({ title: t("scn_delete"), message: t("scn_delete_q", { name: s.name }), okLabel: t("scn_delete"), danger: true }))) return;
    const r = await bc.call("scenes.delete", { scene: id });
    if (!r.ok) return toast(errText(r), "err");
    if (S.sel === id) { S.sel = null; S.base = null; S.draft = null; }
    await load(true);
  }

  function renderList() {
    const col = fr.col;
    clear(col);
    col.append(colHead(t("scn_title")), h("button", { class: "newbtn", type: "button", onclick: newScene }, icon("plus"), t("scn_new")));
    const rows = h("div", { class: "rows" });
    if (!S.scenes.length) rows.append(h("div", { class: "empty" }, t("scn_none")));
    for (const s of S.scenes) {
      const n = Object.keys(s.devices || {}).length + (s.openrgb ? 1 : 0);
      rows.append(h("div", { class: "row" + (s.id === S.sel ? " on" : "") },
        h("button", { class: "pick", type: "button", "aria-pressed": s.id === S.sel ? "true" : "false", onclick: () => pick(s.id) },
          h("div", { class: "tile" }, icon("bulb")),
          h("div", { class: "txt" }, h("div", { class: "nm h" }, s.name), h("div", { class: "sub" }, t("scn_summary", { n })))),
        h("div", { class: "acts" },
          iconBtn("copy", t("scn_duplicate") + ": " + s.name, () => duplicate(s.id)),
          iconBtn("trash", t("scn_delete") + ": " + s.name, () => remove(s.id)))));
    }
    col.append(rows);
  }

  // ── the editor ────────────────────────────────────────────────────────────
  let saveBtn = null;
  const changed = () => { if (saveBtn) saveBtn.disabled = !editorDirty(); };

  const defaults = {
    off: () => ({ mode: "off" }),
    color: () => ({ mode: "color", color: "#ff8800", brightness: 100 }),
  };

  /** One row: a device (or the PC lighting, key "openrgb") with its mode and the fields of the mode. */
  function entryRow(key, label, present) {
    const d = S.draft;
    const get = () => (key === "openrgb" ? d.openrgb : d.devices[key]) || null;
    const put = (e) => {
      if (key === "openrgb") d.openrgb = e;
      else if (e) d.devices[key] = e;
      else delete d.devices[key];
      changed();
    };
    const orgb = key === "openrgb";
    const cur = get();
    const modes = ["keep", "off"];
    if (key !== "displaypad") modes.push("color");
    if (key === "displaypad" || (cur && cur.mode === "lighting")) modes.push("lighting");
    if (orgb || PROFILE_DEVS.includes(key)) modes.push("profile");
    const sel = h("select", { class: "field", "aria-label": label + ": " + t("scn_mode") },
      modes.map((m) => h("option", { value: m }, m === "lighting" && key === "displaypad" ? modeText("bright") : modeText(m === "lighting" ? "light" : m))));
    sel.value = cur ? cur.mode : "keep";
    const extra = h("div", { class: "scn-extra" });

    function fields() {
      clear(extra);
      const e = get();
      if (!e) return;
      if (e.mode === "color") {
        const c = colorInput({ class: "colorin", value: e.color, "aria-label": label + ": " + t("orgb_color") });
        c.addEventListener("change", () => { e.color = c.value; changed(); });
        c.addEventListener("input", () => { e.color = c.value; changed(); });
        extra.append(c, numberField(label, e.brightness, 1, 100, (v) => { e.brightness = v; changed(); }));
      } else if (e.mode === "lighting" && key === "displaypad") {
        extra.append(numberField(label, e.lighting.brightness, 0, 100, (v) => { e.lighting.brightness = v; changed(); }));
      } else if (e.mode === "lighting") {
        extra.append(h("span", { class: "help scn-note" }, t("scn_captured", { effect: effectName(e.lighting.effect) })));
      } else if (e.mode === "profile" && orgb) {
        const list = h("datalist", { id: "scn-orgb-profiles" });
        const inp = h("input", { class: "field", type: "text", list: "scn-orgb-profiles", autocomplete: "off", maxlength: 300, value: e.profile,
          placeholder: t("scn_orgb_profile"), "aria-label": label + ": " + t("scn_orgb_profile") });
        inp.addEventListener("input", () => { e.profile = inp.value; changed(); });
        inp.addEventListener("focus", async () => {
          if (list.childNodes.length) return;
          const r = await bc.call("openrgb.inventory");
          if (r && r.ok) list.append(...(r.profiles || []).map((p) => h("option", { value: p })));
        }, { once: true });
        extra.append(inp, list);
      } else if (e.mode === "profile") {
        const ps = h("select", { class: "field", "aria-label": label + ": " + t("scn_mode_profile") });
        profilesOf(key).then((rows) => {
          if (!ps.isConnected && !extra.contains(ps)) return;
          clear(ps);
          for (const p of rows) ps.append(h("option", { value: p.id }, p.name));
          if (e.profile && !rows.some((p) => p.id === e.profile)) ps.append(h("option", { value: e.profile }, t("profile_key_missing", { name: e.profile })));
          ps.value = e.profile;
        });
        ps.addEventListener("change", () => { e.profile = ps.value; changed(); });
        extra.append(ps);
      }
    }

    sel.addEventListener("change", async () => {
      const m = sel.value;
      if (m === "keep") put(null);
      else if (m === "off" || m === "color") put(defaults[m]());
      else if (m === "lighting") put({ mode: "lighting", lighting: { brightness: 100 } });
      else if (orgb) put({ mode: "profile", profile: "" });
      else {
        const rows = await profilesOf(key);
        if (!rows.length) { toast(t("scn_no_profiles"), "err"); sel.value = get() ? get().mode : "keep"; return; }
        put({ mode: "profile", profile: rows[0].id });
      }
      fields();
    });
    fields();
    return h("div", { class: "scn-row" },
      h("div", { class: "scn-dev" }, h("span", { class: "h" }, label), present ? null : h("span", { class: "help scn-absent" }, t("scn_absent"))),
      sel, extra);
  }

  function numberField(label, value, lo, hi, set) {
    const n = h("input", { class: "field scn-num", type: "number", min: lo, max: hi, step: 1, value, "aria-label": label + ": " + t("scn_bright") });
    n.addEventListener("input", () => { const v = Math.max(lo, Math.min(hi, parseInt(n.value, 10) || lo)); set(v); });
    return h("span", { class: "scn-numw" }, n, h("span", { class: "help scn-unit" }, "%"));
  }

  function effectName(id) {
    for (const key of ["em_fx_" + id, "mp_effect_" + id]) { const s = t(key); if (s !== key) return s; }
    return id || "?";
  }

  async function capture() {
    const r = await bc.call("scenes.capture");
    if (!r.ok) return toast(errText(r), "err");
    const got = Object.keys(r.devices || {});
    for (const k of got) S.draft.devices[k] = r.devices[k];
    const skipped = Object.keys(r.skipped || {}).map((k) => (DEVS.find((d) => d[0] === k) || [k, k])[1]);
    toast(t("scn_captured_ok", { n: got.length }) + (skipped.length ? " · " + t("scn_capture_skipped", { names: skipped.join(", ") }) : ""), got.length ? "ok" : "err");
    renderEditor();
    changed();
  }

  async function save() {
    const d = S.draft;
    const r = await bc.call("scenes.save", { scene: { id: d.id, name: d.name, devices: d.devices, openrgb: d.openrgb } });
    if (!r.ok) { toast(errText(r), "err"); return false; }
    toast(t("settings_saved"), "ok");
    S.base = draftOf(r.scene); S.draft = copy(S.base);
    await load(true);
    return true;
  }

  async function applyNow() {
    if (editorDirty() && !(await save())) return;
    const r = await bc.call("scenes.apply", { scene: S.sel });
    if (!r.ok) return toast(errText(r), "err");
    reportOf(r);
  }

  function renderEditor() {
    clear(editorHost);
    saveBtn = null;
    if (!S.draft) {
      editorHost.append(panel(t("scn_title"), h("div", { class: "empty", style: "padding:20px 0" }, S.scenes.length ? t("scn_pick") : t("scn_none"))));
      return;
    }
    const d = S.draft;
    const name = h("input", { class: "field", id: "scn-name", type: "text", value: d.name, maxlength: 60, autocomplete: "off" });
    name.addEventListener("input", () => { d.name = name.value; changed(); });
    saveBtn = h("button", { class: "btn primary", type: "button", disabled: !editorDirty(), onclick: save }, t("scn_save"));
    editorHost.append(withId("scn-editor", panel(d.name || t("scn_title"),
      h("div", { class: "help", style: "margin:14px 0 0" }, t("scn_help")),
      h("div", { class: "grid2" }, h("div", null, h("label", { class: "lab", for: "scn-name" }, t("scn_name")), name)),
      h("div", { class: "lab", style: "margin-top:18px" }, t("scn_devices")),
      h("div", { class: "scn-rows" }, DEVS.map(([key, nm, devId]) => entryRow(key, nm, devices.isPresent(devId)))),
      h("div", { class: "lab", style: "margin-top:18px" }, t("scn_pc")),
      h("div", { class: "scn-rows" }, entryRow("openrgb", t("scn_pc"), true)),
      h("div", { class: "actions" },
        saveBtn,
        h("button", { class: "btn", type: "button", onclick: applyNow }, icon("play"), t("scn_apply")),
        h("button", { class: "btn", type: "button", onclick: capture }, t("scn_capture")),
        h("button", { class: "btn danger", type: "button", style: "margin-left:auto", onclick: () => remove(d.id) }, icon("trash"), t("scn_delete"))),
      h("div", { class: "help" }, t("scn_capture_help")))));
  }

  /** What an apply did, as one message. */
  function reportOf(r) {
    if (r.deferred) return toast(t("scn_deferred"));
    const names = (list) => list.map((k) => (DEVS.find((d) => d[0] === k) || [k, k === "openrgb" ? t("scn_pc") : k])[1]).join(", ");
    const failed = Object.keys(r.failed || {});
    const parts = [t("scn_applied", { n: (r.applied || []).length })];
    if ((r.missing || []).length) parts.push(t("scn_missing", { names: names(r.missing) }));
    if (failed.length) parts.push(t("scn_failed", { names: failed.map((k) => names([k]) + " (" + r.failed[k] + ")").join(", ") }));
    toast(parts.join(" · "), failed.length ? "err" : "ok", { ms: 5000 });
  }

  // ── the schedule ──────────────────────────────────────────────────────────
  function when(at) {
    const d = new Date(at);
    if (isNaN(d)) return at;
    return d.toLocaleString([], { weekday: "short", day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function addEntry() {
    S.sched.entries.push({ id: "", scene: S.sel || (S.scenes[0] && S.scenes[0].id), enabled: true, days: [...DAYS], kind: "time", time: "08:00", offset: 0 });
    renderSchedule();
  }

  function entryEl(e, i) {
    const dirty = () => { saveSched.disabled = !schedDirty(); };
    const scene = h("select", { class: "field", "aria-label": t("scn_entry_scene") }, S.scenes.map((s) => h("option", { value: s.id }, s.name)));
    scene.value = e.scene;
    scene.addEventListener("change", () => { e.scene = scene.value; dirty(); });
    const kind = h("select", { class: "field", "aria-label": t("scn_kind") },
      ["time", "sunrise", "sunset"].map((k) => h("option", { value: k }, t("scn_kind_" + k))));
    kind.value = e.kind;
    kind.addEventListener("change", () => { e.kind = kind.value; renderSchedule(); });
    const on = h("input", { type: "checkbox", checked: e.enabled, "aria-label": t("scn_entry_enabled") });
    on.addEventListener("change", () => { e.enabled = on.checked; dirty(); });
    let at;
    if (e.kind === "time") {
      at = h("input", { class: "field scn-time", type: "time", value: e.time, "aria-label": t("scn_time") });
      at.addEventListener("input", () => { if (at.value) e.time = at.value; dirty(); });
    } else {
      at = h("span", { class: "scn-numw" },
        h("input", { class: "field scn-num", type: "number", min: -180, max: 180, step: 1, value: e.offset, "aria-label": t("scn_offset") }),
        h("span", { class: "help scn-unit" }, t("scn_min")));
      at.firstChild.addEventListener("input", () => { e.offset = Math.max(-180, Math.min(180, parseInt(at.firstChild.value, 10) || 0)); dirty(); });
    }
    const days = h("div", { class: "scn-days", role: "group", "aria-label": t("scn_days") }, DAYS.map((dn) => {
      const b = h("button", { class: "btn scn-day", type: "button", "aria-pressed": e.days.includes(dn) ? "true" : "false" }, t("scn_day_" + dn));
      b.addEventListener("click", () => {
        e.days = e.days.includes(dn) ? e.days.filter((x) => x !== dn) : [...e.days, dn].sort();
        b.setAttribute("aria-pressed", e.days.includes(dn) ? "true" : "false");
        dirty();
      });
      return b;
    }));
    const nx = S.next.find((n) => n.entry === e.id);
    return h("li", { class: "scn-entry" },
      h("label", { class: "check scn-on" }, on),
      scene, kind, at, days,
      iconBtn("trash", t("scn_delete"), () => { S.sched.entries.splice(i, 1); renderSchedule(); }),
      nx && e.enabled && !schedDirty() ? h("div", { class: "help scn-nx" }, t("scn_next", { when: when(nx.at) })) : null);
  }

  let saveSched = null;
  function renderSchedule() {
    clear(schedHost);
    const lat = h("input", { class: "field", id: "scn-lat", type: "text", inputmode: "decimal", autocomplete: "off", value: locText(S.loc.lat) });
    const lon = h("input", { class: "field", id: "scn-lon", type: "text", inputmode: "decimal", autocomplete: "off", value: locText(S.loc.lon) });
    saveSched = h("button", { class: "btn primary", type: "button", disabled: !schedDirty(), onclick: saveSchedule }, t("scn_sched_save"));
    const dirty = () => { saveSched.disabled = !schedDirty(); };
    lat.addEventListener("input", () => { S.loc.lat = lat.value; dirty(); });
    lon.addEventListener("input", () => { S.loc.lon = lon.value; dirty(); });
    const catchup = h("input", { type: "checkbox", id: "scn-catchup", checked: S.sched.catchup });
    catchup.addEventListener("change", () => { S.sched.catchup = catchup.checked; dirty(); });
    const needs = S.sched.entries.some((e) => e.enabled && e.kind !== "time") && (!locText(S.loc.lat) || !locText(S.loc.lon));
    schedHost.append(withId("scn-schedule", panel(t("scn_sched"),
      h("div", { class: "help", style: "margin:14px 0 0" }, t("scn_sched_help")),
      S.sched.entries.length ? h("ul", { class: "scn-entries" }, S.sched.entries.map(entryEl)) : h("div", { class: "empty", style: "padding:14px 0" }, t("scn_sched_none")),
      needs ? h("div", { class: "help", style: "color:var(--warn, #e0a030)" }, t("scn_needs_loc")) : null,
      h("div", { class: "actions" },
        h("button", { class: "btn", type: "button", disabled: !S.scenes.length, onclick: addEntry }, icon("plus"), t("scn_add_entry"))),
      h("div", { class: "lab", style: "margin-top:18px" }, t("scn_loc")),
      h("div", { class: "grid2", id: "scn-loc" },
        h("div", null, h("label", { class: "lab", for: "scn-lat" }, t("scn_lat")), lat),
        h("div", null, h("label", { class: "lab", for: "scn-lon" }, t("scn_lon")), lon),
        h("div", { class: "help wide", style: "margin:0" }, t("scn_loc_help"))),
      h("div", { class: "wide", style: "margin-top:14px" },
        h("label", { class: "check", style: "margin:0" }, catchup, h("span", null, t("scn_catchup"))),
        h("div", { class: "help" }, t("scn_catchup_help"))),
      h("div", { class: "actions" }, saveSched))));
  }

  async function saveSchedule() {
    const lat = locText(S.loc.lat), lon = locText(S.loc.lon);
    const bad = (v, lim) => v !== "" && !(Number.isFinite(Number(v)) && Math.abs(Number(v)) <= lim);
    if (bad(lat, 90) || bad(lon, 180)) return toast(t("scn_bad_coord"), "err");
    const r = await bc.call("scenes.set_schedule", {
      entries: S.sched.entries, catchup: S.sched.catchup,
      location: { lat: lat === "" ? null : Number(lat), lon: lon === "" ? null : Number(lon) } });
    if (!r.ok) return toast(errText(r), "err");
    toast(t("settings_saved"), "ok");
    await load(true);
  }

  scope.on("scenes.changed", () => { if (!editorDirty() && !schedDirty()) load(true); });
  scope.on("scenes.deferred", () => load(true));
  scope.on("scenes.applied", () => load(true));
  scope.add(devices.onChange(() => renderEditor()));
  renderAll();
  await load(false);
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
