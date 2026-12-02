// Discord: the Discord application the keys use (core/discord.py), the one-time authorisation and the
// state of the connection. Only at the PC (discord.config, set_config, authorize and logout are pc_only);
// the secret comes back only as "secret_set", the tokens never.
import bc from "../bridge.js";
import { t } from "../i18n.js";
import { h, clear, toast, makeScope } from "../ui.js";
import { frame, panel, errText, withId } from "./set-common.js";
import { copy } from "../system-check.js";

const DEV_URL = "https://discord.com/developers/applications";
const REDIRECT = "http://localhost";      // core/discord.py REDIRECT_URI

let scope = null;

const AUTH_ENDS = ["no_redirect", "oauth", "needs_auth", "network", "timeout"];
const ERRORS = { bad_client_id: "dc_bad_client_id", bad_secret: "dc_bad_secret", denied: "dc_denied", not_running: "dc_state_searching" };

/** A copy button for `text`: nobody has to type an address off the screen. */
function copyBtn(text) {
  return h("button", { class: "btn dccopy", type: "button", title: text, "aria-label": t("sys_copy") + ": " + text,
    onclick: async () => toast(t((await copy(text)) ? "dc_copied" : "sys_copy_failed"), "ok") }, t("sys_copy"));
}

/** A guide line with {url} (the developer portal: a link that opens it, and Copy) and {redirect}
 *  (the redirect to enter there, with Copy) put in as elements. */
function guideParts(text) {
  return text.split(/(\{url\}|\{redirect\})/).filter((x) => x !== "").map((part) => {
    if (part === "{url}") {
      return h("span", { class: "dclink" }, h("a", { href: DEV_URL, onclick: (e) => { e.preventDefault(); bc.openExternal(DEV_URL); } },
        DEV_URL.replace(/^https:\/\//, "")), " ", copyBtn(DEV_URL));
    }
    if (part === "{redirect}") return h("span", { class: "dclink" }, h("code", null, REDIRECT), " ", copyBtn(REDIRECT));
    return part;
  });
}

export async function mount(el) {
  scope = makeScope();
  const fr = frame(el, "discord", false);
  const S = { status: "off", message: "", authorized: false, secretSet: false, user: "" };

  const cid = h("input", { class: "field", id: "dc-client-id", type: "text", inputmode: "numeric", autocomplete: "off", spellcheck: "false", maxlength: 20 });
  const secret = h("input", { class: "field", id: "dc-secret", type: "password", autocomplete: "new-password", spellcheck: "false", maxlength: 64 });
  const stateHost = h("div", { class: "status", role: "status" });
  const userLine = h("div", { class: "help", role: "status" });
  const saveBtn = h("button", { class: "btn primary", type: "button" }, t("dc_save"));
  const authBtn = h("button", { class: "btn", type: "button", id: "dc-authorize" }, t("dc_authorize"));
  const logoutBtn = h("button", { class: "btn", type: "button", id: "dc-logout" }, t("dc_logout"));

  function stateText() {
    if (S.status === "needs_auth" && S.message === "denied") return t("dc_denied");
    // why the last authorisation ended, so the user knows what to fix (a missing redirect looked like a "no")
    if (S.status === "needs_auth" && AUTH_ENDS.includes(S.message)) return t("dc_auth_" + S.message);
    return t("dc_state_" + (["off", "no_app", "searching", "needs_auth", "authorizing", "ready", "error"].includes(S.status) ? S.status : "off"));
  }

  function render() {
    clear(stateHost);
    const warn = ["needs_auth", "error"].includes(S.status);
    stateHost.append(h("span", { class: "chip" + (warn ? " warn" : "") },
      h("span", { class: "dot " + (S.status === "ready" ? "ok" : warn ? "bad" : "off"), "aria-hidden": "true" }), stateText()));
    userLine.textContent = S.authorized && S.user ? t("dc_user", { user: S.user }) : "";
    userLine.hidden = !userLine.textContent;
    authBtn.textContent = S.authorized ? t("dc_authorize_again") : t("dc_authorize");
    authBtn.disabled = S.status !== "needs_auth";
    logoutBtn.hidden = !S.authorized;
    secret.placeholder = S.secretSet ? "<hidden>" : "";
  }

  function takeConfig(c) {
    S.authorized = !!c.authorized; S.secretSet = !!c.secret_set; S.user = c.user || "";
  }

  async function loadState() {
    const st = await bc.call("discord.state");
    if (!scope.alive || !st.ok) return;
    S.status = st.status; S.message = st.message || "";
    render();
  }

  async function save() {
    const params = { client_id: cid.value.trim() };
    if (secret.value) params.client_secret = secret.value.trim();
    const r = await bc.call("discord.set_config", params);
    if (!r.ok) return toast(ERRORS[r.code] ? t(ERRORS[r.code]) : errText(r), "err");
    secret.value = "";
    takeConfig(r);
    toast(t("settings_saved"), "ok");
    loadState();
  }

  async function authorize() {
    authBtn.disabled = true;
    const r = await bc.call("discord.authorize");
    if (!r.ok) { toast(ERRORS[r.code] ? t(ERRORS[r.code]) : errText(r), "err"); render(); return; }
    loadState();
  }

  async function logout() {
    const r = await bc.call("discord.logout");
    if (!r.ok) return toast(errText(r), "err");
    S.authorized = false; S.user = "";
    S.status = r.status || S.status; S.message = r.message || "";
    render();
  }

  saveBtn.addEventListener("click", save);
  authBtn.addEventListener("click", authorize);
  logoutBtn.addEventListener("click", logout);
  for (const f of [cid, secret]) f.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); save(); } });

  const field = (id, label, input, help) => h("div", null, h("label", { class: "lab", for: id }, label), input,
    help ? h("div", { class: "help" }, help) : null);

  fr.main.append(stateHost, userLine,
    withId("dc-guide", panel(t("dc_guide_title"),
      h("ol", { class: "help dcguide", style: "margin:14px 0 0;padding-left:22px" },
        [1, 2, 3, 4].map((n) => h("li", { style: "margin-bottom:8px" }, ...guideParts(t("dc_guide_" + n))))))),
    withId("dc-settings", panel(t("dc_title"),
      h("div", { class: "help", style: "margin:14px 0 0" }, t("dc_help")),
      h("div", { class: "grid2" },
        field("dc-client-id", t("dc_client_id"), cid),
        field("dc-secret", t("dc_secret"), secret, t("dc_secret_help"))),
      h("div", { class: "actions" }, saveBtn, authBtn, logoutBtn))));

  scope.on("discord.changed", (_t, p) => {
    p = p || {};
    S.status = p.status || "off"; S.message = p.message || "";
    // authorising ends with a stored user: read the config again then
    if (p.status === "ready" || p.status === "needs_auth") bc.call("discord.config").then((c) => { if (scope && scope.alive && c.ok) { takeConfig(c); render(); } });
    render();
  });

  render();
  const c = await bc.call("discord.config");
  if (!scope.alive) return;
  if (c.ok) { cid.value = c.client_id || ""; takeConfig(c); }
  render();
  await loadState();
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
