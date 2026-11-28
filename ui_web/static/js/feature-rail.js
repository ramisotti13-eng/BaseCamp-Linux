// The rail items of the optional features' device pages (feature-pages.js): one link per page whose feature
// is on, at the end of a device's rail. Follows Settings > Features while it is on screen.
import bc from "./bridge.js";
import { t } from "./i18n.js";
import * as features from "./features.js";
import { h, icon, clear } from "./ui.js";
import { pagesFor, pageAllowed } from "./feature-pages.js";

/** The links for `device`; `active` is the id of the page being shown. */
export function railItems(device, active) {
  const box = h("span", { style: "display:contents", class: "rail-feat" });
  const draw = () => {
    clear(box);
    const isOn = (f) => features.state() !== null && features.on(f);
    const allowed = (p) => pageAllowed(p, !!bc.remote, bc.rights);
    for (const p of pagesFor(device, isOn, allowed)) {
      box.append(h("a", { href: "#/" + device + "/" + p.id, class: active === p.id ? "on" : "", "aria-current": active === p.id ? "page" : null },
        icon(p.icon), p.id === "companion" ? "Companion" : t(p.labelKey)));
    }
  };
  draw();
  const off = features.onChange(() => { if (box.isConnected) draw(); else off(); });
  return box;
}
