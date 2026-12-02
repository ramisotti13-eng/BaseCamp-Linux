// Quick access: one card per plugged-in device with the controls changed most (the active profile,
// brightness, effect, DPI stage, DisplayPad page). Built from the commands the device screens use;
// a card reloads on the events of its device, so a change made elsewhere shows at once. Works at
// phone width (css/phone.css), where it is the page the menu opens first.
import bc from "../bridge.js";
import { t } from "../i18n.js";
import * as devices from "../devices.js";
import { h, icon, clear, toast, makeScope } from "../ui.js";
import { rangeRow, segmented, field } from "../rgbkit.js";
import * as features from "../features.js";

let scope = null;

/** The device id of each device's profiles (core/profiles.py). */
const PROFILE_DEVICE = { displaypad: "displaypad", makalu67: "makalu", everest_max: "everest_max" };

/** The Everest Max's effects as its RGB screen lists them: a family and the variants it can run as. */
const EM_FAMILIES = [
  ["static", ["static"]], ["wave", ["wave", "wave-rainbow"]], ["tornado", ["tornado", "tornado-rainbow"]],
  ["breathing", ["breathing", "breathing-rainbow", "breathing-dual"]], ["reactive", ["reactive"]],
  ["matrix", ["matrix"]], ["yeti", ["yeti"]], ["off", ["off"]],
];

const fail = (r) => { if (!r || !r.ok) { toast(t("ui_error", { err: (r && r.error) || "?" }), "err"); return false; } return true; };

/** An effect's name: the same words as on the RGB screens. */
function effectLabel(id, fallback) {
  for (const key of ["em_fx_" + id, "mp_effect_" + id]) {
    const s = t(key);
    if (s !== key) return s;
  }
  return fallback || id;
}

/** "Label" over a control. */
const row = (label, control, forId) => field(label, control, forId, "qa-row");

/** The profile buttons of a device; null with fewer than two profiles (nothing to switch to). */
async function profileRow(deviceId) {
  const dev = PROFILE_DEVICE[deviceId];
  if (!dev) return null;
  const r = await bc.call("profiles.list", { device: dev });
  if (!r || !r.ok || !Array.isArray(r.profiles) || r.profiles.length < 2) return null;
  const seg = segmented(t("qa_profile"), r.profiles.map((p) => ({ value: p.id, label: p.name })), r.active, async (id) => {
    const a = await bc.call("profiles.activate", { device: dev, id });
    if (!a || !a.ok) { seg.set(r.active); fail(a); }
  });
  return row(t("qa_profile"), seg.el);
}

// ── the cards: each builds its controls from fresh data and says which events make it reload ──

const CARDS = {
  everest_max: {
    events: ["everest_max.rgb_applied", "profiles.*"],
    async build() {
      const [er, sr] = await Promise.all([bc.call("everest_max.effects"), bc.call("everest_max.rgb_settings")]);
      if (!sr.ok) return null;
      const info = new Map(((er.ok && er.effects) || []).map((e) => [e.id, e]));
      const cur = info.get(sr.effect) || {};
      const fam = EM_FAMILIES.find(([, vs]) => vs.includes(sr.effect)) || EM_FAMILIES[0];
      const apply = async (effect, brightness) => {
        const params = { effect, speed: sr.speed, brightness, color1: sr.color1, color2: sr.color2 };
        const i = info.get(effect) || {};
        if (i.direction && i.directions && i.directions.length) {
          params.direction = i.directions.includes(sr.direction_label) ? sr.direction_label : i.directions[0];
        }
        fail(await bc.call("everest_max.apply_rgb", params));
      };
      const sel = h("select", { class: "field", id: "qa-em-fx", "aria-label": t("qa_effect") },
        EM_FAMILIES.map(([id]) => h("option", { value: id }, effectLabel(id))));
      sel.value = fam[0];
      sel.addEventListener("change", () => {
        const f = EM_FAMILIES.find(([id]) => id === sel.value);
        apply(f[1].includes(sr.effect) ? sr.effect : f[1][0], sr.brightness);
      });
      const out = [row(t("qa_effect"), sel, "qa-em-fx")];
      if (!info.size || cur.brightness) {
        const b = rangeRow("qa-em-bri", sr.brightness, { onChange: (v) => apply(sr.effect, v) });
        out.push(row(t("qa_brightness"), b.el, "qa-em-bri"));
      }
      return out;
    },
  },

  everest60: {
    events: ["everest60.rgb_applied"],
    async build() {
      const [er, lr] = await Promise.all([bc.call("everest60.effects"), bc.call("everest60.lighting")]);
      if (!er.ok || !lr.ok) return null;
      const effects = er.effects || [];
      const cur = effects.find((e) => e.id === lr.effect) || {};
      const apply = async (patch) => fail(await bc.call("everest60.apply_lighting", {
        effect: lr.effect, color_mode: lr.color_mode, speed: lr.speed, brightness: lr.brightness,
        color1: lr.color1, color2: lr.color2, direction: lr.direction, ...patch }));
      // "Custom" has no apply (the per-key editor sends it): offered only while it is the effect.
      const list = effects.filter((e) => e.id !== "custom" || lr.effect === "custom");
      const sel = h("select", { class: "field", id: "qa-e60-fx", "aria-label": t("qa_effect") },
        list.map((e) => h("option", { value: e.id }, effectLabel(e.id, e.name))));
      sel.value = lr.effect;
      sel.addEventListener("change", () => apply({ effect: sel.value }));
      const out = [row(t("qa_effect"), sel, "qa-e60-fx")];
      if (cur.has_brightness) {
        const b = rangeRow("qa-e60-bri", lr.brightness, { onChange: (v) => apply({ brightness: v }) });
        out.push(row(t("qa_brightness"), b.el, "qa-e60-bri"));
      }
      return out;
    },
  },

  makalu67: {
    events: ["makalu.dpi", "makalu.result", "profiles.*"],
    async build() {
      const [dr, lr] = await Promise.all([bc.call("makalu.dpi"), bc.call("makalu.lighting")]);
      const out = [];
      if (dr.ok && Array.isArray(dr.levels) && dr.levels.length) {
        const seg = segmented(t("qa_dpi"), dr.levels.map((v, i) => ({ value: i, label: String(v) })), dr.active || 0, async (i) => {
          const r = await bc.call("makalu.set_dpi", { levels: dr.levels, active: i });
          if (!fail(r)) seg.set(dr.active || 0);
        });
        out.push(row(t("qa_dpi"), seg.el));
      }
      if (lr.ok && lr.effect !== "off") {
        const custom = lr.effect === "custom";
        const cr = custom ? await bc.call("makalu.custom_leds") : null;
        const bri = custom ? (cr && cr.ok && cr.brightness != null ? cr.brightness : 100) : lr.brightness;
        const send = async (v) => fail(custom
          ? await bc.call("makalu.set_custom_leds", { leds: cr.leds, brightness: v, preset: "" })
          : await bc.call("makalu.set_lighting", { effect: lr.effect, speed: lr.speed, brightness: v, direction: lr.direction,
              color1: lr.color1, color2: lr.color2 }));
        if (!custom || (cr && cr.ok)) {
          const b = rangeRow("qa-mk-bri", bri, { step: 25, onChange: send });
          out.push(row(t("qa_lighting"), b.el, "qa-mk-bri"));
        }
      }
      return out.length ? out : null;
    },
    /** Once when the card is first drawn: ask the mouse for its levels, as its settings screen does. */
    start() { bc.call("makalu.read_dpi"); },
  },

  displaypad: {
    events: ["displaypad.settings_changed", "displaypad.page_switched", "displaypad.pages_changed", "displaypad.device_connected", "profiles.*"],
    async build() {
      const [sr, pr] = await Promise.all([bc.call("displaypad.status"), bc.call("displaypad.list_pages")]);
      const out = [];
      if (sr.ok && sr.settings && sr.settings.brightness != null) {
        const b = rangeRow("qa-dp-bri", sr.settings.brightness, { step: 25,   // the pad has five levels (#124)
          onChange: async (v) => fail(await bc.call("displaypad.set_brightness", { percent: v })) });
        out.push(row(t("qa_brightness"), b.el, "qa-dp-bri"));
      }
      if (pr.ok && Array.isArray(pr.pages) && pr.pages.length > 1) {
        const seg = segmented(t("qa_page"), pr.pages.map((p) => ({ value: p.id, label: p.name })), pr.current, async (id) => {
          const r = await bc.call("displaypad.switch_page", { page: id });
          if (!fail(r)) seg.set(pr.current);
        });
        out.push(row(t("qa_page"), seg.el));
      }
      return out.length ? out : null;
    },
  },

  macropad: {
    events: ["macropad.lighting_changed"],
    async build() {
      const r = await bc.call("macropad.lighting");
      if (!r.ok || !r.lighting) return null;
      const b = rangeRow("qa-mp-bri", r.lighting.brightness, { onChange: async (v) => {
        if (!fail(await bc.call("macropad.update_lighting", { brightness: v }))) return;
        fail(await bc.call("macropad.apply_lighting"));
      } });
      return [row(t("qa_brightness"), b.el, "qa-mp-bri")];
    },
  },
};

/** One device's card. The body is built again whenever one of the card's events comes. */
function card(d, sc) {
  const spec = CARDS[d.id];
  const body = h("div", { class: "qa-body" });
  const el = h("section", { class: "qa-card", "aria-label": d.name },
    h("div", { class: "qa-head" }, h("span", { class: "acc" }), h("h2", { class: "h" }, d.name),
      h("a", { class: "qa-more", href: d.route, "aria-label": t("qa_open", { name: d.name }), title: t("qa_open", { name: d.name }) }, icon("wrench"))),
    body);
  let token = 0;
  async function load() {
    const my = ++token;
    let rows = null;
    try {
      const [prof, main] = await Promise.all([profileRow(d.id), spec.build()]);
      rows = [prof, ...(main || [])].filter(Boolean);
    } catch (e) { console.error(e); }
    if (!sc.alive || my !== token) return;
    clear(body);
    body.append(...(rows && rows.length ? rows : [h("p", { class: "help" }, t("qa_nothing"))]));
  }
  for (const pattern of spec.events) sc.on(pattern, () => load());
  if (spec.start) spec.start();
  load();
  return el;
}

/** The scenes as one row of buttons (core/scenes): a press applies the scene. Nothing without scenes. */
function scenesCard(sc) {
  const body = h("div", { class: "qa-scenes" });
  const el = h("section", { class: "qa-card qa-wide", "aria-label": t("qa_scenes"), hidden: true },
    h("div", { class: "qa-head" }, h("span", { class: "acc" }), h("h2", { class: "h" }, t("qa_scenes"))), body);
  async function load() {
    const r = await bc.call("scenes.names").catch(() => null);
    if (!sc.alive) return;
    const rows = r && r.ok && Array.isArray(r.scenes) ? r.scenes : [];
    clear(body);
    el.hidden = !rows.length;
    for (const s of rows) {
      body.append(h("button", { class: "btn", type: "button", onclick: async () => {
        const a = await bc.call("scenes.apply", { scene: s.id });
        if (!fail(a)) return;
        toast(a.deferred ? t("scn_deferred") : t("scn_applied", { n: (a.applied || []).length }), "ok");
      } }, s.name));
    }
  }
  sc.on("scenes.changed", () => load());
  load();
  return el;
}

function render(el) {
  if (scope && scope.cards) scope.cards.dispose();
  const sc = makeScope();
  scope.cards = sc;
  const list = devices.DEVICES.filter((d) => devices.isPresent(d.id) && CARDS[d.id]);
  clear(el);
  el.append(h("div", { class: "quick" },
    h("h1", { class: "h qa-title" }, t("qa_title")),
    list.length ? h("div", { class: "qa-grid" }, list.map((d) => card(d, sc))) : h("p", { class: "home-empty" }, t("qa_empty")),
    features.on("scenes") ? scenesCard(sc) : null));
}

export async function mount(el) {
  scope = makeScope();
  render(el);
  scope.add(devices.onChange(() => render(el)));
}

export function unmount() {
  if (scope) { if (scope.cards) scope.cards.dispose(); scope.dispose(); }
  scope = null;
}
