// The Profile page of a device (Everest Max, Makalu, DisplayPad): the list of software profiles on the
// left, the active one on the right. The core (core/profiles.py, service "profiles") does the work; every
// command takes the device. Also the rail entry ("Profile" first in every device's rail) and the toasts.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, icon, clear, toast, confirmDialog, modal, makeScope } from "./ui.js";
import { openImageEditor } from "./image-editor.js";
import * as features from "./features.js";

const ERR_CODES = ["unknown_device", "no_adapter", "not_found", "limit", "last_profile", "bad_name", "bad_picture",
  "bad_file", "bad_mode", "wrong_device", "no_data", "snapshot_failed", "busy"];

export function errMsg(r) {
  const code = r && r.code;
  if (code && ERR_CODES.includes(code)) return t("prof_err_" + code, (r && r.params) || {});
  return t("ui_error", { err: (r && r.error) || "?" });
}

const STEAM = "steam:";
const isSteam = (program) => typeof program === "string" && program.startsWith(STEAM);

/** The dialog that picks an installed Steam game (steam.games, with the covers steam.picture copies into
 *  the library). Resolves to the app id, or null. */
async function pickSteamGame() {
  const r = await bc.call("steam.games");
  const games = r && r.ok && Array.isArray(r.games) ? r.games : [];
  return new Promise((resolve) => {
    const list = h("div", { class: "steamlist", role: "listbox", style: "display:grid;gap:6px;max-height:50vh;overflow:auto;margin-top:8px" });
    const filter = h("input", { class: "field", type: "search", placeholder: t("prof_steam_filter"), "aria-label": t("prof_steam_filter"), autocomplete: "off" });
    let done = null;
    const row = (g) => {
      const thumb = h("span", { style: "width:36px;height:36px;border-radius:4px;overflow:hidden;flex:none;background:var(--card)" });
      if (g.picture) {
        bc.call("steam.picture", { appid: g.appid, kind: "cover" }).then(async (pr) => {
          const url = pr && pr.ok && pr.path ? await bc.image(pr.path, 72) : null;
          if (url && thumb.isConnected) thumb.append(h("img", { src: url, alt: "", style: "width:100%;height:100%;object-fit:cover" }));
        }).catch(() => {});
      }
      return h("button", { class: "btn steamrow", type: "button", role: "option", "data-appid": g.appid, style: "display:flex;gap:10px;align-items:center;text-align:left",
        onclick: () => done(g.appid) }, thumb, h("span", null, g.name));
    };
    const draw = () => {
      clear(list);
      const q = filter.value.trim().toLowerCase();
      const shown = games.filter((g) => !q || g.name.toLowerCase().includes(q));
      for (const g of shown) list.append(row(g));
      if (!games.length) list.append(h("p", { class: "help" }, r && r.ok && r.steam === false ? t("steam_not_installed") : t("steam_none_found")));
    };
    filter.addEventListener("input", draw);
    draw();
    const { close } = modal({
      title: t("prof_steam_title"),
      body: h("div", null, h("p", { class: "help", style: "margin:0" }, t("prof_steam_help")), games.length ? filter : "", list),
      buttons: (close) => { done = close; return [h("button", { class: "btn", type: "button", onclick: () => close(null) }, t("ui_cancel"))]; },
      onClose: resolve,
    });
    void close;
  });
}

const baseName = (p) => String(p || "").split(/[\\/]/).pop();

/** Calls profiles.<cmd>; a refusal becomes a toast and null. */
async function call(cmd, params) {
  const r = await bc.call("profiles." + cmd, params);
  if (!r.ok) { toast(errMsg(r), "err"); return null; }
  return r;
}

/** The toast text for "<name> is now the active ... profile". */
export function activatedText(device, name) {
  const key = device === "makalu" ? "prof_active_mouse" : device === "displaypad" ? "prof_active_pad" : "prof_active_kbd";
  return t(key, { name });
}

// ── the rail entry ─────────────────────────────────────────────────────────

/** The "Profile" link for a device's rail: the active profile's picture, or its number in a tile. */
export function railItem(device, active) {
  const tile = h("span", { class: "prof-rail-tile" }, "1");
  const a = h("a", { href: "#/" + device + "/profile", class: active === "profile" ? "on" : "", "aria-current": active === "profile" ? "page" : null },
    tile, t("prof_rail"));
  const draw = async () => {
    const r = await bc.call("profiles.list", { device });
    if (!r.ok || !a.isConnected) return;
    const list = r.profiles || [];
    const i = Math.max(0, list.findIndex((p) => p.id === r.active));
    const p = list[i];
    const url = p && p.picture_url ? await bc.image(p.picture_url, 64) : null;
    clear(tile);
    if (url) tile.append(h("img", { src: url, alt: "" })); else tile.textContent = String(i + 1);
  };
  draw();
  const off = bc.on("profiles.*", (_t, p) => {
    if (!a.isConnected) { off(); return; }
    if (!p || !p.device || p.device === device) draw();
  });
  return a;
}

// ── global toasts (started once from app.js) ───────────────────────────────

let gameShown = false;   // the "Game mode active" toast comes once per start

export function startToasts() {
  bc.on("game_mode.state", (_t, p) => {
    if (p && p.active && Array.isArray(p.games) && p.games.length && !gameShown) toast(t("gm_active", { name: p.games.join(", ") }), "ok");
    gameShown = !!(p && p.active);
  });
  bc.on("profiles.activated", (_t, p) => { if (p && p.name) toast(activatedText(p.device, p.name), "ok"); });
  bc.on("profiles.migrated", (_t, p) => {
    const created = (p && p.created) || [];
    const sk = p && p.skipped;
    const skipped = Array.isArray(sk) ? sk.length : Number(sk || 0);
    if (created.length) toast(t("prof_migrated", { n: created.length }), "ok");
    if (skipped) toast(t("prof_migrated_skipped", { n: skipped }), "ok", { ms: 12000 });
  });
}

// ── the page ───────────────────────────────────────────────────────────────

/** Fills `col` (the list) and `main` (the active profile) of a device frame. Returns the scope to dispose. */
export async function mountProfiles(col, main, device) {
  const scope = makeScope();
  const S = { profiles: [], active: "", limit: null, urls: new Map(), editing: false, jobs: new Map(), sent: 0, queued: 0 };

  const tile = (p, i, size) => {
    const el = h("div", { class: "prof-tile" }, h("span", { class: "n" }, String(i + 1)));
    if (p.picture_url) {
      const key = p.picture_url + "@" + size;
      const put = (url) => { if (url && el.isConnected) { clear(el); el.append(h("img", { src: url, alt: "" })); } };
      if (!S.urls.has(key)) S.urls.set(key, bc.image(p.picture_url, size));
      S.urls.get(key).then(put);
    }
    return el;
  };

  // ── the left column ─────────────────────────────────────────────────────
  const count = h("span", { class: "prof-count" });
  const importBtn = h("button", { class: "iconbtn", type: "button", id: "prof-import", title: t("prof_import"), "aria-label": t("prof_import"), onclick: doImport }, icon("down"));
  const exportBtn = h("button", { class: "iconbtn", type: "button", id: "prof-export", title: t("prof_export"), "aria-label": t("prof_export"), onclick: doExport }, icon("up"));
  const newBtn = h("button", { class: "newbtn", type: "button", id: "prof-new", onclick: doCreate }, icon("plus"), t("prof_new"));
  const rows = h("div", { class: "rows prof-rows" });
  col.classList.add("prof-col");
  col.append(
    h("div", { class: "head" }, h("span", { class: "acc" }), h("h2", { class: "t h", style: "margin:0;font-weight:400" }, t("prof_list_title"), " ", count),
      h("span", { style: "margin-left:auto;display:flex;gap:2px" }, importBtn, exportBtn)),
    newBtn, rows);

  // ── the right panel ─────────────────────────────────────────────────────
  const panel = h("div", { class: "prof-panel" });
  main.append(panel);

  const active = () => S.profiles.find((p) => p.id === S.active) || S.profiles[0] || null;

  function drawList() {
    clear(rows);
    S.profiles.forEach((p, i) => {
      const on = p.id === S.active;
      rows.append(h("div", { class: "row" + (on ? " on" : "") },
        h("button", { class: "pick", type: "button", "aria-pressed": on ? "true" : "false", onclick: () => activate(p) },
          tile(p, i, 96),
          h("div", { class: "txt" }, h("div", { class: "pos" }, String(i + 1)), h("div", { class: "nm h" }, p.name))),
        h("div", { class: "acts" }, h("button", { class: "iconbtn", type: "button", title: t("prof_delete") + ": " + p.name,
          "aria-label": t("prof_delete") + ": " + p.name, disabled: S.profiles.length <= 1, onclick: () => doDelete(p) }, icon("trash")))));
    });
    count.textContent = S.profiles.length + (S.limit ? "/" + S.limit : "");
    newBtn.disabled = !!(S.limit && S.profiles.length >= S.limit);
    exportBtn.disabled = !active();
  }

  const progress = h("div", { class: "prof-progress", role: "status", hidden: true });
  function drawProgress() {
    clear(progress);
    const jobs = [...S.jobs.values()];
    progress.hidden = !jobs.length;
    if (!jobs.length) return;
    const j = jobs[0];
    const what = j.kind === "main_upload" ? t("prof_main_picture") : "D" + ((j.button != null ? j.button : 0) + 1);
    progress.append(h("span", null, t("prof_sending", { what, n: Math.min(S.sent + 1, S.queued), total: S.queued })),
      h("div", { class: "pbar" + (typeof j.pct === "number" ? "" : " busy"), role: "progressbar" },
        h("i", { style: typeof j.pct === "number" ? "width:" + Math.max(2, j.pct) + "%" : null })));
  }

  function drawPanel() {
    clear(panel);
    const p = active();
    if (!p) return;
    const i = S.profiles.indexOf(p);

    const pic = h("button", { class: "prof-pic", type: "button", title: t("prof_picture_change"), "aria-label": t("prof_picture_change"), onclick: () => changePicture(p) },
      tile(p, i, 280), h("span", { class: "pen" }, icon("pencil")));
    const picWrap = h("div", { class: "prof-picwrap" }, pic,
      p.picture_url ? h("button", { class: "iconbtn prof-picx", type: "button", title: t("prof_picture_remove"), "aria-label": t("prof_picture_remove"), onclick: () => removePicture(p) }, "×") : null);

    const nameRow = h("div", { class: "prof-namerow" });
    const drawName = () => {
      clear(nameRow);
      if (S.editing) {
        const inp = h("input", { class: "field prof-nameinp", type: "text", value: p.name, maxlength: 40, "aria-label": t("prof_rename") });
        let done = false;
        const finish = async (save) => {
          if (done) return;
          done = true; S.editing = false;
          const v = inp.value.trim();
          if (save && v && v !== p.name) { const r = await call("rename", { device, id: p.id, name: v }); if (r) await load(); else drawName(); }
          else drawName();
        };
        inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); finish(true); } else if (e.key === "Escape") finish(false); });
        inp.addEventListener("blur", () => finish(true));
        nameRow.append(inp);
        inp.focus(); inp.select();
      } else {
        nameRow.append(h("h2", { class: "prof-name h" }, p.name),
          h("button", { class: "iconbtn", type: "button", title: t("prof_rename"), "aria-label": t("prof_rename"), onclick: () => { S.editing = true; drawName(); } }, icon("pencil")));
      }
    };
    drawName();

    const prog = h("input", { class: "field", type: "text", readonly: true, id: "prof-program", value: p.program || "", placeholder: t("prof_program_none"), title: p.program || "" });
    if (isSteam(p.program)) {      // shown with the game's name, not the id
      const id = p.program.slice(STEAM.length);
      prog.value = t("prof_steam_game_n", { id });
      bc.call("steam.games").then((r) => {
        const g = r && r.ok && Array.isArray(r.games) ? r.games.find((x) => x.appid === id) : null;
        if (g && prog.isConnected) prog.value = t("prof_steam_rule", { name: g.name });
      }).catch(() => {});
    }
    const clearBtn = p.program ? h("button", { class: "iconbtn prof-clear", type: "button", title: t("prof_program_clear"), "aria-label": t("prof_program_clear"), onclick: async () => {
      if (await call("set_program", { device, id: p.id, path: null })) load();
    } }, "×") : null;
    // A phone cannot browse the PC's programs.
    const browse = bc.remote ? null : h("button", { class: "btn", type: "button", onclick: async () => {
      const path = await bc.pickFile({ title: t("prof_program_label"), kind: "any" });
      if (path && await call("set_program", { device, id: p.id, path })) load();
    } }, t("prof_browse"));

    // "Steam game...": only while the feature is on
    const steamBtn = (features.state() || []).some((f) => f.id === "steam" && f.on) ? h("button", { class: "btn", type: "button", id: "prof-steam", onclick: async () => {
      const id = await pickSteamGame();
      if (id && await call("set_program", { device, id: p.id, path: STEAM + id, mode: "run" })) load();
    } }, t("prof_steam_game")) : null;

    const modeBox = h("div", { class: "prof-mode", id: "prof-mode" });
    drawMode(p, modeBox);

    const gmBox = h("div", { class: "prof-gm", id: "prof-gm" });
    drawGame(p, gmBox);

    panel.append(
      h("div", { class: "prof-top" }, picWrap,
        h("div", { class: "prof-who" }, h("div", { class: "lab", style: "margin:0 0 6px" }, t("prof_active_label")), nameRow)),
      progress,
      h("hr", { class: "prof-hr" }),
      h("label", { class: "lab", for: "prof-program" }, t("prof_program_label")),
      h("div", { class: "prof-prog" }, h("div", { class: "prof-proginp" }, prog, clearBtn), browse, steamBtn),
      modeBox,
      gmBox,
      h("div", { class: "prof-btns" },
        h("button", { class: "btn prof-wide", type: "button", onclick: () => doDuplicate(p) }, icon("copy"), t("prof_duplicate")),
        h("button", { class: "btn prof-wide", type: "button", id: "prof-reset", onclick: () => doReset(p) }, icon("refresh"), t("prof_reset"))));
    drawProgress();
  }

  // ── when the program rule switches: while it runs, or while its window has the focus (#130) ──
  function drawMode(p, box) {
    clear(box);
    if (!p.program || isSteam(p.program)) return;      // a game rule always switches while the game runs
    const feat = (features.state() || []).find((f) => f.id === "profile_focus");
    const usable = !!feat && feat.available && feat.on;
    const mode = p.program_mode === "focus" ? "focus" : "run";
    const sel = h("select", { class: "field", id: "prof-program-mode", "aria-describedby": "prof-mode-note" },
      h("option", { value: "run", selected: mode === "run" }, t("prof_mode_run")),
      h("option", { value: "focus", selected: mode === "focus", disabled: !usable && mode !== "focus" }, t("prof_mode_focus")));
    sel.addEventListener("change", async () => {
      const r = await call("set_program", { device, id: p.id, path: p.program, mode: sel.value });
      if (r) load(); else sel.value = mode;
    });
    let note = null;
    if (!feat || !feat.available) {
      const why = feat && feat.reason ? t("focus_why_" + feat.reason) : "";
      note = h("p", { class: "help", id: "prof-mode-note" }, t("feat_unavailable_why", { why }));
    } else if (!feat.on) {
      note = h("p", { class: "help", id: "prof-mode-note" }, t("prof_mode_off"), " ",
        bc.remote ? "" : h("a", { href: "#/settings/features" }, t("gm_open_settings")));
    }
    box.append(h("label", { class: "lab", for: "prof-program-mode" }, t("prof_mode_label")), sel, note);
  }

  // ── game mode: extras while the profile's program runs (core/game_mode.py) ──
  async function drawGame(p, box) {
    // Game mode switched off (Settings > Features): one line and the way there, no options.
    if (!features.on("game_mode")) {
      clear(box);
      box.append(h("div", { class: "lab", style: "margin:0" }, t("gm_title")),
        h("p", { class: "help", id: "prof-gm-off" }, t("gm_box_off"), " ",
          bc.remote ? "" : h("a", { href: "#/settings/features" }, t("gm_open_settings"))));
      return;
    }
    const scenesOn = features.on("scenes");
    const [gm, sc] = await Promise.all([bc.call("game_mode.get"), scenesOn ? bc.call("scenes.names") : { ok: false }]);
    if (!scope.alive || !box.isConnected || !gm.ok) return;
    const cap = gm.capabilities || {};
    const opts = p.game_mode || { lock_super: false, dnd: false, scene: null };
    const save = async (patch) => {
      const r = await call("set_game_mode", { device, id: p.id, options: { ...opts, ...patch } });
      if (r) { Object.assign(opts, r.game_mode); p.game_mode = r.game_mode; }
      return r;
    };
    const tick = (id, label, help, on, supported, onChange) => {
      const input = h("input", { type: "checkbox", id, checked: !!on, disabled: !supported });
      input.addEventListener("change", async () => { if (!(await onChange(input.checked))) input.checked = !input.checked; });
      return h("div", { class: "prof-gm-row" },
        h("label", { class: "check" }, input, h("span", null, label)),
        h("div", { class: "help" }, supported ? help : t("gm_unsupported")));
    };
    const scenes = (sc.ok && sc.scenes) || [];
    const sel = h("select", { class: "field", id: "prof-gm-scene", "aria-label": t("gm_scene") },
      h("option", { value: "" }, t("gm_scene_none")),
      scenes.map((x) => h("option", { value: x.id }, x.name)));
    sel.value = opts.scene && scenes.some((x) => x.id === opts.scene) ? opts.scene : "";
    sel.addEventListener("change", async () => { await save({ scene: sel.value || null }); });
    clear(box);
    box.append(
      h("div", { class: "lab", style: "margin:0" }, t("gm_title")),
      !gm.settings.enabled ? h("p", { class: "help", id: "prof-gm-off" }, t("gm_box_off"), " ",
        h("a", { href: "#/settings" }, t("gm_open_settings"))) : "",
      !p.program ? h("p", { class: "help", id: "prof-gm-noprog" }, t("gm_need_program")) : "",
      tick("prof-gm-super", t("gm_lock"), t("gm_lock_help"), opts.lock_super, !!cap.super_lock, (v) => save({ lock_super: v })),
      tick("prof-gm-dnd", t("gm_dnd"), t("gm_dnd_help"), opts.dnd, !!cap.dnd, (v) => save({ dnd: v })),
      scenesOn ? h("div", { class: "prof-gm-row" }, h("label", { class: "lab", for: "prof-gm-scene", style: "margin:0 0 6px" }, t("gm_scene")), sel) : "");
  }

  async function load() {
    const r = await bc.call("profiles.list", { device });
    if (!scope.alive) return;
    if (!r.ok) { toast(errMsg(r), "err"); return; }
    S.profiles = r.profiles || [];
    S.active = r.active || (S.profiles[0] && S.profiles[0].id) || "";
    S.limit = r.limit || null;
    S.urls.clear();
    drawList();
    if (!S.editing) drawPanel();
  }

  // ── actions ─────────────────────────────────────────────────────────────
  async function activate(p) {
    if (p.id === S.active) return;
    if (await call("activate", { device, id: p.id })) load();
  }
  async function doCreate() { if (await call("create", { device })) { S.editing = false; await load(); } }
  async function doDuplicate(p) { if (await call("duplicate", { device, id: p.id })) { S.editing = false; await load(); } }
  async function doDelete(p) {
    const ok = await confirmDialog({ title: t("prof_delete"), message: t("prof_delete_confirm", { name: p.name }), okLabel: t("prof_delete"), danger: true });
    if (ok && await call("delete", { device, id: p.id })) load();
  }
  async function doReset(p) {
    const ok = await confirmDialog({ title: t("prof_reset"), message: t("prof_reset_confirm", { name: p.name }), okLabel: t("prof_reset_ok"), danger: true });
    if (ok && await call("reset", { device, id: p.id })) { toast(t("prof_reset_done", { name: p.name }), "ok"); load(); }
  }
  async function changePicture(p) {
    const path = await openImageEditor({ target: "everest_dkey", current: p.picture_url || null, title: t("prof_picture_change") });
    if (path && await call("set_picture", { device, id: p.id, path })) load();
  }
  async function removePicture(p) { if (await call("set_picture", { device, id: p.id, path: null })) load(); }
  async function doExport() {
    const p = active();
    if (!p) return;
    const path = await bc.pickFile({ title: t("prof_export"), kind: "save", name: p.name + ".bcprofile" });
    if (!path) return;
    const r = await call("export", { device, id: p.id, path });
    if (r) toast(t("prof_exported", { file: baseName(r.path || path) }), "ok");
  }
  async function doImport() {
    const path = await bc.pickFile({ title: t("prof_import"), kind: "any", accept: ".bcprofile", upload: "profile" });
    if (!path) return;
    const r = await call("import", { path, device });
    if (!r) return;
    toast(t("prof_imported", { name: baseName(path).replace(/\.bcprofile$/i, "") }), "ok");
    load();
  }

  // ── events ──────────────────────────────────────────────────────────────
  scope.on("profiles.*", (topic, p) => {
    if (topic === "profiles.migrated" || (p && p.device && p.device !== device)) return;
    load();
  });
  if (device === "everest_max") {
    const isPic = (k) => k === "dbutton_upload" || k === "main_upload";
    scope.on("everest_max.*", (topic, p) => {
      p = p || {};
      if (!isPic(p.kind)) return;
      switch (topic.slice("everest_max.".length)) {
        case "job_started": S.jobs.set(p.id, { ...p, pct: null }); S.queued += 1; break;
        case "job_progress": { const j = S.jobs.get(p.id) || { ...p }; if (typeof p.pct === "number") j.pct = p.pct; S.jobs.set(p.id, j); break; }
        case "job_done": S.jobs.delete(p.id); S.sent += 1; if (!S.jobs.size) { S.sent = 0; S.queued = 0; } break;
        default: return;
      }
      drawProgress();
    });
    bc.call("everest_max.status").then((r) => {
      if (!scope.alive || !r.ok) return;
      for (const j of r.jobs || []) if (isPic(j.kind) && !S.jobs.has(j.id)) { S.jobs.set(j.id, j); S.queued += 1; }
      drawProgress();
    });
  }

  await load();
  return scope;
}
