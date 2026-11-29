// A plugin's own page (core/plugin_pages.py): the blocks plugins.page returns, drawn with the window's
// controls. Text goes into text nodes only. When the plugin asks for a refresh (plugins.page) the page is
// fetched again; with the same structure the values are put in place, and a control someone is using
// (a focused field, a slider being dragged) keeps what is in it. A different structure is drawn anew.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, append, clear, toast, confirmDialog } from "./ui.js";
import { colorInput } from "./colorpicker.js";

const TONE_DOT = { ok: "ok", warn: "warn", err: "bad", info: "update", muted: "off", "": "off" };
const REFRESH_MS = 250;

/** The structure of a page: types and keys in order (and a select's options), so a refresh knows whether
 *  the values can be put in place. */
export function signature(blocks) {
  const out = [];
  (function walk(list) {
    for (const b of list || []) {
      out.push(b.type + ":" + (b.key || "") + (b.type === "select" ? ":" + (b.options || []).map((o) => o.value).join("|") : ""));
      if (b.blocks) { out.push("["); walk(b.blocks); out.push("]"); }
    }
  })(blocks);
  return out.join(",");
}

const fmtNum = (v, unit) => String(v) + (unit ? " " + unit : "");

/** pluginPage(id) -> {el, refresh(), dispose()}. */
export function pluginPage(id) {
  const el = h("div", { class: "pp", "data-plugin": id });
  const body = h("div", { class: "pp-body" });
  const foot = h("div", { class: "pp-foot" });
  el.append(body, foot);
  let sig = null;
  let updaters = [];
  let alive = true;
  let timer = null;
  let loading = false;
  let again = false;
  let uid = 0;

  const off = bc.on("plugins.page", (_t, p) => { if (p && p.id === id) schedule(); });

  function schedule() {
    if (!alive || timer) return;
    timer = setTimeout(() => { timer = null; refresh(); }, REFRESH_MS);
  }

  async function refresh() {
    if (!alive) return;
    if (loading) { again = true; return; }
    loading = true;
    let r;
    try { r = await bc.call("plugins.page", { id }); } finally { loading = false; }
    if (!alive) return;
    if (!r || !r.ok) showError(r || {});
    else {
      const s = signature(r.blocks);
      if (s === sig) { const all = flat(r.blocks); updaters.forEach((u, i) => u(all[i])); }
      else build(r.blocks, s);
      showNotes(r.notes || []);
    }
    if (again) { again = false; schedule(); }
  }

  function flat(blocks) {
    const out = [];
    (function walk(list) { for (const b of list || []) { out.push(b); if (b.blocks) walk(b.blocks); } })(blocks);
    return out;
  }

  function showError(r) {
    sig = null; updaters = [];
    const text = r.code === "page_timeout" ? t("plugin_page_timeout")
      : t("plugin_page_error", { err: r.error || "?" });
    clear(body).append(h("div", { class: "msg err", role: "alert" }, text,
      h("button", { class: "btn", type: "button", style: "margin-left:auto", onclick: () => refresh() }, t("plugin_page_retry"))));
  }

  function showNotes(notes) {
    clear(foot);
    if (!notes.length) return;
    foot.append(h("details", { class: "pp-notes" }, h("summary", null, t("plugin_page_notes", { n: notes.length })),
      h("ul", null, notes.map((n) => h("li", null, n)))));
  }

  async function send(key, value) {
    const r = await bc.call("plugins.page_event", { id, key, value });
    if (!alive) return;
    if (!r || !r.ok) toast(t("plugin_page_error", { err: (r && r.error) || "?" }), "err");
    else if (r.message) toast(r.message, "ok");
  }

  function build(blocks, s) {
    sig = s;
    updaters = [];
    clear(body);
    append(body, [blocks.map(block)]);
    if (!blocks.length) body.append(h("div", { class: "empty" }, t("plugin_page_empty")));
  }

  // Each block returns its element and registers one updater, in the order of flat().
  function block(b) {
    const make = KINDS[b.type];
    if (!make) { updaters.push(() => {}); return null; }
    return make(b);
  }

  const busy = (node) => node.contains(document.activeElement);

  function labelled(b, control, forId) {
    return h("div", { class: "pp-ctl" + (b.disabled ? " off" : "") },
      b.label ? h("label", { class: "lab", for: forId || null }, b.label) : null, control,
      b.hint ? h("div", { class: "help" }, b.hint) : null);
  }

  const KINDS = {
    heading(b) {
      const e = h("h3", { class: "pp-h" }, b.text);
      updaters.push((n) => { e.textContent = n.text; });
      return e;
    },
    text(b) {
      const e = h("p", { class: "pp-text" + (b.tone ? " " + b.tone : "") }, b.text);
      updaters.push((n) => { e.textContent = n.text; e.className = "pp-text" + (n.tone ? " " + n.tone : ""); });
      return e;
    },
    status(b) {
      const dot = h("span", { class: "dot " + TONE_DOT[b.tone || ""], "aria-hidden": "true" });
      const txt = h("span", null, b.text);
      updaters.push((n) => { dot.className = "dot " + TONE_DOT[n.tone || ""]; txt.textContent = n.text; });
      return h("div", { class: "pp-status", role: "status" }, dot, txt);
    },
    progress(b) {
      const fill = h("span", { style: "width:" + Math.round(b.value * 1000) / 10 + "%" });
      const bar = h("div", { class: "pp-bar", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(Math.round(b.value * 100)) }, fill);
      const txt = h("span", { class: "pp-prog-t" }, b.text);
      updaters.push((n) => {
        fill.style.width = Math.round(n.value * 1000) / 10 + "%";
        bar.setAttribute("aria-valuenow", String(Math.round(n.value * 100)));
        txt.textContent = n.text;
      });
      return h("div", { class: "pp-prog" }, bar, txt);
    },
    image(b) {
      const img = h("img", { class: "pp-img", src: b.src, alt: b.alt || "", style: "max-width:" + b.size + "px;max-height:" + b.size + "px" });
      updaters.push((n) => { if (img.getAttribute("src") !== n.src) img.src = n.src; img.alt = n.alt || ""; });
      return img;
    },
    divider() { updaters.push(() => {}); return h("hr", { class: "pp-hr" }); },
    field(b) {
      const fid = "pp-" + id + "-" + (++uid);
      const inp = h("input", { class: "field", id: fid, type: b.kind === "password" ? "password" : b.kind === "number" ? "number" : "text",
        autocomplete: "off", spellcheck: "false", placeholder: b.placeholder || null, disabled: !!b.disabled,
        min: b.kind === "number" ? b.min : null, max: b.kind === "number" ? b.max : null, step: b.kind === "number" ? b.step : null, value: String(b.value) });
      inp.addEventListener("change", () => send(b.key, b.kind === "number" ? Number(inp.value) : inp.value));
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") inp.blur(); });
      updaters.push((n) => { inp.disabled = !!n.disabled; if (!busy(inp)) inp.value = String(n.value); });
      return labelled(b, inp, fid);
    },
    textarea(b) {
      const fid = "pp-" + id + "-" + (++uid);
      const ta = h("textarea", { class: "field pp-ta", id: fid, rows: b.rows, placeholder: b.placeholder || null, disabled: !!b.disabled, spellcheck: "false", value: b.value });
      ta.addEventListener("change", () => send(b.key, ta.value));
      updaters.push((n) => { ta.disabled = !!n.disabled; if (!busy(ta)) ta.value = n.value; });
      return labelled(b, ta, fid);
    },
    toggle(b) {
      const box = h("input", { type: "checkbox", disabled: !!b.disabled });
      box.checked = !!b.value;
      box.addEventListener("change", () => send(b.key, box.checked));
      updaters.push((n) => { box.disabled = !!n.disabled; box.checked = !!n.value; });
      return h("div", { class: "pp-ctl" }, h("label", { class: "check" }, box, h("span", null, b.label)),
        b.hint ? h("div", { class: "help" }, b.hint) : null);
    },
    slider(b) {
      const fid = "pp-" + id + "-" + (++uid);
      const inp = h("input", { type: "range", id: fid, min: b.min, max: b.max, step: b.step, value: b.value, disabled: !!b.disabled });
      const out = h("output", { for: fid }, fmtNum(b.value, b.unit));
      let held = false;
      inp.addEventListener("pointerdown", () => { held = true; });
      inp.addEventListener("pointerup", () => { held = false; });
      inp.addEventListener("input", () => { out.textContent = fmtNum(inp.value, b.unit); });
      inp.addEventListener("change", () => { held = false; send(b.key, Number(inp.value)); });
      updaters.push((n) => {
        inp.disabled = !!n.disabled;
        if (held) return;
        inp.value = n.value; out.textContent = fmtNum(n.value, n.unit);
      });
      return labelled(b, h("div", { class: "range-row" }, inp, out), fid);
    },
    select(b) {
      const fid = "pp-" + id + "-" + (++uid);
      const sel = h("select", { class: "field", id: fid, disabled: !!b.disabled },
        (b.options || []).map((o) => h("option", { value: o.value }, o.label)));
      sel.value = b.value;
      sel.addEventListener("change", () => send(b.key, sel.value));
      updaters.push((n) => { sel.disabled = !!n.disabled; if (!busy(sel)) sel.value = n.value; });
      return labelled(b, sel, fid);
    },
    color(b) {
      const fid = "pp-" + id + "-" + (++uid);
      const inp = colorInput({ id: fid, value: b.value, disabled: !!b.disabled, "aria-label": b.label || null });
      const out = h("output", { class: "rgbhex", for: fid }, b.value);
      inp.addEventListener("input", () => { out.textContent = inp.value; });
      inp.addEventListener("change", () => { out.textContent = inp.value; send(b.key, inp.value); });
      updaters.push((n) => {
        inp.disabled = !!n.disabled;
        if (inp.getAttribute("aria-expanded") === "true") return;    // the picker is open
        inp.value = n.value; out.textContent = n.value;
      });
      return labelled(b, h("span", { class: "rgbcf" }, inp, out), fid);
    },
    button(b) {
      const btn = h("button", { class: "btn" + (b.style ? " " + b.style : ""), type: "button", disabled: !!b.disabled }, b.label);
      let confirm = b.confirm;
      btn.addEventListener("click", async () => {
        if (confirm && !(await confirmDialog({ title: b.label, message: confirm, okLabel: b.label, danger: b.style === "danger" }))) return;
        send(b.key, null);
      });
      updaters.push((n) => { btn.disabled = !!n.disabled; btn.textContent = n.label; btn.className = "btn" + (n.style ? " " + n.style : ""); confirm = n.confirm; });
      return h("div", { class: "pp-btn" }, btn, b.hint ? h("div", { class: "help" }, b.hint) : null);
    },
    section(b) {
      const title = h("div", { class: "pp-sect" }, b.title);
      updaters.push((n) => { title.textContent = n.title; });
      return h("section", { class: "pp-section" }, b.title ? title : null, (b.blocks || []).map(block));
    },
    row(b) {
      updaters.push(() => {});
      return h("div", { class: "pp-row" }, (b.blocks || []).map(block));
    },
  };

  refresh();
  return {
    el,
    refresh,
    dispose() { alive = false; off(); if (timer) clearTimeout(timer); },
  };
}
