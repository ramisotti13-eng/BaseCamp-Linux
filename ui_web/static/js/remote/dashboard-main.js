// The dashboard page (dashboard.html): the tablet beside the monitor. The server only serves it
// to a paired device (a redirect to the pairing page otherwise); a 401 later ("bc:unpaired") goes
// back there too. The language follows the browser, as on the pressing page.
import bc from "../bridge.js";
import { useBundled } from "../i18n.js";
import { mountDashboard } from "../dashboard.js";

useBundled(String(navigator.language || "").toLowerCase().startsWith("de") ? "de" : "en");
document.documentElement.lang = navigator.language || "en";

const app = document.getElementById("app");

window.addEventListener("bc:unpaired", () => { location.href = "/"; });

async function start() {
  const who = await bc.call("remote.whoami");
  if (!who.ok && /401|not paired/i.test(String(who.error || ""))) { location.href = "/"; return; }
  mountDashboard(app, { mode: "page" });
}

start();
