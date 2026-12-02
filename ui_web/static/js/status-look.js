// The drawn look of a status key (B7): a coloured ring, a simple symbol and a label, in SVG. The
// same picture the DisplayPad gets (core/devices/displaypad/live.py render_status_key), on a
// 102 x 102 canvas, so a virtual pad's tile, the key form's preview and the pad look alike.
//
//   statusLook(kind, state, label) -> SVG element
//
// kind: mic_mute speaker_mute caps_lock num_lock obs_record obs_stream discord_mute discord_deaf.
// state: on (muted, recording, streaming, lock active), off, unavailable.

const NS = "http://www.w3.org/2000/svg";
const RED = "#eb4040", GREEN = "#46d278", GREY = "#6e7280", NEUTRAL = "#969cb0", BG = "#0c0e14";
const ALERT = ["mic_mute", "speaker_mute", "obs_record", "obs_stream", "discord_mute", "discord_deaf"];

export function statusColor(kind, state) {
  if (state !== "on" && state !== "off") return GREY;
  const alert = ALERT.includes(kind);
  if (state === "on") return alert ? RED : GREEN;
  return alert ? GREEN : NEUTRAL;
}

function el(name, attrs, ...kids) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
  for (const c of kids) e.append(c);
  return e;
}

/** An elliptical arc from angle a0 to a1 in degrees, clockwise from 3 o'clock (like PIL's arc). */
function arc(cx, cy, rx, ry, a0, a1, col, w = 3) {
  const p = (a) => [cx + rx * Math.cos((a * Math.PI) / 180), cy + ry * Math.sin((a * Math.PI) / 180)];
  const [x0, y0] = p(a0), [x1, y1] = p(a1);
  const large = (((a1 - a0) % 360) + 360) % 360 > 180 ? 1 : 0;
  return el("path", { d: `M${x0.toFixed(1)} ${y0.toFixed(1)} A${rx} ${ry} 0 ${large} 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`,
    fill: "none", stroke: col, "stroke-width": w });
}

function symbol(kind, col, slash) {
  const g = el("g");
  const fill = { fill: col };
  if (kind === "mic_mute" || kind === "discord_mute") {
    g.append(el("rect", { x: 45, y: 27, width: 12, height: 20, rx: 6, ...fill }),
      arc(51, 45, 12, 11, 0, 180, col), el("line", { x1: 51, y1: 56, x2: 51, y2: 60, stroke: col, "stroke-width": 3 }));
  } else if (kind === "discord_deaf") {
    // a headset: the band over two ear cups
    g.append(arc(51, 42, 15, 15, 180, 360, col, 4),
      el("rect", { x: 33, y: 42, width: 9, height: 14, rx: 3, ...fill }), el("rect", { x: 60, y: 42, width: 9, height: 14, rx: 3, ...fill }));
  } else if (kind === "speaker_mute") {
    g.append(el("polygon", { points: "34,37 42,37 52,29 52,55 42,47 34,47", ...fill }));
    if (!slash) g.append(arc(56, 42, 6, 9, -55, 55, col), arc(61, 42, 8, 14, -55, 55, col));
  } else if (kind === "caps_lock") {
    g.append(el("polygon", { points: "51,27 66,43 58,43 58,51 44,51 44,43 36,43", ...fill }),
      el("rect", { x: 44, y: 55, width: 14, height: 4, ...fill }));
  } else if (kind === "num_lock") {
    const tx = el("text", { x: 51, y: 54, "text-anchor": "middle", "font-size": 36, "font-weight": 700,
      "font-family": "DejaVu Sans, sans-serif", ...fill });
    tx.textContent = "1";
    g.append(tx);
  } else if (kind === "obs_record") {
    g.append(el("circle", { cx: 51, cy: 42, r: 12, ...fill }));
  } else if (kind === "obs_stream") {
    g.append(el("circle", { cx: 51, cy: 42, r: 5, ...fill }));
    for (const r of [13, 21]) g.append(arc(51, 42, r, r, -45, 45, col), arc(51, 42, r, r, 135, 225, col));
  }
  if (slash) g.append(el("line", { x1: 33, y1: 24, x2: 69, y2: 60, stroke: col, "stroke-width": 5 }));
  return g;
}

export function statusLook(kind, state, label) {
  const col = statusColor(kind, state);
  const svg = el("svg", { viewBox: "0 0 102 102", width: "100%", height: "100%", "aria-hidden": "true" });
  svg.style.cssText = "display:block;position:absolute;inset:0";
  const lab = el("text", { x: 51, y: 95, "text-anchor": "middle", "font-size": 15, "font-weight": 700,
    "font-family": "DejaVu Sans, sans-serif", fill: state === "unavailable" ? "#969cb0" : "#fff" });
  lab.textContent = label || "";
  svg.append(el("rect", { width: 102, height: 102, fill: BG }),
    el("circle", { cx: 51, cy: 42, r: 28.5, fill: "none", stroke: col, "stroke-width": 5 }),
    symbol(kind, col, state === "on" && ["mic_mute", "speaker_mute", "discord_mute", "discord_deaf"].includes(kind)), lab);
  return svg;
}
