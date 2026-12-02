// The items of a pop-up menu key (type "popup", core/key_menu.py): up to 11 items that open on the keys
// around the menu key. Used by the key editor of the DisplayPad and of the virtual pads (key-action-form.js).
//
//   menuForm(ctx, {menu, slots, ownKey, picture, onChange}) -> {el, value()}
//
// ctx is {types, pages, newPage, onPicture} as the other editors take it. menu: the stored {items, place,
// close_on_choice, timeout_s}. slots: [{idx, label}], the keys of the device (for "on the keys I choose");
// ownKey: the menu key itself, which cannot hold an item. picture: {pick(current) -> Promise<path|null>,
// url(path) -> Promise<string|null>} gives each item a picture row; without it items have no picture.
// onChange() runs on every edit. value() -> the menu as core/key_menu.py clean_menu takes it.
//
// An item is {type, action, target?, actions?, image?, text?, slot?}: any action but a menu. "Start from"
// fills the items from a template (displaypad.menu_templates: PC info, media, sound outputs, OBS scenes).
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear, confirmDialog } from "./ui.js";
import { makeValueEditor, makeTypeSelect } from "./key-action-form.js";
import { stepList } from "./step-list.js";

export const MAX_ITEMS = 11;
export const MAX_TEXT = 40;
const MAX_TIMEOUT = 60;

export function menuForm(ctx, { menu, slots = [], ownKey = null, picture = null, onChange } = {}) {
  const m0 = menu && typeof menu === "object" ? menu : {};
  const sctx = { get types() { return ctx.types; }, get pages() { return ctx.pages; }, newPage: false, onPicture: null };
  const touch = () => { if (onChange) onChange(); };
  let uid = 0;
  const mk = (it) => {
    const o = { id: ++uid, type: typeof it.type === "string" ? it.type : "none", value: typeof it.action === "string" ? it.action : "",
      target: it.target, text: typeof it.text === "string" ? it.text : "",
      image: typeof it.image === "string" && it.image ? it.image : null,
      slot: Number.isInteger(it.slot) ? it.slot : null };
    o.sl = stepList(ctx, { steps: it.actions, onChange: touch, idPrefix: "ins-mi" + o.id + "-step" });
    return o;
  };
  const items = (Array.isArray(m0.items) ? m0.items : []).filter((x) => x && typeof x === "object" && x.type !== "popup" && x.type !== "countdown").slice(0, MAX_ITEMS).map(mk);
  const st = {
    place: m0.place === "fixed" ? "fixed" : "nearest",
    close: m0.close_on_choice !== false,
    timeout: Number.isInteger(m0.timeout_s) && m0.timeout_s >= 0 && m0.timeout_s <= MAX_TIMEOUT ? m0.timeout_s : 8,
  };
  const host = h("div", { class: "menuitems" });
  const addBtn = h("button", { class: "btn", type: "button", onclick: () => { items.push(mk({ type: "none", action: "" })); build(); touch(); } }, t("dp_menu_add"));
  const limit = h("span", { class: "help", style: "margin-left:8px" }, t("dp_menu_limit"));

  function pictureRow(o) {
    const thumb = h("div", { class: "thumb" });
    const show = async () => {
      clear(thumb);
      const url = o.image ? await picture.url(o.image) : null;
      if (url && thumb.isConnected) thumb.append(h("img", { src: url, alt: "" }));
    };
    queueMicrotask(show);
    // the same ways to a picture as the key's own: a file, the library, the key designer
    const pickWith = (fn) => async () => { const p = await fn(o.image); if (p) { o.image = p; touch(); show(); } };
    return h("div", { class: "picrow" }, h("div", { class: "thumbcol" }, thumb), h("div", { class: "picbtns" },
      h("button", { class: "btn", type: "button", onclick: pickWith(picture.pick) }, t("dp_insp_pick_image")),
      picture.library ? h("button", { class: "btn", type: "button", onclick: pickWith(picture.library) }, t("dp_insp_from_library")) : null,
      picture.design ? h("button", { class: "btn", type: "button", onclick: pickWith(picture.design) }, t("kd_open")) : null,
      h("button", { class: "btn", type: "button", onclick: () => { o.image = null; touch(); show(); } }, t("dp_insp_clear"))));
  }

  function slotSelect(o, n) {
    const sel = h("select", { class: "field", id: "ins-mi" + o.id + "-slot", "aria-label": t("dp_menu_slot") });
    sel.append(h("option", { value: "" }, "-"));
    for (const s of slots) if (s.idx !== ownKey) sel.append(h("option", { value: String(s.idx) }, s.label));
    sel.value = o.slot != null ? String(o.slot) : "";
    sel.addEventListener("change", () => { o.slot = sel.value === "" ? null : Number(sel.value); touch(); });
    return sel;
  }

  function itemRow(o, n) {
    let ed;
    const valHost = h("div", { class: "grow" });
    const sel = makeTypeSelect(sctx, "ins-mi" + o.id + "-type", o.type, () => { o.type = sel.value; o.value = ""; o.target = undefined; buildVal(); touch(); },
      t("dp_insp_action"), { exclude: ["popup", "countdown"] });
    function buildVal() {
      clear(valHost);
      ed = makeValueEditor(sctx, o.type, o.value, o.target ?? o.value, () => { const g = ed.get(); o.value = g.value; o.target = g.target; touch(); },
        "ins-mi" + o.id + "-val", true);
      valHost.append(ed.el);
      o.get = () => ed.get();
    }
    buildVal();
    const text = h("input", { class: "field plain", type: "text", maxlength: MAX_TEXT, value: o.text, placeholder: t("dp_menu_text"),
      "aria-label": t("dp_menu_text") + " " + (n + 1) });
    text.addEventListener("input", () => { o.text = text.value; touch(); });
    const move = (to) => { items.splice(to, 0, items.splice(n, 1)[0]); build(); touch(); };
    const btns = h("div", { class: "stepbtns" },
      h("button", { class: "btn", type: "button", title: t("dp_step_up"), "aria-label": t("dp_step_up"), disabled: n === 0, onclick: () => move(n - 1) }, "↑"),
      h("button", { class: "btn", type: "button", title: t("dp_step_down"), "aria-label": t("dp_step_down"), disabled: n === items.length - 1, onclick: () => move(n + 1) }, "↓"),
      h("button", { class: "btn", type: "button", title: t("dp_menu_remove"), "aria-label": t("dp_menu_remove"),
        onclick: () => { items.splice(n, 1); build(); touch(); } }, "×"));
    const parts = [
      h("div", { class: "inline-row" }, h("strong", null, String(n + 1)), text, btns),
      h("div", { class: "grid2" }, h("div", null, h("span", { class: "lab" }, t("dp_insp_action")), sel),
        h("div", null, h("span", { class: "lab" }, t("dp_insp_value")), valHost))];
    if (picture) parts.push(pictureRow(o));
    if (st.place === "fixed" && slots.length) parts.push(h("div", { class: "inline-row" }, h("label", { class: "lab", for: "ins-mi" + o.id + "-slot", style: "margin:0" }, t("dp_menu_slot")), slotSelect(o, n)));
    parts.push(h("details", { class: "menusteps" }, h("summary", null, t("dp_steps_title")), o.sl.el));
    return h("div", { class: "staterow menuitem" }, parts);
  }

  function build() {
    clear(host);
    items.forEach((o, n) => host.append(itemRow(o, n)));
    addBtn.disabled = items.length >= MAX_ITEMS;
    limit.hidden = items.length < MAX_ITEMS;
  }
  build();

  // Start from a template (core: displaypad.menu_templates); it fills the items.
  const tplSel = h("select", { class: "field", id: "ins-menu-tpl", "aria-label": t("dp_menu_template") });
  tplSel.append(h("option", { value: "" }, t("dp_menu_template_none")));
  let tpls = [];
  bc.call("displaypad.menu_templates").then((r) => {
    if (!r || !r.ok || !Array.isArray(r.templates)) return;
    tpls = r.templates;
    for (const x of tpls) tplSel.append(h("option", { value: x.id, disabled: !x.available }, x.label));
  });
  tplSel.addEventListener("change", async () => {
    const x = tpls.find((e) => e.id === tplSel.value);
    tplSel.value = "";
    if (!x || !x.available) return;
    if (items.length && !(await confirmDialog({ title: t("dp_menu_template"), message: t("dp_menu_template_replace") }))) return;
    items.length = 0;
    for (const it of (x.menu && x.menu.items) || []) items.push(mk(it));
    build(); touch();
  });

  const place = (v, label) => {
    const r = h("input", { type: "radio", name: "ins-menu-place", value: v });
    r.checked = st.place === v;
    r.addEventListener("change", () => { if (r.checked) { st.place = v; build(); touch(); } });
    return h("label", { class: "check" }, r, h("span", null, label));
  };
  const closeBox = h("input", { type: "checkbox", id: "ins-menu-close" });
  closeBox.checked = st.close;
  closeBox.addEventListener("change", () => { st.close = closeBox.checked; touch(); });
  const timeout = h("input", { class: "field plain", id: "ins-menu-timeout", type: "number", min: 0, max: MAX_TIMEOUT, step: 1, value: st.timeout,
    style: "max-width:6rem", "aria-label": t("dp_menu_timeout") });
  timeout.addEventListener("input", () => { st.timeout = Math.max(0, Math.min(MAX_TIMEOUT, Math.round(Number(timeout.value) || 0))); touch(); });

  const el = h("div", { class: "wide menuform" },
    h("span", { class: "lab" }, t("dp_menu_items")),
    h("p", { class: "help", style: "margin:2px 0 6px" }, t("dp_menu_help")),
    h("label", { class: "lab", for: "ins-menu-tpl" }, t("dp_menu_template")), tplSel,
    host,
    h("div", { class: "inline-row" }, addBtn, limit),
    h("span", { class: "lab" }, t("dp_menu_place")),
    h("div", { class: "inline-row", role: "radiogroup", "aria-label": t("dp_menu_place") },
      place("nearest", t("dp_menu_place_nearest")), place("fixed", t("dp_menu_place_fixed"))),
    h("label", { class: "check" }, closeBox, h("span", null, t("dp_menu_close_choice"))),
    h("div", { class: "inline-row" }, h("label", { class: "lab", for: "ins-menu-timeout", style: "margin:0" }, t("dp_menu_timeout")), timeout));

  return {
    el,
    value: () => { const used = new Set(); return ({
      items: items.map((o) => {
        const g = o.get ? o.get() : { value: o.value, target: o.target };
        const out = { type: o.type, action: o.type === "none" ? "" : g.value };
        if (o.type === "page" && g.target !== undefined) out.target = g.target;
        const acts = o.sl.value();
        if (acts.length) out.actions = acts;
        if (o.image) out.image = o.image;
        if (o.text) out.text = o.text.slice(0, MAX_TEXT);
        if (st.place === "fixed" && o.slot != null && o.slot !== ownKey && !used.has(o.slot)) { out.slot = o.slot; used.add(o.slot); }
        return out;
      }),
      place: st.place,
      close_on_choice: st.close,
      timeout_s: st.timeout,
    }); },
  };
}
