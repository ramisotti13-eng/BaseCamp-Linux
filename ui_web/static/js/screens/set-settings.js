// Settings: language, start-up, profiles, backup and restore, updates, device photos, version.
import bc from "../bridge.js";
import { t, languages } from "../i18n.js";
import { h, append, clear, toast, makeScope, confirmDialog, modal } from "../ui.js";

const put = (host, ...kids) => append(host, kids);
import { frame, panel, errText, withId } from "./set-common.js";
import * as features from "../features.js";
import { errMsg } from "../profiles-page.js";
import { sessionLighting } from "../session-panel.js";
import { openHistory } from "../update-history.js";
import { attachRow, openSendDialog } from "../makalu-max.js";

let scope = null;
let lastTab = "general";              // the tab shown last, kept while the app runs

const UPDATE_HINTS = { arch: "settings_update_hint_arch", debian: "settings_update_hint_debian", source: "settings_update_hint_source", appimage: "settings_update_hint_appimage",
  "windows-installer": "settings_update_hint_windows_installer", "windows-portable": "settings_update_hint_windows_portable" };

function updateError(code, message) {
  switch (code) {
    case "no_asset": return t("settings_update_no_asset");
    case "no_checksum": return t("settings_update_no_checksum");
    case "bad_checksum": return t("settings_update_bad_checksum");
    default: return t("settings_update_error", { err: message || code || "?" });
  }
}

function progressLine(o) {
  return h("div", { class: "updline", role: "status" }, t("set_stage_" + o.stage, { pct: o.pct }),
    h("div", { class: "progress", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": o.pct }, h("i", { style: "width:" + o.pct + "%" })));
}

function photoError(r) {
  switch (r.code) {
    case "network": return t("set_dl_err_network");
    case "bad_package": return t("set_dl_err_bad_package");
    case "not_found": return t("set_photos_err_not_found");
    case "no_images": return t("set_photos_err_no_images");
    default: return errText(r);
  }
}

export async function mount(el) {
  scope = makeScope();
  const fr = frame(el, "settings", false);
  // On a phone (bc.remote) what stays on the PC is left out: the interface switch, updates, the
  // backups of the whole configuration, and whatever picks a folder or a zip file on the PC.
  const phone = bc.remote;
  const pcOnly = (el) => (phone ? null : el);
  // Two tabs with two columns each (app.css .tabbar, .cols2): the eight panels under each other were
  // more than twice the window's height.
  const sections = h("div", { style: "width:100%" });
  fr.main.append(sections);

  const check = (label, checked, fn) => {
    const box = h("input", { type: "checkbox", checked });
    box.addEventListener("change", () => fn(box.checked, box));
    return h("label", { class: "check" }, box, h("span", null, label));
  };

  // ── language ───────────────────────────────────────────────────────────────
  const langHost = h("div");
  async function drawLanguage() {
    const { list, current } = await languages();
    if (!scope.alive) return;
    const sel = h("select", { class: "field", id: "set-lang", value: current },
      Object.entries(list).map(([code, name]) => h("option", { value: code }, name)));
    sel.value = current;
    sel.addEventListener("change", async () => {
      const r = await bc.call("i18n.set_language", { code: sel.value });
      if (!r.ok) toast(errText(r), "err");
    });
    clear(langHost);
    langHost.append(h("label", { class: "lab", for: "set-lang" }, t("settings_language")), sel);
  }

  // ── start-up ───────────────────────────────────────────────────────────────
  const appHost = h("div", { class: "checks", id: "settings-app-row" });
  function drawApp(s) {
    clear(appHost);
    appHost.append(
      check(t("settings_autostart"), !!s.autostart, async (v, box) => {
        const r = await bc.call("settings.set_autostart", { enabled: v });
        if (!r.ok) { box.checked = !v; toast(errText(r), "err"); } else toast(t("settings_saved"), "ok");
      }));   // no splash option: this interface has no splash screen (see ui_web/app.py)
    // The PC window's size (default on, as 3.x); off, every start opens at 1280x720 as Base Camp does.
    if (!phone) appHost.append(Object.assign(check(t("settings_remember_window"), s.remember_window !== false, async (v, box) => {
      const r = await bc.call("settings.set_remember_window", { enabled: v });
      if (!r.ok) { box.checked = !v; toast(errText(r), "err"); } else toast(t("settings_saved"), "ok");
    }), { title: t("settings_remember_window_hint"), id: "settings-remember-window" }));
    // Moving weather symbols on the keys (default on); off, they show the still symbol. Harmless, so a phone may switch it too.
    appHost.append(Object.assign(check(t("settings_animations"), s.animations !== false, async (v, box) => {
      const r = await bc.call("settings.set_animations", { enabled: v });
      if (!r.ok) { box.checked = !v; toast(errText(r), "err"); } else toast(t("settings_saved"), "ok");
    }), { title: t("settings_animations_hint"), id: "settings-animations" }));
    // The classic interface of 3.x: chosen here, back again in its own settings.
    // On the autostart line: a row of its own would make the page scroll at 1100x700.
    // on a line of its own under the boxes: beside three of them it ran out of the panel
    if (!phone) appHost.append(h("div", { class: "uiswitchrow" }, h("button", { class: "btn uiswitch", type: "button", id: "settings-classic",
      title: t("settings_ui_classic_hint"), onclick: toClassic }, t("settings_ui_classic_btn"))));
  }
  async function toClassic() {
    const ok = await confirmDialog({ title: t("settings_ui_classic"), message: t("settings_ui_classic_confirm"),
      okLabel: t("settings_ui_restart") });
    if (!ok) return;
    const r = await bc.call("settings.set_interface", { interface: "classic" });
    if (!r.ok) { toast(errText(r), "err"); return; }
    const rr = await bc.call("shell.restart");
    if (rr && rr.ok === false) toast(errText(rr), "err");
  }

  // ── profiles: they live on each device's page now; left-over 3.x folders can still be imported ──
  const profHost = h("div");
  async function import3x() {
    const path = await bc.pickFile({ title: t("settings_import3_title"), kind: "folder" });
    if (!path) return;
    const r = await bc.call("profiles.import", { path });
    if (!r.ok) return toast(errMsg(r), "err");
    const names = (r.profiles || []).map((p) => p.name || p.id);
    toast(names.length ? t("settings_import3_done", { n: names.length, names: names.join(", ") }) : t("settings_import3_none"), names.length ? "ok" : "err");
  }
  put(profHost, h("p", { class: "help", style: "margin:0 0 14px" }, t("settings_profiles_hint")),
    pcOnly(h("button", { class: "btn", type: "button", onclick: import3x }, t("settings_import3"))));

  // ── backup ─────────────────────────────────────────────────────────────────
  async function backup() {
    const d = new Date(), p = (n) => String(n).padStart(2, "0");
    const name = "basecamp-backup-" + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + ".zip";
    const path = await bc.pickFile({ title: t("settings_backup"), kind: "save", name });
    if (!path) return;
    const r = await bc.call("backup.make", { path });
    toast(r.ok ? t("settings_backup_ok", { n: r.files }) : t("settings_backup_err", { err: r.error || "?" }), r.ok ? "ok" : "err");
  }
  // Restore: the file is checked first (backup.inspect) and its facts are shown
  // before anything is replaced.
  async function restore() {
    const path = await bc.pickFile({ title: t("settings_restore"), kind: "any" });
    if (!path) return;
    const r = await bc.call("backup.inspect", { path });
    if (!r.ok) return toast(t("settings_restore_err", { err: r.error || "?" }), "err");
    const base = (s) => String(s || "").split(/[\\/]/).pop();
    const kids = [
      h("p", null, t("backup_dlg_facts", { ver: r.app_version || "?", date: String(r.date || "?").replace("T", " "), n: r.files, size: fmtSize(r.bytes) })),
      h("p", { class: "help" }, t("backup_dlg_auto", { file: base(r.auto_backup) })),
      h("p", { class: "help" }, t("backup_dlg_restart"))];
    if (r.plugin_code) kids.push(h("p", { class: "msg err", role: "alert", id: "backup-plugin-warn" }, t("backup_dlg_plugins", { n: r.plugin_code })));
    if (r.ignored && r.ignored.length) kids.push(h("p", { class: "help" }, t("backup_dlg_ignored", { n: r.ignored.length })));
    let go = null;
    modal({
      title: t("settings_restore").replace(/…$/, ""), body: h("div", { id: "backup-dlg" }, kids), onClose: () => {},
      buttons: (done) => {
        go = h("button", { class: "btn danger", type: "button", id: "backup-go", onclick: async () => {
          go.disabled = true; go.textContent = t("backup_restoring");
          const x = await bc.call("backup.restore", { path });
          if (!x.ok) { toast(t("settings_restore_err", { err: x.error || "?" }), "err"); done(null); return; }
          toast(t(x.restarting ? "backup_restored" : "backup_restored_manual", { n: x.files }), "ok");
          done(true);
        } }, t("backup_dlg_go"));
        return [h("button", { class: "btn", type: "button", onclick: () => done(null) }, t("ui_cancel")), go];
      } });
  }

  // ── bug report: the files are listed first, then saved with the save dialog ──
  const fmtSize = (n) => (n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB");
  function openBugReport() {
    const list = h("ul", { class: "bugrep-list", id: "bugrep-list" }, h("li", null, t("bugrep_loading")));
    const total = h("p", { class: "help", id: "bugrep-total", style: "margin:0 0 6px" });
    // A Makalu Max connected: its read-out can be attached here (PC only, makalu-max.js).
    const dscope = makeScope();
    const attach = attachRow(dscope, () => loadPreview());
    const body = h("div", null, h("p", null, t("bugrep_intro")), h("p", { class: "help" }, t("bugrep_hidden")), attach, list, total);
    let saveBtn = null;
    const sendBtn = phone ? null : h("button", { class: "btn", type: "button", id: "bugrep-send", hidden: true,
      onclick: () => openSendDialog() }, t("mmx_send"));
    const { close } = modal({
      title: t("bugrep_title"), body, onClose: () => dscope.dispose(),
      buttons: (done) => {
        saveBtn = h("button", { class: "btn primary", type: "button", id: "bugrep-save", disabled: true, onclick: async () => {
          const d = new Date(), p = (n) => String(n).padStart(2, "0");
          const name = "basecamp-bugreport-" + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + ".zip";
          const path = await bc.pickFile({ title: t("bugrep_title"), kind: "save", name });
          if (!path) return;
          const r = await bc.call("bugreport.save", { path });
          if (r.ok) { toast(t("bugrep_saved", { n: r.files }), "ok"); done(true); }
          else toast(t("bugrep_err", { err: r.error || "?" }), "err");
        } }, t("bugrep_save"));
        return [h("button", { class: "btn", type: "button", onclick: () => done(null) }, t("ui_cancel")), sendBtn, saveBtn];
      } });
    document.querySelector(".dialog")?.classList.add("wide");
    const loadPreview = () => bc.call("bugreport.preview").then((r) => {
      clear(list);
      if (!r.ok) { list.append(h("li", null, t("bugrep_err", { err: r.error || "?" }))); return; }
      for (const f of r.files) list.append(h("li", null, h("span", { class: "nm mono", title: f.note || "" }, f.name),
        h("span", { class: "kd" }, t("bugrep_kind_" + f.kind)), h("span", { class: "sz" }, fmtSize(f.size))));
      total.textContent = t("bugrep_files", { n: r.files.length, size: fmtSize(r.total) });
      saveBtn.disabled = false;
      if (sendBtn) sendBtn.hidden = !r.files.some((f) => f.kind === "probe");
    });
    loadPreview();
    return close;
  }

  // ── updates ────────────────────────────────────────────────────────────────
  const U ={ version: "", type: "source", canInstall: false, info: null, checked: false, checking: false, state: "idle", pct: 0, error: "", doneKind: "" };
  const updHost = h("div");
  function drawUpdates() {
    clear(updHost);
    const line = (kids) => updHost.append(h("div", { class: "updline", role: "status" }, kids));
    if (U.state === "downloading") {
      line([t("settings_update_downloading", { pct: U.pct }),
        h("div", { class: "progress", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": U.pct }, h("i", { style: "width:" + U.pct + "%" }))]);
    } else if (U.state === "installing") line(t("settings_update_installing"));
    else if (U.state === "done" && U.doneKind === "setup") line(t("settings_update_setup_started"));
    else if (U.state === "done") {
      line(t("settings_update_done"));
      updHost.append(h("div", { class: "actions" }, h("button", { class: "btn primary", type: "button", onclick: restart }, t("settings_update_restart"))));
    } else {
      if (U.state === "error") updHost.append(h("div", { class: "msg err", role: "alert" }, updateError(U.errCode, U.error)));
      if (U.info) {
        line([t("settings_update_available", { ver: U.info.version }), " ",
          h("button", { class: "linkbtn", type: "button", onclick: () => openHistory({ focus: U.info.version }) }, t("upd_whats_new"))]);
        if (U.canInstall && U.info.url) updHost.append(h("div", { class: "actions" },
          h("button", { class: "btn primary", type: "button", onclick: download }, t("settings_update_button"))));
        else {
          updHost.append(h("div", { class: "help" }, t(UPDATE_HINTS[U.type] || UPDATE_HINTS.source)));
          // Windows without the installer (the portable zip): the release page, to download by hand.
          if (U.type.startsWith("windows-") && U.info.page) updHost.append(h("div", { class: "actions" },
            h("button", { class: "btn primary", type: "button", id: "update-open-page", onclick: () => bc.openExternal(U.info.page) }, t("settings_update_open_page"))));
        }
      } else if (U.checked) line(t("settings_update_current", { ver: U.version }));
      updHost.append(h("div", { class: "actions", style: "margin-top:12px" },
        h("button", { class: "btn", type: "button", disabled: U.checking, onclick: checkNow }, U.checking ? t("pluginmgr_loading") : t("set_update_check")),
        h("button", { class: "btn", type: "button", onclick: () => openHistory() }, t("upd_history_btn"))));
    }
  }
  async function checkNow() {
    U.checking = true; U.state = "idle"; drawUpdates();
    const r = await bc.call("update.check");
    U.checking = false;
    if (!scope.alive) return;
    U.checked = true;
    U.info = r.ok && r.update ? r.update : null;
    drawUpdates();
  }
  async function download() {
    U.state = "downloading"; U.pct = 0; drawUpdates();
    const r = await bc.call("update.download");
    if (!r.ok) { U.state = "error"; U.errCode = "failed"; U.error = r.error; drawUpdates(); }
  }
  async function restart() {
    const r = await bc.call("update.restart");
    if (!r.ok) toast(errText(r), "err");
  }
  scope.on("update.available", (_t, p) => { if (p && p.version) { U.info = p; U.checked = true; if (U.state === "idle") drawUpdates(); } });
  scope.on("update.progress", (_t, p) => { U.state = "downloading"; U.pct = (p || {}).pct || 0; drawUpdates(); });
  scope.on("update.installing", () => { U.state = "installing"; drawUpdates(); });
  scope.on("update.done", (_t, p) => { U.state = "done"; U.doneKind = (p || {}).kind || ""; drawUpdates(); });
  scope.on("update.error", (_t, p) => { U.state = "error"; U.errCode = (p || {}).code; U.error = (p || {}).message; drawUpdates(); });

  // ── device photos ──────────────────────────────────────────────────────────
  const photoHost = h("div");
  const P = { imported: false, source: "", found: false, path: "", busy: false, error: "", stage: "", pct: 0 };
  function drawPhotos() {
    clear(photoHost);
    put(photoHost, h("p", { class: "help", style: "margin:14px 0" }, t("set_photos_explain")),
      h("div", { class: "updline", role: "status" }, P.imported ? t("set_photos_imported", { source: P.source || "?" }) : t("set_photos_none")),
      P.found && !P.imported ? h("div", { class: "help" }, t("set_photos_found", { path: P.path })) : null,
      P.busy && P.stage ? progressLine(P) : null,
      P.error ? h("div", { class: "msg err", role: "alert" }, P.error) : null,
      h("div", { class: "actions", style: "flex-wrap:wrap" },
        h("button", { class: "btn", type: "button", disabled: P.busy, onclick: downloadPhotos }, t("set_photos_download")),
        pcOnly(h("button", { class: "btn", type: "button", disabled: P.busy, onclick: async () => {
          const path = await bc.pickFile({ title: t("set_photos_import_file"), kind: "any" });
          if (path) importPhotos(path, true);
        } }, t("set_photos_import_file"))),
        h("button", { class: "btn primary", type: "button", disabled: P.busy || !P.found, onclick: () => importPhotos(null) },
          P.busy ? t("pluginmgr_installing") : t("set_photos_import_found")),
        pcOnly(h("button", { class: "btn", type: "button", disabled: P.busy, onclick: async () => {
          const path = await bc.pickFile({ title: t("set_photos_pick"), kind: "folder" });
          if (path) importPhotos(path);
        } }, t("set_photos_import_folder"))),
        P.imported ? h("button", { class: "btn danger", type: "button", disabled: P.busy, onclick: removePhotos }, t("set_photos_remove")) : null),
      // The hint on the drawings (photo-hint.js) was hidden: it can come back while there are no photos.
      !P.imported && P.hintHidden ? h("button", { class: "btn", type: "button", style: "margin-top:10px",
        onclick: () => bc.call("device_images.set_hint_hidden", { hidden: false }) }, t("photo_hint_show")) : null);
  }
  async function loadPhotos() {
    const [st, found] = await Promise.all([bc.call("device_images.status"), bc.call("device_images.find")]);
    if (!scope.alive) return;
    P.imported = !!(st.ok && st.imported);
    P.source = (st.ok && st.source) || "";
    P.hintHidden = !!(st.ok && st.hint_hidden);
    P.found = !!(found.ok && found.found);
    P.path = (found.ok && found.path) || "";
    drawPhotos();
  }
  async function downloadPhotos() {
    const ok = await confirmDialog({ title: t("set_photos_download"), message: t("set_photos_download_confirm"), okLabel: t("set_photos_download") });
    if (!ok) return;
    P.busy = true; P.error = ""; P.stage = "download"; P.pct = 0; drawPhotos();
    const r = await bc.call("device_images.download", {});
    if (!scope.alive) return;
    if (!r.ok) { P.busy = false; P.stage = ""; P.error = photoError(r); drawPhotos(); }
    // otherwise progress and the result arrive as events
  }
  scope.on("device_images.progress", (_t, p) => { p = p || {}; P.busy = true; P.stage = p.stage || "download"; P.pct = p.pct || 0; drawPhotos(); });
  scope.on("device_images.changed", () => { P.busy = false; P.stage = ""; P.error = ""; loadPhotos(); });
  scope.on("device_images.error", (_t, p) => { P.busy = false; P.stage = ""; P.error = photoError(p || {}); drawPhotos(); });
  async function importPhotos(path, file) {
    P.busy = true; P.error = ""; drawPhotos();
    const r = file ? await bc.call("device_images.import_file", { path }) : await bc.call("device_images.import", path ? { path } : {});
    P.busy = false;
    if (!scope.alive) return;
    if (!r.ok) { P.error = photoError(r); drawPhotos(); return; }
    toast(t("set_photos_done"), "ok");
    loadPhotos();
  }
  async function removePhotos() {
    const r = await bc.call("device_images.remove");
    if (!r.ok) return toast(errText(r), "err");
    P.error = "";
    loadPhotos();
  }

  // ── icon packs ─────────────────────────────────────────────────────────────
  const packHost = h("div");
  const K = { packs: [], available: [], busy: false, stage: "", pct: 0, error: "", missing: false };
  function packInfo(name) {
    const list = Array.isArray(K.packs) ? K.packs : Object.entries(K.packs || {}).map(([id, v]) => ({ id, ...(v || {}) }));
    return list.find((p) => (p.id || p.pack || p.name) === name) || null;
  }
  function packError(r) {
    switch (r.code) {
      case "network": return t("set_dl_err_network");
      case "not_found": return t("set_dl_err_not_found");
      case "bad_package": return t("set_dl_err_bad_package");
      default: return r.message || r.error ? t("ui_error", { err: r.message || r.error }) : "?";
    }
  }
  function basecampInfo() {
    const list = Array.isArray(K.packs) ? K.packs : [];
    const own = list.filter((p) => String(p.id || "").startsWith("basecamp-"));
    const av = (K.available || []).find((a) => a.id === "basecamp");
    if (!own.length && !(av && av.installed)) return null;
    return { count: own.reduce((n, p) => n + (p.count || 0), 0) };
  }
  function drawPacks() {
    clear(packHost);
    const info = packInfo("mountain");
    const count = info ? (info.count != null ? info.count : "") : "";
    const bci = basecampInfo();
    put(packHost, h("p", { class: "help", style: "margin:14px 0" }, t("set_packs_explain")),
      h("div", { class: "updline", role: "status" }, h("strong", null, t("set_pack_mountain")), " · ",
        info ? t("set_pack_installed", { n: count }) : t("set_pack_not_installed")),
      info && info.folder ? h("div", { class: "help mono" }, info.folder) : null,
      h("div", { class: "actions", style: "flex-wrap:wrap" },
        h("button", { class: "btn primary", type: "button", disabled: K.busy, onclick: () => installPack("mountain") }, info ? t("set_pack_reinstall") : t("set_pack_install")),
        pcOnly(h("button", { class: "btn", type: "button", disabled: K.busy, onclick: async () => {
          const path = await bc.pickFile({ title: t("set_pack_from_zip"), kind: "any" });
          if (path) installPack(path);
        } }, t("set_pack_from_zip"))),
        info ? h("button", { class: "btn danger", type: "button", disabled: K.busy, onclick: () => removePack("mountain") }, t("set_pack_remove")) : null),
      h("div", { class: "updline", role: "status", style: "margin-top:18px" }, h("strong", null, t("set_pack_basecamp")), " · ",
        bci ? t("set_pack_installed", { n: bci.count }) : t("set_pack_not_installed")),
      h("div", { class: "help" }, t("set_pack_basecamp_help")),
      h("div", { class: "actions", style: "flex-wrap:wrap" },
        h("button", { class: "btn primary", type: "button", disabled: K.busy, onclick: () => installPack("basecamp") }, bci ? t("set_pack_reinstall") : t("set_pack_install")),
        pcOnly(h("button", { class: "btn", type: "button", disabled: K.busy, onclick: async () => {
          const path = await bc.pickFile({ title: t("set_pack_from_file"), kind: "any" });
          if (path) installPack("basecamp", path);
        } }, t("set_pack_from_file"))),
        bci ? h("button", { class: "btn danger", type: "button", disabled: K.busy, onclick: () => removePack("basecamp") }, t("set_pack_remove")) : null),
      K.busy && K.stage ? progressLine(K) : null,
      K.error ? h("div", { class: "msg err", role: "alert" }, K.error) : null);
  }
  async function loadPacks() {
    const r = await bc.call("icon_packs.status");
    if (!scope.alive) return;
    K.packs = r.ok ? (r.packs || r.installed || []) : [];
    K.available = r.ok ? (r.available || []) : [];
    K.missing = !r.ok;
    if (!r.ok) K.error = r.error || "";
    drawPacks();
  }
  async function installPack(pack, path) {
    K.busy = true; K.error = ""; K.stage = "download"; K.pct = 0; drawPacks();
    const r = await bc.call("icon_packs.install", path ? { pack, path } : { pack });
    if (!scope.alive) return;
    if (!r.ok) { K.busy = false; K.stage = ""; K.error = packError(r); drawPacks(); }
  }
  async function removePack(pack) {
    const r = await bc.call("icon_packs.remove", { pack });
    if (!r.ok) { K.error = packError(r); drawPacks(); return; }
    K.error = "";
    loadPacks();
  }
  scope.on("icon_packs.progress", (_t, p) => { p = p || {}; K.busy = true; K.stage = p.stage || "download"; K.pct = p.pct || 0; drawPacks(); });
  scope.on("icon_packs.changed", () => { K.busy = false; K.stage = ""; K.error = ""; loadPacks(); });
  scope.on("icon_packs.error", (_t, p) => { K.busy = false; K.stage = ""; K.error = packError(p || {}); drawPacks(); });

  // ── lighting and power: dim or switch off while locked or idle (core/session_lighting.py) ──
  const sl = sessionLighting(scope);
  const slHost = sl.host;
  const loadSL = sl.load;

  // ── game mode: the one on/off switch (core/game_mode.py); the options are per profile ──
  const gmHost = h("div", { id: "gm-body" });
  async function drawGM() {
    const r = await bc.call("game_mode.get");
    if (!scope.alive || !r.ok) return;
    const cap = r.capabilities || {}, st = r.status || {};
    const name = t("gm_desk_" + (cap.desktop === "kde" || cap.desktop === "gnome" ? cap.desktop : "other"));
    const line = (label, ok) => h("div", { class: "help" }, label + ": " + (ok ? t("gm_supported") : t("gm_unsupported")));
    clear(gmHost);
    gmHost.append(
      h("p", { class: "help", style: "margin:14px 0" }, t("gm_hint")),
      check(t("gm_enable"), !!r.settings.enabled, async (v, box) => {
        const x = await bc.call("game_mode.set", { enabled: v });
        if (!x.ok) { toast(errText(x), "err"); box.checked = !v; return; }
        toast(t("settings_saved"), "ok");
        drawGM();
      }),
      h("div", { id: "gm-caps", style: "margin-top:12px" },
        h("div", { class: "help" }, t("gm_desktop", { name })),
        line(t("gm_lock"), cap.super_lock), line(t("gm_dnd"), cap.dnd),
        h("div", { class: "help", style: "margin-top:6px" }, t("gm_lock_help"))),
      st.active ? h("p", { class: "help", id: "gm-now", style: "margin-top:12px" }, t("gm_active", { name: (st.games || []).join(", ") })) : "");
  }
  scope.on("game_mode.state", () => { if (!phone && features.on("game_mode")) drawGM(); });
  if (!phone && features.on("game_mode")) drawGM();

  // ── sound keys into the microphone: which microphone goes in (core/virtual_mic.py) ──
  const skHost = h("div", { id: "sk-body" });
  async function drawSK() {
    const r = await bc.call("virtual_mic.sources");
    if (!scope.alive) return;
    clear(skHost);
    if (!r.ok) { skHost.append(h("p", { class: "help warn" }, errText(r))); return; }
    const list = r.sources || [];
    const sel = h("select", { class: "field", id: "sk-mic" });
    sel.append(h("option", { value: "" }, t("sk_mic_default")));
    for (const s of list) sel.append(h("option", { value: s.name }, s.description || s.name));
    // A chosen microphone that is unplugged stays chosen (it is found again by its name).
    if (r.chosen && !list.some((s) => s.name === r.chosen)) sel.append(h("option", { value: r.chosen }, t("sk_mic_missing", { name: r.chosen })));
    sel.value = r.chosen || "";
    sel.addEventListener("change", async () => {
      const x = await bc.call("virtual_mic.set_source", { name: sel.value });
      if (!scope.alive) return;
      if (!x.ok) { toast(errText(x), "err"); drawSK(); return; }
      toast(t("settings_saved"), "ok");
      drawSK();
    });
    skHost.append(h("label", { class: "lab", for: "sk-mic", style: "margin-top:14px" }, t("sk_mic")), sel,
      h("p", { class: "help", style: "margin-top:8px" }, t("sk_mic_help")),
      list.length ? "" : h("p", { class: "help warn", id: "sk-none" }, t("sk_mic_none")),
      r.fallback ? h("p", { class: "help warn", id: "sk-fallback", role: "status" }, t("sk_mic_fallback")) : "");
  }
  if (!phone && features.on("soundboard_mic")) drawSK();

  // ── PC lighting through OpenRGB: where its SDK server is (core/openrgb/service.py) ──
  const orgbHost = h("div", { id: "orgb-body" });
  async function drawOrgb() {
    const cfg = await bc.call("openrgb.get");
    if (!scope.alive) return;
    const host = h("input", { class: "field", id: "orgb-host", type: "text", autocomplete: "off", spellcheck: "false", value: cfg.ok ? cfg.host : "127.0.0.1" });
    const port = h("input", { class: "field", id: "orgb-port", type: "number", min: 1, max: 65535, step: 1, value: cfg.ok ? cfg.port : 6742 });
    const result = h("div", { class: "help", id: "orgb-result", role: "status", hidden: true });
    const testBtn = h("button", { class: "btn", type: "button", id: "orgb-test" }, t("orgb_test"));
    const save = async () => {
      const r = await bc.call("openrgb.set", { host: host.value.trim(), port: Number(port.value) || 6742 });
      if (!scope.alive) return false;
      if (!r.ok) { toast(errText(r), "err"); return false; }
      host.value = r.host; port.value = r.port;
      return true;
    };
    for (const f of [host, port]) f.addEventListener("change", async () => { if (await save()) toast(t("settings_saved"), "ok"); });
    testBtn.addEventListener("click", async () => {
      if (!(await save())) return;
      testBtn.disabled = true;
      result.hidden = false;
      result.className = "help";
      result.textContent = t("orgb_testing");
      const r = await bc.call("openrgb.test");
      if (!scope.alive) return;
      testBtn.disabled = false;
      if (r.ok) result.textContent = t("orgb_test_ok", { protocol: r.protocol, devices: r.devices });
      else { result.className = "help warn"; result.textContent = r.error || "?"; }
    });
    clear(orgbHost);
    orgbHost.append(h("p", { class: "help", style: "margin:14px 0" }, t("orgb_settings_help")),
      h("div", { class: "grid2" },
        h("div", null, h("label", { class: "lab", for: "orgb-host" }, t("orgb_host")), host),
        h("div", null, h("label", { class: "lab", for: "orgb-port" }, t("orgb_port")), port)),
      h("div", { class: "actions" }, testBtn), result);
  }
  if (features.on("openrgb")) drawOrgb();

  // ── the page ───────────────────────────────────────────────────────────────
  const aboutHost = h("div");
  const general = h("div", { class: "cols2", "data-tabpanel": "general" },
    h("div", { class: "stack" },
      panel(t("settings_language"), h("div", { style: "margin-top:20px;max-width:360px" }, langHost)),
      panel(t("settings_app_section"), h("div", { style: "margin-top:16px" }, appHost)),
      pcOnly(withId("settings-profiles", panel(t("settings_profiles"), h("div", { style: "margin-top:16px" }, profHost)))),
      // The panels of optional features only while they are on (Settings > Features).
      features.on("session_lighting") ? pcOnly(withId("settings-session-lighting", panel(t("sl_title"), slHost))) : null,
      features.on("soundboard_mic") ? pcOnly(withId("settings-sound-keys", panel(t("sk_title"), skHost))) : null,
      features.on("game_mode") ? pcOnly(withId("settings-game-mode", panel(t("gm_title"), gmHost))) : null,
      features.on("openrgb") ? withId("settings-openrgb", panel(t("orgb_title"), orgbHost)) : null),
    h("div", { class: "stack" },
      pcOnly(withId("settings-backup", panel(t("settings_backup_section"),
        h("p", { class: "help", style: "margin:14px 0" }, t("settings_backup_hint")),
        h("div", { class: "actions", style: "margin-top:0;flex-wrap:wrap" },
          h("button", { class: "btn", type: "button", onclick: backup }, t("settings_backup")),
          h("button", { class: "btn", type: "button", onclick: restore }, t("settings_restore")))))),
      pcOnly(h("div", { id: "settings-update" }, panel(t("settings_update_section"), h("div", { style: "margin-top:16px" }, updHost)))),
      pcOnly(withId("settings-about", panel(t("settings_about_section"), aboutHost)))));
  const media = h("div", { class: "cols2", "data-tabpanel": "media" },
    h("div", { class: "stack" }, h("div", { id: "settings-photos" }, panel(t("set_photos_title"), photoHost))),
    h("div", { class: "stack" }, withId("settings-packs", panel(t("set_packs_title"), packHost))));
  const TABS = [["general", t("set_rail_general"), general], ["media", t("set_tab_media"), media]];
  const tabBar = h("div", { class: "tabbar", role: "tablist", "aria-label": t("set_rail_general") });
  const showTab = (id) => {
    lastTab = id;
    for (const [tid, , el] of TABS) {
      el.hidden = tid !== id;
      const b = tabBar.querySelector(`[data-tab="${tid}"]`);
      b.classList.toggle("on", tid === id);
      b.setAttribute("aria-selected", tid === id ? "true" : "false");
    }
  };
  for (const [tid, label] of TABS) tabBar.append(h("button", { type: "button", class: "tabbtn", role: "tab", "data-tab": tid, onclick: () => showTab(tid) }, label));
  sections.append(tabBar, general, media);
  showTab(lastTab);       // the gear's update badge shows the general tab itself (app.js focusPending)

  drawApp({});
  if (!phone && features.on("session_lighting")) loadSL();
  drawUpdates();
  drawPhotos();
  drawPacks();
  loadPacks();
  drawLanguage();
  const [s, upd] = await Promise.all([bc.call("settings.get"), phone ? { ok: false } : bc.call("update.status")]);
  if (!scope.alive) return;
  if (s.ok) { drawApp(s); }
  if (upd.ok) {
    U.version = upd.version || ""; U.type = upd.install_type || "source"; U.canInstall = !!upd.can_install; U.info = upd.update || null;
    U.checked = !!U.info;
    drawUpdates();
  }
  aboutHost.append(h("dl", { class: "kv", style: "margin-top:16px" }, h("dt", null, t("settings_about_version")), h("dd", null, U.version || "?")),
    h("div", { class: "actions", style: "margin-top:14px" },
      h("button", { class: "btn", type: "button", id: "bugrep-open", onclick: openBugReport }, t("bugrep_btn"))));
  loadPhotos();
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
