// The Makalu Max read-out (#115): the calm box on the Makalu page, the button in the bug report and the send dialog.
// The read-out runs in the core (makalu.max_probe, read only, about 30 s) and is followed through makalu.max_probe
// events. Sending is always a click and goes through the user's own mail program or browser (bugreport.send_mail,
// bugreport.send_github); the dialog shows the file first. PC only: on a phone none of it is shown.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear, modal } from "./ui.js";

/** The send buttons to offer: mail only when the core has an address. */
export function sendChoices(opts) {
  const out = [];
  if (opts && opts.mail) out.push("mail");
  out.push("github");
  return out;
}

const KNOWN = ["not_max", "busy", "timeout", "permission", "not_found"];

/** A read-out error ({code, message} or a command reply) in words. */
export function probeError(p) {
  const code = p && p.code;
  if (KNOWN.includes(code)) return t("mmx_err_" + code);
  return t("mmx_err_failed", { err: (p && (p.message || p.error)) || "?" });
}

const day = (created) => String(created || "").slice(0, 16);

function progressRow(pct) {
  return h("div", { class: "updline", role: "status" }, t("mmx_running", { pct }),
    h("div", { class: "progress", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": pct },
      h("i", { style: "width:" + pct + "%" })));
}

/** Starts the read-out; resolves to null or an error text. */
async function start() {
  const r = await bc.call("makalu.max_probe");
  return r.ok ? null : probeError(r);
}

/** Follows the read-out: `draw(S)` is called on each change. S: {available, hidden, state, pct, last, error}. */
function follow(scope, draw) {
  const S = { available: false, hidden: false, state: "idle", pct: 0, last: null, error: "" };
  const load = async () => {
    const r = await bc.call("makalu.max_probe_state");
    if (!scope.alive || !r.ok) return;
    Object.assign(S, { available: !!r.available, hidden: !!r.hidden, last: r.last || null,
      state: r.running ? "running" : S.state === "done" ? "done" : "idle", pct: r.pct || 0 });
    draw(S);
  };
  scope.on("makalu.max_probe", (_t, p) => {
    p = p || {};
    if (p.state === "running") { S.state = "running"; S.pct = p.pct || 0; S.error = ""; draw(S); }
    else if (p.state === "done") { S.state = "done"; S.error = ""; load(); }
    else if (p.state === "error") { S.state = "error"; S.error = probeError(p); draw(S); }
  });
  scope.on("makalu.presence", () => load());
  load();
  return { S, load, run: async () => {
    S.state = "running"; S.pct = 0; S.error = ""; draw(S);
    const err = await start();
    if (err) { S.state = "error"; S.error = err; draw(S); }
  } };
}

/** The box on the Makalu page (empty on a phone). Shown only with a Makalu Max connected and until hidden. */
export function probeBox(scope) {
  const host = h("div", { id: "mmx-box" });
  if (bc.remote) return host;
  const draw = (S) => {
    clear(host);
    if (!S.available || S.hidden) return;
    const hide = h("button", { class: "linkbtn", type: "button", id: "mmx-hide", onclick: async () => {
      const r = await bc.call("makalu.max_probe_hide", { hidden: true });
      if (r.ok) { S.hidden = true; draw(S); }
    } }, t("mmx_hide"));
    const read = (label, id = "mmx-read") => h("button", { class: "btn", type: "button", id, onclick: () => f.run() }, label);
    let kids;
    if (S.state === "running") kids = [h("div", null, progressRow(S.pct), h("div", { class: "help" }, t("mmx_running_note")))];
    else if (S.state === "done") kids = [h("span", null, t("mmx_done")),
      h("button", { class: "btn primary", type: "button", id: "mmx-send", onclick: () => openSendDialog() }, t("mmx_send_now")), hide];
    else if (S.state === "error") kids = [h("span", { role: "alert" }, S.error), read(t("mmx_retry")), hide];
    else if (S.last) kids = [h("span", null, t("mmx_ready", { date: day(S.last.created) })),
      h("button", { class: "btn", type: "button", id: "mmx-send", onclick: () => openSendDialog() }, t("mmx_send")),
      h("button", { class: "linkbtn", type: "button", id: "mmx-again", onclick: () => f.run() }, t("mmx_again")), hide];
    else kids = [h("span", null, t("mmx_intro")), read(t("mmx_read")),
      h("span", { class: "help", style: "margin:0" }, t("mmx_read_note")), hide];
    host.append(h("div", { class: "msg note mmx-box" + (S.state === "error" ? " warn" : "") }, kids));
  };
  const f = follow(scope, draw);
  return host;
}

/** The bug report's "Attach Makalu Max data" row (empty on a phone). `onDone()` refreshes the file list. */
export function attachRow(scope, onDone) {
  const host = h("div", { id: "mmx-attach" });
  if (bc.remote) return host;
  let was = "idle";
  const draw = (S) => {
    clear(host);
    if (!S.available) return;
    if (was === "running" && S.state === "done") onDone();
    was = S.state;
    const btn = h("button", { class: "btn", type: "button", id: "mmx-attach-btn", disabled: S.state === "running",
      onclick: () => f.run() }, t("mmx_attach"));
    const kids = [btn];
    if (S.state === "running") kids.push(progressRow(S.pct));
    else if (S.state === "error") kids.push(h("span", { class: "help warn", role: "alert" }, S.error));
    else if (S.last) kids.push(h("span", { class: "help", style: "margin:0" }, t("mmx_attached", { date: day(S.last.created) })));
    else kids.push(h("span", { class: "help", style: "margin:0" }, t("mmx_attach_note")));
    host.append(h("div", { class: "mmx-attach" }, kids));
  };
  const f = follow(scope, draw);
  return host;
}

/** The send dialog: the file as it will go, then mail (when there is an address) or GitHub. */
export async function openSendDialog() {
  const pre = h("pre", { class: "mmx-pre mono", id: "mmx-preview", tabindex: "0" }, t("mmx_preview_loading"));
  const note = h("p", { class: "help", id: "mmx-sent", role: "status" });
  const name = h("p", { class: "help mono", style: "margin:0 0 4px" });
  const body = h("div", null, h("p", null, t("mmx_send_intro")), name, pre, note);
  const opts = await bc.call("bugreport.send_options");
  const choices = sendChoices(opts.ok ? opts : null);
  const send = (cmd, ok) => async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    const r = await bc.call(cmd);
    b.disabled = false;
    note.classList.toggle("warn", !r.ok);
    const file = r.path ? String(r.path).split(/[\\/]/).pop() : "";
    note.textContent = r.ok ? ok(r, file) : t("mmx_send_err", { err: r.error || "?" });
  };
  const { dlg } = modal({
    title: t("mmx_send_title"), body, onClose: () => {},
    buttons: (done) => [
      h("button", { class: "btn", type: "button", onclick: () => done(null) }, t("ui_close")),
      choices.includes("mail") ? h("button", { class: "btn", type: "button", id: "mmx-mail",
        onclick: send("bugreport.send_mail", (r, file) => (r.via === "mailto" ? t("mmx_sent_mailto", { name: file }) : t("mmx_sent_mail"))) },
      t("mmx_send_mail")) : null,
      h("button", { class: "btn primary", type: "button", id: "mmx-github",
        onclick: send("bugreport.send_github", (_r, file) => t("mmx_sent_github", { name: file })) }, t("mmx_send_github")),
    ].filter(Boolean) });
  dlg.classList.add("wide");
  const r = await bc.call("makalu.max_probe_preview");
  if (r.ok) { name.textContent = r.name; pre.textContent = r.text; }
  else pre.textContent = probeError(r);
}
