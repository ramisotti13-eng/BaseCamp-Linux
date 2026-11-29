// Home Assistant: the MQTT broker the application announces its entities on (core/homeassistant.py), the
// login, TLS and the topics, a connection test and the state. Only at the PC (homeassistant.config,
// set_config and test are pc_only); the password comes back only as "<hidden>".
import bc from "../bridge.js";
import { t } from "../i18n.js";
import { h, clear, toast, makeScope } from "../ui.js";
import { frame, panel, errText, withId } from "./set-common.js";

let scope = null;

const ERRORS = { bad_host: "ha_bad_host", bad_port: "ha_bad_port", bad_prefix: "ha_bad_topic", bad_base: "ha_bad_topic" };

export async function mount(el) {
  scope = makeScope();
  const fr = frame(el, "homeassistant", false);
  const S = { status: "off", connected: false, message: "", entities: 0, passwordSet: false };

  const enable = h("input", { type: "checkbox", id: "ha-on" });
  const host = h("input", { class: "field", id: "ha-host", type: "text", autocomplete: "off", spellcheck: "false", maxlength: 253, placeholder: "homeassistant.local" });
  const port = h("input", { class: "field", id: "ha-port", type: "number", min: 1, max: 65535, step: 1 });
  const user = h("input", { class: "field", id: "ha-user", type: "text", autocomplete: "off", spellcheck: "false", maxlength: 256 });
  const pass = h("input", { class: "field", id: "ha-pass", type: "password", autocomplete: "new-password", maxlength: 256 });
  const tls = h("input", { type: "checkbox", id: "ha-tls" });
  const insecure = h("input", { type: "checkbox", id: "ha-insecure" });
  const prefix = h("input", { class: "field", id: "ha-prefix", type: "text", autocomplete: "off", spellcheck: "false", maxlength: 64 });
  const base = h("input", { class: "field", id: "ha-base", type: "text", autocomplete: "off", spellcheck: "false", maxlength: 96 });
  const baseHelp = h("div", { class: "help" });
  const stateHost = h("div", { class: "status", role: "status" });
  const testOut = h("div", { class: "help", role: "status", "aria-live": "polite" });
  const saveBtn = h("button", { class: "btn primary", type: "button" }, t("ha_save"));
  const testBtn = h("button", { class: "btn", type: "button" }, t("ha_test"));

  function stateText() {
    switch (S.status) {
      case "connected": return t("ha_status_connected", { n: S.entities });
      case "connecting": return t("ha_status_connecting");
      case "refused": return t("ha_status_refused");
      case "unreachable": return t("ha_status_unreachable");
      case "disconnected": return t("ha_status_disconnected");
      case "error": return t("ha_status_error", { msg: S.message || "?" });
      default: return t("ha_status_off");
    }
  }

  function render() {
    clear(stateHost);
    const warn = ["unreachable", "error", "disconnected", "refused"].includes(S.status);
    stateHost.append(h("span", { class: "chip" + (warn ? " warn" : "") },
      h("span", { class: "dot " + (S.connected ? "ok" : warn ? "bad" : "off"), "aria-hidden": "true" }), stateText()));
    baseHelp.textContent = t("ha_base_help", { base: base.value.trim() || "basecamp/..." });
    insecure.disabled = !tls.checked;
  }

  async function loadState() {
    const st = await bc.call("homeassistant.state");
    if (!scope.alive || !st.ok) return;
    S.status = st.status; S.connected = !!st.connected; S.message = st.message || ""; S.entities = st.entities || 0;
    render();
  }

  function settings() {
    const p = { host: host.value.trim(), port: Number(port.value), username: user.value.trim(),
      tls: tls.checked, tls_insecure: tls.checked && insecure.checked };
    if (pass.value) p.password = pass.value;
    return p;
  }

  async function save() {
    const params = Object.assign(settings(), { enabled: enable.checked, prefix: prefix.value.trim(), base: base.value.trim() });
    const r = await bc.call("homeassistant.set_config", params);
    if (!r.ok) return toast(ERRORS[r.code] ? t(ERRORS[r.code]) : errText(r), "err");
    if (pass.value) { pass.value = ""; }
    S.passwordSet = !!r.password_set;
    pass.placeholder = S.passwordSet ? "••••••••" : "";
    toast(t("settings_saved"), "ok");
    loadState();
  }

  async function test() {
    testBtn.disabled = true;
    testOut.textContent = t("ha_testing");
    const where = settings();
    const r = await bc.call("homeassistant.test", where);
    testBtn.disabled = false;
    if (!scope.alive) return;
    if (!r.ok) { testOut.textContent = ERRORS[r.code] ? t(ERRORS[r.code]) : errText(r); return; }
    testOut.textContent = r.reachable
      ? t("ha_test_ok")
      : t("ha_test_fail", { host: where.host, port: where.port, err: t("ha_err_" + (r.error || "unreachable")) });
  }

  // TLS normally runs on 8883, plain MQTT on 1883: the port follows unless it was changed by hand.
  tls.addEventListener("change", () => {
    if (tls.checked && port.value === "1883") port.value = "8883";
    else if (!tls.checked && port.value === "8883") port.value = "1883";
    render();
  });
  base.addEventListener("input", render);
  saveBtn.addEventListener("click", save);
  testBtn.addEventListener("click", test);
  for (const f of [host, port, user, pass, prefix, base]) f.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); save(); } });

  const check = (box, label, help) => h("div", { class: "wide" },
    h("label", { class: "check", style: "margin:0" }, box, h("span", null, label)),
    help ? h("div", { class: "help" }, help) : null);
  const field = (id, label, input, help) => h("div", null, h("label", { class: "lab", for: id }, label), input,
    help ? (typeof help === "string" ? h("div", { class: "help" }, help) : help) : null);

  fr.main.append(stateHost, withId("ha-settings", panel(t("ha_title"),
    h("div", { class: "help", style: "margin:14px 0 0" }, t("ha_help")),
    h("div", { class: "grid2" },
      check(enable, t("ha_enable")),
      field("ha-host", t("ha_host"), host),
      field("ha-port", t("ha_port"), port),
      field("ha-user", t("ha_user"), user),
      field("ha-pass", t("ha_password"), pass, t("ha_password_help")),
      check(tls, t("ha_tls")),
      check(insecure, t("ha_tls_insecure"), t("ha_tls_insecure_help")),
      field("ha-prefix", t("ha_prefix"), prefix),
      field("ha-base", t("ha_base"), base, baseHelp)),
    h("div", { class: "actions" }, saveBtn, testBtn),
    testOut,
    h("div", { class: "help", style: "margin-top:14px" }, t("ha_safe")))));

  scope.on("homeassistant.changed", (_t, p) => {
    p = p || {};
    S.status = p.status || "off"; S.connected = !!p.connected; S.message = p.message || ""; S.entities = p.entities || 0;
    render();
  });

  render();
  const cfg = await bc.call("homeassistant.config");
  if (!scope.alive) return;
  if (cfg.ok) {
    enable.checked = !!cfg.enabled; host.value = cfg.host || ""; port.value = cfg.port || 1883;
    user.value = cfg.username || ""; tls.checked = !!cfg.tls; insecure.checked = !!cfg.tls_insecure;
    prefix.value = cfg.prefix || "homeassistant"; base.value = cfg.base || cfg.default_base || "";
    S.passwordSet = !!cfg.password_set;
    if (S.passwordSet) pass.placeholder = "••••••••";
  } else { port.value = 1883; prefix.value = "homeassistant"; }
  await loadState();
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
