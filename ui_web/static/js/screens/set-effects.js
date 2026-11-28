// Lighting effects (Settings, gear page): the frame; the body is shared with the device pages.
import { makeScope } from "../ui.js";
import { frame } from "./set-common.js";
import { mountEffects } from "../effects-panels.js";

let scope = null;

export async function mount(el) {
  scope = makeScope();
  const fr = frame(el, "effects", false);
  await mountEffects(fr.main, scope);
}

export function unmount() { if (scope) scope.dispose(); scope = null; }
