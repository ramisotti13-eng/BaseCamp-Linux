// DisplayPad, key binding: pages column, key grid with pictures, key inspector.
import bc from "../bridge.js";
import { t } from "../i18n.js";
import * as devices from "../devices.js";
import { h, icon, esc, clear, toast, makeScope, promptDialog, confirmDialog } from "../ui.js";
import { frame, statusBar } from "./dp-common.js";
import { PAD_DRAWING, drawingRects, photoRects } from "../hotspots.js";
import { pickFromLibrary } from "../library-picker.js";
import { openImageEditor } from "../image-editor.js";
import { openKeyDesigner, designPicture } from "../key-designer.js";
import { TEXT_FONTS_FALLBACK, textLayer, textButton } from "../key-text.js";
import { takeEditRequest } from "../hold.js";
import { setRing } from "../sound-ring.js";
import { FALLBACK_TYPES, parseTypes, typeLabel, actionForm, steamCoverPath } from "../key-action-form.js";
import { copyKey, clip, onClip, pasteAction } from "../key-clipboard.js";
import { menuKeys, showFlash } from "../pad-grid.js";

const NUM_KEYS = 12;
const MAIN_PAGE = 0;

let scope = null;

export async function mount(el) {
  scope = makeScope();
  const fr = frame(el, "keys", true);
  const rings = new Map();          // key -> fraction: the rings on the keys of the pad's page
  const S = {
    pages: [], current: 0, view: 0, keys: new Map(),   // page id -> [{idx, image, action}]
    types: FALLBACK_TYPES, sel: null, draft: null, dirty: false,
    ready: false,                                      // the pages, keys and action types are loaded
    imgs: new Map(),                                   // "page:idx" -> {path, url}
    present: null, padPhoto: null,
    menu: new Map(),                                   // page id -> the open pop-up menu (displaypad.keys), while one is open
    fs: new Map(),                                     // page id -> {kind: "gif"|"picture", path} (the page's fullscreen)
    panel: new Map(),                                  // page id -> {w, h, keys: [[l, t, w, h]]} of the panel picture
    fsUrl: new Map(),                                  // fullscreen path -> data URL of its (first) frame
    fonts: TEXT_FONTS_FALLBACK,
    comp: { enabled: false, connected: false, dp_pages: [] },   // companion.given: pages given to Companion
  };
  const sb = statusBar(scope, (st) => { S.present = st.present; });
  const padHost = h("div", { style: "width:100%;display:flex;flex-direction:column;align-items:center" });
  const compHost = h("div", { style: "width:100%" });
  const inspHost = h("div", { style: "width:100%" });
  fr.main.append(sb.el, padHost, compHost, inspHost);
  const given = (page) => S.comp.enabled && S.comp.dp_pages.includes(page);

  const pageName = (id) => (S.pages.find((p) => p.id === id) || {}).name || String(id);

  // ── data ────────────────────────────────────────────────────────────────
  async function loadKeys(page) {
    const r = await bc.call("displaypad.keys", { page });
    if (!scope.alive) return;
    const arr = r.ok && Array.isArray(r.keys) ? r.keys : [];
    const keys = [];
    for (let i = 0; i < NUM_KEYS; i++) keys.push(arr.find((k) => k.idx === i) || { idx: i, image: null, action: { type: "none", action: "" } });
    S.keys.set(page, keys);
    if (r.ok && r.fullscreen && typeof r.fullscreen === "object") { S.fs.set(page, r.fullscreen); if (r.panel) S.panel.set(page, r.panel); }
    else { S.fs.delete(page); S.panel.delete(page); }
    if (r.ok && r.menu) S.menu.set(page, r.menu); else S.menu.delete(page);
  }

  // A refused command's own message when it has one (dp_error_<code>), else the core's text.
  const errText = (r) => { const k = r && r.code ? "dp_error_" + r.code : ""; return k && t(k) !== k ? t(k) : r.error; };

  async function loadPages() {
    const r = await bc.call("displaypad.list_pages");
    if (!scope.alive) return;
    if (!r.ok) { toast(t("ui_error", { err: r.error }), "err"); return; }
    S.pages = (r.pages || []).map((p) => ({ id: p.id, name: p.name, home: p.home === true }));
    S.current = r.current;
    if (!S.pages.some((p) => p.id === S.view)) S.view = S.pages.some((p) => p.id === S.current) ? S.current : (S.pages[0] || {}).id;
    await Promise.all(S.pages.map((p) => loadKeys(p.id)));
    for (const k of [...S.keys.keys()]) if (!S.pages.some((p) => p.id === k)) S.keys.delete(k);
  }

  const keyOf = (idx, page = S.view) => ((S.keys.get(page) || [])[idx]) || { idx, image: null, action: { type: "none", action: "" } };
  const assigned = (k) => !!(k.action && k.action.type && k.action.type !== "none");
  // A key's states as set_action takes them: the list of states, or false for none. The 4.1.2 toggle
  // {type, action, image?} reads as two states.
  const statesOf = (a) => {
    if (a && Array.isArray(a.states) && a.states.length >= 2) return a.states;
    const g = a && a.toggle;
    if (!g || typeof g !== "object" || typeof g.type !== "string") return false;
    return [{}, g];
  };

  // pictures: fetched when the path changes (or forced by a key_frame event). The grid shows what the pad shows
  // (`shown`: the picture of the state a key with states is in); own: the key's own picture (the inspector).
  async function ensureImg(page, idx, force, size = 128, own = false) {
    const k = keyOf(idx, page);
    const id = page + ":" + idx + (own ? ":own" : "");
    const pick = own ? k.image : (typeof k.shown === "string" ? k.shown : k.image);
    const path = typeof pick === "string" ? pick : null;
    const have = S.imgs.get(id);
    if (!path) { S.imgs.delete(id); return null; }
    if (have && have.path === path && !force) return have.url;
    const url = await bc.image(path, size);
    S.imgs.set(id, { path, url });
    return url;
  }

  // ── pages column ─────────────────────────────────────────────────────────
  function renderPages() {
    const col = fr.col;
    const keepFocus = col.contains(document.activeElement) ? document.activeElement.getAttribute("data-f") : null;
    clear(col);
    col.append(
      h("div", { class: "head" }, h("span", { class: "acc" }), h("h2", { class: "t h", id: "dp-pages", style: "margin:0;font-weight:400" }, t("dp_pages_title"))),
      h("button", { class: "newbtn", type: "button", onclick: newPage }, icon("plus"), t("dp_new_page").replace(/^＋\s*/, "")));
    const rows = h("div", { class: "rows" });
    for (const p of S.pages) {
      const keys = S.keys.get(p.id) || [];
      const n = keys.filter(assigned).length;
      const onPad = p.id === S.current;
      const tile = h("div", { class: "tile" }, icon("shape"));
      const first = keys.find((k) => typeof k.image === "string");
      if (first) ensureImg(p.id, first.idx, false, 64).then((url) => {
        if (url && tile.isConnected) { clear(tile); tile.append(h("img", { src: url, alt: "" })); }
      });
      rows.append(h("div", { class: "row many" + (p.id === S.view ? " on" : "") },   // the buttons under the name: over it they hid the key count
        h("button", { class: "pick", type: "button", "data-f": "pick" + p.id, "aria-pressed": p.id === S.view ? "true" : "false",
          onclick: () => selectPage(p.id) },
          tile,
          h("div", { class: "txt" },
            h("div", { class: "nm h" }, p.name),
            (onPad || given(p.id)) ? h("div", { class: "sub", style: "margin:2px 0" },
              onPad ? h("span", { class: "badge", style: "margin:0 6px 0 0" }, t("dp_on_pad")) : null,
              given(p.id) ? h("span", { class: "badge", style: "margin:0 6px 0 0" }, "Companion") : null) : null,
            h("div", { class: "sub" }, t("dp_page_summary", { keys: NUM_KEYS, n })))),
        h("div", { class: "acts" },
          pinBtn(p),
          iconBtn("play", t("dp_switch_to_page", { name: p.name }), () => switchTo(p.id), onPad),
          iconBtn("pencil", t("dp_rename_page_btn") + ": " + p.name, () => renamePage(p), false),
          iconBtn("trash", t("dp_delete_page_btn") + ": " + p.name, () => deletePage(p), p.id === MAIN_PAGE))));
    }
    col.append(rows);
    if (keepFocus) { const f = col.querySelector(`[data-f="${keepFocus}"]`); if (f) f.focus(); }
  }

  // "Show on the home page": the page as a live card there (core/home_pins.py).
  function pinBtn(p) {
    const b = iconBtn("house", t("pin_show_on_home") + ": " + p.name, () => togglePin(p), false);
    b.setAttribute("aria-pressed", p.home ? "true" : "false");
    b.classList.toggle("on", p.home);
    return b;
  }

  async function togglePin(p) {
    const r = await bc.call("displaypad.set_home", { page: p.id, on: !p.home });
    if (!r.ok) return toast(r.code === "too_many_pins" ? t("pin_too_many") : t("ui_error", { err: r.error }), "err");
    p.home = !p.home;
    renderPages();
  }

  function iconBtn(name, label, fn, disabled) {
    return h("button", { class: "iconbtn", type: "button", title: label, "aria-label": label, disabled, onclick: fn }, icon(name));
  }

  async function selectPage(id) {
    if (S.dirty && !(await confirmDialog({ title: t("dp_discard_title"), message: t("dp_discard_msg"), okLabel: t("dp_discard_btn") }))) return;
    S.view = id; S.sel = null; S.draft = null; S.dirty = false;
    await loadKeys(id);
    renderAll();
    // The page chosen in the editor comes up on the pad as well, as it did before 4.0 (#123); without the page's box,
    // since this is the editor moving, not someone pressing a key. The play button stays for a page that was left on purpose.
    if (id !== S.current) {
      const r = await bc.call("displaypad.switch_page", { page: id, hints: false, origin: "editor" });
      if (!r.ok && scope.alive) toast(t("ui_error", { err: r.error }), "err");
    }
  }

  async function newPage() {
    const title = await promptDialog({ title: t("dp_page_name_title"), label: t("dp_page_name_prompt") });
    if (!title) return;
    const r = await bc.call("displaypad.create_page", { title });
    if (!r.ok) return toast(t("ui_error", { err: r.error }), "err");
    await loadPages();
    if (r.page != null) { S.view = r.page; S.sel = null; S.draft = null; S.dirty = false; await loadKeys(r.page); }
    renderAll();
  }

  async function renamePage(p) {
    const title = await promptDialog({ title: t("dp_rename_page_title"), label: t("dp_page_name_prompt"), value: p.name });
    if (!title || title === p.name) return;
    const r = await bc.call("displaypad.rename_page", { page: p.id, title });
    if (!r.ok) return toast(t("ui_error", { err: r.error }), "err");
    await loadPages(); renderAll();
  }

  async function deletePage(p) {
    if (p.id === MAIN_PAGE) return toast(t("dp_delete_page_main_error"), "err");
    const refs = await bc.call("displaypad.page_references", { page: p.id });
    const list = refs.ok && Array.isArray(refs.references) ? refs.references : [];
    const kinds = { action: "dp_ref_kind_action", also_on_press: "dp_ref_kind_also_on_press", double_click: "dp_ref_kind_double_click", timeout: "dp_ref_kind_timeout" };
    const lines = list.slice(0, 8).map((x) => `${pageName(x.from_page)}${x.key != null ? " · " + t("dp_key_n", { n: x.key + 1 }) : ""}: ${t(kinds[x.kind] || "dp_ref_kind_action")}`);
    if (list.length > 8) lines.push(t("dp_delete_page_more", { count: list.length - 8 }));
    const message = list.length
      ? t("dp_delete_page_referenced_warning", { name: p.name, count: list.length })
      : t("dp_delete_page_confirm", { name: p.name });
    if (!(await confirmDialog({ title: t("dp_delete_page_title"), message, details: lines, okLabel: t("dp_delete_page_btn"), danger: true }))) return;
    const r = await bc.call("displaypad.delete_page", { page: p.id });
    if (!r.ok) return toast(t("ui_error", { err: r.error }), "err");
    if (S.view === p.id) { S.view = MAIN_PAGE; S.sel = null; S.draft = null; S.dirty = false; }
    await loadPages(); renderAll();
  }

  async function switchTo(id) {
    const r = await bc.call("displaypad.switch_page", { page: id });
    if (!r.ok) toast(t("ui_error", { err: r.error }), "err");
  }

  // ── key grid: the picture (drawing or photo) with a layer of buttons over it ─────────
  // S.padPhoto = {url, rects} when an imported photo with a known hotspot table is in use.

  // Dragging a key onto another swaps them. Pointer events, not the browser's drag and drop: pywebview's Qt
  // window takes the drag events for dropped files, so a drag inside the page never arrived there (ren, in
  // the app; it worked in Chrome). A move under 6 px stays a click.
  let dragJustEnded = false;
  function keyDrag(e, from, layer) {
    if (bc.remote || e.button !== 0) return;
    const src = e.currentTarget, x0 = e.clientX, y0 = e.clientY;
    let active = false, over = null;
    const under = (ev) => {
      const el = document.elementFromPoint(ev.clientX, ev.clientY);
      const b = el && el.closest(".hs");
      return b && layer.contains(b) && Number(b.dataset.idx) !== from ? b : null;
    };
    const move = (ev) => {
      if (!active && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 6) return;
      if (!active) { active = true; layer.classList.add("dragging"); src.classList.add("dragsrc"); }
      const b = under(ev);
      if (b !== over) { if (over) over.classList.remove("droptarget"); over = b; if (over) over.classList.add("droptarget"); }
    };
    const done = (ev, drop) => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", cancel);
      layer.classList.remove("dragging"); src.classList.remove("dragsrc");
      if (over) over.classList.remove("droptarget");
      if (!active) return;
      dragJustEnded = true;                       // the click that follows the release is not a selection
      setTimeout(() => { dragJustEnded = false; }, 0);
      if (drop && over) swapKeys(from, Number(over.dataset.idx));
    };
    const up = (ev) => done(ev, true);
    const cancel = (ev) => done(ev, false);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", cancel);
  }

  function renderPad() {
    const focusIdx = padHost.contains(document.activeElement) ? document.activeElement.getAttribute("data-idx") : null;
    const photoMode = !!S.padPhoto;
    const rects = photoMode ? S.padPhoto.rects : drawingRects("displaypad", "page");
    clear(padHost);

    let picture;
    if (photoMode) picture = h("img", { class: "padpic", src: S.padPhoto.url, alt: "", draggable: "false" });
    else {
      const tpl = document.createElement("template");
      tpl.innerHTML =
        `<svg class="padpic" viewBox="0 0 ${PAD_DRAWING.w} ${PAD_DRAWING.h}" aria-hidden="true"><defs>` +
        `<linearGradient id="pb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a4f5e"/><stop offset=".55" stop-color="#23262f"/><stop offset="1" stop-color="#121318"/></linearGradient></defs>` +
        `<path d="M280 0 v18" stroke="#111" stroke-width="10"/>` +
        `<rect x="10" y="14" width="540" height="270" rx="26" fill="url(#pb)" stroke="#5d6375"/>` +
        `<rect x="36" y="50" width="488" height="190" rx="10" fill="#101217"/>` +
        `<path d="M210 262 L350 262 L336 270 L224 270Z" fill="#3a3f4d"/></svg>`;
      picture = tpl.content.firstChild;
    }
    const layer = h("div", { class: "hotspots", role: "group", "aria-label": t("dp_grid_label") });
    const fs = S.fs.get(S.view) || null;
    for (let i = 0; i < NUM_KEYS; i++) {
      const [x, y, w, hh] = rects[i];
      const k = keyOf(i), on = assigned(k), sel = S.sel === i;
      const typ = on ? typeLabel(S.types, k.action.type) : t("dp_key_empty");
      const val = k.action && typeof k.action.action === "string" ? k.action.action.trim() : "";
      // the value only when it is words a person reads: a JSON value (Discord, OpenRGB, a window op) was read out raw
      const label = t("dp_key_n", { n: i + 1 }) + ": " + typ + (val && !/^[{[]/.test(val) ? " " + val : "");
      const btn = h("button", { type: "button", class: "hs" + (on ? " assigned" : "") + (sel ? " sel" : "") + (photoMode ? " onphoto" : ""),
        "data-idx": i, "aria-label": label, "aria-pressed": sel ? "true" : "false",
        style: `left:${x * 100}%;top:${y * 100}%;width:${w * 100}%;height:${hh * 100}%`,
        onclick: () => { if (!dragJustEnded) selectKey(i); }, oncontextmenu: (e) => { e.preventDefault(); selectKey(i); },
        // Drag a key onto another: they change places (displaypad.swap_keys); see keyDrag.
        draggable: "false", onpointerdown: (e) => keyDrag(e, i, layer) },
        h("span", { class: "face" }, h("img", { alt: "", hidden: true, draggable: "false" }),
          // A page key without a picture of its own gets the pad's folder sign (the core draws the
          // real one when that page comes up); other keys show their type, short.
          on && k.action.type === "page" ? h("span", { class: "lbl lblicon" }, icon("folder")) : on ? h("span", { class: "lbl" }, typ.slice(0, 9)) : null,
          textLayer(k.text)),
        h("span", { class: "num", "aria-hidden": "true" }, i + 1));
      if (fs) btn.classList.add("fsk");
      layer.append(btn);
    }
    // A pop-up menu is open on this page: the preview shows what the pad shows (the menu key as an X, the items, the rest dark).
    const mv = S.menu.get(S.view) || null;
    if (mv) {
      for (let i = 0; i < NUM_KEYS; i++) {
        const btn = layer.querySelector(`.hs[data-idx="${i}"]`);
        const slot = mv.slots && mv.slots[String(i)];
        if (!btn) continue;
        btn.classList.remove("assigned");
        const face = btn.querySelector(".face");
        for (const old of face.querySelectorAll(".lbl, .lblicon, .keytext")) old.remove();
        if (i === mv.key) { btn.classList.add("menuclose"); btn.setAttribute("aria-label", t("dp_menu_close")); }
        else if (!slot) btn.classList.add("dark");
        else if (slot.text) face.append(h("span", { class: "lbl" }, slot.text));
      }
    }
    const box = h("div", { class: "padbox" + (photoMode ? " photo" : "") }, picture, layer);
    padHost.append(box,
      h("div", { class: "padfoot" },
        h("div", { class: "legend" },
          h("span", null, h("i", { style: "background:#3a3f4d" }), t("dp_legend_default")),
          h("span", null, h("i", { style: "border:2px solid #fff" }), t("dp_legend_selected")),
          h("span", null, h("i", { style: "background:var(--logo-blue)" }), t("dp_legend_assigned"))),
        given(S.view) ? null : fullscreenBar(fs)),
      h("div", { class: "gridhint" }, t("dp_grid_hint")));
    if (mv) {
      for (const [k, slot] of Object.entries(mv.slots || {})) {
        if (!slot.shown) continue;
        bc.image(slot.shown, 128).then((url) => {
          const btn = layer.querySelector(`.hs[data-idx="${k}"]`);
          const im = btn && btn.querySelector("img");
          if (url && im) { im.src = url; im.hidden = false; btn.classList.add("haspic"); }
        });
      }
    } else if (fs && fs.path) {
      // A fullscreen picture or GIF: each key shows its window of the panel (the first frame of a GIF).
      const pg = S.panel.get(S.view) || { w: 800, h: 240, keys: null };
      fullscreenUrl(fs.path).then((url) => {
        if (!url) return;
        for (let i = 0; i < NUM_KEYS; i++) {
          const btn = layer.querySelector(`.hs[data-idx="${i}"]`);
          const im = btn && btn.querySelector("img");
          if (!im) continue;
          im.src = url; im.hidden = false; btn.classList.add("haspic");
          // The window is a 102 px key in panel pixels; the geometry comes from the core (approximate).
          const [kl, kt, kw, kh] = (pg.keys && pg.keys[i]) || [i % 6 * 139.6, Math.floor(i / 6) * 138, 102, 102];
          im.style.cssText = `width:${pg.w / kw * 100}%;height:${pg.h / kh * 100}%;left:${-kl / kw * 100}%;top:${-kt / kh * 100}%;object-fit:fill`;
        }
      });
    } else {
      for (let i = 0; i < NUM_KEYS; i++) {
        ensureImg(S.view, i, false).then((url) => {
          const btn = layer.querySelector(`.hs[data-idx="${i}"]`);
          if (!btn) return;
          const im = btn.querySelector("img");
          if (url) { im.src = url; im.hidden = false; btn.classList.add("haspic"); }
        });
      }
    }
    if (focusIdx != null) { const b = padHost.querySelector(`.hs[data-idx="${focusIdx}"]`); if (b) b.focus(); }
    if (S.view === S.current) for (const [i, frac] of rings) setRing(padHost.querySelector(`.hs[data-idx="${i}"] .face`), frac, true);
  }

  // ── fullscreen: one picture or GIF over the twelve keys of the page on view ──────
  async function fullscreenUrl(path) {
    if (!S.fsUrl.has(path)) S.fsUrl.set(path, await bc.image(path, 800));
    return S.fsUrl.get(path);
  }

  /** The row under the grid: a badge when the page is in fullscreen, the pick button, the remove button. */
  function fullscreenBar(fs) {
    const pick = h("button", { class: "btn fsbtn", type: "button", "data-f": "fs-pick", title: t("dp_pick_fullscreen"), onclick: pickFullscreen }, t("dp_fullscreen"));
    const rm = h("button", { class: "btn fsbtn", type: "button", "data-f": "fs-clear", disabled: !fs, onclick: removeFullscreen }, t("dp_fullscreen_remove"));
    return h("div", { class: "fsbar" },
      fs ? h("span", { class: "badge fsbadge" }, fs.kind === "gif" ? t("dp_fullscreen_badge_gif") : t("dp_fullscreen_badge")) : null,
      pick, rm);
  }

  async function pickFullscreen() {
    if (S.dirty && !(await confirmDialog({ title: t("dp_discard_title"), message: t("dp_discard_msg"), okLabel: t("dp_discard_btn") }))) return;
    const cur = S.fs.get(S.view);
    // The editor's crop box has the whole panel's shape (800 x 240); a GIF keeps every frame.
    const p = await openImageEditor({ target: "displaypad_fullscreen", current: cur && cur.path || null, title: t("dp_pick_fullscreen") });
    if (!p) return;
    const page = S.view;
    const r = await bc.call("displaypad.set_fullscreen", { path: p, page });
    if (!r.ok) return toast(t("ui_error", { err: r.error }), "err");
    toast(t(r.kind === "gif" ? "dp_fullscreen_gif" : "dp_fullscreen_static", { name: p.split(/[\\/]/).pop() }), "ok");
    await reloadFullscreen(page);
  }

  async function removeFullscreen() {
    const page = S.view;
    const r = await bc.call("displaypad.clear_fullscreen", { page });
    if (!r.ok) return toast(t("ui_error", { err: r.error }), "err");
    toast(t("dp_fullscreen_removed"), "ok");
    await reloadFullscreen(page);
  }

  async function reloadFullscreen(page) {
    for (const k of [...S.imgs.keys()]) if (k.startsWith(page + ":")) S.imgs.delete(k);
    await loadKeys(page);
    if (!scope.alive) return;
    if (page === S.view) {
      if (S.sel != null && !S.dirty) S.draft = makeDraft(keyOf(S.sel));
      renderAll();
    } else renderPages();
  }

  /** On a phone the inspector sits below the grid: bring it up after a hand-off. */
  function showInspector() {
    const el = inspHost.querySelector(".inspector");
    if (el && el.scrollIntoView) el.scrollIntoView({ block: "start" });
  }

  async function selectKey(i) {
    // Not before the keys and the action types are there: the editor showed "None" for a key clicked in
    // the first moment, and Apply then overwrote its action.
    if (!S.ready) return;
    if (S.sel !== i && S.dirty && !(await confirmDialog({ title: t("dp_discard_title"), message: t("dp_discard_msg"), okLabel: t("dp_discard_btn") }))) return;
    S.sel = i; S.dirty = false; S.draft = makeDraft(keyOf(i));
    renderPad(); renderInspector();
  }

  async function swapKeys(a, b) {
    if (S.dirty && !(await confirmDialog({ title: t("dp_discard_title"), message: t("dp_discard_msg"), okLabel: t("dp_discard_btn") }))) return;
    const r = await bc.call("displaypad.swap_keys", { a, b, page: S.view });
    if (!r.ok) return toast(t("ui_error", { err: r.error }), "err");
    toast(t("key_swapped", { a: a + 1, b: b + 1 }), "ok");
    await loadKeys(S.view);
    if (S.sel === a || S.sel === b) { S.sel = S.sel === a ? b : a; S.dirty = false; S.draft = makeDraft(keyOf(S.sel)); }
    renderAll();
  }

  function copySelected(i) {
    const k = keyOf(i);
    copyKey({ kind: "dp", action: k.action, image: typeof k.image === "string" ? k.image : null, text: k.text });
    toast(t("key_copied", { k: i + 1 }), "ok");
  }

  async function pasteOn(i) {
    const c = clip();
    const p = pasteAction(c, "dp");
    if (p.error) return toast(t(p.error), "err");
    if (S.dirty && !(await confirmDialog({ title: t("dp_discard_title"), message: t("dp_discard_msg"), okLabel: t("dp_discard_btn") }))) return;
    const a = p.action;
    // an old chain may hold a page step in the middle; the core refuses it, so say so instead of failing quietly
    if (Array.isArray(a.actions) && a.actions.some((x, n) => x && x.type === "page" && n < a.actions.length - 1)) return toast(t("dp_error_page_not_last"), "err");
    const params = { key: i, page: S.view, type: a.type || "none", action: a.action || "",
      extra: Array.isArray(a.actions) ? a.actions : [], double: a.double || { type: "none", action: "" },
      hold: a.hold || { type: "none", action: "" }, release: a.release || { type: "none", action: "" },
      repeat: a.repeat || { every: 0 }, run: a.run || {}, states: statesOf(a) };
    if (a.type === "popup") params.menu = a.menu || { items: [] };
    if (a.type === "page") {
      const pg = S.pages.find((x) => x.name === a.target || x.id === a.target || x.name === a.action);
      if (!pg) return toast(t("key_clip_page_gone"), "err");
      params.target = pg.id;
    }
    let r = await bc.call("displaypad.set_action", params);
    if (r.ok && c.image) r = await bc.call("displaypad.set_image", { idx: i, path: c.image, page: S.view });
    if (r.ok && c.kind === "dp") r = await bc.call("displaypad.set_key_text", { key: i, page: S.view, text: c.text || null });
    if (!r.ok) return toast(t("ui_error", { err: r.error }), "err");
    toast(t("key_pasted", { k: i + 1 }), "ok");
    S.dirty = false;
    await loadKeys(S.view);
    S.draft = makeDraft(keyOf(i));
    renderAll();
  }

  async function clearKey(i) {
    if (!assigned(keyOf(i)) && typeof keyOf(i).image !== "string") return;
    const r = S.view === S.current
      ? await bc.call("displaypad.clear_key", { key: i })
      : await bc.call("displaypad.set_action", { key: i, page: S.view, type: "none", action: "", double: { type: "none", action: "" }, extra: [], run: {}, states: false });
    if (!r.ok) return toast(t("ui_error", { err: r.error }), "err");
    if (S.view !== S.current) await bc.call("displaypad.set_image", { idx: i, path: null, page: S.view });
    await loadKeys(S.view);
    if (S.sel === i) { S.draft = makeDraft(keyOf(i)); S.dirty = false; }
    renderAll();
  }

  // ── inspector ────────────────────────────────────────────────────────────
  function makeDraft(k) {
    return {
      action: k.action || {},      // the action, its double press and chain (key-action-form.js)
      hint: typeof k.hint === "string" ? k.hint : "",
      text: k.text && typeof k.text === "object" ? k.text : null,   // the text over the picture (saved by its own OK)
      image: undefined,            // undefined = unchanged, string = new file, null = cleared
    };
  }

  // ── Companion: the switch for the page on view, and its note instead of the key form ─────────
  async function loadCompanion() {
    const r = await bc.call("companion.given");
    if (!scope.alive || !r.ok) return;
    S.comp = { enabled: !!r.enabled, connected: !!r.connected, dp_pages: Array.isArray(r.dp_pages) ? r.dp_pages : [] };
  }

  function renderCompanion() {
    clear(compHost);
    if (!S.comp.enabled) return;
    const on = given(S.view);
    const box = h("input", { type: "checkbox", id: "dp-comp", role: "switch", checked: on,
      disabled: bc.remote && bc.rights !== "menu" });
    box.addEventListener("change", async () => {
      box.disabled = true;
      const r = await bc.call("companion.give", { kind: "dp", id: S.view, given: box.checked });
      if (!scope.alive) return;
      if (!r.ok) { box.checked = !box.checked; box.disabled = false; return toast(t("ui_error", { err: r.error }), "err"); }
      S.comp.dp_pages = r.dp_pages || [];
      if (box.checked) { S.sel = null; S.draft = null; S.dirty = false; }
      renderAll();
    });
    compHost.append(h("div", { class: "compbar" },
      h("label", { class: "check", style: "margin:0" }, box, h("span", null, t("comp_give_page"))),
      on && !S.comp.connected ? h("span", { class: "chip warn" }, t("companion_not_connected")) : null));
  }

  function renderInspector() {
    clear(inspHost);
    if (given(S.view)) {
      inspHost.append(h("div", { class: "inspector" }, h("div", { class: "head" }, h("span", { class: "acc" }), h("span", { class: "t h" }, t("comp_owned"))),
        h("p", { class: "help", style: "margin:12px 0 0" }, t("comp_owned_help"))));
      return;
    }
    if (S.sel == null) {
      inspHost.append(h("div", { class: "inspector" }, h("div", { class: "head" }, h("span", { class: "acc" }), h("span", { class: "t h" }, t("dp_inspector_title"))),
        h("div", { class: "empty", style: "padding-left:0" }, t("dp_key_select"))));
      return;
    }
    const i = S.sel, d = S.draft, k = keyOf(i);
    const touch = () => { S.dirty = true; };
    // type, value, double press, the step list and the states (key-action-form.js)
    // The keys a menu item may be fixed to: the pad's twelve but the menu key itself.
    const menuSlots = Array.from({ length: NUM_KEYS }, (_v, n) => ({ idx: n, label: t("dp_key_n", { n: n + 1 }) }));
    const form = actionForm({ types: S.types, value: d.action, pages: S.pages, triggers: !bc.remote, states: true,
      // the fresh list also replaces the screen's own, so the next key (or this one after Apply) shows it too
      reloadTypes: async () => { const r = await bc.call("displaypad.action_types"); const nt = parseTypes(r); if (r && r.ok) S.types = nt; return nt; },
      menu: { slots: menuSlots, ownKey: i, picture: {
        url: (path) => bc.image(path, 112),
        pick: (cur) => openImageEditor({ target: "displaypad_key", current: cur || null }),
        library: async () => { const picked = await pickFromLibrary(); return picked ? openImageEditor({ target: "displaypad_key", current: picked }) : null; },
        design: (cur) => designPicture(cur) } },
      onChange: () => { d.action = form.value(); touch(); },
      onPicture: (path) => { d.image = path; touch(); showThumb(); },
      statePicture: {
        url: (path) => bc.image(path, 112),
        pick: (_n, cur) => openImageEditor({ target: "displaypad_key", current: cur || null }),
        library: async () => { const picked = await pickFromLibrary(); return picked ? openImageEditor({ target: "displaypad_key", current: picked }) : null; },
        design: (_n, cur) => designPicture(cur),
      } });

    // picture
    const thumb = h("div", { class: "thumb" });
    const showThumb = async () => {
      clear(thumb);
      let url = null;
      if (d.image === null) url = null;
      else if (typeof d.image === "string") url = await bc.image(d.image, 112);
      else url = await ensureImg(S.view, i, false, 112, true);
      if (url && thumb.isConnected) thumb.append(h("img", { src: url, alt: "" }));
      if (thumb.isConnected) { const lay = textLayer(d.text); if (lay) thumb.append(lay); }
      refreshDesign();
    };
    const pickBtn = h("button", { class: "btn", type: "button", onclick: async () => {
      // The image editor (crop, rotate, flip; a GIF keeps every frame) hands back the prepared picture.
      const p = await openImageEditor({ target: "displaypad_key", current: typeof d.image === "string" ? d.image : null });
      if (p) { d.image = p; touch(); showThumb(); }
    } }, t("dp_insp_pick_image"));
    // A picture from the DisplayPad library (the Mountain icon pack among them), set like a picked file.
    const libBtn = h("button", { class: "btn", type: "button", onclick: async () => {
      const picked = await pickFromLibrary();
      const p = picked && await openImageEditor({ target: "displaypad_key", current: picked });
      if (p) { d.image = p; touch(); showThumb(); }
    } }, t("dp_insp_from_library"));
    // The key designer: a symbol, a background and text drawn into a new picture; "Edit design" reopens the
    // design of the picture the key has now (only when it was made there).
    const designBtn = h("button", { class: "btn", type: "button", id: "ins-design", onclick: async () => {
      const p = await openKeyDesigner({});
      if (p) { d.image = p; touch(); showThumb(); }
    } }, t("kd_open"));
    const editDesignBtn = h("button", { class: "btn", type: "button", id: "ins-design-edit", hidden: true, onclick: async () => {
      const p = await openKeyDesigner({ spec: editDesignBtn.__spec });
      if (p) { d.image = p; touch(); showThumb(); }
    } }, t("kd_edit"));
    const refreshDesign = async () => {
      const cur = typeof d.image === "string" ? d.image : (d.image === undefined && typeof k.image === "string" ? k.image : null);
      const r = cur ? await bc.call("designer.load", { path: cur }) : null;
      if (!editDesignBtn.isConnected) return;
      editDesignBtn.__spec = r && r.ok ? r.spec : null;
      editDesignBtn.hidden = !editDesignBtn.__spec;
    };
    const clrBtn = h("button", { class: "btn", type: "button", onclick: () => { d.image = null; touch(); showThumb(); } }, t("dp_insp_clear"));

    // The "T" under the picture: text drawn over it, with its own small form.
    const tHost = textButton({ text: () => d.text, fonts: () => S.fonts, save: async (text) => {
      const r = await bc.call("displaypad.set_key_text", { key: i, page: S.view, text });
      if (!r.ok) { toast(t("ui_error", { err: r.error }), "err"); return false; }
      d.text = r.text || null;
      toast(t("dp_text_saved", { k: i + 1 }), "ok");
      showThumb();
      return true;
    } });

    // The few words the page's hint box shows for this key (#93).
    const hintIn = h("input", { class: "field plain", id: "ins-hint", value: d.hint, maxlength: 60,
      placeholder: t("dp_insp_hint_ph") });
    hintIn.addEventListener("input", () => { d.hint = hintIn.value; touch(); });

    const apply = h("button", { class: "cta inline", type: "button", onclick: async () => {
      apply.disabled = true;
      const av = form.value();
      const params = { key: i, page: S.view, type: av.type, action: av.action, hint: d.hint };
      if (av.target !== undefined) params.target = av.target;
      params.double = av.double;
      if (av.hold) { params.hold = av.hold; params.release = av.release; params.repeat = av.repeat; }
      params.extra = av.actions || [];
      params.run = av.run || {};
      if (av.states !== undefined) params.states = av.states;
      if (av.menu !== undefined) params.menu = av.menu;
      // a Steam launch key without a picture of its own gets the game's cover (never over a picture the user chose)
      // The core lists an empty key with its blank tile, a live key with its frame: neither is a picture the user chose.
      const ownPicture = typeof k.image === "string" && k.image !== "" && !/\/dp_blank\.png$/.test(k.image) && !/\/frames\//.test(k.image);
      if (av.type === "steam" && d.image === undefined && !ownPicture) {
        const cover = await steamCoverPath(av.action);
        if (cover) { d.image = cover; showThumb(); }
      }
      let r = await bc.call("displaypad.set_action", params);
      if (r.ok && d.image !== undefined) r = await bc.call("displaypad.set_image", { idx: i, path: d.image, page: S.view });
      apply.disabled = false;
      if (!r.ok) return toast(t("ui_error", { err: errText(r) }), "err");
      toast(t("dp_act_saved", { k: i + 1 }), "ok");
      S.dirty = false;
      await loadPages();                    // a page action may have made a page
      await loadKeys(S.view);
      S.draft = makeDraft(keyOf(i));
      renderAll();
    } }, t("dp_apply"));

    inspHost.append(h("div", { class: "inspector" },
      h("div", { class: "head" }, h("span", { class: "acc" }), h("h3", { class: "t h", style: "margin:0;font-weight:400" }, t("dp_key_title", { n: i + 1 })),
        // Apply beside "clear key" in the head: a row of its own under the fields needed scrolling.
        h("div", { class: "headacts" },
          h("button", { class: "btn", type: "button", title: t("key_copy_title"), onclick: () => copySelected(i) }, t("key_copy")),
          h("button", { class: "btn", type: "button", title: t("key_paste_title"), disabled: !clip(), onclick: () => pasteOn(i) }, t("key_paste")),
          h("button", { class: "btn", type: "button", onclick: () => clearKey(i) }, t("dp_clear_key")), apply)),
      h("div", { class: "grid2" },
        form.el,
        h("div", { class: "wide" }, h("span", { class: "lab" }, t("dp_insp_image")), h("div", { class: "picrow" }, h("div", { class: "thumbcol" }, thumb, tHost), h("div", { class: "picbtns" }, pickBtn, libBtn, designBtn, editDesignBtn, clrBtn))),
        h("div", { class: "wide" }, h("label", { class: "lab", for: "ins-hint" }, t("dp_insp_hint")), hintIn))));
    showThumb();
  }

  // ── photo (optional): used only when its source file has a hotspot table here ──────
  async function updatePhoto() {
    const rects = photoRects("displaypad", "page", devices.photoSource("displaypad", "page"));
    const url = rects ? await devices.photoUrl("displaypad", "page", 900) : null;
    if (!scope.alive) return;
    const next = url && rects ? { url, rects } : null;
    if ((next && next.url) !== (S.padPhoto && S.padPhoto.url)) { S.padPhoto = next; renderPad(); }
  }
  scope.add(devices.onPhotos(updatePhoto));

  function renderAll() { renderPages(); renderPad(); renderCompanion(); renderInspector(); }

  // ── events ───────────────────────────────────────────────────────────────
  const timers = new Map();
  const soon = (key, fn, ms = 80) => { scope.cancel(timers.get(key)); timers.set(key, scope.later(fn, ms)); };

  scope.on("displaypad.pages_changed", () => soon("pages", async () => { await loadPages(); renderAll(); }));
  scope.on("displaypad.key_changed", (_t, p) => {
    const page = p && p.page != null ? p.page : S.view;
    soon("key" + page, async () => {
      await loadKeys(page);
      if (page === S.view) {
        renderPad();
        if (S.sel != null && !S.dirty) { S.draft = makeDraft(keyOf(S.sel)); renderInspector(); }
      }
      renderPages();
    });
  });
  // A pop-up menu opened or closed (or a live item drew a frame): the preview follows the pad.
  scope.on("displaypad.menu", (_t, p) => {
    const page = p && p.page != null ? p.page : S.view;
    soon("menu" + page, async () => { await loadKeys(page); if (page === S.view) renderPad(); }, 0);
  });
  scope.on("displaypad.fullscreen_changed", (_t, p) => {
    const page = p && p.page != null ? p.page : S.view;
    soon("fs" + page, () => reloadFullscreen(page));
  });
  scope.on("displaypad.page_switched", (_t, p) => {
    const prev = S.current;
    S.current = p && p.page != null ? p.page : S.current;
    rings.clear();
    // Follow the pad, but not when it went by itself: a page timeout must not pull the editor away from the page being edited (#126).
    // Nor after the editor's own switch: the editor is already where it wants to be (two quick clicks would make it jump).
    const noFollow = !!(p && (p.origin === "timeout" || p.origin === "editor"));
    if (S.view === prev && !noFollow && !S.dirty && S.pages.some((x) => x.id === S.current)) {   // follow the pad
      S.view = S.current; S.sel = null; S.draft = null;
      loadKeys(S.view).then(renderAll);
    } else if (S.view === S.current && given(S.current)) {
      loadKeys(S.view).then(() => { renderPages(); renderPad(); });   // Companion's pictures came up with it
    } else renderPages();
  });
  // The ring on a key (a step list or a sound, one ring; the pad draws its own): kept for when the keys are drawn again.
  scope.on("displaypad.key_progress", (_t, p) => {
    if (!p || p.idx == null) return;
    if (p.active) rings.set(p.idx, p.fraction); else rings.delete(p.idx);
    if (p.page == null || p.page === S.view) setRing(padHost.querySelector(`.hs[data-idx="${p.idx}"] .face`), p.fraction, p.active);
  });
  // A notification rule's flash (core/notify_keys.py): over the key's face, only while its page is shown.
  const flashes = new Map();
  scope.on("displaypad.key_flash", (_t, p) => {
    if (!p || p.idx == null || p.page !== S.view) return;
    const face = padHost.querySelector(`.hs[data-idx="${p.idx}"] .face`);
    const old = flashes.get(p.idx);
    if (old) old();
    const stop = showFlash(face, p);
    if (stop) flashes.set(p.idx, stop); else flashes.delete(p.idx);
  });
  scope.on("displaypad.key_frame", (_t, p) => {
    if (!p || S.view !== S.current) return;
    if (S.menu.get(S.view)) { soon("menuframe", async () => { await loadKeys(S.view); renderPad(); }, 150); return; }
    soon("frame" + p.idx, async () => {
      await loadKeys(S.view);
      const url = await ensureImg(S.view, p.idx, true);
      const im = padHost.querySelector(`.hs[data-idx="${p.idx}"] img`);
      if (im && url) { im.src = url; im.hidden = false; }
    }, 120);
  });

  scope.on("companion.changed", () => soon("companion", async () => {
    await loadCompanion();
    if (S.dirty) { renderPages(); renderCompanion(); } else renderAll();
  }));

  // ── start ────────────────────────────────────────────────────────────────
  renderPad(); renderInspector();
  const [, tr] = await Promise.all([loadPages(), bc.call("displaypad.action_types"), loadCompanion()]);
  if (!scope.alive) return;
  S.types = parseTypes(tr);
  S.ready = true;
  renderAll();
  // The phone's long press (remote.html): that page and key, if the page is still there.
  let want = null;
  try { want = takeEditRequest(sessionStorage, "dp", Date.now()); } catch (e) { /* no storage */ }
  if (want && S.pages.some((p) => p.id === want.page) && Number.isInteger(want.key) && want.key >= 0 && want.key < NUM_KEYS) {
    await selectPage(want.page);
    if (scope.alive && S.view === want.page) {
      await selectKey(want.key);
      showInspector();
    }
  }
  bc.call("displaypad.fonts").then((fr2) => {
    if (fr2 && fr2.ok && Array.isArray(fr2.fonts) && fr2.fonts.length) S.fonts = fr2.fonts;
  });
  await updatePhoto();
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
