"""Plugin pages: a plugin's own page in the window, without a toolkit.

A plugin that wants a page has two methods (docs/PLUGINS.md, "Plugin pages"):

    def page(self):            -> a list of blocks (dicts), the whole page
    def on_page(self, key, value):
                               a control with that key changed (value) or a
                               button was pressed (value None); may return a
                               text, shown as a short message

and calls ctx.refresh_page(plugin_id) when the page should be asked again
(a value changed on its side). The window draws the blocks; the classic
interface keeps create_panel().

This module turns what a plugin returns into something the window can draw
without trusting it: unknown block types are dropped with a note, strings are
cut, numbers clamped to their own range, lists and nesting are bounded, and a
picture (a PIL image, a file path or a data URL) becomes a small data URL.
Nothing a plugin returns reaches the page as HTML: the page puts text into
text nodes only.

The plugin's methods run on a thread of their own and are waited for a short
while (CALL_TIMEOUT): a page that takes longer is reported as not answering,
an on_page() that takes longer goes on in the background (a pairing that
waits for a button on a bridge) and the plugin refreshes its page when done.
"""
import base64
import io
import math
import os
import threading

#: How long a command waits for page() or on_page().
CALL_TIMEOUT = 2.0
#: Limits on what a page may hold.
MAX_BLOCKS = 400
MAX_DEPTH = 4
MAX_TEXT = 2000
MAX_SHORT = 200
MAX_KEY = 80
MAX_OPTIONS = 200
#: Pictures: longest side in pixels, and the largest data URL taken as it is.
IMAGE_SIDE = 320
MAX_DATA_URL = 1_500_000

TONES = ("", "muted", "ok", "warn", "err", "info")
STYLES = ("", "primary", "danger")
FIELD_KINDS = ("text", "password", "number")
IMAGE_TYPES = ("image/png", "image/jpeg", "image/gif", "image/webp")

#: block type -> the controls among them (they carry a key)
CONTROLS = ("field", "textarea", "toggle", "slider", "select", "color", "button")
CONTAINERS = ("section", "row")
BLOCK_TYPES = ("heading", "text", "status", "progress", "image", "divider") + CONTROLS + CONTAINERS


def _text(v, limit=MAX_TEXT):
    if v is None:
        return ""
    s = v if isinstance(v, str) else str(v)
    s = s.replace("\x00", "")
    return s[:limit]


def _num(v, default=0.0):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


def _int_or_float(f):
    return int(f) if float(f).is_integer() else f


def _choice(v, allowed):
    v = v if isinstance(v, str) else ""
    return v if v in allowed else allowed[0]


def _key(v):
    s = _text(v, MAX_KEY).strip()
    return s or None


def _color(v):
    s = _text(v, 9).strip().lower()
    if len(s) == 7 and s[0] == "#" and all(c in "0123456789abcdef" for c in s[1:]):
        return s
    return "#000000"


def _range(b):
    lo, hi = _num(b.get("min"), 0.0), _num(b.get("max"), 100.0)
    if hi < lo:
        lo, hi = hi, lo
    step = _num(b.get("step"), 1.0)
    if step <= 0:
        step = 1.0
    return lo, hi, step


def image_data_url(src, side=IMAGE_SIDE):
    """A data URL for a picture: a PIL image, a path to an image file or a
    data URL already (taken when it is an image and not too large). None
    when it is none of these or cannot be read."""
    if src is None:
        return None
    if isinstance(src, str):
        if src.startswith("data:"):
            head = src[5:].split(";", 1)[0].split(",", 1)[0].lower()
            if head in IMAGE_TYPES and ";base64," in src[:60] and len(src) <= MAX_DATA_URL:
                return src
            return None
        if not os.path.isfile(src):
            return None
        try:
            from PIL import Image
            with Image.open(src) as im:
                return _encode(im, side)
        except Exception:
            return None
    if hasattr(src, "size") and hasattr(src, "convert"):
        try:
            return _encode(src, side)
        except Exception:
            return None
    return None


def _encode(im, side):
    im = im.copy()
    im.thumbnail((side, side))
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA")
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class _Clean:
    """One sanitizing pass: counts blocks, collects notes on what was dropped."""

    def __init__(self):
        self.count = 0
        self.notes = []
        self.keys = set()

    def blocks(self, items, depth=0):
        out = []
        if not isinstance(items, (list, tuple)):
            self.notes.append("blocks must be a list")
            return out
        for b in items:
            if self.count >= MAX_BLOCKS:
                self.notes.append("more than %d blocks, the rest is left out" % MAX_BLOCKS)
                break
            c = self.block(b, depth)
            if c is not None:
                out.append(c)
        return out

    def block(self, b, depth):
        if not isinstance(b, dict):
            self.notes.append("a block is not a dict")
            return None
        t = b.get("type")
        if t not in BLOCK_TYPES:
            self.notes.append("unknown block type %r" % (t,))
            return None
        self.count += 1
        out = {"type": t}
        if t in CONTROLS:
            key = _key(b.get("key"))
            if key is None:
                self.notes.append("a %s without a key" % t)
                return None
            if key in self.keys:
                self.notes.append("the key %r is used twice" % key)
                return None
            self.keys.add(key)
            out["key"] = key
            out["label"] = _text(b.get("label"), MAX_SHORT)
            if b.get("disabled"):
                out["disabled"] = True
            if b.get("hint"):
                out["hint"] = _text(b.get("hint"), MAX_SHORT)
        if t == "heading":
            out["text"] = _text(b.get("text"), MAX_SHORT)
        elif t == "text":
            out["text"] = _text(b.get("text"))
            out["tone"] = _choice(b.get("tone"), TONES)
        elif t == "status":
            out["text"] = _text(b.get("text"), MAX_SHORT)
            out["tone"] = _choice(b.get("tone"), TONES)
        elif t == "progress":
            out["value"] = min(1.0, max(0.0, _num(b.get("value"))))
            out["text"] = _text(b.get("text"), MAX_SHORT)
        elif t == "image":
            url = image_data_url(b.get("image", b.get("path", b.get("src"))))
            if url is None:
                self.notes.append("a picture that could not be read")
                return None
            out["src"] = url
            out["alt"] = _text(b.get("alt"), MAX_SHORT)
            out["size"] = int(min(IMAGE_SIDE, max(16, _num(b.get("size"), 160))))
        elif t == "divider":
            pass
        elif t == "field":
            kind = _choice(b.get("kind"), FIELD_KINDS)
            out["kind"] = kind
            if kind == "number":
                lo, hi, step = _range(b)
                v = min(hi, max(lo, _num(b.get("value"), lo)))
                out.update(value=_int_or_float(v), min=_int_or_float(lo),
                           max=_int_or_float(hi), step=_int_or_float(step))
            else:
                out["value"] = _text(b.get("value"))
            out["placeholder"] = _text(b.get("placeholder"), MAX_SHORT)
        elif t == "textarea":
            out["value"] = _text(b.get("value"), 20000)
            out["rows"] = int(min(30, max(2, _num(b.get("rows"), 4))))
            out["placeholder"] = _text(b.get("placeholder"), MAX_SHORT)
        elif t == "toggle":
            out["value"] = bool(b.get("value"))
        elif t == "slider":
            lo, hi, step = _range(b)
            v = min(hi, max(lo, _num(b.get("value"), lo)))
            out.update(value=_int_or_float(v), min=_int_or_float(lo),
                       max=_int_or_float(hi), step=_int_or_float(step),
                       unit=_text(b.get("unit"), 16))
        elif t == "select":
            opts = []
            raw = b.get("options") or []
            for o in raw[:MAX_OPTIONS] if isinstance(raw, (list, tuple)) else []:
                if isinstance(o, dict):
                    val = _text(o.get("value"), MAX_SHORT)
                    opts.append({"value": val, "label": _text(o.get("label", val), MAX_SHORT)})
                else:
                    val = _text(o, MAX_SHORT)
                    opts.append({"value": val, "label": val})
            out["options"] = opts
            v = _text(b.get("value"), MAX_SHORT)
            out["value"] = v if any(o["value"] == v for o in opts) else (opts[0]["value"] if opts else "")
        elif t == "color":
            out["value"] = _color(b.get("value"))
        elif t == "button":
            out["style"] = _choice(b.get("style"), STYLES)
            if b.get("confirm"):
                out["confirm"] = _text(b.get("confirm"), MAX_SHORT)
        elif t in CONTAINERS:
            if depth + 1 >= MAX_DEPTH:
                self.notes.append("blocks nested deeper than %d" % MAX_DEPTH)
                return None
            if t == "section":
                out["title"] = _text(b.get("title"), MAX_SHORT)
            out["blocks"] = self.blocks(b.get("blocks") or [], depth + 1)
        return out


def sanitize(blocks):
    """(clean blocks, notes): what the window may draw, and what was left out
    and why (for the plugin's author, shown under the page)."""
    c = _Clean()
    out = c.blocks(blocks)
    return out, c.notes


def control_keys(blocks):
    """{key: block type} of the controls in clean blocks."""
    keys = {}
    for b in blocks:
        if b.get("key"):
            keys[b["key"]] = b["type"]
        if b.get("blocks"):
            keys.update(control_keys(b["blocks"]))
    return keys


def coerce_value(kind, block, value):
    """The value of an event for a control as the plugin gets it: a bool for
    a toggle, a number for a slider or number field, a #rrggbb colour, one of
    the options for a select, a string for text, None for a button. Raises
    ValueError when it cannot be one."""
    if kind == "button":
        return None
    if kind == "toggle":
        return bool(value)
    if kind == "slider" or (kind == "field" and block.get("kind") == "number"):
        f = _num(value, float("nan"))
        if f != f:
            raise ValueError("not a number")
        lo, hi = _num(block.get("min"), f), _num(block.get("max"), f)
        return _int_or_float(min(hi, max(lo, f)))
    if kind == "color":
        c = _color(value)
        if c != _text(value, 9).strip().lower():
            raise ValueError("not a #rrggbb colour")
        return c
    if kind == "select":
        v = _text(value, MAX_SHORT)
        if not any(o["value"] == v for o in block.get("options", [])):
            raise ValueError("not one of the options")
        return v
    return _text(value, 20000)


def find_control(blocks, key):
    for b in blocks:
        if b.get("key") == key:
            return b
        if b.get("blocks"):
            f = find_control(b["blocks"], key)
            if f is not None:
                return f
    return None


class Timeout(Exception):
    pass


def call_with_timeout(fn, *args, timeout=CALL_TIMEOUT, name="plugin-page"):
    """fn(*args) on a thread of its own. Returns (done, result); done is
    False when it is still running after `timeout` (it goes on). An
    exception in fn is raised here when it came in time."""
    box = {}

    def run():
        try:
            box["result"] = fn(*args)
        except BaseException as e:      # handed to the caller
            box["error"] = e

    t = threading.Thread(target=run, name=name, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        return False, None
    if "error" in box:
        raise box["error"]
    return True, box.get("result")
