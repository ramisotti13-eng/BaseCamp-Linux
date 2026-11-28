// The drawn look of a clock key and a PC info key on a virtual pad (C4), in SVG on a 102 x 102
// canvas, like the DisplayPad's (core/devices/displaypad/live.py render_clock_key, render_pc_info_key):
// the core sends text, the tile draws it.
//
//   liveLook(extra, text, state) -> SVG element, or null for a kind it does not draw
//
// extra: {kind: "clock", style: "digital"|"analog", sub: date}, {kind: "pc_info", sub: label,
// pct: 0..100 | null} or {kind: "spotify", sub: artist, cover: JPEG data URL or ""} (the song info key
// of core/spotify_keys.py; text is the title, state "on" while Spotify runs). text: "14:05", "2:05:09 PM", "14:05:09" (analog), "42%", "1.2 MB/s", "-".

const NS = "http://www.w3.org/2000/svg";
const BG = "#0c0e14", FG = "#fff", DIM = "#969cb0", ACCENT = "#0038e2", TRACK = "#2c303e", AMPM = "#6e96ff";
const FONT = "DejaVu Sans, sans-serif";

function el(name, attrs, ...kids) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
  for (const c of kids) e.append(c);
  return e;
}

function label(x, y, size, fill, text, weight = 700) {
  const t = el("text", { x, y, "text-anchor": "middle", "dominant-baseline": "central", "font-size": size,
    "font-weight": weight, "font-family": FONT, fill });
  t.textContent = text;
  return t;
}

/** The largest font size (at most `max`) at which `text` fits `width` of the 102 canvas. */
export function fitSize(text, width, max) {
  return Math.max(10, Math.min(max, Math.floor(width / (Math.max(1, String(text).length) * 0.64))));
}

function canvas() {
  const svg = el("svg", { viewBox: "0 0 102 102", width: "100%", height: "100%", "aria-hidden": "true" });
  svg.style.cssText = "display:block;position:absolute;inset:0";
  svg.append(el("rect", { width: 102, height: 102, fill: BG }));
  return svg;
}

function analog(svg, text) {
  const [hh, mm, ss] = String(text).split(":").map((x) => parseInt(x, 10) || 0);
  const cx = 51, cy = 51, r = 46;
  const pt = (deg, len) => [cx + len * Math.sin((deg * Math.PI) / 180), cy - len * Math.cos((deg * Math.PI) / 180)];
  svg.append(el("circle", { cx, cy, r, fill: "#14161e", stroke: "#505668", "stroke-width": 2 }));
  for (let i = 0; i < 12; i++) {
    const q = i % 3 === 0;
    const [x0, y0] = pt(i * 30, r - (q ? 11 : 7)), [x1, y1] = pt(i * 30, r - 3);
    svg.append(el("line", { x1: x0, y1: y0, x2: x1, y2: y1, stroke: q ? FG : DIM, "stroke-width": q ? 3 : 2 }));
  }
  const sec = ss === undefined ? 0 : ss;
  const minute = mm + sec / 60, hour = (hh % 12) + minute / 60;
  const hand = (deg, len, w, col = FG, tail = 0) => {
    const [x1, y1] = pt(deg, len), [x0, y0] = tail ? pt(deg + 180, tail) : [cx, cy];
    svg.append(el("line", { x1: x0, y1: y0, x2: x1, y2: y1, stroke: col, "stroke-width": w, "stroke-linecap": "round" }));
  };
  hand(hour * 30, r * 0.52, 5);
  hand(minute * 6, r * 0.8, 3);
  if (String(text).split(":").length > 2) hand(sec * 6, r * 0.86, 1.6, "#fd9d02", r * 0.18);
  svg.append(el("circle", { cx, cy, r: 3, fill: FG }));
}

function clock(svg, text, extra) {
  if (extra.style === "analog") return analog(svg, text);
  const m = /^(.*?)\s*(AM|PM)$/.exec(text);
  const main = m ? m[1] : text;
  svg.append(label(51, m ? 40 : 44, fitSize(main, 94, 38), FG, main, 600));
  if (m) svg.append(label(51, 66, 15, AMPM, m[2]));
  svg.append(label(51, 88, 12, DIM, extra.sub || "", 400));
}

function pcInfo(svg, text, state, extra) {
  svg.append(label(51, 15, 15, DIM, extra.sub || "", 700));
  if (state === "unavailable" || text === "-") {
    svg.append(label(51, 52, 34, FG, "–", 700));
    return;
  }
  const m = /^(\S+)\s+(\S+)$/.exec(text);          // "1.2 MB/s": a rate with its unit
  if (m) {
    svg.append(label(51, 50, fitSize(m[1], 92, 36), FG, m[1], 700), label(51, 80, 14, DIM, m[2], 400));
    return;
  }
  svg.append(label(51, 50, fitSize(text, 92, 36), FG, text, 700));
  if (typeof extra.pct === "number") {
    svg.append(el("rect", { x: 12, y: 78, width: 78, height: 8, fill: TRACK }),
      el("rect", { x: 12, y: 78, width: Math.round((78 * Math.max(0, Math.min(100, extra.pct))) / 100), height: 8, fill: ACCENT }));
  }
}

const SP_GREEN = "#1db954", SP_GREY = "#464c5c";

/** `text` broken at spaces into at most `maxLines` lines of `maxChars`; a long word is cut, a long text ends in "...". */
export function wrapWords(text, maxChars, maxLines) {
  const lines = [];
  let cur = "";
  for (let w of String(text || "").split(/\s+/).filter(Boolean)) {
    if ((cur ? cur.length + 1 : 0) + w.length <= maxChars) { cur = cur ? cur + " " + w : w; continue; }
    if (cur) { lines.push(cur); cur = ""; }
    while (w.length > maxChars) { lines.push(w.slice(0, maxChars)); w = w.slice(maxChars); }
    cur = w;
  }
  if (cur) lines.push(cur);
  if (lines.length > maxLines) {
    lines.length = maxLines;
    const last = lines[maxLines - 1];
    lines[maxLines - 1] = (last.length + 3 > maxChars ? last.slice(0, maxChars - 3) : last) + "...";
  }
  return lines;
}

function spotify(svg, text, state, extra) {
  const up = state === "on";
  const cover = up && typeof extra.cover === "string" && extra.cover.startsWith("data:image/jpeg;base64,") ? extra.cover : "";
  if (cover) {
    svg.append(el("image", { href: cover, x: 0, y: 0, width: 102, height: 102, preserveAspectRatio: "xMidYMid slice" }),
      el("rect", { width: 102, height: 102, fill: "#000", "fill-opacity": 0.55 }));
  }
  if (!up) {
    svg.append(el("circle", { cx: 42, cy: 46, r: 9.5, fill: SP_GREY }), el("rect", { x: 48, y: 14, width: 6, height: 32, fill: SP_GREY }),
      el("polygon", { points: "53,14 68,20 68,28 53,22", fill: SP_GREY }), label(51, 78, 15, DIM, "Spotify"));
    return;
  }
  const lines = wrapWords(text, 11, 2), art = wrapWords(extra.sub, 13, 1);
  let y = 96 - (lines.length * 17 + (art.length ? 15 : 0));
  for (const l of lines) { svg.append(label(51, y + 8, 14, FG, l, 600)); y += 17; }
  for (const l of art) svg.append(label(51, y + 7, 12, SP_GREEN, l, 600));
}

export function liveLook(extra, text, state) {
  if (!extra || (extra.kind !== "clock" && extra.kind !== "pc_info" && extra.kind !== "spotify")) return null;
  const svg = canvas();
  if (extra.kind === "clock") clock(svg, String(text || ""), extra);
  else if (extra.kind === "spotify") spotify(svg, String(text || ""), state, extra);
  else pcInfo(svg, String(text || ""), state, extra);
  return svg;
}
