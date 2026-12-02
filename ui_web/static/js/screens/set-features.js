// Settings > Features (core/features.py): one switch per optional feature, in four groups, each with one
// line of what it does and, while it is on, a link to its own settings. Nothing feature-specific is set
// here. A switch acts at once (no restart). Only at the PC (features.set is pc_only).
import { t } from "../i18n.js";
import { h, clear, toast, makeScope } from "../ui.js";
import * as shell from "../shell-state.js";
import * as features from "../features.js";
import { frame, panel, errText } from "./set-common.js";

let scope = null;

/** Where a feature's own settings are: its route, and the panel on the general settings page. */
function settingsLink(f) {
  if (!f.route) return null;
  const onclick = f.route === "settings" && f.el ? (e) => { e.preventDefault(); shell.set({ focus: f.el }); } : null;
  return h("a", { class: "featlink", href: "#/" + f.route, onclick }, t("feat_settings_link"));
}

export async function mount(el) {
  scope = makeScope();
  const S = { busy: new Set() };

  function row(f) {
    const id = "feat-sw-" + f.id;
    const box = h("input", { type: "checkbox", role: "switch", id, checked: !!f.on,
      disabled: (!f.available && !f.on) || S.busy.has(f.id), "aria-describedby": "feat-desc-" + f.id });
    box.addEventListener("change", async () => {
      const want = box.checked;
      S.busy.add(f.id);
      box.disabled = true;
      const r = await features.set(f.id, want);
      S.busy.delete(f.id);
      if (!scope || !scope.alive) return;
      if (!r || !r.ok) { toast(errText(r), "err"); box.checked = !want; box.disabled = false; return; }
      toast(t(want ? "feat_now_on" : "feat_now_off", { name: features.label(f.id) }), "ok");
      draw(id);
    });
    const why = f.reason ? t("focus_why_" + f.reason) : "";
    const note = !f.available ? (f.reason ? t("feat_unavailable_why", { why }) : t(f.later ? "feat_later" : "feat_unavailable")) : null;
    return h("div", { class: "featrow" + (f.on ? " on" : ""), id: "feat-" + f.id },
      h("label", { class: "featsw", for: id }, box, h("span", { class: "featname" }, features.label(f.id))),
      f.on && f.available ? settingsLink(f) : null,
      h("p", { class: "featdesc", id: "feat-desc-" + f.id }, t("feat_" + f.id + "_desc"),
        note ? h("span", { class: "featnote" }, " " + note) : null));
  }

  function draw(focusId) {
    const fr = frame(el, "features", false);
    const list = features.state() || [];
    const body = h("div", { class: "featpage" },
      h("p", { class: "help featintro" }, t("feat_intro")));
    for (const g of features.groupIds()) {
      const rows = list.filter((f) => f.group === g);
      if (!rows.length) continue;
      body.append(h("div", { id: "feat-group-" + g }, panel(t("feat_group_" + g), h("div", { class: "featlist" }, rows.map(row)))));
    }
    if (!list.length) body.append(h("p", { class: "help" }, t("feat_none")));
    fr.main.append(body);
    if (focusId) { const b = document.getElementById(focusId); if (b) b.focus({ preventScroll: true }); }
  }

  await features.load(true);
  if (!scope.alive) return;
  draw();
  // Switched elsewhere (a feature's own page, another window): drawn again, the focus kept.
  scope.add(features.onChange(() => {
    if (!scope || !scope.alive) return;
    const a = document.activeElement;
    draw(a && a.id && a.id.startsWith("feat-sw-") ? a.id : null);
  }));
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
