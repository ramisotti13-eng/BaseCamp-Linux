// The "Vorlage" row above an Everest keyboard: choose a colour preset, save the picture as one, delete an own one.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, toast, promptDialog, confirmDialog } from "./ui.js";

/** The listing split into the names of the built-in and of the own presets (the order is kept). */
export function optionGroups(list) {
  const out = { builtin: [], own: [] };
  for (const p of list || []) (p.builtin ? out.builtin : out.own).push(p.name);
  return out;
}

/**
 * device: "everest_max" or "everest60". current(): {leds, side, brightness} of the picture now.
 * onPick(preset): gets the listing entry. Returns {el, reload}.
 */
export function presetRow({ device, scope, current, onPick }) {
  let list = [];
  const sel = h("select", { class: "field", id: "pre-sel", "aria-label": t("pre_label") });
  const saveBtn = h("button", { class: "btn", type: "button" }, t("pre_save"));
  const delBtn = h("button", { class: "btn", type: "button", disabled: true }, t("pre_delete"));
  const el = h("div", { class: "preset-row" },
    h("label", { class: "lab", for: "pre-sel" }, t("pre_label")), sel, saveBtn, delBtn);

  const isOwn = (name) => list.some((p) => p.name === name && !p.builtin);
  const fail = (r) => toast(r.code === "builtin" ? t("pre_builtin") : r.code === "missing" ? t("pre_missing") : (r.error || String(r.code || "")), "err");

  function fill(keep) {
    const g = optionGroups(list);
    while (sel.firstChild) sel.removeChild(sel.firstChild);
    sel.append(h("option", { value: "" }, t("pre_choose")));
    for (const n of g.builtin) sel.append(h("option", { value: n }, n));
    if (g.own.length) {
      const og = h("optgroup", { label: t("pre_own") });
      for (const n of g.own) og.append(h("option", { value: n }, n));
      sel.append(og);
    }
    sel.value = list.some((p) => p.name === keep) ? keep : "";
    delBtn.disabled = !isOwn(sel.value);
  }

  async function reload() {
    const keep = sel.value;
    const r = await bc.call(device + ".presets");
    if (scope && !scope.alive) return;
    if (r && r.ok !== false && Array.isArray(r.presets)) { list = r.presets; fill(keep); }
  }

  sel.addEventListener("focus", reload);
  sel.addEventListener("change", async () => {
    delBtn.disabled = !isOwn(sel.value);
    if (!sel.value) return;
    const name = sel.value;
    await reload();
    const p = list.find((x) => x.name === name);
    if (!p) { toast(t("pre_missing"), "err"); return; } // deleted elsewhere: the list is fresh now, nothing is applied
    sel.value = name;
    delBtn.disabled = !isOwn(name);
    onPick(p);
  });

  saveBtn.addEventListener("click", async () => {
    const name = await promptDialog({ title: t("pre_save"), label: t("pre_name"), value: isOwn(sel.value) ? sel.value : "" });
    if (!name) return;
    await reload();
    if (isOwn(name) && !(await confirmDialog({ title: t("pre_save"), message: t("pre_overwrite", { name }) }))) return;
    const c = current();
    const r = await bc.call(device + ".save_preset", { name, leds: c.leds, side: c.side, brightness: c.brightness });
    if (!r || r.ok === false) { fail(r || {}); return; }
    list = r.presets || list;
    fill(name);
  });

  delBtn.addEventListener("click", async () => {
    const name = sel.value;
    if (!isOwn(name)) return;
    if (!(await confirmDialog({ title: t("pre_delete"), message: t("pre_delete_ask", { name }), okLabel: t("pre_delete"), danger: true }))) return;
    const r = await bc.call(device + ".delete_preset", { name });
    if (!r || r.ok === false) { fail(r || {}); await reload(); return; }
    list = r.presets || list;
    fill("");
  });

  reload();
  return { el, reload };
}
