// Hold detection for a pad key: a touch held 500 ms without sliding opens the key's editor.
// No imports: the test runs this file in node.
//
//   const s = holdState();
//   s.down(x, y, t); s.move(x, y); s.fired(t) -> true once; s.up() -> "press" | "hold" | "none"
//   s.markHeld(): a contextmenu event arrived (Android fires one on a long press); the click that
//   follows is then a hold, and fired() stays false so the editor opens once.

export const HOLD_MS = 500;
export const HOLD_SLOP = 10;

export function holdState() {
  let x0 = 0, y0 = 0, at = 0;
  let moved = false, done = false, held = false;
  return {
    down(x, y, t) { x0 = x; y0 = y; at = t; moved = false; done = false; held = false; },
    move(x, y) {
      if (Math.hypot(x - x0, y - y0) >= HOLD_SLOP) moved = true;
    },
    fired(t) {
      if (done || moved || held || t - at < HOLD_MS) return false;
      done = true;
      return true;
    },
    markHeld() { held = true; },
    up() {
      if (held || done) return "hold";
      return moved ? "none" : "press";
    },
  };
}

// The phone pad page (remote.html) hands a hold to the full interface (/app) in sessionStorage:
// the key to open. The page that takes it removes it, and only a fresh request of its own kind counts.
export const EDIT_KEY = "bc-edit-key";
export const EDIT_MAX_AGE_MS = 30000;

/** JSON of a request: kind "pad" with {pad, key}, kind "dp" with {page, key}. */
export function editRequest(kind, fields, now) {
  return JSON.stringify({ kind, ...fields, at: now });
}

/** The request of this kind, or null when there is none, it is older than 30 s or it is broken.
 *  A request of this kind is always removed; one of another kind stays for its own page. */
export function takeEditRequest(storage, kind, now) {
  try {
    const raw = storage.getItem(EDIT_KEY);
    if (!raw) return null;
    const r = JSON.parse(raw);
    if (!r || r.kind !== kind) return null;
    storage.removeItem(EDIT_KEY);
    return now - r.at <= EDIT_MAX_AGE_MS ? r : null;
  } catch (e) {
    return null;
  }
}
