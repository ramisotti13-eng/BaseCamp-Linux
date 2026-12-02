// Notification keys (core/notify_keys.py): rules on the app and the text of a desktop notification that make a
// key flash, show the app's icon or open a page. Only at the PC and the phone with the whole menu
// (notify_keys.* is menu class). The text of a notification is checked on the PC and forgotten at once; this page
// never sees it. While the feature is "later" on this system (Windows) the route shows the feature's own off page.
import bc from "../bridge.js";
import { t } from "../i18n.js";
import { h, clear, toast, makeScope } from "../ui.js";
import { colorInput } from "../colorpicker.js";
import { pickFromLibrary } from "../library-picker.js";
import { frame, panel, iconBtn, errText, withId } from "./set-common.js";

let scope = null;

const EFFECTS = ["flash", "icon", "page"];
const WATCHER = ["off", "connecting", "watching", "refused", "unavailable", "unsupported"];
const ERRORS = { bad_rule: "nk_err_bad_rule", bad_target: "nk_err_bad_target", bad_color: "nk_err_bad_color",
  bad_effect: "nk_err_bad_effect", too_many_rules: "nk_err_too_many" };
const GRID_COLS = 8;
const copy = (x) => JSON.parse(JSON.stringify(x));

const newRule = (app) => ({ id: "", name: "", enabled: true, app: app || "", text: "", effect: "flash",
  target: { device: "displaypad", page: "", key: 0 }, color: "#ff8800", picture: "", seconds: 5, back_s: 0 });

export async function mount(el) {
  scope = makeScope();
  const me = scope;
  const fr = frame(el, "notify_keys", false);
  const S = { settings: { dnd: true, rules: [] }, status: { watcher: "off", seen: [], fired: [] },
    dpPages: [], pads: [], padPages: {} };
  const head = h("div", { id: "nk-head" });
  const body = h("div", { id: "nk-body" });
  const seenList = h("datalist", { id: "nk-seen-apps" });
  fr.main.append(withId("nk-main", panel(t("nk_title"), head, body, seenList)));

  async function save(rules, dnd) {
    const params = {};
    if (rules) params.rules = rules;
    if (dnd !== undefined) params.dnd = dnd;
    const r = await bc.call("notify_keys.set", params);
    if (!me.alive) return false;
    if (!r.ok) { toast(ERRORS[r.code] ? t(ERRORS[r.code]) : errText(r), "err"); draw(); return false; }
    S.settings = r.settings; S.status = r.status;
    draw();
    toast(t("settings_saved"), "ok");
    return true;
  }

  const check = (label, checked, fn) => {
    const box = h("input", { type: "checkbox", checked });
    box.addEventListener("change", () => fn(box.checked));
    return h("label", { class: "check" }, box, h("span", null, label));
  };

  async function padPages(pad) {
    if (!pad || S.padPages[pad]) return;
    const r = await bc.call("vpads.keys", { pad });
    if (me.alive && r.ok && Array.isArray(r.pages)) S.padPages[pad] = r.pages;
  }

  function keyGrid(r, label, onPick) {
    const t0 = r.target;
    let rows = 2, cols = 6, stride = 6;
    if (t0.device === "vpad") {
      const p = S.pads.find((x) => x.id === t0.pad);
      rows = (p && p.rows) || 3; cols = (p && p.cols) || 4; stride = GRID_COLS;
    }
    const grid = h("div", { class: "nk-keys", role: "group", "aria-label": label,
      style: `display:grid;grid-template-columns:repeat(${cols},28px);gap:4px` });
    for (let y = 0; y < rows; y++) {
      for (let x = 0; x < cols; x++) {
        const idx = y * stride + x;
        const on = t0.key === idx;
        const b = h("button", { class: "btn" + (on ? " primary" : ""), type: "button", "aria-pressed": on ? "true" : "false",
          "aria-label": t("nk_key") + " " + (y * cols + x + 1), style: "min-width:0;padding:4px 0" }, String(y * cols + x + 1));
        b.addEventListener("click", () => onPick(idx));
        grid.append(b);
      }
    }
    return grid;
  }

  function ruleCard(rules, i) {
    const r = rules[i];
    const label = r.name || t("nk_rule_n", { n: i + 1 });
    const edit = (fn) => { const n = copy(rules); fn(n[i]); return save(n); };
    const name = h("input", { class: "field", type: "text", maxlength: 40, value: r.name, placeholder: t("nk_rule_n", { n: i + 1 }),
      "aria-label": label + ": " + t("nk_rule_name") });
    name.addEventListener("change", () => edit((x) => { x.name = name.value.trim(); }));
    const app = h("input", { class: "field", type: "text", list: "nk-seen-apps", autocomplete: "off", spellcheck: "false",
      maxlength: 100, value: r.app, placeholder: t("nk_any_app"), "aria-label": label + ": " + t("nk_app") });
    app.addEventListener("change", () => edit((x) => { x.app = app.value.trim(); }));
    const text = h("input", { class: "field", type: "text", autocomplete: "off", spellcheck: "false", maxlength: 100,
      value: r.text, "aria-label": label + ": " + t("nk_text") });
    text.addEventListener("change", () => edit((x) => { x.text = text.value.trim(); }));
    const effect = h("select", { class: "field", "aria-label": label + ": " + t("nk_effect") },
      EFFECTS.map((e) => h("option", { value: e }, t("nk_effect_" + e))));
    effect.value = r.effect;
    effect.addEventListener("change", () => edit((x) => {
      x.effect = effect.value;
      if (x.effect === "page" && x.target.device === "displaypad" && !x.target.page && S.dpPages[0]) x.target.page = S.dpPages[0].name;
      if (x.effect === "page" && x.target.device === "vpad" && x.target.page == null) x.target.page = 0;
    }));

    const dev = h("select", { class: "field", "aria-label": label + ": " + t("nk_target") },
      h("option", { value: "displaypad" }, t("nk_dev_displaypad")),
      S.pads.map((p) => h("option", { value: "vpad:" + p.id }, p.name)));
    dev.value = r.target.device === "vpad" ? "vpad:" + r.target.pad : "displaypad";
    if (dev.value !== (r.target.device === "vpad" ? "vpad:" + r.target.pad : "displaypad")) {
      dev.append(h("option", { value: "vpad:" + r.target.pad }, r.target.pad));
      dev.value = "vpad:" + r.target.pad;
    }
    dev.addEventListener("change", async () => {
      if (dev.value === "displaypad") return edit((x) => { x.target = { device: "displaypad", page: "", key: 0 }; });
      const pad = dev.value.slice(5);
      await padPages(pad);
      edit((x) => { x.target = { device: "vpad", pad, page: x.effect === "page" ? 0 : null, key: 0 }; });
    });

    const page = h("select", { class: "field", "aria-label": label + ": " + t("nk_page") });
    if (r.target.device === "displaypad") {
      if (r.effect !== "page") page.append(h("option", { value: "" }, t("nk_page_current")));
      for (const p of S.dpPages) page.append(h("option", { value: p.name }, p.name));
      if (r.target.page && !S.dpPages.some((p) => p.name === r.target.page)) page.append(h("option", { value: r.target.page }, r.target.page));
      page.value = r.target.page;
      page.addEventListener("change", () => edit((x) => { x.target.page = page.value; }));
    } else {
      const pages = S.padPages[r.target.pad] || [];
      if (r.effect !== "page") page.append(h("option", { value: "" }, t("nk_page_current")));
      for (const p of pages) page.append(h("option", { value: String(p.id) }, p.name || String(p.id)));
      page.value = r.target.page == null ? "" : String(r.target.page);
      page.addEventListener("change", () => edit((x) => { x.target.page = page.value === "" ? null : Number(page.value); }));
    }

    const color = colorInput({ class: "colorin", value: r.color, "aria-label": label + ": " + t("nk_color") });
    color.addEventListener("change", () => edit((x) => { x.color = color.value; }));
    const secs = h("input", { class: "field", type: "number", min: 1, max: 60, step: 1, value: r.seconds,
      "aria-label": label + ": " + t("nk_seconds") });
    secs.addEventListener("change", () => edit((x) => { x.seconds = Math.max(1, Math.min(60, Number(secs.value) || 5)); }));
    const back = h("input", { class: "field", type: "number", min: 0, max: 600, step: 1, value: r.back_s,
      "aria-label": label + ": " + t("nk_back") });
    back.addEventListener("change", () => edit((x) => { x.back_s = Math.max(0, Math.min(600, Number(back.value) || 0)); }));

    const pic = h("div", { style: "display:flex;gap:8px;align-items:center;flex-wrap:wrap" },
      h("span", { class: "help", style: "margin:0" }, r.picture ? r.picture.split("/").pop() : t("nk_picture_app")),
      h("button", { class: "btn", type: "button" }, t("nk_picture_choose")),
      r.picture ? h("button", { class: "btn", type: "button" }, t("nk_picture_app_use")) : null);
    const [choose, useApp] = pic.querySelectorAll("button");
    choose.addEventListener("click", async () => { const p = await pickFromLibrary(); if (p && me.alive) edit((x) => { x.picture = p; }); });
    if (useApp) useApp.addEventListener("click", () => edit((x) => { x.picture = ""; }));

    const testBtn = h("button", { class: "btn", type: "button" }, t("nk_test"));
    testBtn.addEventListener("click", async () => {
      const res = await bc.call("notify_keys.test", { rule: i });
      if (me.alive && !res.ok) toast(res.code === "locked" ? t("fx_test_locked") : errText(res), "err");
    });
    const del = iconBtn("trash", t("nk_remove"), () => { const n = copy(rules); n.splice(i, 1); save(n); });
    const field = (lab, ctl, grow) => h("div", { style: grow ? "flex:1 1 180px;min-width:0" : "" }, h("span", { class: "lab" }, lab), ctl);

    return h("div", { class: "nk-rule", style: "border-top:1px solid var(--line);padding:12px 0;margin-top:8px" },
      h("div", { style: "display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end" },
        check(t("nk_enabled"), r.enabled, (v) => edit((x) => { x.enabled = v; })),
        field(t("nk_rule_name"), name, true), field(t("nk_app"), app, true), field(t("nk_text"), text, true), del),
      r.text ? h("p", { class: "help" }, t("nk_text_privacy")) : null,
      h("div", { style: "display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin-top:8px" },
        field(t("nk_effect"), effect, true), field(t("nk_target"), dev, true), field(t("nk_page"), page, true),
        r.effect === "flash" ? field(t("nk_color"), color) : null,
        r.effect !== "page" ? field(t("nk_seconds"), secs) : null,
        r.effect === "page" ? field(t("nk_back"), back) : null),
      r.effect === "icon" ? h("div", { style: "margin-top:8px" }, h("span", { class: "lab" }, t("nk_picture")), pic) : null,
      r.effect !== "page" ? h("div", { style: "margin-top:8px" }, h("span", { class: "lab" }, t("nk_key")), keyGrid(r, label + ": " + t("nk_key"),
        (idx) => edit((x) => { x.target.key = idx; }))) : null,
      r.problem ? h("p", { class: "help", style: "color:var(--danger)", role: "status" }, t(r.problem === "pad_missing" ? "nk_pad_missing" : "nk_page_missing")) : null,
      h("div", { class: "actions", style: "margin-top:6px" }, testBtn));
  }

  let shown = null;          // the watcher state the status line shows
  function draw() {
    const st = S.status.watcher;
    clear(head);
    const warn = ["refused", "unavailable", "unsupported"].includes(st);
    shown = st;
    head.append(h("p", { class: "help" }, t("nk_intro")),
      h("div", { class: "status", role: "status" },
        h("span", { class: "chip" + (warn ? " warn" : "") },
          h("span", { class: "dot " + (st === "watching" ? "ok" : warn ? "bad" : "off"), "aria-hidden": "true" }), t(st === "off" && !(S.settings.rules || []).some((x) => x.enabled) ? "nk_watcher_no_rules"   // off by design, not broken
            : "nk_watcher_" + (WATCHER.includes(st) ? st : "off")))),
      check(t("nk_dnd"), !!S.settings.dnd, (v) => save(null, v)));
    clear(seenList);
    for (const a of S.status.seen || []) seenList.append(h("option", { value: a }));
    const rules = S.settings.rules || [];
    clear(body);
    rules.forEach((_r, i) => body.append(ruleCard(rules, i)));
    const add = h("button", { class: "btn", type: "button", id: "nk-add", disabled: rules.length >= 20 }, t("nk_add"));
    add.addEventListener("click", () => save(copy(rules).concat([newRule((S.status.seen || [])[0])])));
    body.append(h("div", { class: "actions" }, add));
  }

  scope.on("notify_keys.state", (_t, p) => { if (p && p.status) { S.status = p.status; if (!document.activeElement || !fr.main.contains(document.activeElement)) draw(); } });
  // The reader of the notification bus changes its state on its own thread ("connecting" to "unavailable" or
  // "watching") without an event: while the page is open its status is asked for now and then.
  const poll = async () => {
    const g = await bc.call("notify_keys.get");
    if (!me.alive) return;
    if (g.ok && g.status && g.status.watcher !== shown) {
      S.status = g.status;
      if (!document.activeElement || !fr.main.contains(document.activeElement)) draw();
    }
    me.later(poll, shown === "connecting" ? 800 : 3000);
  };
  me.later(poll, 800);

  const [g, dp, vl] = await Promise.all([bc.call("notify_keys.get"), bc.call("displaypad.list_pages"), bc.call("vpads.list")]);
  if (!me.alive) return;
  if (g.ok) { S.settings = g.settings; S.status = g.status; }
  if (dp.ok && Array.isArray(dp.pages)) S.dpPages = dp.pages;
  if (vl.ok && Array.isArray(vl.pads)) S.pads = vl.pads;
  await Promise.all([...new Set((S.settings.rules || []).filter((r) => r.target.device === "vpad").map((r) => r.target.pad))].map(padPages));
  if (!me.alive) return;
  draw();
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
