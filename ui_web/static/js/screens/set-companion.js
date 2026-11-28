// Companion (Settings, gear page): the frame; the body is shared with the device pages.
import { makeScope } from "../ui.js";
import { frame } from "./set-common.js";
import { mountCompanion } from "../companion-panel.js";

let scope = null;

export async function mount(el) {
  scope = makeScope();
  const fr = frame(el, "companion", false);
  await mountCompanion(fr.main, scope);
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
