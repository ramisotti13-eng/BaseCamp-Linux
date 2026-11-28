// A device's page of an optional feature (Licht-Effekte, Sitzungslicht, Companion): the device's own frame
// with the same bodies the pages under Settings show. Routes: <device>/<page id> (feature-pages.js).
import { t } from "../i18n.js";
import { h, makeScope } from "../ui.js";
import { FEATURE_PAGES } from "../feature-pages.js";
import { panel } from "./set-common.js";
import { mountEffects } from "../effects-panels.js";
import { sessionLighting } from "../session-panel.js";
import { mountCompanion } from "../companion-panel.js";
import { frame as emFrame } from "./em-common.js";
import { frame as mkFrame } from "./mk-common.js";
import { frame as e60Frame } from "./e60-common.js";
import { frame as mpFrame } from "./mp-common.js";
import { frame as dpFrame } from "./dp-common.js";

const NAMES = { everest_max: "Everest Max", everest60: "Everest 60", macropad: "MacroPad", displaypad: "DisplayPad", makalu: "Makalu" };
const FRAMES = { everest_max: emFrame, makalu: mkFrame, everest60: e60Frame, macropad: mpFrame, displaypad: dpFrame };

let scope = null;

export async function mount(el, ctx) {
  scope = makeScope();
  const [device, id] = ctx.path.split("/");
  const page = FEATURE_PAGES.find((p) => p.id === id);
  const fr = FRAMES[device](el, id, false);
  const main = fr.main;
  if (id !== "companion") {
    main.append(h("p", { class: "help", id: "dfp-note" }, t(id === "effects" ? "dfp_shared_note_fx" : "dfp_shared_note", { name: id === "session" && device === "displaypad" ? t("sl_dev_displaypad") : NAMES[device] }) + " ",
      h("a", { class: "syslink", href: page.gear }, t("dfp_all_devices"))));
  }
  if (id === "effects") {
    await mountEffects(main, scope, { device });
  } else if (id === "session") {
    const sl = sessionLighting(scope, { device });
    main.append(panel(t("sl_title"), sl.host));
    await sl.load();
  } else {
    await mountCompanion(main, scope);
  }
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
