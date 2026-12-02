"""Pop-up menu keys: the data rules, the layout and the MenuHost.

A key of type "popup" opens up to 11 items on the keys around it. This module
holds what every pad shares: the cleaning of a key's `menu` dict, the
nearest-first placement of the items on the grid, the templates the editor
offers, and MenuHost, which keeps one open menu per pad, routes presses to it
and closes it on a choice or after a time. No PIL and no device code; the pad
services draw the tiles themselves.

A key index is row * stride + col; `rows` and `cols` are the grid of the
device (DisplayPad 2 x 6 with stride 6, a virtual pad rows x cols with the
stride of the widest pad).
"""
import logging
import threading

from core import key_steps
from core.key_steps import StepError

log = logging.getLogger("basecamp.core.key_menu")

MAX_ITEMS = 11
TIMEOUT_DEFAULT_S = 8
TIMEOUT_MAX_S = 60
PLACES = ("nearest", "fixed")
MAX_TEXT = 40
CLOSE_REASONS = ("key", "choice", "timeout", "page", "edited", "lock", "dark", "given", "gone", "stop")


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


# ── Rules ────────────────────────────────────────────────────────────────────

def _clean_item(item, strict):
    """One item as stored, or None for a lenient item that is not one."""
    if not isinstance(item, dict) or not isinstance(item.get("type"), str):
        if strict:
            raise StepError("bad_menu", "an item needs a type")
        return None
    t = item["type"]
    if t == "popup":
        if strict:
            raise StepError("nested_menu", "a menu cannot open another menu")
        t = "none"
    if t == "countdown":
        # a countdown fires from the keys of the pages (core/livekeys), not from a menu that may never open
        if strict:
            raise StepError("menu_countdown", "a countdown cannot be a menu item")
        t = "none"
    a = item.get("action", "")
    out = {"type": t, "action": a if isinstance(a, str) else ""}
    if item.get("target") is not None:
        out["target"] = item["target"]
    acts = key_steps.clean_steps(item.get("actions"), strict=strict)
    if acts:
        out["actions"] = acts
    img = item.get("image")
    if isinstance(img, str) and img:
        out["image"] = img
    text = item.get("text")
    if text is not None and not isinstance(text, str):
        if strict:
            raise StepError("bad_text", "text must be a string")
        text = None
    if text:
        out["text"] = text[:MAX_TEXT]
    if "slot" in item and item["slot"] is not None:
        s = item["slot"]
        if _is_int(s) and s >= 0:
            out["slot"] = s
        elif strict:
            raise StepError("bad_slot", "slot must be a key index")
    return out


def clean_menu(menu, *, strict):
    """The menu as stored, always the full shape {items, place,
    close_on_choice, timeout_s}. strict raises StepError (bad_menu,
    too_many_items, nested_menu, menu_countdown, bad_timeout, bad_slot, bad_text and the step
    codes of an item's actions); lenient cuts, clamps and falls back to the
    defaults (files may hold anything)."""
    if menu is None or menu == {}:
        menu = {}
    if not isinstance(menu, dict):
        if strict:
            raise StepError("bad_menu", "a menu is a dict")
        menu = {}
    raw = menu.get("items")
    if raw is None:
        raw = []
    if not isinstance(raw, (list, tuple)):
        if strict:
            raise StepError("bad_menu", "items must be a list")
        raw = []
    if len(raw) > MAX_ITEMS:
        if strict:
            raise StepError("too_many_items", "at most %d items" % MAX_ITEMS)
        raw = raw[:MAX_ITEMS]
    items, used = [], set()
    for r in raw:
        it = _clean_item(r, strict)
        if it is None:
            continue
        if "slot" in it:
            if it["slot"] in used:
                if strict:
                    raise StepError("bad_slot", "two items on one key")
                del it["slot"]
            else:
                used.add(it["slot"])
        items.append(it)
    place = menu.get("place", "nearest")
    if place not in PLACES:
        if strict and "place" in menu:
            raise StepError("bad_menu", "place is nearest or fixed")
        place = "nearest"
    close = menu.get("close_on_choice", True)
    if not isinstance(close, bool):
        if strict:
            raise StepError("bad_menu", "close_on_choice is a boolean")
        close = True
    timeout = menu.get("timeout_s", TIMEOUT_DEFAULT_S)
    if not _is_int(timeout) or not 0 <= timeout <= TIMEOUT_MAX_S:
        if strict:
            raise StepError("bad_timeout", "timeout_s is 0..%d" % TIMEOUT_MAX_S)
        timeout = TIMEOUT_DEFAULT_S
    return {"items": items, "place": place, "close_on_choice": close, "timeout_s": timeout}


def keeps_open(item):
    """An item that draws itself (a live type, a Spotify song info): a press on
    it never closes the menu."""
    from core.devices.displaypad.actions import LIVE_TYPES
    from core.spotify_keys import is_song_info
    if not isinstance(item, dict):
        return False
    t = item.get("type")
    return t in LIVE_TYPES or (t == "spotify" and is_song_info(item.get("action")))


# ── Layout ───────────────────────────────────────────────────────────────────

def nearest_order(menu_idx, rows, cols, stride):
    """Every key of the grid but the menu key, nearest first. The order is
    (Chebyshev distance, same column, then same row, then the rest; Manhattan
    distance; above before below; left before right)."""
    mr, mc = divmod(menu_idx, stride)
    keys = []
    for r in range(rows):
        for c in range(cols):
            idx = r * stride + c
            if idx == menu_idx:
                continue
            dr, dc = r - mr, c - mc
            kind = 0 if dc == 0 else (1 if dr == 0 else 2)
            keys.append(((max(abs(dr), abs(dc)), kind, abs(dr) + abs(dc), dr, dc), idx))
    keys.sort()
    return [idx for _, idx in keys]


def layout(menu_idx, menu, rows, cols, stride):
    """{key index: item index} for a cleaned menu. Items that do not fit are
    not shown."""
    items = menu.get("items") or []
    order = nearest_order(menu_idx, rows, cols, stride)
    out = {}
    pending = []
    if menu.get("place") == "fixed":
        free = set(order)
        for n, it in enumerate(items):
            s = it.get("slot") if isinstance(it, dict) else None
            if _is_int(s) and s in free and s not in out:
                out[s] = n
            else:
                pending.append(n)
    else:
        pending = list(range(len(items)))
    rest = [k for k in order if k not in out]
    for n, k in zip(pending, rest):
        out[k] = n
    return out


# ── The host ─────────────────────────────────────────────────────────────────

class OpenMenu:
    """A menu that is open: where, what and which key shows which item."""

    def __init__(self, page, key, menu, slots, serial, opts):
        self.page = page
        self.key = key
        self.menu = menu
        self.slots = slots
        self.serial = serial
        self.opts = opts


class MenuHost:
    """One open menu at most. Everything runs on the scheduler's thread, as
    the pad service does; `on_open(m)`, `on_close(m, reason)` and
    `run_item(m, idx, item_index, item)` are the owner's."""

    def __init__(self, scheduler, *, on_open, on_close, run_item, rows, cols, stride):
        self.scheduler = scheduler
        self.on_open = on_open
        self.on_close = on_close
        self.run_item = run_item
        self.rows, self.cols, self.stride = rows, cols, stride
        self.current = None
        self._serial = 0
        self._timer = None
        self._lock = threading.RLock()

    @property
    def is_open(self):
        return self.current is not None

    def set_geometry(self, rows, cols, stride):
        self.rows, self.cols, self.stride = rows, cols, stride

    def item_at(self, idx):
        m = self.current
        if m is None or idx not in m.slots:
            return None
        n = m.slots[idx]
        return n, m.menu["items"][n]

    # -- opening and closing --
    def open(self, page, key, menu_cfg, opts):
        if self.current is not None:
            self.close("key")
        menu = clean_menu(menu_cfg, strict=False)
        self._serial += 1
        m = OpenMenu(page, key, menu, layout(key, menu, self.rows, self.cols, self.stride),
                     self._serial, dict(opts or {}))
        self.current = m
        self._arm(m)
        try:
            self.on_open(m)
        except Exception:
            log.exception("menu open failed")
        return m

    def close(self, reason):
        m = self.current
        if m is None:
            return False
        self.current = None
        self.scheduler.cancel(self._timer)
        self._timer = None
        try:
            self.on_close(m, reason)
        except Exception:
            log.exception("menu close failed")
        return True

    def _arm(self, m):
        self.scheduler.cancel(self._timer)
        self._timer = None
        secs = m.menu.get("timeout_s", 0)
        if secs:
            self._timer = self.scheduler.call_later(secs * 1000, self._expired, m)

    def _expired(self, m):
        if self.current is m:
            self.close("timeout")

    # -- presses --
    def press(self, idx):
        """"none" (no menu), "close" (the menu key), "item" or "dark"."""
        m = self.current
        if m is None:
            return "none"
        if idx == m.key:
            self.close("key")
            return "close"
        self._arm(m)
        got = self.item_at(idx)
        if got is None:
            return "dark"
        n, item = got
        try:
            self.run_item(m, idx, n, item)
        except Exception:
            log.exception("menu item failed")
        if self.current is m and m.menu.get("close_on_choice") and not keeps_open(item):
            self.close("choice")
        return "item"


# ── Templates ────────────────────────────────────────────────────────────────

PC_ORDER = ("cpu", "ram", "gpu", "disk", "net", "cpu_temp")
MEDIA_OPS = ("play_pause", "previous", "next", "volume_down", "volume_up", "volume_mute")
#: The Media pad's pictures (core/vpads/template_icons) for the same operations.
MEDIA_ICONS = {"play_pause": "play_pause", "previous": "prev", "next": "next",
               "volume_down": "vol_down", "volume_up": "vol_up", "volume_mute": "mute"}


def templates(*, pc_names, outputs, scenes, translate, icon=None):
    """[{id, label, available, menu}] for the editor's "Start from" list.
    `icon(name)` gives a picture file for a Media item (the Media pad's): with
    only a text the items were white words on black next to a pad whose keys
    had pictures."""
    from core import audio_keys, media_keys

    def tpl(tid, items):
        return {"id": tid, "label": translate("dp_menu_tpl_" + tid), "available": bool(items),
                "menu": clean_menu({"items": items[:MAX_ITEMS]}, strict=True)}

    pc = [{"type": "pc_info", "action": n} for n in PC_ORDER if n in (pc_names or ())]
    labels = {o["value"]: o["label"] for o in media_keys.options(translate)}
    media = []
    for op in MEDIA_OPS:
        item = {"type": "media", "action": op}
        pic = icon(MEDIA_ICONS[op]) if icon is not None else None
        if pic:
            item["image"] = pic             # the picture says it: a key's text lies over its picture
        else:
            item["text"] = str(labels.get(op, op))[:MAX_TEXT]
        media.append(item)
    outs = []
    for o in outputs or []:
        label = str(o.get("label") or o.get("id"))
        outs.append({"type": "audio_output", "action": audio_keys.build_set(o["id"], label),
                     "text": label[:MAX_TEXT]})
    obs = [{"type": "obs", "action": "scene:" + str(s), "text": str(s)[:MAX_TEXT]}
           for s in scenes or []]
    return [tpl("pc_info", pc), tpl("media", media), tpl("outputs", outs), tpl("obs", obs)]
