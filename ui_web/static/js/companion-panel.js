// The body of the Companion page: connect to Bitfocus Companion's Satellite API (core/companion), test it, and see
// which DisplayPad pages and virtual pads are in Companion. Shared by Settings > Companion and the device pages.
// Only at the PC (companion.config, set_config, state and test are pc_only).
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear, toast } from "./ui.js";
import { panel, errText, withId } from "./screens/set-common.js";

const ERRORS = { bad_host: "comp_bad_host", bad_port: "comp_bad_port" };

// `main` is the page body, `scope` the caller's makeScope().
export async function mountCompanion(main, scope) {
  const S = { status: "off", connected: false, version: "", message: "", devices: [] };

  const enable = h("input", { type: "checkbox", id: "comp-on" });
  const host = h("input", { class: "field", id: "comp-host", type: "text", autocomplete: "off", spellcheck: "false", maxlength: 253 });
  const port = h("input", { class: "field", id: "comp-port", type: "number", min: 1, max: 65535, step: 1 });
  const bright = h("input", { type: "checkbox", id: "comp-bright" });
  const leave = h("input", { type: "checkbox", id: "comp-leave" });
  const stateHost = h("div", { class: "status", role: "status" });
  const testOut = h("div", { class: "help", role: "status", "aria-live": "polite" });
  const devHost = h("div");
  const saveBtn = h("button", { class: "btn primary", type: "button" }, t("comp_save"));
  const testBtn = h("button", { class: "btn", type: "button" }, t("comp_test"));

  function stateText() {
    switch (S.status) {
      case "connected": return t("comp_status_connected", { ver: S.version || "?" });
      case "connecting": return t("comp_status_connecting");
      case "unreachable": return t("comp_status_unreachable");
      case "disconnected": return t("comp_status_disconnected");
      case "error": return t("comp_status_error", { msg: S.message || "?" });
      default: return t("comp_status_off");
    }
  }

  function render() {
    clear(stateHost);
    const warn = ["unreachable", "error", "disconnected"].includes(S.status);
    stateHost.append(h("span", { class: "chip" + (warn ? " warn" : "") },
      h("span", { class: "dot " + (S.connected ? "ok" : warn ? "bad" : "off"), "aria-hidden": "true" }), stateText()));
    clear(devHost);
    devHost.append(h("div", { class: "lab", style: "margin-top:18px" }, t("comp_devices")));
    if (!S.devices.length) { devHost.append(h("div", { class: "help" }, t("comp_devices_none"))); return; }
    devHost.append(h("ul", { class: "scenes" }, S.devices.map((d) => h("li", null, d.name,
      h("span", { class: "help", style: "margin:0 0 0 8px;display:inline" },
        d.error ? t("comp_dev_error", { msg: d.error }) : d.added ? t("comp_dev_ok") : t("comp_dev_wait"))))));
  }

  async function loadState() {
    const st = await bc.call("companion.state");
    if (!scope.alive || !st.ok) return;
    S.status = st.status; S.connected = !!st.connected; S.version = st.version || ""; S.message = st.message || "";
    S.devices = Array.isArray(st.devices) ? st.devices : [];
    render();
  }

  async function save() {
    const params = { enabled: enable.checked, host: host.value.trim(), port: Number(port.value),
      brightness: bright.checked, leave_long_press: leave.checked };
    const r = await bc.call("companion.set_config", params);
    if (!r.ok) return toast(ERRORS[r.code] ? t(ERRORS[r.code]) : errText(r), "err");
    toast(t("settings_saved"), "ok");
    loadState();
  }

  async function test() {
    testBtn.disabled = true;
    testOut.textContent = t("comp_testing");
    const where = { host: host.value.trim(), port: Number(port.value) };
    const r = await bc.call("companion.test", where);
    testBtn.disabled = false;
    if (!scope.alive) return;
    if (!r.ok) { testOut.textContent = ERRORS[r.code] ? t(ERRORS[r.code]) : errText(r); return; }
    testOut.textContent = r.reachable
      ? t("comp_test_ok", { ver: r.version || "?", api: r.api || "?" })
      : t("comp_test_fail", { host: where.host, port: where.port, err: t("comp_err_" + (r.error || "unreachable")) });
  }

  saveBtn.addEventListener("click", save);
  testBtn.addEventListener("click", test);
  for (const f of [host, port]) f.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); save(); } });

  const check = (box, label, help) => h("div", { class: "wide" },
    h("label", { class: "check", style: "margin:0" }, box, h("span", null, label)),
    help ? h("div", { class: "help" }, help) : null);

  main.append(stateHost, withId("comp-settings", panel(t("comp_title"),
    h("div", { class: "help", style: "margin:14px 0 0" }, t("comp_help")),
    h("div", { class: "grid2" },
      check(enable, t("comp_enable")),
      h("div", null, h("label", { class: "lab", for: "comp-host" }, t("comp_host")), host),
      h("div", null, h("label", { class: "lab", for: "comp-port" }, t("comp_port")), port),
      check(leave, t("comp_long_press"), t("comp_long_press_help")),
      check(bright, t("comp_brightness"), t("comp_brightness_help"))),
    h("div", { class: "actions" }, saveBtn, testBtn),
    testOut,
    devHost)));

  scope.on("companion.changed", (_t, p) => {
    p = p || {};
    S.status = p.status || "off"; S.connected = !!p.connected; S.version = p.version || ""; S.message = p.message || "";
    loadState();
  });

  render();
  const cfg = await bc.call("companion.config");
  if (!scope.alive) return;
  if (cfg.ok) {
    enable.checked = !!cfg.enabled; host.value = cfg.host || "127.0.0.1"; port.value = cfg.port || 16622;
    bright.checked = !!cfg.brightness; leave.checked = cfg.leave_long_press !== false;
  } else { host.value = "127.0.0.1"; port.value = 16622; leave.checked = true; }
  await loadState();
}
