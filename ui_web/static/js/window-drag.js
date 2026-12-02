// The top bar moves the window (frameless). pywebview's own drag-region script sets the window to
// (pointer screenX - clientX), which is Chromium's idea of the screen: on a second screen to the left or a scaled
// screen that is not the toolkit's origin, so the window only moved up and down and snapped (#131). This moves it
// by how far the pointer went, from the place Python reports. Only once Python answers; until then (and in a browser)
// the pywebview drag region stays as it was.
import bc from "./bridge.js";
import { filled, windowStart } from "./window-resize.js";

const INTERACTIVE = "button, a, input, select, textarea, [role=button]";

export function startWindowDrag() {
  Promise.resolve(bc.ready).then((name) => { if (name === "pywebview") install(); }).catch(() => {});
}

async function install() {
  const bar = document.getElementById("topbar");
  if (bc.remote || !bar) return;
  let probe = null;
  try { probe = await bc.win.geometry(); } catch (err) { /* below */ }
  if (!Array.isArray(probe)) return;           // no answer: the old drag region keeps working
  bar.classList.remove("pywebview-drag-region");
  bar.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target.closest(INTERACTIVE) || filled()) return;
    const sx = e.screenX, sy = e.screenY;
    let start = null, last = null, pending = null, busy = false;
    const push = async () => {
      if (busy || !pending) return;
      busy = true;
      const p = pending; pending = null;
      try { await bc.win.move(p.x, p.y); } catch (err) { /* the window may be gone */ }
      busy = false;
      if (pending) push();
    };
    let done = false;
    const move = (ev) => {
      if (ev.buttons === 0) { up(); return; }       // released without a pointerup reaching us: stop following
      last = ev;
      if (!start) return;
      pending = { x: Math.round(start.x + ev.screenX - sx), y: Math.round(start.y + ev.screenY - sy) };
      push();
    };
    const up = () => {
      if (done) return;
      done = true;
      bar.removeEventListener("pointermove", move);
      for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) bar.removeEventListener(t, up);
      window.removeEventListener("pointerup", up, true);
      window.removeEventListener("blur", up);
    };
    try { bar.setPointerCapture(e.pointerId); } catch (err) { /* synthetic */ }
    bar.addEventListener("pointermove", move);
    for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) bar.addEventListener(t, up);
    window.addEventListener("pointerup", up, true);
    window.addEventListener("blur", up);
    windowStart().then((g) => { start = g; if (last) move(last); });
  });
}
