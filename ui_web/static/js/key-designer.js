// The key designer: a picture for a key from a symbol, a background and text. The core draws it
// (core/key_designer.py): the live preview on the left is the core's own answer to designer.render, so what
// is shown is what the key gets; "Save picture" calls designer.create, which puts the PNG into the DisplayPad
// library with its design beside it. Symbols come as small thumbnails from the core (designer.icons), so
// neither the PC window nor a phone needs the font.
//
//   const path = await openKeyDesigner({ spec });      // spec: a stored design, or null for a new one
//   const path = await designPicture(currentPath);     // opens the picture's own design when it has one
//
// Resolves with the path of the created picture, or null when cancelled.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear, modal, toast } from "./ui.js";
import { colorInput } from "./colorpicker.js";

export const EMOJI_SUGGESTIONS = [
  "🎤", "🔇", "🔊", "▶️", "⏭️", "🎮", "🎬", "💬",
  "🎵", "🎧", "📷", "🔴", "⏸️", "⏹️", "⏮️", "🔔",
  "💡", "🔒", "⭐", "❤️", "👍", "🔥", "🏠", "⚙️",
];

const PER_PAGE_PC = 120;
const PER_PAGE_PHONE = 60;
const POSITIONS = ["top", "bottom", "none"];

/** The code in front of a core error ("bad_colour: ..."), else the text. */
function errorText(err) {
  const m = /^([a-z_]+):/.exec(err || "");
  const key = m ? `kd_err_${m[1]}` : "";
  const text = key ? t(key) : "";
  return text && text !== key ? text : t("ui_error", { err: err || "designer" });
}

/** The form's state from a stored spec (or the defaults of a new design). */
function stateOf(spec) {
  const s = spec && typeof spec === "object" ? spec : {};
  const grad = Array.isArray(s.bg);
  const ic = s.icon && typeof s.icon === "object" ? s.icon : null;
  const tx = s.text && typeof s.text === "object" ? s.text : null;
  return {
    gradient: grad,
    c1: grad ? s.bg[0] : (typeof s.bg === "string" ? s.bg : "#1E2A44"),
    c2: grad ? s.bg[1] : "#5500FF",
    angle: grad ? s.bg[2] : 45,
    icon: ic ? { set: ic.set, name: ic.name } : null,
    iconColour: ic && ic.colour ? ic.colour : "#FFFFFF",
    scale: ic && Number.isFinite(ic.scale) ? ic.scale : 70,
    text: tx ? tx.value || "" : "",
    textColour: tx && tx.colour ? tx.colour : "#FFFFFF",
    textSize: tx && Number.isFinite(tx.size) ? tx.size : 14,
    position: tx && POSITIONS.includes(tx.position) ? tx.position : "bottom",
    shape: s.shape === "square" ? "square" : "rounded",
  };
}

/** The spec the core takes, from the form's state. */
function specOf(S) {
  return {
    v: 1,
    bg: S.gradient ? [S.c1, S.c2, S.angle] : S.c1,
    icon: S.icon ? { set: S.icon.set, name: S.icon.name, colour: S.iconColour, scale: S.scale } : null,
    text: S.text.trim() ? { value: S.text, colour: S.textColour, size: S.textSize, position: S.position } : null,
    shape: S.shape,
  };
}

/** Opens the design a picture was made from, or a new one; the created picture's path or null. */
export async function designPicture(current) {
  let spec = null;
  if (typeof current === "string" && current) {
    const r = await bc.call("designer.load", { path: current });
    if (r && r.ok && r.spec) spec = r.spec;
  }
  return openKeyDesigner({ spec });
}

export async function openKeyDesigner({ spec = null, title } = {}) {
  const perPage = bc.remote ? PER_PAGE_PHONE : PER_PAGE_PC;
  const infoReply = await bc.call("designer.info");
  const info = infoReply && infoReply.ok ? infoReply : { icons: false, emoji: false };
  const S = stateOf(spec);
  let closeDialog = () => {};

  // ── the preview ───────────────────────────────────────────────────────────
  const prev = h("img", { class: "kd-prev", alt: "", width: 204, height: 204 });
  const msg = h("div", { class: "help kd-msg", "aria-live": "polite" });
  let timer = 0;
  let token = 0;
  function refresh() {
    clearTimeout(timer);
    prev.classList.toggle("round", S.shape === "rounded");
    timer = setTimeout(async () => {
      const mine = ++token;
      const r = await bc.call("designer.render", { spec: specOf(S), size: 204 });
      if (mine !== token) return;
      if (r && r.ok && r.url) { prev.src = r.url; msg.textContent = ""; }
      else msg.textContent = errorText(r && r.error);
    }, 150);
  }

  // ── small form helpers ────────────────────────────────────────────────────
  let seq = 0;
  const uid = (name) => `kd-${name}-${++seq}`;
  function colourRow(label, key) {
    const id = uid("c");
    const sw = colorInput({ id, value: S[key], "aria-label": label });
    sw.addEventListener("change", () => { S[key] = sw.value; refresh(); });
    sw.addEventListener("input", () => { S[key] = sw.value; refresh(); });
    return sw;
  }
  function rangeRow(label, key, min, max) {
    const id = uid("r");
    const out = h("span", { class: "kd-val" }, String(S[key]));
    const inp = h("input", { type: "range", id, min, max, step: 1, value: S[key], "aria-label": label, class: "kd-range" });
    inp.addEventListener("input", () => { S[key] = Number(inp.value); out.textContent = inp.value; refresh(); });
    return h("span", { class: "kd-rangebox" }, inp, out);
  }
  function selectRow(label, key, options) {
    const sel = h("select", { class: "field", id: uid("s"), "aria-label": label },
      options.map(([v, text]) => h("option", { value: v }, text)));
    sel.value = S[key];
    sel.addEventListener("change", () => { S[key] = sel.value; refresh(); });
    return sel;
  }
  const field = (label, ...controls) => h("div", { class: "kd-field" }, h("span", { class: "lab" }, label), h("div", { class: "kd-ctl" }, controls));

  // ── the tabs ──────────────────────────────────────────────────────────────
  const panels = {};
  const tabBtns = {};
  function showTab(id) {
    for (const k of Object.keys(panels)) {
      panels[k].hidden = k !== id;
      tabBtns[k].setAttribute("aria-selected", String(k === id));
      tabBtns[k].classList.toggle("on", k === id);
    }
  }

  // Symbol: search and a grid with a "More" button.
  const search = h("input", { class: "field", id: "kd-search", type: "search", maxlength: 64, autocomplete: "off",
    placeholder: t("kd_search"), "aria-label": t("kd_search") });
  const grid = h("div", { class: "kd-grid", role: "list" });
  const more = h("button", { class: "btn", type: "button", id: "kd-more", hidden: true }, t("kd_more"));
  const noneFound = h("div", { class: "empty" }, t("kd_none_found"));
  let page = 0;
  let searchToken = 0;
  async function loadIcons(reset) {
    const mine = ++searchToken;
    if (reset) { page = 0; clear(grid); }
    const r = await bc.call("designer.icons", { query: search.value, page, per_page: perPage });
    if (mine !== searchToken) return;
    if (!r || !r.ok) { msg.textContent = errorText(r && r.error); return; }
    for (const it of r.items) {
      const on = !!S.icon && S.icon.set === "tabler" && S.icon.name === it.name;
      const cell = h("button", { type: "button", class: "kd-cell" + (on ? " on" : ""), title: it.name, "aria-label": it.name,
        "aria-pressed": String(on), "data-name": it.name }, h("img", { src: it.url, alt: "" }));
      cell.addEventListener("click", () => {
        S.icon = { set: "tabler", name: it.name };
        for (const c of grid.querySelectorAll(".kd-cell.on")) { c.classList.remove("on"); c.setAttribute("aria-pressed", "false"); }
        cell.classList.add("on");
        cell.setAttribute("aria-pressed", "true");
        refresh();
      });
      grid.append(cell);
    }
    if (!grid.querySelector(".kd-cell")) grid.append(noneFound);
    more.hidden = (r.page + 1) * r.per_page >= r.total;
  }
  let searchTimer = 0;
  search.addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => loadIcons(true), 250); });
  more.addEventListener("click", () => { page += 1; loadIcons(false); });
  const clearSymbol = h("button", { class: "btn", type: "button", id: "kd-noicon", onclick: () => {
    S.icon = null;
    for (const c of grid.querySelectorAll(".kd-cell.on")) { c.classList.remove("on"); c.setAttribute("aria-pressed", "false"); }
    refresh();
  } }, t("dp_insp_clear"));
  panels.symbol = info.icons
    ? h("div", { class: "kd-panel", role: "tabpanel" }, h("div", { class: "inline-row" }, search, clearSymbol), grid, h("div", { class: "inline-row" }, more))
    : h("div", { class: "kd-panel", role: "tabpanel" }, h("div", { class: "empty" }, t("kd_no_icons")));

  // Emoji: one typed or pasted, and a fixed row to pick from. Only when the system can draw them.
  if (info.emoji) {
    const em = h("input", { class: "field", id: "kd-emoji", type: "text", maxlength: 16, autocomplete: "off",
      placeholder: t("kd_emoji_hint"), "aria-label": t("kd_emoji_hint") });
    const useEmoji = (v) => {
      const val = (v || "").trim();
      if (!val) return;
      S.icon = { set: "emoji", name: val };
      refresh();
    };
    em.addEventListener("input", () => useEmoji(em.value));
    const row = h("div", { class: "kd-emojis" }, EMOJI_SUGGESTIONS.map((e) =>
      h("button", { type: "button", class: "kd-emoji", "aria-label": e, onclick: () => { em.value = e; useEmoji(e); } }, e)));
    panels.emoji = h("div", { class: "kd-panel", role: "tabpanel" }, em, row);
  }

  // Ideas: a pick only fills the form; nothing is written until "Save".
  const ideaHost = h("div", { class: "kd-ideas" });
  panels.ideas = h("div", { class: "kd-panel", role: "tabpanel" }, ideaHost);
  let ideasLoaded = false;
  async function loadIdeas() {
    if (ideasLoaded) return;
    ideasLoaded = true;
    const r = await bc.call("designer.ideas");
    if (!r || !r.ok) { msg.textContent = errorText(r && r.error); return; }
    for (const idea of r.ideas) {
      const im = h("img", { alt: "", width: 72, height: 72 });
      bc.call("designer.render", { spec: idea.spec, size: 96 }).then((x) => { if (x && x.ok && im.isConnected) im.src = x.url; });
      ideaHost.append(h("button", { type: "button", class: "kd-idea", "data-idea": idea.id, onclick: () => {
        Object.assign(S, stateOf(idea.spec));
        rebuildForm();
        refresh();
      } }, im, h("span", null, t(idea.label_key))));
    }
  }

  const tabs = h("div", { class: "kd-tabs", role: "tablist" });
  const tabDefs = [["symbol", t("kd_tab_symbol")]];
  if (info.emoji) tabDefs.push(["emoji", t("kd_tab_emoji")]);
  tabDefs.push(["ideas", t("kd_tab_ideas")]);
  for (const [id, label] of tabDefs) {
    const b = h("button", { type: "button", class: "btn kd-tab", role: "tab", id: "kd-tab-" + id, "aria-selected": "false",
      onclick: () => { showTab(id); if (id === "ideas") loadIdeas(); } }, label);
    tabBtns[id] = b;
    tabs.append(b);
  }

  // ── the form under the tabs ───────────────────────────────────────────────
  const formHost = h("div", { class: "kd-form" });
  function rebuildForm() {
    clear(formHost);
    const bgMode = h("select", { class: "field", id: uid("s"), "aria-label": t("kd_bg") },
      h("option", { value: "plain" }, t("kd_bg_plain")), h("option", { value: "gradient" }, t("kd_bg_gradient")));
    bgMode.value = S.gradient ? "gradient" : "plain";
    const second = h("span", { class: "kd-second", hidden: !S.gradient },
      colourRow(t("kd_bg"), "c2"), h("span", { class: "kd-lab" }, t("kd_angle")), rangeRow(t("kd_angle"), "angle", 0, 359));
    bgMode.addEventListener("change", () => { S.gradient = bgMode.value === "gradient"; second.hidden = !S.gradient; refresh(); });
    formHost.append(
      field(t("kd_bg"), bgMode, colourRow(t("kd_bg"), "c1"), second),
      field(t("kd_symbol_colour"), colourRow(t("kd_symbol_colour"), "iconColour")),
      field(t("kd_symbol_size"), rangeRow(t("kd_symbol_size"), "scale", 30, 100)),
      field(t("kd_text"), textInput(), selectRow(t("kd_text"), "position",
        [["top", t("kd_pos_top")], ["bottom", t("kd_pos_bottom")], ["none", t("kd_pos_none")]])),
      field(t("kd_text_colour"), colourRow(t("kd_text_colour"), "textColour")),
      field(t("kd_text_size"), rangeRow(t("kd_text_size"), "textSize", 8, 28)),
      field(t("kd_shape"), selectRow(t("kd_shape"), "shape", [["square", t("kd_shape_square")], ["rounded", t("kd_shape_rounded")]])));
  }
  function textInput() {
    const inp = h("input", { class: "field", id: "kd-text", type: "text", maxlength: 24, value: S.text, autocomplete: "off",
      "aria-label": t("kd_text") });
    inp.addEventListener("input", () => { S.text = inp.value; refresh(); });
    return inp;
  }
  rebuildForm();

  // ── save ──────────────────────────────────────────────────────────────────
  const save = h("button", { class: "btn primary", type: "button", id: "kd-save", onclick: async () => {
    save.disabled = true;
    const r = await bc.call("designer.create", { spec: specOf(S) });
    save.disabled = false;
    if (!r || !r.ok || !r.path) { toast(errorText(r && r.error), "err"); return; }
    toast(t("kd_saved"), "ok");
    closeDialog(r.path);
  } }, t("kd_save"));

  return new Promise((resolve) => {
    const left = h("div", { class: "kd-left" }, prev, msg);
    const right = h("div", { class: "kd-right" }, tabs, ...Object.values(panels), formHost);
    const { dlg, close } = modal({
      title: title || t("kd_title"),
      body: h("div", { class: "kd-body" }, left, right),
      buttons: (c) => [
        h("button", { class: "btn", type: "button", id: "kd-cancel", onclick: () => c(null) }, t("ui_cancel")),
        save,
      ],
      onClose: (path) => { clearTimeout(timer); clearTimeout(searchTimer); resolve(typeof path === "string" ? path : null); },
    });
    closeDialog = close;
    dlg.classList.add("wide", "kd");
    showTab("symbol");
    if (info.icons) loadIcons(true);
    refresh();
    (info.icons ? search : save).focus();
  });
}
