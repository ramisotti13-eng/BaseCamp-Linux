// Downloads (core/downloads.py): icon packs and ready pads from the basecamp-plugins repository. Only at the PC
// (downloads.* is pc_only). Every file is checked against its checksum by the core before it is used; a pad's
// commands stay out unless the box "with its commands" is ticked (it is never ticked by itself).
import bc from "../bridge.js";
import { t } from "../i18n.js";
import { h, clear, toast, makeScope, confirmDialog } from "../ui.js";
import { frame, panel, errText, withId } from "./set-common.js";

let scope = null;

const CODES = ["network", "not_found", "changed", "too_large", "bad_package", "no_images", "no_space", "busy",
  "cancelled", "unknown_pack", "too_new", "failed", "bad_index", "off"];

const size = (n) => (n >= 1048576 ? t("dl_size_mb", { n: (n / 1048576).toFixed(1) }) : t("dl_size_kb", { n: Math.max(1, Math.round(n / 1024)) }));
const codeText = (code, fallback) => (CODES.includes(code) ? t("dl_err_" + code) : fallback);

export async function mount(el) {
  scope = makeScope();
  const me = scope;
  const fr = frame(el, "downloads", false);
  const S = { packs: [], loaded: false, error: null, busy: null, progress: null, previews: new Map(), withCommands: new Set() };
  const head = h("div", { class: "actions" });
  const status = h("div", { role: "status", "aria-live": "polite" });
  const iconsHost = h("div", { class: "dl-grid", style: "display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px" });
  const padsHost = h("div", { class: "dl-grid", style: "display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px" });
  const reload = h("button", { class: "btn", type: "button", id: "dl-reload" }, t("dl_reload"));
  head.append(reload);
  const iconsHead = h("h3", { class: "lab" }, t("dl_icons"));
  const padsHead = h("h3", { class: "lab", style: "margin-top:16px" }, t("dl_pads"));
  fr.main.append(withId("dl-main", panel(t("dl_title"), head, status,
    iconsHead, iconsHost, padsHead, padsHost,
    h("p", { class: "help", style: "margin-top:14px" }, t("dl_source")))));

  async function load(refresh) {
    S.error = null;
    status.textContent = "";
    const r = await bc.call("downloads.list", refresh ? { refresh: true } : {});
    if (!me.alive) return;
    if (r.ok) { S.packs = r.packs || []; S.loaded = true; }
    // No index on the server yet (HTTP 404 of packs.json): nothing to offer, not a failure.
    else if (r.code === "not_found") { S.packs = []; S.loaded = true; }
    else { S.error = { code: r.code, text: codeText(r.code, errText(r)) }; }
    draw();
  }
  reload.addEventListener("click", () => load(true));

  function preview(p, box) {
    if (!p.preview) return;
    if (S.previews.has(p.id)) { box.replaceChildren(h("img", { alt: "", src: S.previews.get(p.id), style: "max-width:100%;max-height:100%" })); return; }
    bc.call("downloads.preview", { id: p.id }).then((r) => {
      if (!me.alive || !r.ok || !r.data) return;
      S.previews.set(p.id, r.data);
      box.replaceChildren(h("img", { alt: "", src: r.data, style: "max-width:100%;max-height:100%" }));
    });
  }

  async function install(p) {
    // A pad that is there already would come in a second time: ask first.
    if (p.kind === "pad" && p.installed !== "no") {
      const ok = await confirmDialog({ title: t("dl_again_title"), message: t("dl_again", { name: p.name }), okLabel: t("dl_add_pad") });
      if (!ok || !me.alive) return;
    }
    S.busy = p.id; S.progress = null; draw();
    const params = { id: p.id };
    if (p.kind === "pad") params.with_commands = S.withCommands.has(p.id);
    const r = await bc.call("downloads.install", params);
    if (!me.alive) return;
    if (!r.ok) { S.busy = null; toast(codeText(r.code, errText(r)), "err"); draw(); }
  }

  async function remove(p) {
    const r = await bc.call("downloads.remove", { id: p.id });
    if (!me.alive) return;
    if (!r.ok) return toast(errText(r), "err");
    load(false);
  }

  function card(p) {
    const box = h("div", { style: "height:96px;background:var(--panel-2,#1b1d26);display:grid;place-items:center;border-radius:6px;overflow:hidden", "aria-hidden": "true" });
    preview(p, box);
    const facts = [p.author ? t("dl_by", { name: p.author }) : null, "v" + p.version, size(p.size || 0), p.license || null,
      p.kind === "icons" ? t("dl_count_icons", { n: p.count }) : t("dl_grid", { rows: p.rows, cols: p.cols })].filter(Boolean).join(" · ");
    const busy = S.busy === p.id;
    const label = p.kind === "pad" ? t("dl_add_pad") : p.installed === "update" ? t("dl_update") : t("dl_install");
    const btn = h("button", { class: "btn primary", type: "button", disabled: !!S.busy || p.too_new || (p.kind === "icons" && p.installed === "yes") },
      p.kind === "icons" && p.installed === "yes" ? t("dl_installed") : label);
    btn.addEventListener("click", () => install(p));
    const kids = [box, h("div", { class: "lab", style: "margin-top:6px" }, p.name),
      h("div", { class: "help" }, facts), p.description ? h("p", { class: "help" }, p.description) : null];
    if (p.too_new) kids.push(h("p", { class: "help", style: "color:var(--danger)" }, t("dl_too_new", { ver: p.min_app })));
    if (p.kind === "pad" && p.commands > 0) {
      const box2 = h("input", { type: "checkbox" });
      box2.addEventListener("change", () => { if (box2.checked) S.withCommands.add(p.id); else S.withCommands.delete(p.id); });
      box2.checked = S.withCommands.has(p.id);
      kids.push(h("label", { class: "check" }, box2, h("span", null, t("dl_with_commands"))),
        h("p", { class: "help" }, t("dl_commands_warn", { n: p.commands })));
    }
    const row = h("div", { class: "actions", style: "margin-top:6px" }, btn);
    if (p.kind === "icons" && p.installed !== "no") {
      const rm = h("button", { class: "btn", type: "button", disabled: !!S.busy }, t("dl_remove"));
      rm.addEventListener("click", () => remove(p));
      row.append(rm);
    }
    kids.push(row);
    if (busy) {
      const pct = S.progress && S.progress.pct != null ? S.progress.pct : null;
      kids.push(h("progress", { max: 100, value: pct == null ? undefined : pct, "aria-label": t("dl_title"), style: "width:100%" }));
    }
    return h("div", { class: "dl-card", style: "border:1px solid var(--line);border-radius:8px;padding:10px;min-width:0" }, kids);
  }

  function draw() {
    clear(status); clear(iconsHost); clear(padsHost);
    if (S.error) {
      status.append(h("p", { class: "help", style: "color:var(--danger)", role: "alert" }, S.error.text));
    } else if (S.loaded && !S.packs.length) {
      status.append(h("p", { class: "help", id: "dl-empty" }, t("dl_empty")));
    }
    for (const p of S.packs) (p.kind === "pad" ? padsHost : iconsHost).append(card(p));
    // A heading only above something (no empty sections).
    iconsHead.hidden = !iconsHost.childNodes.length;
    padsHead.hidden = !padsHost.childNodes.length;
  }

  scope.on("downloads.progress", (_t, p) => { S.progress = p; if (S.busy) draw(); });
  scope.on("downloads.changed", (_t, p) => {
    const done = S.busy; S.busy = null; S.progress = null;
    const res = p && p.result;
    if (done && res && res.kind === "pad") {
      toast(t("dl_added_pad", { name: res.name }), "ok", { action: { label: t("dl_open_pad"), fn: () => { location.hash = "#/displaypad/pads/" + encodeURIComponent(res.pad); } } });
    } else if (done && res) {
      toast(t("dl_added_icons", { name: res.name, n: res.count }), "ok", { action: { label: t("dl_open_library"), fn: () => { location.hash = "#/displaypad/keys"; } } });
    }
    load(false);
  });
  scope.on("downloads.error", (_t, p) => {
    S.busy = null; S.progress = null;
    const code = p && p.code;
    if (code === "changed") {
      toast(t("dl_err_changed"), "err", { action: { label: t("dl_reload_list"), fn: () => load(true) } });
    } else toast(codeText(code, (p && p.message) || "?"), "err");
    draw();
  });

  draw();
  await load(false);
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
