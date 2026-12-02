// The pure logic of a plugin's value form (js/plugin-form.js draws it): which fields and options are
// offered for the current values, the value built from them. No DOM, so tools/test_plugin_forms.py runs it
// under node.

const inList = (list, v) => Array.isArray(list) && list.map(String).includes(String(v));

/** Does every entry of a `when` / `show_when` rule hold for the current values? */
export function ruleHolds(rule, values) {
  if (!rule) return true;
  return Object.entries(rule).every(([id, list]) => values[id] !== undefined && inList(list, values[id]));
}

/** The fields to show for the current values, in order. */
export function visibleFields(spec, values) {
  return spec.fields.filter((f) => ruleHolds(f.show_when, values));
}

/** The options of a select field that the current values offer. */
export function offeredOptions(field, values) {
  return (field.options || []).filter((o) => ruleHolds(o.when, values));
}

/** The values with every shown field in range: a hidden field is dropped, a select whose value is no longer offered
 *  goes to its first option (or the field's default when that is offered), a range is clamped, a colour is
 *  upper case. `keep`: ids of selects whose stored value is kept although it is not offered (`true`: all). */
export function normalise(spec, values, keep = {}) {
  const out = {};
  for (const f of spec.fields) {
    if (!ruleHolds(f.show_when, out)) continue;
    const cur = values[f.id];
    if (f.kind === "select") {
      const offered = offeredOptions(f, out);
      if ((keep === true || (keep && keep[f.id])) && cur !== undefined && cur !== "") { out[f.id] = String(cur); continue; }
      if (!offered.length) continue;
      if (cur !== undefined && offered.some((o) => o.value === String(cur))) out[f.id] = String(cur);
      else out[f.id] = (f.default !== undefined && offered.some((o) => o.value === f.default)) ? f.default : offered[0].value;
    } else if (f.kind === "range") {
      const n = Math.round(Number(cur === undefined ? f.default : cur));
      out[f.id] = Math.max(f.min, Math.min(f.max, Number.isFinite(n) ? n : f.default));
    } else if (f.kind === "color") {
      out[f.id] = /^#[0-9a-f]{6}$/i.test(String(cur)) ? String(cur).toUpperCase() : f.default;
    } else {
      out[f.id] = cur === undefined || cur === null ? (f.default || "") : String(cur);
    }
  }
  return out;
}

/** The label of the chosen option of every shown select. */
export function labelsOf(spec, values) {
  const labels = {};
  for (const f of visibleFields(spec, values)) {
    if (f.kind !== "select" || values[f.id] === undefined) continue;
    const o = offeredOptions(f, values).find((x) => x.value === String(values[f.id]));
    if (o) labels[f.id] = o.label;
  }
  return labels;
}

/** The JSON string of the shown fields' values. `labels` (id -> label) is kept only for shown selects. */
export function buildValue(spec, values, labels = {}) {
  const out = { v: 1 };
  const shown = visibleFields(spec, values);
  for (const f of shown) {
    if (values[f.id] === undefined) continue;
    out[f.id] = f.kind === "range" ? Math.round(Number(values[f.id])) : values[f.id];
  }
  const lab = {};
  for (const f of shown) if (f.kind === "select" && labels[f.id] !== undefined && values[f.id] !== undefined) lab[f.id] = labels[f.id];
  out.labels = lab;
  return JSON.stringify(out);
}

/** The value of a form left as it is drawn first (first options, defaults), or "" when a required select
 *  has nothing to offer. */
export function defaultValue(spec) {
  const vals = normalise(spec, {});
  for (const f of visibleFields(spec, vals)) if (f.required && f.kind === "select" && vals[f.id] === undefined) return "";
  return buildValue(spec, vals, labelsOf(spec, vals));
}
