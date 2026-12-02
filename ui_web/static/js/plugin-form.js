// A plugin's value form for its key action (core/plugin_forms.py): linked dropdowns, a slider, a colour
// field, a text box, drawn from the spec the plugin hands over. The value is JSON:
//   {"v":1, <field id>: <value of each shown field>, "labels": {<select id>: <label of the chosen option>}}
//
//   pluginFormEditor(spec, value, onInput, labelId, {reload}) -> {el, get(), update(spec)}
//
// Only text nodes and form controls are made here, never markup from the plugin. The pure helpers
// (plugin-form-logic.js, re-exported here) have no DOM and are run under node by tools/test_plugin_forms.py.
import { t } from "./i18n.js";
import { h, clear } from "./ui.js";
import { colorInput } from "./colorpicker.js";
import { ruleHolds, visibleFields, offeredOptions, normalise, labelsOf, buildValue, defaultValue } from "./plugin-form-logic.js";

export { ruleHolds, visibleFields, offeredOptions, normalise, labelsOf, buildValue, defaultValue };

function parseStored(value) {
  try { const o = JSON.parse(String(value || "")); return o && typeof o === "object" && !Array.isArray(o) ? o : null; } catch (_e) { return null; }
}

/** The editor. `value`: the stored string. `onInput()`: told after a change by the user (not on the first
 *  draw). `opts.reload`: async () -> a new spec or null, behind the "Reload list" button. Returns
 *  {el, get() -> {value}, update(spec)}. */
export function pluginFormEditor(spec, value, onInput, labelId, opts = {}) {
  const stored = parseStored(value);
  const storedLabels = stored && stored.labels && typeof stored.labels === "object" ? stored.labels : {};
  let values = {}, keep = {}, changed = false;
  const host = h("div", { class: "neted" });
  const noticeEl = h("p", { class: "nethelp" });
  const reloadBtn = opts.reload ? h("button", { class: "btn", type: "button" }, t("pf_reload")) : null;
  const controls = {};   // field id -> {wrap, input, sig}

  /** Until the user changes something the stored value rules; a select whose stored value is not offered keeps
   *  it and shows it as "<name> (not found)". After a change the values are only brought into range. */
  function settle() {
    if (!changed) {
      const seed = {};
      if (stored) for (const f of spec.fields) if (stored[f.id] !== undefined) seed[f.id] = stored[f.id];
      values = normalise(spec, seed, true);
      keep = {};
      for (const f of spec.fields) {
        if (f.kind === "select" && values[f.id] !== undefined && !offeredOptions(f, values).some((o) => o.value === String(values[f.id]))) keep[f.id] = true;
      }
    } else {
      values = normalise(spec, values, keep);
      for (const k of Object.keys(keep)) if (values[k] === undefined) delete keep[k];
    }
  }

  function selectOptions(f) {
    const offered = offeredOptions(f, values);
    const nodes = [];
    const missing = keep[f.id] ? String(values[f.id]) : null;
    if (missing !== null && !offered.some((o) => o.value === missing)) {
      nodes.push(h("option", { value: missing }, t("pf_missing", { name: storedLabels[f.id] || missing })));
    }
    const groups = new Map();
    for (const o of offered) {
      const opt = h("option", { value: o.value }, o.label);
      if (o.group) {
        if (!groups.has(o.group)) { const g = h("optgroup", { label: o.group }); groups.set(o.group, g); nodes.push(g); }
        groups.get(o.group).append(opt);
      } else nodes.push(opt);
    }
    if (!nodes.length) nodes.push(h("option", { value: "" }, t("pf_none")));
    return nodes;
  }

  function control(f, first_) {
    const id = first_ ? labelId : undefined;
    if (f.kind === "select") {
      const sel = h("select", { class: "field", id });
      sel.addEventListener("change", () => user(f.id, sel.value));
      return { input: sel };
    }
    if (f.kind === "range") {
      const rng = h("input", { class: "field-range", type: "range", min: f.min, max: f.max, step: f.step || 1, id, style: "flex:1;min-width:0" });
      const num = h("span", { class: "rangeval", style: "min-width:3.2em;text-align:right" });
      rng.addEventListener("input", () => { num.textContent = rng.value; user(f.id, Number(rng.value)); });
      return { input: rng, extra: num, row: true };
    }
    if (f.kind === "color") {
      const c = colorInput({ id, value: f.default, "aria-label": f.label });
      c.addEventListener("change", () => user(f.id, c.value));
      return { input: c };
    }
    const inp = h("input", { class: "field", type: "text", id, autocomplete: "off", spellcheck: "false" });
    inp.addEventListener("input", () => user(f.id, inp.value));
    return { input: inp };
  }

  function build() {
    clear(host);
    for (const k of Object.keys(controls)) delete controls[k];
    spec.fields.forEach((f, n) => {
      const c = control(f, n === 0);
      const lab = h("span", { class: "lab" }, f.label || f.id);
      const body = c.row ? h("div", { class: "inline-row", style: "align-items:center" }, c.input, c.extra) : c.input;
      const wrap = h("div", { class: "netfield" }, lab, body);
      if (!c.input.id) c.input.setAttribute("aria-label", f.label || f.id);
      c.wrap = wrap;
      controls[f.id] = c;
      host.append(wrap);
    });
    const foot = h("div", { class: "inline-row", style: "align-items:center" }, noticeEl);
    if (reloadBtn) foot.append(reloadBtn);
    host.append(foot);
    refresh();
  }

  function refresh() {
    settle();
    for (const f of spec.fields) {
      const c = controls[f.id];
      const shown = values[f.id] !== undefined;
      c.wrap.hidden = !ruleHolds(f.show_when, values);
      if (f.kind === "select") {
        const sig = JSON.stringify([selectOptions(f).map((n) => n.textContent), keep[f.id] || false]);
        if (c.sig !== sig) { clear(c.input); selectOptions(f).forEach((n) => c.input.append(n)); c.sig = sig; }
        c.input.value = values[f.id] !== undefined ? String(values[f.id]) : "";
      } else if (f.kind === "range") {
        if (shown) { c.input.value = values[f.id]; c.extra.textContent = String(values[f.id]); }
      } else if (f.kind === "color") {
        if (shown) c.input.value = values[f.id];
      } else if (shown) c.input.value = values[f.id];
    }
    noticeEl.textContent = spec.notice || "";
    noticeEl.className = "nethelp" + (spec.tone ? " " + spec.tone : "");
    noticeEl.style.color = spec.tone === "err" ? "var(--danger)" : spec.tone === "warn" ? "var(--beak)" : "";
    noticeEl.hidden = !spec.notice;
  }

  function user(id, v) {
    changed = true;
    // what was picked is no longer "not found"; what depends on it is offered afresh
    const at = spec.fields.findIndex((f) => f.id === id);
    spec.fields.forEach((f, n) => { if (n >= at) delete keep[f.id]; });
    values[id] = v;
    refresh();
    onInput();
  }

  if (reloadBtn) {
    reloadBtn.addEventListener("click", async () => {
      reloadBtn.disabled = true;
      noticeEl.hidden = false; noticeEl.textContent = t("pf_loading");
      try {
        await new Promise((r) => setTimeout(r, 1500));
        const next = await opts.reload();
        if (next && next.fields) update(next);
      } finally { reloadBtn.disabled = false; refresh(); }
    });
  }

  function update(next) {
    spec = next;
    build();
  }

  build();
  return {
    el: host,
    update,
    get: () => {
      // A stored value is handed back as it was until the user changes something.
      if (!changed && stored && String(value || "").trim()) return { value: String(value) };
      const v = normalise(spec, values, keep);
      const required = spec.fields.some((f) => f.required && f.kind === "select" && ruleHolds(f.show_when, v) && v[f.id] === undefined);
      return { value: required ? "" : buildValue(spec, v, { ...storedLabels, ...labelsOf(spec, v) }) };
    },
  };
}
