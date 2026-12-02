// The window is frameless, so it has no border to drag (#123). Eight thin handles along its edges and corners do it:
// a press on one follows the pointer and asks the window for its new place and size (bc.win.setGeometry); Python
// keeps it above the minimum size. Only for the application's own window, not for a phone or a browser.
import bc from "./bridge.js";

const EDGE = 5;       // px, the width of a side handle
const CORNER = 12;    // px, the square of a corner handle

// name: [cursor, left, top, width, height] in CSS
const HANDLES = {
  n: ["ns-resize", `${CORNER}px`, "0", `calc(100% - ${2 * CORNER}px)`, `${EDGE}px`],
  s: ["ns-resize", `${CORNER}px`, `calc(100% - ${EDGE}px)`, `calc(100% - ${2 * CORNER}px)`, `${EDGE}px`],
  w: ["ew-resize", "0", `${CORNER}px`, `${EDGE}px`, `calc(100% - ${2 * CORNER}px)`],
  e: ["ew-resize", `calc(100% - ${EDGE}px)`, `${CORNER}px`, `${EDGE}px`, `calc(100% - ${2 * CORNER}px)`],
  nw: ["nwse-resize", "0", "0", `${CORNER}px`, `${CORNER}px`],
  ne: ["nesw-resize", `calc(100% - ${CORNER}px)`, "0", `${CORNER}px`, `${CORNER}px`],
  sw: ["nesw-resize", "0", `calc(100% - ${CORNER}px)`, `${CORNER}px`, `${CORNER}px`],
  se: ["nwse-resize", `calc(100% - ${CORNER}px)`, `calc(100% - ${CORNER}px)`, `${CORNER}px`, `${CORNER}px`],
};

/** The new {x, y, w, h} when the edge `edge` is dragged by (dx, dy) from `start`. Pure, so a test can run it. */
export function dragged(edge, start, dx, dy, min = { w: 1100, h: 700 }) {
  let { x, y, w, h } = start;
  if (edge.includes("e")) w = start.w + dx;
  if (edge.includes("s")) h = start.h + dy;
  if (edge.includes("w")) { w = start.w - dx; x = start.x + start.w - Math.max(w, min.w); }
  if (edge.includes("n")) { h = start.h - dy; y = start.y + start.h - Math.max(h, min.h); }
  w = Math.max(w, min.w); h = Math.max(h, min.h);
  return { x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h) };
}

/** True when the window fills the screen's work area (maximised): there is no edge to drag then. The toolkit's own
 *  maximised events miss a window the window manager maximised, so Python asks the page (#127). */
export function filled() {
  return window.outerWidth >= screen.availWidth - 4 && window.outerHeight >= screen.availHeight - 4;
}

/** The window's place and size as the toolkit has them (Python): the page's own screenX is not that origin on a second
 *  or a scaled screen (#131). Only if Python does not answer, the page's guess. */
export async function windowStart() {
  let g = null;
  try { g = await bc.win.geometry(); } catch (err) { /* below */ }
  if (Array.isArray(g) && g.length === 4 && g.every(Number.isFinite)) return { x: g[0], y: g[1], w: g[2], h: g[3] };
  return { x: window.screenX, y: window.screenY, w: window.innerWidth, h: window.innerHeight };
}

export function startWindowResize() {
  // Only in the application's own window: the development server and the phone are browser tabs.
  Promise.resolve(bc.ready).then((name) => { if (name === "pywebview") build(); }).catch(() => {});
}

function build() {
  if (bc.remote || document.getElementById("win-resize")) return;
  const host = document.createElement("div");
  host.id = "win-resize";
  host.setAttribute("aria-hidden", "true");
  host.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:2147483000";
  for (const [edge, [cursor, left, top, width, height]] of Object.entries(HANDLES)) {
    const el = document.createElement("div");
    el.dataset.edge = edge;
    el.style.cssText = `position:absolute;pointer-events:auto;left:${left};top:${top};width:${width};height:${height};cursor:${cursor};-webkit-app-region:no-drag;touch-action:none`;
    el.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      const sx = e.screenX, sy = e.screenY;
      let start = null, last = null, pending = null, busy = false;
      const push = async () => {
        if (busy || !pending) return;
        busy = true;
        const g = pending; pending = null;
        try { await bc.win.setGeometry(g.x, g.y, g.w, g.h); } catch (err) { /* the window may be gone */ }
        busy = false;
        if (pending) push();
      };
      let done = false;
      const move = (ev) => {
        // The button is up but no pointerup came: with a bottom edge the window grows under the pointer and the
        // release was lost, so the handle went on resizing without a press. End it here.
        if (ev.buttons === 0) { up(); return; }
        last = ev;
        if (!start) return;
        pending = dragged(edge, start, ev.screenX - sx, ev.screenY - sy); push();
      };
      const up = () => {
        if (done) return;
        done = true;
        el.removeEventListener("pointermove", move);
        for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) el.removeEventListener(t, up);
        window.removeEventListener("pointerup", up, true);
        window.removeEventListener("blur", up);
        try { el.releasePointerCapture(e.pointerId); } catch (err) { /* already released */ }
      };
      el.setPointerCapture(e.pointerId);
      el.addEventListener("pointermove", move);
      for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) el.addEventListener(t, up);
      window.addEventListener("pointerup", up, true);     // a release that reaches the page but not the handle
      window.addEventListener("blur", up);                // the window lost the pointer (another window, a menu)
      windowStart().then((g) => { start = g; if (last) move(last); });
    });
    host.append(el);
  }
  document.body.append(host);
  let said = null;
  const follow = () => {
    const on = filled();
    host.style.display = on ? "none" : "";
    if (on !== said) { said = on; try { bc.win.reportMaximized(on); } catch (err) { /* no window */ } }
  };
  window.addEventListener("resize", follow);
  follow();
}
