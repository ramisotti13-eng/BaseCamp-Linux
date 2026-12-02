// One copied key (plan beyond K2, phase 1 item 3): its action (with the double press, hold, release,
// repeat, the steps and the states), its picture and its text, for pasting on another key of the
// DisplayPad or a virtual pad. Kept in this window only, gone when it closes.
//
//   copyKey({kind: "dp"|"vpad", action, image, text})   kind says whose text format it is
//   clip() -> the copied key or null;   onClip(fn) -> unsubscribe
//   pasteAction(c, kind) -> the action to store, or {error: key} when it cannot go there

let current = null;
const subs = new Set();

const clone = (v) => (v == null ? v : JSON.parse(JSON.stringify(v)));

export function copyKey(key) {
  current = { kind: key.kind, action: clone(key.action) || { type: "none", action: "" },
    image: typeof key.image === "string" ? key.image : null, text: clone(key.text) };
  subs.forEach((fn) => fn(current));
}

export const clip = () => current;

export function onClip(fn) { subs.add(fn); return () => subs.delete(fn); }

/** The action to paste on a key of `kind`: a page key only on the same kind of pad (a page of the DisplayPad
 *  is not a page of a virtual pad), the rest as it is. */
export function pasteAction(c, kind) {
  if (!c) return { error: "key_clip_empty" };
  const a = clone(c.action) || { type: "none", action: "" };
  // a page step anywhere in the key: its own type, the double press, hold, release, the steps, the states' steps and a menu's items
  const pageIn = (x, depth = 0) => {
    if (!x || typeof x !== "object" || depth > 6) return false;
    if (x.type === "page") return true;
    return [x.double, x.hold, x.release, x.toggle, ...(Array.isArray(x.actions) ? x.actions : []), ...(Array.isArray(x.states) ? x.states : []),
      ...(x.menu && Array.isArray(x.menu.items) ? x.menu.items : [])]
      .some((c) => pageIn(c, depth + 1));
  };
  if (c.kind !== kind && pageIn(a)) return { error: "key_clip_page_other" };
  if (kind !== "dp") { delete a.hold; delete a.release; delete a.repeat; }   // the DisplayPad's alone so far
  return { action: a };
}
