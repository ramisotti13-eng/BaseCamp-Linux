// Settings > System: every outside program the app uses (green or red, what it is for, what of the
// user's setup uses it), the install button or the command to copy, the ydotoold service, the udev
// rule and "reset hints". Only at the PC (system.* is pc_only). On Windows (no programs, no udev rule)
// instead: the device library, WebView2, Mountain's service and the functions that come later.
// Mountain's Base Camp can be stopped there (and given back) after a question; Windows then asks for
// administrator rights (core/platform/mountain_win.py).
import bc from "../bridge.js";
import { t } from "../i18n.js";
import { h, append, clear, toast, makeScope, confirmDialog } from "../ui.js";
import { frame, panel, withId } from "./set-common.js";
import * as sys from "../system-check.js";

let scope = null;

const list = (ids) => ids.map(sys.featureLabel).join(", ");

function toolRow(row, busy) {
  const missing = !row.present;
  const where = row.server ? row.server.host + ":" + row.server.port : "";
  const state = !missing ? "sys_ok" : row.missing_what === "server" ? "sys_missing_server" : "sys_missing";
  const right = missing && row.can_install
    ? h("button", { class: "btn primary", type: "button", disabled: busy, onclick: () => sys.install([row.id]) }, t("sys_install"))
    : null;
  return h("div", { class: "sysrow", "data-tool": row.id },
    h("span", { class: "dot " + (missing ? "bad" : "ok"), "aria-hidden": "true" }),
    h("div", { class: "sysmain" },
      h("div", { class: "sysname" }, h("b", null, row.name),
        h("span", { class: "sysstate" + (missing ? " bad" : "") }, t(state))),
      h("div", { class: "help" }, t("sys_for", { list: list(row.features || []) })),
      row.needed_by && row.needed_by.length
        ? h("div", { class: "help" + (missing ? " warn" : "") }, t("sys_used_by", { list: list(row.needed_by) })) : null,
      missing && row.dismissed ? h("div", { class: "help" }, t("sys_hint_off")) : null,
      missing && row.hint ? h("div", { class: "help" }, t(row.hint === "server" ? "sys_orgb_server" : "sys_orgb_get", { where })) : null,
      missing && !row.can_install && row.command ? sys.commandBox(row.command) : null),
    right);
}

/** A program reached over the network (Companion, the Home Assistant broker): nothing to install here. */
function serviceRow(row) {
  const missing = row.needed && row.present === false;
  const state = !row.needed ? "sys_service_unused" : missing ? "sys_service_missing" : "sys_service_ok";
  return h("div", { class: "sysrow", "data-tool": row.id },
    h("span", { class: "dot " + (missing ? "bad" : row.needed ? "ok" : "off"), "aria-hidden": "true" }),
    h("div", { class: "sysmain" },
      h("div", { class: "sysname" }, h("b", null, row.name),
        h("span", { class: "sysstate" + (missing ? " bad" : "") }, t(state))),
      h("div", { class: "help" }, t("sys_for", { list: t(row.for || "sys_companion_for") })),
      missing ? h("div", { class: "help warn" }, t(row.hint || "sys_companion_hint")) : null));
}

function daemonPanel(r, busy) {
  const d = r.daemon || {};
  if (!d.ydotool && r.session !== "wayland") return null;
  const state = !d.ydotool ? null : !d.binary ? "sys_daemon_missing" : d.running ? "sys_daemon_running" : "sys_daemon_stopped";
  const ok = d.running;
  const setup = async () => {
    const yes = await confirmDialog({ title: t("sys_daemon_confirm_title"), message: t("sys_daemon_confirm"), okLabel: t("sys_daemon_setup") });
    if (yes) sys.setupDaemon();
  };
  return withId("sys-daemon", panel(t("sys_daemon_title"),
    h("p", { class: "help", style: "margin-top:12px" }, t("sys_daemon_help")),
    state ? h("div", { class: "sysrow" }, h("span", { class: "dot " + (ok ? "ok" : "bad"), "aria-hidden": "true" }),
      h("div", { class: "sysmain" }, h("div", { class: "sysname" }, h("b", null, "ydotoold"),
        h("span", { class: "sysstate" + (ok ? "" : " bad") }, t(state))),
      !d.binary && d.command ? sys.commandBox(d.command) : null),
      d.can_setup && !d.running ? h("button", { class: "btn", type: "button", disabled: busy, onclick: setup }, t("sys_daemon_setup")) : null)
      : h("div", { class: "help" }, t("sys_daemon_no_ydotool"))));
}

function udevPanel(r, busy) {
  const u = r.udev || {};
  const st = u.status || "missing";
  const dot = st === "current" ? "ok" : st === "outdated" ? "warn" : "bad";
  const label = { current: "sys_udev_current", outdated: "sys_udev_outdated", missing: "sys_udev_missing" }[st] || "sys_udev_missing";
  const btn = st !== "current" && u.can_install
    ? h("button", { class: "btn primary", type: "button", disabled: busy, onclick: () => sys.installRule() }, t(st === "outdated" ? "sys_udev_update" : "sys_install"))
    : null;
  return withId("sys-udev", panel(t("sys_udev_title"),
    h("div", { class: "sysrow" }, h("span", { class: "dot " + dot, "aria-hidden": "true" }),
      h("div", { class: "sysmain" },
        h("div", { class: "sysname" }, h("b", null, "99-mountain.rules"), h("span", { class: "sysstate" + (st === "current" ? "" : " bad") }, t(label))),
        h("div", { class: "help" }, t("sys_udev_help")),
        u.found && u.found.length ? h("div", { class: "help" }, t("sys_udev_found", { paths: u.found.join(", ") })) : null,
        u.shadow_package ? h("div", { class: "help warn" }, t("sys_udev_shadow")) : null,
        st !== "current" && !u.can_install && u.command ? sys.commandBox(u.command) : null,
        u.dismissed && st !== "current" ? h("div", { class: "help" }, t("sys_hint_off")) : null),
      btn)));
}

/** Windows: stop Mountain's Base Camp (service, processes, service to manual start) after a question. */
async function stopMountain() {
  const yes = await confirmDialog({
    title: t("sys_mountain_stop_title"), message: t("sys_mountain_stop_confirm"),
    details: [t("sys_mountain_stop_d_service"), t("sys_mountain_stop_d_procs"), t("sys_mountain_d_admin"),
      t("sys_mountain_stop_d_undo")],
    okLabel: t("sys_mountain_stop_ok") });
  if (yes) sys.mountainStop();
}

/** Windows: Mountain's service back to automatic start, and started. */
async function restoreMountain() {
  const yes = await confirmDialog({
    title: t("sys_mountain_restore_title"), message: t("sys_mountain_restore_confirm"),
    details: [t("sys_mountain_d_admin")], okLabel: t("sys_mountain_restore_ok") });
  if (yes) sys.mountainRestore();
}

const START_TYPES = ["automatic", "manual", "disabled"];

/** The row of Mountain's Base Camp: what runs, how its service starts, Stop / Give back. */
function mountainHelp(m, busy) {
  const run = m.running || [];
  const svc = m.service || {};
  const buttons = [
    m.can_stop ? h("button", { class: "btn primary", type: "button", disabled: busy, onclick: stopMountain }, t("sys_mountain_stop")) : null,
    m.can_restore ? h("button", { class: "btn", type: "button", disabled: busy, onclick: restoreMountain }, t("sys_mountain_restore")) : null,
  ].filter(Boolean);
  return [
    run.length ? h("div", { class: "help warn" }, t("sys_win_mountain")) : null,
    svc.installed && START_TYPES.includes(svc.start_type) ? h("div", { class: "help" }, t("sys_mountain_start_" + svc.start_type)) : null,
    buttons.length ? h("div", { class: "actions", style: "margin-top:10px;flex-wrap:wrap" }, buttons) : null,
  ];
}

/** Windows: the device library, WebView2, Mountain's service and the functions that come later. */
function systemPanel(r, busy) {
  const row = (id, name, ok, state, help) => h("div", { class: "sysrow", "data-tool": id },
    h("span", { class: "dot " + (ok ? "ok" : "bad"), "aria-hidden": "true" }),
    h("div", { class: "sysmain" },
      h("div", { class: "sysname" }, h("b", null, name), h("span", { class: "sysstate" + (ok ? "" : " bad") }, state)),
      help));
  const rows = [];
  if (r.hid) {
    rows.push(row("hid", t("sys_hid_name"), r.hid.ok, t(r.hid.ok ? "sys_ok" : "sys_missing"),
      h("div", { class: "help" + (r.hid.ok ? "" : " warn") }, t(r.hid.ok ? "sys_hid_help" : "sys_win_hid"))));
  }
  if (r.webview2) {
    const v = r.webview2.version;
    rows.push(row("webview2", "WebView2", !!v, v ? t("sys_webview2_version", { ver: v }) : t("sys_missing"), null));
  }
  if (r.winpkgs) {
    for (const m of r.winpkgs.missing || []) {
      rows.push(row("winpkgs-" + m.id, t("sys_winpkgs_" + m.id), false, t("sys_missing"),
        h("div", { class: "help warn" }, t("sys_winpkgs_help", { names: m.packages.join(" ") }))));
    }
  }
  if (r.mountain) {
    const run = r.mountain.running || [];
    rows.push(row("mountain", "Mountain Base Camp", !run.length,
      run.length ? t("sys_mountain_running", { names: run.join(", ") }) : t("sys_mountain_off"),
      mountainHelp(r.mountain, busy)));
  }
  const later = r.later || [];
  return [
    rows.length ? withId("sys-pc", panel(t("sys_pc_title"), h("div", { class: "syslistrows" }, rows))) : null,
    later.length ? withId("sys-later", panel(t("sys_later_title"),
      h("p", { class: "help", style: "margin-top:12px" }, t("sys_later_help")),
      h("div", { class: "help" }, list(later)),
      r.later_used && r.later_used.length ? h("div", { class: "help warn" }, t("sys_used_by", { list: list(r.later_used) })) : null)) : null,
  ];
}

export async function mount(el) {
  scope = makeScope();
  const fr = frame(el, "system", false);
  const host = h("div", { class: "stack" });
  fr.main.append(host);

  function render(r) {
    clear(host);
    if (!r) { host.append(h("div", { class: "help" }, t("ui_error", { err: "system.check" }))); return; }
    const busy = sys.jobRunning();
    const d = r.distro || {};
    const notes = [];
    if (!(r.tools || []).length) { /* no programs to install on this system (Windows) */ }
    else if (d.immutable) notes.push(t("sys_err_immutable"));
    else if (!r.pkexec) notes.push(t("sys_no_pkexec"));
    else if (!d.family) notes.push(t("sys_unknown_distro"));
    append(host, [
      h("div", { class: "status", role: "status" },
        h("span", { class: "chip" }, t("sys_distro", { name: d.name || d.id || "?" })
          + (r.session ? " · " + (r.session === "wayland" ? "Wayland" : "X11") : "")),
        busy ? h("span", { class: "chip warn" }, t(sys.isMountainJob(r.job) ? "sys_mountain_job_running" : "sys_job_running")) : null),
      withId("sys-tools", panel(t("sys_title"),
        h("p", { class: "help", style: "margin-top:12px" }, t("sys_help")),
        notes.map((n) => h("p", { class: "help warn" }, n)),
        h("div", { class: "syslistrows" }, (r.tools || []).map((row) => toolRow(row, busy)),
          (r.services || []).map(serviceRow)))),
      systemPanel(r, busy),
      daemonPanel(r, busy),
      r.udev ? udevPanel(r, busy) : null,
      withId("sys-reset", panel(t("sys_reset_title"),
        h("p", { class: "help", style: "margin-top:12px" }, t("sys_reset_help")),
        h("div", { class: "actions" }, h("button", { class: "btn", type: "button", onclick: async () => {
          const res = await bc.call("system.reset_dismissed");
          if (res && res.ok) { toast(t("sys_reset_done"), "ok"); sys.load(true); } else toast(sys.errText(res), "err");
        } }, t("sys_reset")))))]);
  }

  scope.add(sys.onChange(render));
  render(await sys.load(true));
}

export function unmount() {
  if (scope) scope.dispose();
  scope = null;
}
