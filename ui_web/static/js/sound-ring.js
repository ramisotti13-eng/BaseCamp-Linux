// THE progress ring of a key (a playing sound or a running step list, core/key_ring.py): the same ring the DisplayPad draws on its own
// key (core/devices/displaypad/live.py draw_progress_ring), drawn as an SVG on the pad views.
//
//   soundRing(frac) -> SVGElement   a grey track and a white arc from 12 o'clock clockwise;
//                                   frac null = the whole ring (the sound's length is unknown)
//   setRing(face, frac, active)     puts the ring on `face` (a key's picture box, position:
//                                   relative or absolute), replaces it, or removes it when
//                                   `active` is false
const NS = "http://www.w3.org/2000/svg";

function el(name, attrs) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  return e;
}

export function soundRing(frac) {
  const svg = el("svg", { viewBox: "0 0 102 102", class: "sndring", "aria-hidden": "true", focusable: "false" });
  // the ring is 4 px wide with its outer edge 5 px inside the 102 px tile: radius 44 around the middle
  svg.append(el("circle", { class: "sndtrack", cx: 51, cy: 51, r: 44, fill: "none", "stroke-width": 4 }));
  const f = frac == null ? 1 : Math.max(0, Math.min(1, Number(frac) || 0));
  if (f > 0) {
    svg.append(el("circle", {
      class: "sndarc", cx: 51, cy: 51, r: 44, fill: "none", "stroke-width": 4, pathLength: 100,
      "stroke-dasharray": `${f * 100} 100`, transform: "rotate(-90 51 51)",
    }));
  }
  return svg;
}

export function setRing(face, frac, active) {
  if (!face) return;
  for (const old of face.querySelectorAll(":scope > .sndring")) old.remove();
  if (active) face.append(soundRing(frac));
}
