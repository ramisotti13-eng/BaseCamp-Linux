// The step list of a key: the steps after the key's own action, each with a pause before it, and the run
// options of the list. Used by the key editor of the DisplayPad (window and phone), the virtual pads and the
// MacroPad, and inside every state of a key with several states (key-action-form.js).
//
//   stepList(ctx, {steps, onChange, max = 19, idPrefix = "ins-step"}) -> {el, value()}
//   runOptions(run, onChange, list?) -> {el, value()}   (with the step list: shown only while it has a step)
//
// ctx is {types, pages, newPage, onPicture} as key-action-form.js's makeValueEditor takes it. A step is
// {type, action, target?, delay_ms?}. A page step can only be the last one (core/key_steps.py), so the type
// menu offers "page" in the last row alone and the up and down buttons do not move one off the end.
// value() gives the cleaned list: no "none" rows, delay_ms only when above 0.
import { t } from "./i18n.js";
import { h, clear } from "./ui.js";
import { makeValueEditor, makeTypeSelect } from "./key-action-form.js";

const MAX_DELAY = 60000;
const NOT_A_STEP = ["popup"];

export function stepList(ctx, { steps, onChange, max = 19, idPrefix = "ins-step" } = {}) {
  const sctx = { get types() { return ctx.types; }, get pages() { return ctx.pages; }, newPage: false, onPicture: null };
  const rows = (Array.isArray(steps) ? steps : []).filter((s) => s && typeof s === "object" && typeof s.type === "string")
    .map((s) => ({ type: s.type, value: s.action || "", target: s.target, delay: Number(s.delay_ms) || 0 }));
  const host = h("div", { class: "steplist" });
  const addBtn = h("button", { class: "btn", type: "button", onclick: () => {
    // before a page step: that one has to stay last
    const at = rows.length && rows[rows.length - 1].type === "page" ? rows.length - 1 : rows.length;
    rows.splice(at, 0, { type: "none", value: "", delay: 0 }); build(); touch();
  } }, t("dp_step_add"));
  const limit = h("span", { class: "help", style: "margin-left:8px" }, t("dp_step_limit", { n: max }));
  const touch = () => { if (onChange) onChange(); };
  let dragFrom = -1;
  const countFns = [];

  function build() {
    clear(host);
    rows.forEach((r, i) => host.append(row(r, i)));
    addBtn.disabled = rows.length >= max;
    limit.hidden = rows.length < max;
    for (const fn of countFns) fn(rows.length);
  }

  function row(r, i) {
    const last = i === rows.length - 1;
    const id = idPrefix + "-" + i;
    // "page" only in the last row. A page step of an old chain that is not last stays what it is, with a warning
    // under the row: dropping it silently on Apply would lose it, and the core refuses to save it as it is.
    const misplaced = r.type === "page" && !last;
    let ed;
    const valHost = h("div", { class: "grow" });
    const sel = makeTypeSelect(sctx, id + "-type", r.type, () => {
      r.type = sel.value; r.value = ""; r.target = undefined; buildVal(); touch();
    }, t("dp_insp_action"), { exclude: last || misplaced ? NOT_A_STEP : [...NOT_A_STEP, "page"] });
    if (!last && !misplaced) for (const o of [...sel.querySelectorAll('option[value="page"]')]) o.remove();
    function buildVal() {
      clear(valHost);
      ed = makeValueEditor(sctx, r.type, r.value, r.target ?? r.value, () => { const g = ed.get(); r.value = g.value; r.target = g.target; touch(); }, id + "-val", true);
      valHost.append(ed.el);
      r.get = () => ed.get();
    }
    buildVal();
    const wait = h("input", { class: "field plain", id: id + "-wait", type: "number", min: 0, max: MAX_DELAY, step: 100,
      value: r.delay, "aria-label": t("dp_step_wait"), title: t("dp_step_wait") });
    wait.addEventListener("input", () => { r.delay = Math.max(0, Math.min(MAX_DELAY, Math.round(Number(wait.value) || 0))); touch(); });
    const move = (to) => { rows.splice(to, 0, rows.splice(i, 1)[0]); build(); touch(); };
    const wrap = h("div", { class: "steprow", draggable: "true" },
      h("div", { class: "stepwait" }, h("label", { class: "lab", for: id + "-wait" }, t("dp_step_wait")), wait),
      // labelled like the pause: an action list and a value with no word above them were guesswork
      h("div", { class: "steptype" }, h("span", { class: "lab" }, t("dp_insp_action")), sel),
      h("div", { class: "stepval" }, h("span", { class: "lab" }, t("dp_insp_value")), valHost),
      h("div", { class: "stepbtns" },
        h("button", { class: "btn", type: "button", title: t("dp_step_up"), "aria-label": t("dp_step_up"), disabled: i === 0 || (last && r.type === "page"), onclick: () => move(i - 1) }, "↑"),
        h("button", { class: "btn", type: "button", title: t("dp_step_down"), "aria-label": t("dp_step_down"),
          disabled: last || (i + 1 === rows.length - 1 && rows[rows.length - 1].type === "page") || rows.length < 2, onclick: () => move(i + 1) }, "↓"),
        h("button", { class: "btn", type: "button", title: t("dp_step_remove"), "aria-label": t("dp_step_remove"),
          onclick: () => { rows.splice(i, 1); build(); touch(); } }, "×")));
    // Mouse drag (HTML5); the buttons do the same for the keyboard. A page step stays last.
    wrap.addEventListener("dragstart", (e) => { dragFrom = i; if (e.dataTransfer) { e.dataTransfer.effectAllowed = "move"; try { e.dataTransfer.setData("text/plain", String(i)); } catch (_e) { /* */ } } });
    wrap.addEventListener("dragover", (e) => { if (dragFrom >= 0) e.preventDefault(); });
    wrap.addEventListener("drop", (e) => {
      e.preventDefault();
      const from = dragFrom; dragFrom = -1;
      if (from < 0 || from === i) return;
      const pageLast = rows.length && rows[rows.length - 1].type === "page";
      if (pageLast && (from === rows.length - 1 || i === rows.length - 1)) return;
      rows.splice(i, 0, rows.splice(from, 1)[0]); build(); touch();
    });
    wrap.addEventListener("dragend", () => { dragFrom = -1; });
    return misplaced ? h("div", null, wrap, h("p", { class: "msg err steperr", role: "alert", style: "margin:4px 0 0" }, t("dp_error_page_not_last"))) : wrap;
  }
  build();

  const titleEl = h("span", { class: "lab" }, t("dp_steps_title"));
  const helpEl = h("p", { class: "help", style: "margin:2px 0 6px" }, t("dp_steps_help"));
  const el = h("div", { class: "wide stepbox" }, titleEl, helpEl,
    host, h("div", { class: "inline-row" }, addBtn, limit));

  return {
    el,
    /** fn(n) now and whenever the number of steps changes (the run options show from the first step on). */
    onCount: (fn) => { countFns.push(fn); fn(rows.length); },
    /** Another title and help for the list (a countdown's "At zero"); null puts the usual ones back. */
    setTitle: (title, help) => { titleEl.textContent = title || t("dp_steps_title"); helpEl.textContent = help || t("dp_steps_help"); },
    value: () => rows.filter((r) => r.type !== "none").map((r) => {
      const g = r.get ? r.get() : { value: r.value, target: r.target };
      const out = { type: r.type, action: g.value };
      if (r.type === "page" && g.target !== undefined) out.target = g.target;
      if (r.delay > 0) out.delay_ms = r.delay;
      return out;
    }),
  };
}

/** The two options of a step list (core/key_steps.py run options): a new press starts the list again, and a
 *  failing step stops the rest. value() -> {} for the defaults, else only what differs. */
export function runOptions(run, onChange, list = null) {
  const r0 = run && typeof run === "object" ? run : {};
  const again = h("input", { type: "checkbox", id: "ins-run-again" });
  const stop = h("input", { type: "checkbox", id: "ins-run-stop" });
  again.checked = r0.again === "restart";
  stop.checked = r0.on_error === "stop";
  for (const b of [again, stop]) b.addEventListener("change", () => { if (onChange) onChange(); });
  const el = h("div", { class: "wide runopts" },
    h("label", { class: "check" }, again, h("span", null, t("dp_run_restart"))),
    h("label", { class: "check" }, stop, h("span", null, t("dp_run_stop"))));
  // Without a step there is nothing to restart or stop; the two values are kept while the row is hidden.
  if (list && list.onCount) list.onCount((n) => { el.hidden = n === 0; });
  return {
    el,
    value: () => {
      const out = {};
      if (again.checked) out.again = "restart";
      if (stop.checked) out.on_error = "stop";
      return out;
    },
  };
}
