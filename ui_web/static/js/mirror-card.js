// The "Window on the pad" card of the DisplayPad settings (core/mirror/service.py): show one window or a screen
// region across the DisplayPad's keys. PC only: the desktop's picker (Linux) or our own list (Windows) appears on
// the PC. Follows the service's state event; while a region is being picked it shows the newest source picture
// with a box to drag and resize (kept 10:3 like the pad when ticked).
import bc from "./bridge.js";
import { t } from "./i18n.js";
import { h, clear, toast } from "./ui.js";

const FPS = [2, 5, 10];
const DISTROS = ["fedora", "debian", "arch", "opensuse"];
const PREVIEW_MS = 1000;
const ASPECT = 10 / 3;

/** Does a box (display pixels, x y w h) fit the picture's size; with `lock` shaped 10:3, grown from its top left. */
export function fitBox(box, bounds, lock) {
  let { x, y, w, h: hh } = box;
  w = Math.max(16, w);
  hh = Math.max(16, hh);
  if (lock) hh = w / ASPECT;
  if (x < 0) x = 0;
  if (y < 0) y = 0;
  if (x + w > bounds.w) { w = bounds.w - x; if (lock) hh = w / ASPECT; }
  if (y + hh > bounds.h) { hh = bounds.h - y; if (lock) w = hh * ASPECT; }
  return { x, y, w: Math.max(16, w), h: Math.max(16, hh) };
}

export function mirrorCard(scope) {
  let st = null;
  let sources = null;
  let fps = 10;
  let keepAspect = true;
  let box = null;
  let drag = null;
  let timer = null;

  const stateLine = h("div", { class: "nethelp", "aria-live": "polite" });
  const why = h("div", { class: "nethelp", hidden: true });
  const btnWindow = h("button", { class: "btn", type: "button" }, t("mir_window"));
  const btnRegion = h("button", { class: "btn", type: "button" }, t("mir_region"));
  const btnRestart = h("button", { class: "btn", type: "button" }, t("mir_restart"));
  const btnStop = h("button", { class: "btn", type: "button" }, t("mir_stop"));
  const fpsSel = h("select", { class: "field", "aria-label": t("mir_fps"), id: "mir-fps" },
    FPS.map((f) => h("option", { value: String(f) }, String(f))));
  fpsSel.value = String(fps);
  const winSel = h("select", { class: "field", "aria-label": t("mir_pick_window") });
  const monSel = h("select", { class: "field", "aria-label": t("mir_monitor") });
  const winRow = h("div", { class: "netfield", hidden: true }, h("span", { class: "lab" }, t("mir_pick_window")), winSel,
    h("span", { class: "lab" }, t("mir_monitor")), monSel);
  const img = h("img", { class: "mirror-img", alt: "", draggable: "false" });
  const boxEl = h("div", { class: "mirror-box" }, h("span", { class: "mirror-grip" }));
  const keep = h("input", { type: "checkbox" });
  keep.checked = keepAspect;
  const use = h("button", { class: "btn", type: "button" }, t("mir_use_region"));
  const stage = h("div", { class: "mirror-stage" }, img, boxEl);
  const picker = h("div", { class: "mirror-pick", hidden: true }, stage,
    h("div", { class: "inline-row" }, h("label", { class: "check" }, keep, h("span", null, t("mir_keep_aspect"))), use));
  const el = h("div", { class: "panel", id: "mirror-card" },
    h("div", { class: "head" }, h("span", { class: "acc" }), h("h2", { class: "t h", style: "margin:0;font-weight:400" }, t("mir_title"))),
    h("div", { class: "neted" },
      h("div", { class: "inline-row mirror-btns" }, btnWindow, btnRegion, btnRestart, btnStop),
      h("div", { class: "netfield mirror-fps" }, h("label", { class: "lab", for: "mir-fps" }, t("mir_fps")), fpsSel),
      winRow, stateLine, why, picker, h("p", { class: "nethelp" }, t("mir_help"))));

  const toastError = (r) => { if (r && !r.ok && r.code !== "cancelled") toast(t("ui_error", { err: r.error }), "err"); };

  function installLines(m, install) {
    const out = [h("div", null, t("mir_why_no_gstreamer") + " ", h("code", null, (m || []).join(", ")))];
    for (const d of DISTROS) if (install && install[d]) out.push(h("div", null, t(`mir_install_${d}`) + ": ", h("code", null, install[d])));
    return out;
  }

  function draw() {
    const s = st || {};
    const running = !!s.running;
    const isWin = !!(sources && sources.windows);
    stateLine.textContent = running ? t("mir_running") : s.reason ? t(`mir_reason_${s.reason}`) : t("mir_stopped");
    clear(why);
    why.hidden = true;
    if (!running && s.why && s.why !== "off") {
      why.hidden = false;
      if (s.why === "no_gstreamer") why.append(...installLines(s.missing, s.install));
      else why.textContent = t(`mir_why_${s.why}`);
    }
    const ok = !!s.available;
    btnWindow.disabled = !ok || (isWin && !winSel.value);
    btnRegion.disabled = !ok && !(running && s.kind === "region");
    btnRestart.hidden = !(s.can_restore && !running);
    btnRestart.disabled = !ok;
    btnStop.hidden = !running;
    winRow.hidden = !isWin || running;
    // Once a region is set the stream is the cropped 800 x 240 picture: the picker would scale a drag by the
    // whole monitor. It is off then; the Region button clears the region and brings the full preview back.
    picking(running && s.kind === "region" && !s.region);
  }

  function picking(on) {
    picker.hidden = !on;
    if (!on) { stopPoll(); box = null; return; }
    if (!timer) poll();
  }

  function stopPoll() { if (timer) { clearTimeout(timer); timer = null; } }

  async function poll() {
    timer = null;
    if (!el.isConnected && timer === null && picker.hidden) return;
    const r = await bc.call("mirror.preview").catch(() => null);
    if (r && r.ok && r.image && !drag) img.src = r.image;
    if (!picker.hidden) timer = setTimeout(poll, PREVIEW_MS);
  }

  function show() {
    if (!box) { boxEl.hidden = true; return; }
    boxEl.hidden = false;
    boxEl.style.left = box.x + "px";
    boxEl.style.top = box.y + "px";
    boxEl.style.width = box.w + "px";
    boxEl.style.height = box.h + "px";
  }
  const bounds = () => ({ w: img.clientWidth || 1, h: img.clientHeight || 1 });
  const local = (e) => { const r = stage.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };

  stage.addEventListener("pointerdown", (e) => {
    if (e.button !== undefined && e.button !== 0) return;
    const p = local(e);
    const grip = e.target === boxEl.firstChild;
    if (box && grip) drag = { kind: "size", ox: p.x, oy: p.y, start: { ...box } };
    else if (box && e.target === boxEl) drag = { kind: "move", ox: p.x, oy: p.y, start: { ...box } };
    else { drag = { kind: "new", ox: p.x, oy: p.y, start: null }; box = fitBox({ x: p.x, y: p.y, w: 16, h: 16 }, bounds(), keep.checked); }
    stage.setPointerCapture && e.pointerId !== undefined && stage.setPointerCapture(e.pointerId);
    e.preventDefault();
    show();
  });
  stage.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const p = local(e);
    const b = bounds();
    if (drag.kind === "move") {
      const nx = Math.max(0, Math.min(b.w - drag.start.w, drag.start.x + p.x - drag.ox));
      const ny = Math.max(0, Math.min(b.h - drag.start.h, drag.start.y + p.y - drag.oy));
      box = { ...drag.start, x: nx, y: ny };
    } else if (drag.kind === "size") {
      box = fitBox({ x: drag.start.x, y: drag.start.y, w: drag.start.w + p.x - drag.ox, h: drag.start.h + p.y - drag.oy }, b, keep.checked);
    } else {
      box = fitBox({ x: Math.min(drag.ox, p.x), y: Math.min(drag.oy, p.y), w: Math.abs(p.x - drag.ox), h: Math.abs(p.y - drag.oy) }, b, keep.checked);
    }
    show();
  });
  const end = () => { drag = null; };
  stage.addEventListener("pointerup", end);
  stage.addEventListener("pointercancel", end);
  keep.addEventListener("change", () => { keepAspect = keep.checked; if (box) { box = fitBox(box, bounds(), keepAspect); show(); } });

  use.addEventListener("click", async () => {
    if (!box || !st || !st.size) return;
    const b = bounds();
    const fx = st.size[0] / b.w, fy = st.size[1] / b.h;
    const rect = [Math.round(box.x * fx), Math.round(box.y * fy), Math.round(box.w * fx), Math.round(box.h * fy)];
    const r = await bc.call("mirror.set_region", { rect, lock: keep.checked });
    toastError(r);
    if (r && r.ok) take(r);
  });

  function take(r) {
    if (!r) return;
    const { ok, ...s } = r;
    if (ok === false) return;
    st = { ...(st || {}), ...s };
    draw();
  }

  async function begin(kind, params) {
    const r = await bc.call("mirror.start", { kind, fps, ...params });
    toastError(r);
    if (r && r.ok) take(r);
    else refresh();
  }

  btnWindow.addEventListener("click", () => {
    if (sources && sources.windows) begin("window", { hwnd: Number(winSel.value) });
    else begin("window", {});
  });
  btnRegion.addEventListener("click", async () => {
    if (st && st.running && st.kind === "region") {
      box = null;
      const r = await bc.call("mirror.set_region", { rect: null, lock: keep.checked });
      toastError(r);
      if (r && r.ok) take(r);
      return;
    }
    if (sources && sources.windows) begin("region", { monitor: Number(monSel.value || 0) });
    else begin("region", {});
  });
  btnRestart.addEventListener("click", () => begin((st && st.kind) || "window", { restore: true }));
  btnStop.addEventListener("click", async () => { const r = await bc.call("mirror.stop"); toastError(r); if (r && r.ok) take(r); });
  fpsSel.addEventListener("change", () => { fps = Number(fpsSel.value) || 10; });

  async function loadSources() {
    const r = await bc.call("mirror.sources").catch(() => null);
    if (!r || !r.ok || !Array.isArray(r.windows)) { sources = r && r.ok ? r : null; return; }
    sources = r;
    clear(winSel);
    for (const w of r.windows) winSel.append(h("option", { value: String(w.hwnd) }, `${w.title} (${w.size[0]} x ${w.size[1]})`));
    clear(monSel);
    for (const m of r.monitors || []) monSel.append(h("option", { value: String(m.index) }, `${m.index + 1}: ${m.rect[2]} x ${m.rect[3]}${m.primary ? " *" : ""}`));
  }
  async function refresh() {
    const r = await bc.call("mirror.state").catch(() => null);
    if (r && r.ok) take(r);
  }

  const off = bc.on("mirror.state", (_t, p) => take(p));
  if (scope && scope.add) scope.add(() => { off(); stopPoll(); });
  draw();
  loadSources().then(refresh);
  return el;
}
