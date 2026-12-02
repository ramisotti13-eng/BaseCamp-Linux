// DisplayPad, virtual pads: the list of pads (made, renamed and deleted here), the selected pad
// as its grid of keys (a click presses, as on the phone), its pages and its size, and with
// "Edit keys" a key inspector (picture, text, action) beside the DisplayPad's.
//
// A virtual pad shows one page at a time: the page its presses run on (vpads.switch_page), so a
// click always presses the key that is shown. Keys are numbered row * 8 + col (pad-grid.js).
// The action menu is the DisplayPad's, plugins' types included. A live key (timer, stopwatch,
// counter, status, clock, PC info, a plugin's frame) is drawn on the tile from vpads.key_live; a key
// picture that is a GIF plays.
//
// "Open as window" puts a pad into a window of its own (shell.open_pad_window, padwin.html), or
// brings its window to the front. Which pads are in a window: shell.pad_windows at start, then
// the event shell.pad_windows_changed {open}; asked again when the main window gets the focus
// back, in case an event was missed.
import bc from "../bridge.js";
import { t } from "../i18n.js";
import { h, icon, clear, toast, makeScope, promptDialog, confirmDialog, modal } from "../ui.js";
import { frame } from "./dp-common.js";
import { padGrid, GRID_COLS, menuKeys, gridIndices } from "../pad-grid.js";
import { pickFromLibrary } from "../library-picker.js";
import { openKeyDesigner, designPicture } from "../key-designer.js";
import { TEXT_DEFAULT, TEXT_FONTS_FALLBACK, textLayer, textButton } from "../key-text.js";
import { FALLBACK_TYPES, parseTypes, typeLabel, actionForm, steamCoverPath } from "../key-action-form.js";
import { copyKey, clip, pasteAction } from "../key-clipboard.js";
import * as features from "../features.js";
import { takeEditRequest } from "../hold.js";

const MAX_ROWS = 6;
const MAX_COLS = 8;
const MAX_NAME = 40;
const MAIN_PAGE = 0;

let scope = null;

/** The action types a virtual pad's key can have: the DisplayPad's, plugins' types included (a phone
 *  without the shell box does not get those in the menu, see key-action-form.js). */
export function padTypes(types) {
  return types.slice();
}

export async function mount(el, opts) {
  // The screen's own scope: a later await still sees it ended after unmount() let go of it.
  const sc = scope = makeScope();
  const fr = frame(el, "pads", true);
  const S = {
    pads: [], sel: null, pad: null,       // pad: the vpads.keys reply of the selected pad
    edit: false, key: null, keyPage: null, draft: null, dirty: false,
    types: padTypes(FALLBACK_TYPES), fonts: TEXT_FONTS_FALLBACK,
    wins: new Set(),                      // the pads in a window of their own
    comp: { enabled: false, connected: false, vpads: [] },   // companion.given: pads given to Companion
  };
  // #/displaypad/pads/<id> (a pad's link on the home page) opens that pad.
  if (opts && opts.id) { try { S.sel = decodeURIComponent(opts.id); } catch (e) { /* a broken link opens the first pad */ } }
  const given = (id) => S.comp.enabled && S.comp.vpads.includes(id);
  // A feature switched on or off elsewhere (the Dashboard button sits in the bar).
  sc.add(features.onChange(() => { if (S.pad) renderBar(); }));
  let grid = null, gridShape = "";
  fr.main.classList.add("vpmain");

  const askDiscard = () => confirmDialog({ title: t("dp_discard_title"), message: t("dp_discard_msg"), okLabel: t("dp_discard_btn") });
  // A refused command's own message when it has one (dp_error_<code>), else the core's text.
  const fail = (r) => { const k = r && r.code ? "dp_error_" + r.code : ""; toast(t("ui_error", { err: k && t(k) !== k ? t(k) : r.error }), "err"); };
  const keyNumber = (idx, cols) => Math.floor(idx / GRID_COLS) * cols + (idx % GRID_COLS) + 1;
  const inGrid = (idx, p) => idx != null && Math.floor(idx / GRID_COLS) < p.rows && idx % GRID_COLS < p.cols;
  const keyOf = (idx) => (S.pad && S.pad.keys && S.pad.keys[String(idx)]) || { image: "", text: "", text_style: {}, action: { type: "none", action: "" } };
  const pageOf = (ref) => ((S.pad && S.pad.pages) || []).find((p) => p.id === ref || p.name === ref);

  /** A name from a prompt, at most MAX_NAME characters (the core clamps the same). */
  async function askName(opts) {
    const asked = promptDialog(opts);
    const inp = document.getElementById("dlg-input");
    if (inp) inp.maxLength = MAX_NAME;
    const name = await asked;
    return name ? name.slice(0, MAX_NAME) : null;
  }

  // ── data ────────────────────────────────────────────────────────────────
  async function loadPads() {
    const r = await bc.call("vpads.list");
    if (!sc.alive) return;
    if (!r.ok) { fail(r); return; }
    S.pads = Array.isArray(r.pads) ? r.pads : [];
    if (!S.pads.some((p) => p.id === S.sel)) {
      S.sel = S.pads.length ? S.pads[0].id : null;
      S.pad = null; dropKey();
    }
  }

  async function loadPad() {
    if (!S.sel) { S.pad = null; return; }
    const id = S.sel;
    const r = await bc.call("vpads.keys", { pad: id });
    if (!sc.alive || id !== S.sel) return;
    if (!r.ok) { fail(r); S.pad = null; return; }
    S.pad = r;
    if (S.key != null && !inGrid(S.key, r) && !S.dirty) dropKey();
  }

  /** Take `open` (pad ids) as the pads in a window. False when nothing changed. */
  function setWins(open) {
    if (!Array.isArray(open)) return false;
    const next = new Set(open);
    if (next.size === S.wins.size && [...next].every((id) => S.wins.has(id))) return false;
    S.wins = next;
    return true;
  }

  /** Which pads are in a window. False when that did not change (or cannot be asked here). */
  async function loadWins() {
    if (bc.remote) return false;            // pad windows are the PC's (pc_only on a phone)
    const r = await bc.call("shell.pad_windows");
    return sc.alive && r.ok && setWins(r.open);
  }

  async function openWindow(id) {
    const r = await bc.call("shell.open_pad_window", { pad: id });
    if (!sc.alive) return;
    if (!r.ok) return fail(r);
    if (await loadWins()) { renderList(); renderBar(); }
  }

  function dropKey() { S.key = null; S.keyPage = null; S.draft = null; S.dirty = false; }

  // ── pads column ─────────────────────────────────────────────────────────
  function renderList() {
    const col = fr.col;
    const keepFocus = col.contains(document.activeElement) ? document.activeElement.getAttribute("data-f") : null;
    clear(col);
    col.append(
      h("div", { class: "head" }, h("span", { class: "acc" }), h("h2", { class: "t h", style: "margin:0;font-weight:400" }, t("vp_rail"))),
      h("button", { class: "newbtn", type: "button", id: "vp-new", "data-f": "new", onclick: newPad }, icon("plus"), t("vp_new_pad")),
      h("button", { class: "newbtn alt", type: "button", id: "vp-import", "data-f": "import", onclick: importPad },
        icon("import"), t("vp_import_pad")));
    const rows = h("div", { class: "rows" });
    S.pads.forEach((p, i) => {
      const on = p.id === S.sel;
      const row = h("div", { class: "row many" + (on ? " on" : ""), "data-pad": p.id },   // seven buttons: they go under the name
        h("button", { class: "pick", type: "button", "data-f": "pick" + p.id, "aria-pressed": on ? "true" : "false", onclick: () => selectPad(p.id) },
          h("div", { class: "tile" }, icon("vpad")),
          h("div", { class: "txt" },
            h("div", { class: "nm h" }, p.name),
            h("div", { class: "sub" }, t("remote_grid", { rows: p.rows, cols: p.cols }),
              S.wins.has(p.id) ? h("span", { class: "winmark", title: t("vp_win_is_open") }, icon("popout"),
                h("span", { class: "sr-only" }, t("vp_win_is_open"))) : null))),
        h("div", { class: "acts" },
          moveBtn("up", t("pin_move_up") + ": " + p.name, p.id, -1, i === 0),
          moveBtn("down", t("pin_move_down") + ": " + p.name, p.id, 1, i === S.pads.length - 1),
          pinBtn(p),
          bc.remote ? null : iconBtn("popout", S.wins.has(p.id) ? t("vp_win_show") : t("vp_win_open_pad", { name: p.name }), () => openWindow(p.id)),
          iconBtn("export", t("vp_export_pad", { name: p.name }), () => exportPad(p)),
          iconBtn("pencil", t("vp_rename_pad", { name: p.name }), () => renamePad(p)),
          iconBtn("trash", t("vp_delete_pad", { name: p.name }), () => deletePad(p))));
      dragRow(row, p.id);
      rows.append(row);
    });
    col.append(rows);
    if (keepFocus) { const f = col.querySelector(`[data-f="${keepFocus}"]`); if (f) f.focus(); }
  }

  // The order of the pads (vpads.reorder): the home page's card shows the first three, the phone lists them so.
  function moveBtn(name, label, id, delta, disabled) {
    const b = iconBtn(name, label, () => movePad(id, delta), disabled);
    b.setAttribute("data-f", name + id);
    return b;
  }

  /** `id` takes the place of the pad `delta` rows away (delta -1 up, 1 down); `to` instead names the pad to land on. */
  async function movePad(id, delta, to) {
    const ids = S.pads.map((p) => p.id);
    const from = ids.indexOf(id);
    const at = to != null ? ids.indexOf(to) : from + delta;
    if (from < 0 || at < 0 || at >= ids.length || at === from) return;
    ids.splice(at, 0, ids.splice(from, 1)[0]);
    const r = await bc.call("vpads.reorder", { ids });
    if (!sc.alive) return;
    if (!r.ok) return fail(r);
    const by = new Map(S.pads.map((p) => [p.id, p]));
    S.pads = (Array.isArray(r.ids) ? r.ids : ids).map((i) => by.get(i)).filter(Boolean);
    renderList();
  }

  /** On the PC a row can be dragged onto another one to take its place; a phone has the arrow buttons. */
  function dragRow(row, id) {
    if (bc.remote) return;
    row.setAttribute("draggable", "true");
    row.addEventListener("dragstart", (e) => {
      try { e.dataTransfer.setData("text/plain", "vpad:" + id); e.dataTransfer.effectAllowed = "move"; } catch (_e) { /* not here */ }
      row.classList.add("dragging");
    });
    row.addEventListener("dragend", () => row.classList.remove("dragging"));
    row.addEventListener("dragover", (e) => { e.preventDefault(); row.classList.add("over"); });
    row.addEventListener("dragleave", () => row.classList.remove("over"));
    row.addEventListener("drop", (e) => {
      e.preventDefault();
      row.classList.remove("over");
      let from = "";
      try { from = e.dataTransfer.getData("text/plain"); } catch (_e) { /* not here */ }
      if (from.startsWith("vpad:")) movePad(from.slice(5), 0, id);
    });
  }

  // "Show on the home page": the pad as a live card there (core/home_pins.py).
  function pinBtn(p) {
    const b = iconBtn("house", t("pin_show_on_home") + ": " + p.name, () => togglePin(p), false);
    b.setAttribute("aria-pressed", p.home ? "true" : "false");
    b.classList.toggle("on", p.home === true);
    return b;
  }

  async function togglePin(p) {
    const r = await bc.call("vpads.set_home", { pad: p.id, on: p.home !== true });
    if (!r.ok) return toast(r.code === "too_many_pins" ? t("pin_too_many") : t("ui_error", { err: r.error }), "err");
    p.home = p.home !== true;
    renderList();
  }

  function iconBtn(name, label, fn, disabled) {
    return h("button", { class: "iconbtn", type: "button", title: label, "aria-label": label, disabled, onclick: fn }, icon(name));
  }

  async function selectPad(id) {
    if (id === S.sel) return;
    if (S.dirty && !(await askDiscard())) return;
    S.sel = id; dropKey();
    await loadPad();
    renderAll();
  }

  // "New pad": first Empty or a ready-made pad (vpads.templates), then its name.
  // A template that cannot be listed leaves just Empty.
  async function pickTemplate() {
    const r = await bc.call("vpads.templates");
    if (!sc.alive) return null;
    const list = r.ok && Array.isArray(r.templates) ? r.templates : [];
    if (!r.ok) toast(t("vp_tpl_load_err", { err: r.error || "?" }), "err");
    if (!list.length) return { id: "", name: "" };
    const card = (tpl, done) => {
      const preview = h("span", { class: "vp-tplprev", "aria-hidden": "true" });
      if (tpl.id) {
        const g = padGrid({ rows: tpl.rows, cols: tpl.cols, keys: tpl.keys, keyImage: (url) => Promise.resolve(url) });
        for (const b of g.el.querySelectorAll(".tile")) { b.tabIndex = -1; b.disabled = true; }
        preview.append(g.el);
      } else preview.append(h("span", { class: "vp-tplnone" }, icon("plus")));
      const sub = tpl.id ? [t("remote_grid", { rows: tpl.rows, cols: tpl.cols }),
        tpl.pages.length > 1 ? t("vp_tpl_pages", { n: tpl.pages.length }) : null].filter(Boolean).join(" · ") : "";
      return h("button", { class: "vp-tpl", type: "button", id: "vp-tpl-" + (tpl.id || "empty"), "data-tpl": tpl.id || "",
        "aria-label": t("vp_tpl_start", { name: tpl.name }), onclick: () => done(tpl) },
        preview,
        h("span", { class: "vp-tpltxt" }, h("span", { class: "nm h" }, tpl.name),
          h("span", { class: "help" }, tpl.description), sub ? h("span", { class: "sub" }, sub) : null,
          // keys of a switched-off feature are left out: say which, or the description promises keys the pad lacks
          Array.isArray(tpl.left_out) && tpl.left_out.length
            ? h("span", { class: "sub vp-tploff" }, t("vp_tpl_left_out", { names: tpl.left_out.map((f) => features.label(f)).join(", ") })) : null));
    };
    return new Promise((resolve) => {
      let dlg = null;
      const done = (tpl) => dlg.close(tpl);
      const empty = { id: "", name: t("vp_tpl_empty"), description: t("vp_tpl_empty_desc") };
      dlg = modal({
        title: t("vp_pad_name_title"), onClose: resolve,
        body: h("div", { id: "vp-tpl-dlg" }, h("p", { class: "help" }, t("vp_tpl_hint")),
          h("div", { class: "vp-tpls" }, [empty, ...list].map((x) => card(x, done)))),
        buttons: (close) => [h("button", { class: "btn", type: "button", onclick: () => close(null) }, t("ui_cancel"))] });
      dlg.dlg.classList.add("wide");
    });
  }

  /** "Pad 1", "Pad 2" ...: the first number no pad has yet (the empty pad's name to start from). */
  function nextPadName() {
    const taken = new Set((S.pads || []).map((p) => p.name));
    let n = 1;
    while (taken.has(t("vp_pad_default", { n }))) n++;
    return t("vp_pad_default", { n });
  }

  async function newPad() {
    const tpl = await pickTemplate();
    if (!tpl || !sc.alive) return;
    const name = await askName({ title: t("vp_pad_name_title"), label: t("vp_pad_name_prompt"), value: tpl.id ? tpl.name : nextPadName() });
    if (!name) return;
    if (S.dirty && !(await askDiscard())) return;
    const r = await bc.call("vpads.create", tpl.id ? { name, template: tpl.id } : { name });
    if (!r.ok) return fail(r);
    S.sel = r.pad && r.pad.id; dropKey();
    await loadPads(); await loadPad();
    renderAll();
  }

  // ── sharing: a pad as a .bcpad file ────────────────────────────────────
  const baseName = (p) => String(p || "").split(/[\\/]/).pop();
  const fileSafe = (s) => String(s).replace(/[\\/:*?"<>|\x00-\x1f]/g, "_").trim() || "pad";

  async function exportPad(p) {
    const path = await bc.pickFile({ title: t("vp_export_title"), kind: "save", name: fileSafe(p.name) + ".bcpad" });
    if (!path) return;
    const r = await bc.call("vpads.export_pad", { pad: p.id, path });
    if (!sc.alive) return;
    toast(r.ok ? t("vp_exported", { file: baseName(r.path || path) }) : t("vp_export_err", { err: r.error || "?" }), r.ok ? "ok" : "err");
  }

  // The file is checked first (vpads.import_inspect); a pad with keys that carry a command asks
  // how to import: without them (the default) or with them.
  async function importPad() {
    const path = await bc.pickFile({ title: t("vp_import_pad"), kind: "any", accept: ".bcpad", upload: "pad" });
    if (!path) return;
    const r = await bc.call("vpads.import_inspect", { path });
    if (!sc.alive) return;
    if (!r.ok) return toast(t("vp_import_err", { err: r.error || "?" }), "err");
    const choice = { with: false };
    const kids = [h("p", null, t("vp_import_facts", { name: r.name, keys: r.keys, pages: r.pages, rows: r.rows, cols: r.cols, pictures: r.pictures }))];
    if (r.commands) {
      const radio = (value, id, label, help) => h("label", { class: "vp-choice", for: id },
        h("input", { type: "radio", name: "vp-cmds", id, checked: value === choice.with, onchange: () => { choice.with = value; } }),
        h("span", null, h("b", null, label), h("span", { class: "help" }, help)));
      kids.push(h("p", { class: "msg err", role: "alert", id: "vp-import-warn" }, t("vp_import_cmds", { n: r.commands })),
        radio(false, "vp-import-without", t("vp_import_without"), t("vp_import_without_help")),
        radio(true, "vp-import-with", t("vp_import_with"), t("vp_import_with_help")));
    } else kids.push(h("p", { class: "help" }, t("vp_import_nocmds")));
    const go = await new Promise((resolve) => {
      modal({
        title: t("vp_import_title"), body: h("div", { id: "vp-import-dlg" }, kids), onClose: resolve,
        buttons: (done) => [
          h("button", { class: "btn", type: "button", onclick: () => done(null) }, t("ui_cancel")),
          h("button", { class: "btn primary", type: "button", id: "vp-import-go", onclick: () => done(true) }, t("vp_import_go"))] });
    });
    if (!go || !sc.alive) return;
    const x = await bc.call("vpads.import_pad", { path, with_commands: choice.with });
    if (!sc.alive) return;
    if (!x.ok) return toast(t("vp_import_err", { err: x.error || "?" }), "err");
    toast(x.stripped ? t("vp_imported_stripped", { name: x.name, n: x.stripped }) : t("vp_imported", { name: x.name }), "ok");
    if (S.dirty && !(await askDiscard())) { await loadPads(); renderList(); return; }
    S.sel = x.pad; dropKey();
    await loadPads(); await loadPad();
    renderAll();
  }

  async function renamePad(p) {
    const name = await askName({ title: t("vp_rename_pad_title"), label: t("vp_pad_name_prompt"), value: p.name });
    if (!name || name === p.name) return;
    const r = await bc.call("vpads.rename", { pad: p.id, name });
    if (!r.ok) return fail(r);
    await loadPads(); await loadPad(); renderAll();
  }

  async function deletePad(p) {
    if (!(await confirmDialog({ title: t("vp_delete_pad_title"), message: t("vp_delete_pad_msg", { name: p.name }),
      okLabel: t("dp_delete_page_btn"), danger: true }))) return;
    const r = await bc.call("vpads.delete", { pad: p.id });
    if (!r.ok) return fail(r);
    if (S.sel === p.id) { S.sel = null; dropKey(); }
    await loadPads(); await loadPad(); renderAll();
  }

  // ── main: the bar (page, size, edit), the pad, the inspector ─────────────
  const barHost = h("div", { class: "vpbar" });
  const stage = h("div", { class: "vpstage" });
  const hint = h("div", { class: "vphint" });
  const inspHost = h("div", { class: "vpinsp" });
  const compHost = h("div", { class: "compbar vpcomp" });
  fr.main.append(barHost, compHost, stage, hint, inspHost);

  // ── Companion: the switch for the selected pad (core/companion) ─────────────
  async function loadCompanion() {
    const r = await bc.call("companion.given");
    if (!sc.alive || !r.ok) return;
    S.comp = { enabled: !!r.enabled, connected: !!r.connected, vpads: Array.isArray(r.vpads) ? r.vpads : [] };
  }

  function renderCompanion() {
    clear(compHost);
    compHost.hidden = !(S.comp.enabled && S.pad);
    if (compHost.hidden) return;
    const on = given(S.pad.id);
    const box = h("input", { type: "checkbox", id: "vp-comp", role: "switch", checked: on,
      disabled: bc.remote && bc.rights !== "menu" });
    box.addEventListener("change", async () => {
      box.disabled = true;
      const r = await bc.call("companion.give", { kind: "vp", id: S.sel, given: box.checked });
      if (!sc.alive) return;
      if (!r.ok) { box.checked = !box.checked; box.disabled = false; return fail(r); }
      S.comp.vpads = r.vpads || [];
      if (box.checked) dropKey();
      await loadPad(); renderMain();
    });
    compHost.append(h("label", { class: "check", style: "margin:0" }, box, h("span", null, t("comp_give_pad"))));
    if (on && !S.comp.connected) compHost.append(h("span", { class: "chip warn" }, t("companion_not_connected")));
  }

  function renderBar() {
    clear(barHost);
    const p = S.pad;
    if (!p) return;
    const pageSel = h("select", { class: "field pagesel", id: "vp-page", "data-f": "page" },
      p.pages.map((pg) => h("option", { value: String(pg.id) }, pg.name)));
    pageSel.value = String(p.current_page);
    pageSel.addEventListener("change", () => switchPage(Number(pageSel.value)));
    const cur = pageOf(p.current_page) || { id: MAIN_PAGE, name: "" };
    const num = (id, label, max, value, fn) => {
      const s = h("select", { class: "field num", id }, Array.from({ length: max }, (_v, i) => h("option", { value: String(i + 1) }, String(i + 1))));
      s.value = String(value);
      s.addEventListener("change", () => fn(Number(s.value)));
      return h("div", { class: "grp" }, h("label", { class: "lab", for: id }, label), s);
    };
    const inWin = S.wins.has(p.id);
    // The labels hide in a narrow bar (app.css): the name stays as aria-label and tooltip.
    const winLabel = inWin ? t("vp_win_show") : t("vp_win_open");
    const win = h("button", { class: "btn vpwin" + (inWin ? " on" : ""), type: "button", title: winLabel, "aria-label": winLabel,
      onclick: () => openWindow(p.id) }, icon("popout"), h("span", { class: "lbl" }, winLabel));
    const edit = h("button", { class: "btn vpedit" + (S.edit ? " primary" : ""), type: "button", "aria-pressed": S.edit ? "true" : "false",
      "aria-label": t("vp_edit"), onclick: toggleEdit }, icon("pencil"), h("span", { class: "lbl" }, t("vp_edit")));
    // The tablet dashboard (js/dashboard.js), loaded when it is first opened.
    const dash = h("button", { class: "btn vpdash", type: "button", id: "vp-dashboard", title: t("dash_vp_button"), "aria-label": t("dash_vp_button"),
      onclick: async () => { const m = await import("../dashboard.js"); m.openDashboardOverlay(); } }, icon("vpad"), h("span", { class: "lbl" }, t("dash_title")));
    barHost.append(
      h("div", { class: "grp" }, h("label", { class: "lab", for: "vp-page" }, t("vp_page")),
        h("div", { class: "inline-row pagerow" }, pageSel,
          iconBtn("plus", t("vp_new_page"), newPage),
          iconBtn("pencil", t("dp_rename_page_btn") + ": " + cur.name, () => renamePage(cur)),
          iconBtn("trash", t("dp_delete_page_btn") + ": " + cur.name, () => deletePage(cur), cur.id === MAIN_PAGE))),
      num("vp-rows", t("vp_rows"), MAX_ROWS, p.rows, (v) => setGrid(v, p.cols)),
      num("vp-cols", t("vp_cols"), MAX_COLS, p.cols, (v) => setGrid(p.rows, v)),
      ...(bc.remote ? [] : [win]), ...(features.on("dashboard") ? [dash] : []), edit);
  }

  async function switchPage(page) {
    if (!S.pad || page === S.pad.current_page) return;
    if (S.dirty && !(await askDiscard())) { renderBar(); return; }
    dropKey();
    const r = await bc.call("vpads.switch_page", { pad: S.sel, page });
    if (!r.ok) fail(r);
    await loadPad(); renderMain();
  }

  async function newPage() {
    const name = await askName({ title: t("dp_page_name_title"), label: t("dp_page_name_prompt") });
    if (!name || !S.pad) return;
    const r = await bc.call("vpads.create_page", { pad: S.sel, name });
    if (!r.ok) return fail(r);
    if (r.page != null) await switchPage(r.page);
    else { await loadPad(); renderMain(); }
  }

  async function renamePage(pg) {
    const name = await askName({ title: t("dp_rename_page_title"), label: t("dp_page_name_prompt"), value: pg.name });
    if (!name || name === pg.name) return;
    const r = await bc.call("vpads.rename_page", { pad: S.sel, page: pg.id, name });
    if (!r.ok) return fail(r);
    await loadPad(); renderMain();
  }

  async function deletePage(pg) {
    if (pg.id === MAIN_PAGE) return;
    if (!(await confirmDialog({ title: t("dp_delete_page_title"), message: t("dp_delete_page_confirm", { name: pg.name }),
      okLabel: t("dp_delete_page_btn"), danger: true }))) return;
    const r = await bc.call("vpads.delete_page", { pad: S.sel, page: pg.id });
    if (!r.ok) return fail(r);
    dropKey();
    await loadPad(); renderMain();
  }

  async function setGrid(rows, cols) {
    const r = await bc.call("vpads.set_grid", { pad: S.sel, rows, cols });
    if (!r.ok) fail(r);
    await loadPads(); await loadPad(); renderAll();
  }

  async function toggleEdit() {
    if (S.edit && S.dirty && !(await askDiscard())) return;
    S.edit = !S.edit; dropKey();
    renderMain();
  }

  /** The keys as the pad shows them: while a pop-up menu is open, its tiles (the page is not seen). */
  const shownKeys = (p) => (p.menu ? menuKeys(p.keys || {}, p.menu, (i) => i, gridIndices(p.rows, p.cols)) : p.keys);

  function renderPad() {
    const p = S.pad;
    if (!p) {
      grid = null; gridShape = "";
      clear(stage);
      if (!S.pads.length) stage.append(h("div", { class: "vpempty" }, h("p", null, t("vp_empty")),
        h("button", { class: "btn primary", type: "button", onclick: newPad }, icon("plus"), t("vp_new_pad"))));
      return;
    }
    const shape = `${p.id}:${p.rows}x${p.cols}`;
    if (!grid || shape !== gridShape) {
      clear(stage);
      grid = padGrid({ rows: p.rows, cols: p.cols, keys: shownKeys(p), onPress: onTile, onHold: onHoldTile });
      grid.el.setAttribute("aria-label", t("vp_grid_label", { name: p.name }));
      gridShape = shape;
      stage.append(grid.el);
    } else grid.update(shownKeys(p));
    for (const b of grid.el.querySelectorAll(".tile")) {
      const idx = Number(b.dataset.idx), k = keyOf(idx);
      const sel = S.edit && S.key != null && idx === S.key && S.keyPage === p.current_page;
      b.classList.toggle("sel", sel);
      // A key with an action but neither picture nor text shows its type, short (as on the DisplayPad's screen).
      const on = !!(k.action && k.action.type && k.action.type !== "none");
      b.classList.toggle("assigned", on);
      const old = b.querySelector(".vplbl");
      if (old) old.remove();
      if (on && !p.menu && !k.image && !k.text && !k.live) b.querySelector(".face").append(h("span", { class: "vplbl", "aria-hidden": "true" }, typeLabel(S.types, k.action.type)));
      if (S.edit) b.setAttribute("aria-pressed", sel ? "true" : "false"); else b.removeAttribute("aria-pressed");
    }
  }

  async function onTile(idx) {
    if (!S.pad) return;
    if (!S.edit) {
      const r = await bc.call("vpads.press", { pad: S.sel, key: idx });
      if (!r.ok) fail(r);
      return;
    }
    if (S.key === idx && S.keyPage === S.pad.current_page) return;
    if (S.dirty && !(await askDiscard())) return;
    S.key = idx; S.keyPage = S.pad.current_page; S.dirty = false; S.draft = makeDraft(keyOf(idx));
    renderPad(); renderInspector();
  }

  /** A right click or a long press: that key's editor, with editing switched on if it was off. */
  let holding = false;                  // a second hold while the discard question is open is ignored
  async function onHoldTile(idx, start) {
    if (!S.pad || holding) return;
    holding = true;
    try {
      if (!S.edit) { S.edit = true; renderMain(); }
      await onTile(idx);
      showInspector(start);
    } finally { holding = false; }
  }

  /** On a phone the inspector sits below the grid: bring it up. */
  function showInspector(start) {
    const el = inspHost.querySelector(".inspector");
    if (el && el.scrollIntoView) el.scrollIntoView({ block: start ? "start" : "nearest" });
  }

  function makeDraft(k) {
    return { action: k.action || {}, image: undefined };   // image: undefined = unchanged, a path = new, null = cleared
  }

  /** The form's action as a virtual pad keeps it: page targets by id (renaming a page keeps them). */
  function padAction(a) {
    const out = { type: a.type, action: a.action };
    if (a.type === "page") {
      const pg = pageOf(a.target) || pageOf(a.action);
      out.target = pg ? pg.id : MAIN_PAGE;
      if (pg) out.action = pg.name;
    }
    const d = a.double;
    if (d && d.type && d.type !== "none") {
      const dbl = { type: d.type, action: d.action };
      if (d.type === "page") { const pg = pageOf(d.target) || pageOf(d.action); if (pg) dbl.target = pg.id; }
      out.double = dbl;
    }
    if (Array.isArray(a.actions) && a.actions.length) out.actions = a.actions;
    if (a.run && Object.keys(a.run).length) out.run = a.run;
    if (a.type === "popup") {
      // a menu key: its items, page items by the pad's page id; no double press, states or the like
      delete out.double;
      const m = a.menu && typeof a.menu === "object" ? a.menu : {};
      out.menu = Object.assign({}, m, { items: (Array.isArray(m.items) ? m.items : []).map((x) => {
        if (!x || x.type !== "page") return x;
        const pg = pageOf(x.target) || pageOf(x.action);
        return Object.assign({}, x, { target: pg ? pg.id : MAIN_PAGE, action: pg ? pg.name : x.action });
      }) });
      return out;
    }
    // The 4.1.2 toggle is two states; the pad has no toggle of its own.
    const sts = Array.isArray(a.states) && a.states.length >= 2 ? a.states
      : (a.toggle && typeof a.toggle === "object" && typeof a.toggle.type === "string" ? [{}, a.toggle] : null);
    if (sts) {
      out.states = sts.map((x, n) => {
        if (n === 0 || !x || x.type !== "page") return x;
        const pg = pageOf(x.target) || pageOf(x.action);
        return Object.assign({}, x, { target: pg ? pg.id : MAIN_PAGE, action: pg ? pg.name : x.action });
      });
      if (Number.isInteger(a.state) && a.state > 0) out.state = a.state;
      delete out.double;
    }
    return out;
  }

  function textCfg(k) {
    return k.text ? { ...TEXT_DEFAULT, ...(k.text_style || {}), text: k.text } : null;
  }

  function renderInspector() {
    clear(inspHost);
    const p = S.pad;
    fr.main.classList.toggle("vpediting", !!(p && S.edit));
    if (!p || !S.edit) { hint.textContent = p ? t("vp_hint_press") : ""; return; }
    hint.textContent = t("vp_hint_edit");
    if (given(p.id)) {
      inspHost.append(h("div", { class: "inspector" }, h("div", { class: "head" }, h("span", { class: "acc" }), h("span", { class: "t h" }, t("comp_owned_pad"))),
        h("p", { class: "help", style: "margin:12px 0 0" }, t("comp_owned_pad_help"))));
      return;
    }
    if (S.key == null) {
      inspHost.append(h("div", { class: "inspector" }, h("div", { class: "head" }, h("span", { class: "acc" }), h("span", { class: "t h" }, t("dp_inspector_title"))),
        h("div", { class: "empty", style: "padding-left:0" }, t("dp_key_select"))));
      return;
    }
    const i = S.key, page = S.keyPage, d = S.draft, k = keyOf(i);
    const n = keyNumber(i, p.cols);
    const touch = () => { S.dirty = true; };
    // The keys a menu item may be fixed to: every key of the grid but the menu key itself.
    const menuSlots = [];
    for (let r = 0; r < p.rows; r++) for (let c = 0; c < p.cols; c++) {
      const idx = r * GRID_COLS + c;
      menuSlots.push({ idx, label: t("dp_key_n", { n: keyNumber(idx, p.cols) }) });
    }
    const pickPicture = (_cur) => (bc.remote ? pickFromLibrary() : bc.pickFile({ title: t("dp_insp_pick_image"), kind: "image" }));
    const form = actionForm({ types: S.types, value: d.action, pages: p.pages, newPage: false, states: true,
      // the fresh list also replaces the screen's own, so the next key (or this one after Apply) shows it too
      reloadTypes: async () => { const r = await bc.call("displaypad.action_types"); const nt = padTypes(parseTypes(r)); if (r && r.ok) S.types = nt; return nt; },
      menu: { slots: menuSlots, ownKey: i, picture: { url: (path) => bc.image(path, 112, /\.gif$/i.test(path)), pick: pickPicture,
        library: bc.remote ? null : () => pickFromLibrary(), design: (cur) => designPicture(cur) } },
      onChange: () => { d.action = form.value(); touch(); }, onPicture: (path) => picked(path),
      // A state's picture: a file of the PC, or on a phone one from the library (a pad key picks the same way).
      statePicture: { url: (path) => bc.image(path, 112, /\.gif$/i.test(path)),
        pick: (_n, _cur) => (bc.remote ? pickFromLibrary() : bc.pickFile({ title: t("dp_insp_pick_image"), kind: "image" })),
        library: bc.remote ? null : () => pickFromLibrary(),        // a phone's own pick is the library already
        design: (_n, cur) => designPicture(cur) } });

    // picture
    const thumb = h("div", { class: "thumb" });
    let text = textCfg(k);
    const showThumb = async () => {
      const path = d.image === undefined ? k.image : d.image;
      const url = path ? await bc.image(path, 112, /\.gif$/i.test(path)) : null;
      if (!thumb.isConnected) return;
      clear(thumb);
      if (url) thumb.append(h("img", { src: url, alt: "" }));
      const lay = textLayer(text); if (lay) thumb.append(lay);
      refreshDesign();
    };
    const picked = (path) => { if (path) { d.image = path; touch(); showThumb(); } };
    const pickBtn = h("button", { class: "btn", type: "button", onclick: async () => picked(await bc.pickFile({ title: t("dp_insp_pick_image"), kind: "image" })) },
      t("dp_insp_pick_image"));
    const libBtn = h("button", { class: "btn", type: "button", onclick: async () => picked(await pickFromLibrary()) }, t("dp_insp_from_library"));
    // The key designer (and "Edit design" for a picture that was made there).
    const designBtn = h("button", { class: "btn", type: "button", id: "ins-design", onclick: async () => picked(await openKeyDesigner({})) }, t("kd_open"));
    const editDesignBtn = h("button", { class: "btn", type: "button", id: "ins-design-edit", hidden: true,
      onclick: async () => picked(await openKeyDesigner({ spec: editDesignBtn.__spec })) }, t("kd_edit"));
    const refreshDesign = async () => {
      const cur = d.image === undefined ? k.image : d.image;
      const r = typeof cur === "string" && cur ? await bc.call("designer.load", { path: cur }) : null;
      if (!editDesignBtn.isConnected) return;
      editDesignBtn.__spec = r && r.ok ? r.spec : null;
      editDesignBtn.hidden = !editDesignBtn.__spec;
    };
    const clrBtn = h("button", { class: "btn", type: "button", onclick: () => { d.image = null; touch(); showThumb(); } }, t("dp_insp_clear"));

    // The "T" under the picture: text over it, saved by its own OK (as on the DisplayPad).
    const tHost = textButton({ text: () => text, fonts: () => S.fonts, save: async (cfg) => {
      const style = cfg ? { ...cfg } : {};
      delete style.text;
      const r = await bc.call("vpads.set_key", { pad: S.sel, key: i, page, text: cfg ? cfg.text : "", text_style: style });
      if (!r.ok) { fail(r); return false; }
      text = cfg;
      toast(t("vp_text_saved", { k: n }), "ok");
      showThumb();
      return true;
    } });

    const apply = h("button", { class: "cta inline", type: "button", onclick: async () => {
      apply.disabled = true;
      const av = form.value();
      const params = { pad: S.sel, key: i, page, action: padAction(av) };
      // a Steam launch key without a picture of its own gets the game's cover (never over a picture the user chose)
      if (av.type === "steam" && d.image === undefined && !k.image) {
        const cover = await steamCoverPath(av.action);
        if (cover) { d.image = cover; showThumb(); }
      }
      if (d.image !== undefined) params.image = d.image || "";
      const r = await bc.call("vpads.set_key", params);
      apply.disabled = false;
      if (!r.ok) return fail(r);
      toast(t("dp_act_saved", { k: n }), "ok");
      S.dirty = false;
      await loadPad();
      if (S.key === i) S.draft = makeDraft(keyOf(i));
      renderMain();
    } }, t("dp_apply"));

    inspHost.append(h("div", { class: "inspector" },
      h("div", { class: "head" }, h("span", { class: "acc" }), h("h3", { class: "t h", style: "margin:0;font-weight:400" }, t("dp_key_title", { n })),
        h("div", { class: "headacts" },
          h("button", { class: "btn", type: "button", title: t("key_copy_title"), onclick: () => {
            const k = keyOf(i);
            copyKey({ kind: "vpad", action: k.action, image: k.image || null, text: { text: k.text || "", text_style: k.text_style || {} } });
            toast(t("key_copied", { k: n }), "ok");
          } }, t("key_copy")),
          h("button", { class: "btn", type: "button", title: t("key_paste_title"), disabled: !clip(), onclick: () => pasteVpad(i, page, n) }, t("key_paste")),
          h("button", { class: "btn", type: "button", onclick: () => clearKey(i, page) }, t("dp_clear_key")), apply)),
      h("div", { class: "grid2" },
        form.el,
        h("div", { class: "wide" }, h("span", { class: "lab" }, t("dp_insp_image")),
          h("div", { class: "picrow" }, h("div", { class: "thumbcol" }, thumb, tHost), h("div", { class: "picbtns" }, pickBtn, libBtn, designBtn, editDesignBtn, clrBtn))))));
    showThumb();
  }

  async function pasteVpad(i, page, n) {
    const c = clip();
    const p = pasteAction(c, "vpad");
    if (p.error) return toast(t(p.error), "err");
    if (S.dirty && !(await confirmDialog({ title: t("dp_discard_title"), message: t("dp_discard_msg"), okLabel: t("dp_discard_btn") }))) return;
    const pa = p.action;
    if (Array.isArray(pa.actions) && pa.actions.some((x, n) => x && x.type === "page" && n < pa.actions.length - 1)) return toast(t("dp_error_page_not_last"), "err");
    const params = { pad: S.sel, key: i, page, action: padAction(p.action) };
    if (c.image) params.image = c.image;
    if (c.kind === "vpad" && c.text) { params.text = c.text.text || ""; params.text_style = c.text.text_style || {}; }
    const r = await bc.call("vpads.set_key", params);
    if (!r.ok) return fail(r);
    toast(t("key_pasted", { k: n }), "ok");
    S.dirty = false;
    await loadPad();
    if (S.key === i) S.draft = makeDraft(keyOf(i));
    renderMain();
  }

  async function clearKey(i, page) {
    const r = await bc.call("vpads.clear_key", { pad: S.sel, key: i, page });
    if (!r.ok) return fail(r);
    await loadPad();
    if (S.key === i) { S.draft = makeDraft(keyOf(i)); S.dirty = false; }
    renderMain();
  }

  function renderMain() { renderBar(); renderCompanion(); renderPad(); renderInspector(); }
  function renderAll() { renderList(); renderMain(); }

  // ── events ───────────────────────────────────────────────────────────────
  const timers = new Map();
  const soon = (key, fn, ms = 80) => { sc.cancel(timers.get(key)); timers.set(key, sc.later(fn, ms)); };

  sc.on("vpads.changed", (_t, p) => {
    const what = p && p.what;
    soon("changed", async () => {
      if (!what || what === "list" || what === "grid" || what === "home") await loadPads();
      if (!what || what === "list") await loadWins();
      if (!p || !p.pad || p.pad === S.sel || !S.pad) {
        await loadPad();
        if (S.key != null && !S.dirty) S.draft = makeDraft(keyOf(S.key));
        if (S.dirty) { renderBar(); renderPad(); } else renderMain();
      }
      renderList();
    });
  });
  sc.on("vpads.page", (_t, p) => {
    if (!p || p.pad !== S.sel) return;
    soon("page", async () => {
      if (!S.dirty) dropKey();
      await loadPad(); renderBar(); renderPad();
      if (!S.dirty) renderInspector();
    });
  });
  // A pop-up menu opened or closed: the grid shows the same as the pad (its tiles, then the page again).
  sc.on("vpads.menu", (_t, p) => { if (p && p.pad === S.sel) soon("menu", async () => { await loadPad(); renderPad(); }, 0); });
  sc.on("vpads.pressed", (_t, p) => { if (p && p.pad === S.sel && grid) grid.pressed(p.key); });
  sc.on("vpads.key_progress", (_t, p) => { if (p && p.pad === S.sel && grid) grid.progress(p.key, p.fraction, p.active); });
  sc.on("vpads.key_flash", (_t, p) => { if (p && p.pad === S.sel && grid) grid.flash(p.key, p); });
  sc.on("vpads.key_error", (_t, p) => { if (p && p.pad === S.sel && grid) grid.failed(p.key); });
  sc.on("vpads.key_live", (_t, p) => {
    if (!p || p.pad !== S.sel || !grid) return;
    // Keep the loaded keys current too: edit mode draws the grid from them again.
    const k = S.pad && S.pad.keys && S.pad.keys[String(p.key)];
    if (k) { const { pad: _p, key: _k, ...rest } = p; k.live = rest; }
    grid.live(p.key, p.text, p.state, p);
  });
  sc.on("shell.pad_windows_changed", (_t, p) => { if (p && setWins(p.open)) { renderList(); renderBar(); } });
  sc.on("companion.changed", () => soon("companion", async () => {
    await loadCompanion();
    if (!S.dirty) { await loadPad(); renderMain(); } else renderCompanion();
  }));
  // The fallback: asked again when the main window gets the focus back.
  const onFocus = () => soon("wins", async () => { if (await loadWins()) { renderList(); renderBar(); } }, 150);
  window.addEventListener("focus", onFocus);
  document.addEventListener("visibilitychange", onFocus);
  sc.add(() => { window.removeEventListener("focus", onFocus); document.removeEventListener("visibilitychange", onFocus); });

  // ── start ────────────────────────────────────────────────────────────────
  renderAll();
  const [, tr] = await Promise.all([loadPads(), bc.call("displaypad.action_types"), loadWins(), loadCompanion()]);
  if (!sc.alive) return;
  S.types = padTypes(parseTypes(tr));
  await loadPad();
  if (!sc.alive) return;
  renderAll();
  // The phone's long press (remote.html): that pad and key, if the pad is still there.
  let want = null;
  try { want = takeEditRequest(sessionStorage, "pad", Date.now()); } catch (e) { /* no storage */ }
  if (want && S.pads.some((p) => p.id === want.pad) && Number.isInteger(want.key)) {
    await selectPad(want.pad);
    // Only the page the phone showed: if the pad moved on meanwhile, the request is dropped.
    if (sc.alive && S.sel === want.pad && S.pad && (want.page == null || S.pad.current_page === want.page)) await onHoldTile(want.key, true);
  }
  bc.call("displaypad.fonts").then((r) => {
    if (r && r.ok && Array.isArray(r.fonts) && r.fonts.length) S.fonts = r.fonts;
  });
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
