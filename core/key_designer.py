"""The key designer's core: a picture for a key from a symbol, a background and text.

A design is a small JSON spec (module constants below). `render` draws it with
Pillow at the DisplayPad key master size (450x450), using the bundled Tabler
Icons font (resources/icons, Task A1) for the symbols and, when this system
has one Pillow can draw, a colour emoji font. `create` stores the picture in
the DisplayPad library with its spec beside it (`design-<hash>.design.json`),
so "Edit design" can open it again.

Spec (stored and accepted):

    {"v": 1,
     "bg": "#1E2A44"  or  ["#FF5500", "#5500FF", 45],
     "icon": null  or  {"set": "tabler" | "emoji", "name": ..., "colour": "#FFFFFF", "scale": 30..100},
     "text": null  or  {"value": "Mute", "colour": "#FFFFFF", "size": 8..28, "position": "top" | "bottom" | "none"},
     "shape": "square" | "rounded"}

Service "designer": info, render {spec, size}, create {spec}, load {path},
icons {query, page, per_page}, ideas.
"""
import base64
import collections
import hashlib
import io
import json
import math
import os
import re
import threading

from PIL import Image, ImageChops, ImageDraw, ImageFont

from core.commands import CommandError

SIZE = 450
PREVIEW_SIZE = 204
SCALE_MIN, SCALE_MAX = 30, 100
TEXT_MAX = 24
TEXT_SIZE_MIN, TEXT_SIZE_MAX = 8, 28
POSITIONS = ("top", "bottom", "none")
SHAPES = ("square", "rounded")
CORNER = 0.12
MAX_QUERY = 64
MAX_PER_PAGE = 200
MAX_DESIGN_BYTES = 64 * 1024
FORMAT = "basecamp-key-design"

THUMB = 48
_THUMB_CACHE = 512
_EMOJI_MAX_CHARS = 16
_KEY_PX = 102                      # the key the text sizes are given for

_COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_ICON_FILES = ("tabler-icons.ttf", "tabler-icons.json")


class DesignError(Exception):
    """`code`: bad_spec, bad_colour, bad_icon, no_icons, no_emoji, bad_text,
    bad_scale, bad_shape, not_found, not_allowed."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# -- the symbol font and its index --------------------------------------------

#: An empty list: not looked up yet; one element: the cached value (None: none found).
_index = []
_emoji = []
_emoji_size = [109]
_lock = threading.Lock()
_thumbs = collections.OrderedDict()
_fonts = {}


def icons_dir():
    """The folder holding the font and its index: the source overlay's first
    (an AppImage updated by overlay), then the bundle's; None when neither does."""
    from core import runtime
    for base in (runtime.HERE, runtime.RES):
        d = os.path.join(base, "resources", "icons")
        if all(os.path.isfile(os.path.join(d, n)) for n in _ICON_FILES):
            return d
    return None


def icon_index():
    """The index file's content ({"version", "count", "icons": {name: {u, c, t}}}), cached; None when missing."""
    if _index:
        return _index[0]
    with _lock:
        if _index:
            return _index[0]
        value = None
        d = icons_dir()
        if d:
            try:
                with open(os.path.join(d, "tabler-icons.json"), encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("icons"), dict):
                    value = data
            except (OSError, ValueError):
                value = None
        _index.append(value)
        return value


def _icon_font(px):
    d = icons_dir()
    if not d:
        raise DesignError("no_icons", "the symbol font is missing in this installation")
    key = (d, int(px))
    f = _fonts.get(key)
    if f is None:
        try:
            f = ImageFont.truetype(os.path.join(d, "tabler-icons.ttf"), int(px))
        except OSError:
            raise DesignError("no_icons", "the symbol font cannot be read") from None
        if len(_fonts) > 64:
            _fonts.clear()
        _fonts[key] = f
    return f


# -- the emoji font -------------------------------------------------------------

def _emoji_candidates():
    """Font files that claim U+1F600, the likely colour ones first."""
    from core.platform import fonts
    return fonts.emoji_candidates()


def _draw_emoji(path, size, glyph="\U0001F600"):
    """The glyph in colour on a transparent RGBA picture, or None when this font
    gives nothing (Pillow cannot draw every colour font)."""
    try:
        font = ImageFont.truetype(path, size)
        im = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((size, size), glyph, font=font, embedded_color=True, anchor="mm")
    except (OSError, ValueError, TypeError):
        return None
    return im


def _probe(path):
    """The pixel size at which `path` draws a colour U+1F600, or None."""
    for size in (109, 128):
        im = _draw_emoji(path, size)
        if im is None or im.getchannel("A").getbbox() is None:
            continue
        flat = Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB")
        r, g, b = flat.split()
        spread = max(ImageChops.difference(r, b).getextrema()[1], ImageChops.difference(g, b).getextrema()[1])
        colours = flat.getcolors(maxcolors=1 << 16)
        if spread > 40 and (colours is None or len(colours) > 2):
            return size
    return None


def emoji_font():
    """The first colour emoji font that renders in Pillow, or None (cached per run)."""
    if _emoji:
        return _emoji[0]
    with _lock:
        if _emoji:
            return _emoji[0]
        value = None
        for p in _emoji_candidates():
            size = _probe(p)
            if size:
                value = p
                _emoji_size[0] = size
                break
        _emoji.append(value)
        return value


# -- the spec --------------------------------------------------------------------

def _colour(value, default=None):
    if value is None and default is not None:
        return default
    if not isinstance(value, str) or not _COLOUR.match(value):
        raise DesignError("bad_colour", "not a #RRGGBB colour: %r" % (value if isinstance(value, str) else type(value).__name__))
    return value.upper()


def _number(value, lo, hi, code, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise DesignError(code, "%s is not a number" % what)
    if value < lo or value > hi:
        raise DesignError(code, "%s must be %d to %d" % (what, lo, hi))
    return int(round(value))


def _clean_bg(bg):
    if bg is None:
        return "#000000"
    if isinstance(bg, str):
        return _colour(bg)
    if isinstance(bg, (list, tuple)) and len(bg) == 3:
        return [_colour(bg[0]), _colour(bg[1]), _number(bg[2], 0, 359, "bad_colour", "the gradient angle")]
    raise DesignError("bad_colour", "the background is one colour or [colour, colour, angle]")


_KEYCAP = re.compile("^[0-9#*]\ufe0f?\u20e3$")


def _clean_emoji(name):
    if isinstance(name, str) and _KEYCAP.match(name):
        return name
    if (not isinstance(name, str) or not name or len(name) > _EMOJI_MAX_CHARS
            or any(ord(ch) < 0xA9 or ch.isalnum() and ord(ch) < 0x2000 or ch.isspace() for ch in name)):
        raise DesignError("bad_icon", "an emoji is expected")
    return name


def _clean_icon(icon):
    if icon is None:
        return None
    if not isinstance(icon, dict):
        raise DesignError("bad_icon", "the icon must be an object or null")
    kind = icon.get("set", "tabler")
    scale = _number(icon.get("scale", 70), SCALE_MIN, SCALE_MAX, "bad_scale", "the symbol size")
    colour = _colour(icon.get("colour"), "#FFFFFF")
    name = icon.get("name")
    if kind == "tabler":
        idx = icon_index()
        if idx is None:
            raise DesignError("no_icons", "the symbol font is missing in this installation")
        if not isinstance(name, str) or name not in idx["icons"]:
            raise DesignError("bad_icon", "no such symbol: %s" % (name if isinstance(name, str) else type(name).__name__))
    elif kind == "emoji":
        name = _clean_emoji(name)
    else:
        raise DesignError("bad_icon", "the symbol set is tabler or emoji")
    return {"set": kind, "name": name, "colour": colour, "scale": scale}


def _clean_text(text):
    if text is None:
        return None
    if not isinstance(text, dict):
        raise DesignError("bad_text", "the text must be an object or null")
    value = text.get("value", "")
    if not isinstance(value, str):
        raise DesignError("bad_text", "the text must be a string")
    value = value.replace("\r", "").replace("\n", " ").strip()
    if len(value) > TEXT_MAX:
        raise DesignError("bad_text", "the text is too long (%d characters at most)" % TEXT_MAX)
    position = text.get("position", "bottom")
    if position not in POSITIONS:
        raise DesignError("bad_text", "the text position is top, bottom or none")
    if not value:
        return None
    return {"value": value, "colour": _colour(text.get("colour"), "#FFFFFF"),
            "size": _number(text.get("size", 14), TEXT_SIZE_MIN, TEXT_SIZE_MAX, "bad_text", "the text size"),
            "position": position}


def clean_spec(spec):
    """The spec as stored: every field in range, defaults filled in. `spec` is a
    dict or a JSON string. Raises DesignError."""
    if isinstance(spec, str):
        if len(spec) > MAX_DESIGN_BYTES:
            raise DesignError("bad_spec", "the design is too big")
        try:
            spec = json.loads(spec)
        except ValueError:
            raise DesignError("bad_spec", "the design is not JSON") from None
    if not isinstance(spec, dict):
        raise DesignError("bad_spec", "a design is an object")
    shape = spec.get("shape", "square")
    if shape not in SHAPES:
        raise DesignError("bad_shape", "the shape is square or rounded")
    return {"v": 1, "bg": _clean_bg(spec.get("bg")), "icon": _clean_icon(spec.get("icon")),
            "text": _clean_text(spec.get("text")), "shape": shape}


# -- drawing ---------------------------------------------------------------------

def _rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def _background(bg, size):
    if isinstance(bg, str):
        return Image.new("RGB", (size, size), _rgb(bg))
    c1, c2, angle = bg
    # A ramp that runs over exactly the picture's extent along the direction,
    # turned by the angle: 0 = first colour at the top, 90 = first on the left.
    ext = abs(math.cos(math.radians(angle))) + abs(math.sin(math.radians(angle)))
    span = max(2, int(math.ceil(size * ext)))
    big = int(math.ceil(size * 1.5)) + 2
    pad = (big - span) // 2
    ramp = Image.new("L", (big, big), 255)
    ramp.paste(0, (0, 0, big, pad))
    ramp.paste(Image.linear_gradient("L").resize((big, span), Image.BILINEAR), (0, pad))
    ramp = ramp.rotate(angle, resample=Image.BICUBIC)
    off = (big - size) // 2
    mask = ramp.crop((off, off, off + size, off + size))
    return Image.composite(Image.new("RGB", (size, size), _rgb(c2)), Image.new("RGB", (size, size), _rgb(c1)), mask)


def _text_font(px):
    from core.devices.displaypad import images as dpi
    path, _ok = dpi._font_file(dpi.default_font(), True, False)
    if path:
        try:
            return ImageFont.truetype(path, px)
        except OSError:
            pass
    return ImageFont.load_default(px)


def _draw_text(img, cfg, size):
    """Draws the text; returns the (top, bottom) rows left free for the symbol."""
    from core.devices.displaypad import images as dpi
    if not cfg or cfg["position"] == "none":
        return 0, size
    margin = max(2, round(size * 0.05))
    maxw = size - 2 * max(margin, round(size * 0.06))
    px = max(6, round(dpi.text_px(cfg["size"]) * size / _KEY_PX))
    font = _text_font(px)
    box = font.getbbox(cfg["value"])
    while box[2] - box[0] > maxw and px > 6:
        px = max(6, min(px - 1, int(px * maxw / (box[2] - box[0]))))
        font = _text_font(px)
        box = font.getbbox(cfg["value"])
    height = box[3] - box[1]
    x = size / 2 - (box[0] + box[2]) / 2
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    if cfg["position"] == "top":
        d.text((x, margin - box[1]), cfg["value"], font=font, fill=255)
        free = (margin * 2 + height, size)
    else:
        d.text((x, size - margin - box[3]), cfg["value"], font=font, fill=255)
        free = (0, size - margin * 2 - height)
    img.paste(_rgb(cfg["colour"]), mask=mask)
    return free


def _draw_tabler(img, icon, size, free):
    idx = icon_index()
    ch = chr(int(idx["icons"][icon["name"]]["u"], 16))
    avail = min(size, free[1] - free[0])
    target = avail * icon["scale"] / 100.0
    ref = _icon_font(100).getbbox(ch)
    side = max(ref[2] - ref[0], ref[3] - ref[1], 1)
    px = max(4, int(round(100 * target / side)))
    font = _icon_font(px)
    box = font.getbbox(ch)
    cx, cy = size / 2, (free[0] + free[1]) / 2
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).text((cx - (box[0] + box[2]) / 2, cy - (box[1] + box[3]) / 2), ch, font=font, fill=255)
    img.paste(_rgb(icon["colour"]), mask=mask)


def _draw_emoji_icon(img, icon, size, free):
    path = emoji_font()
    if not path:
        raise DesignError("no_emoji", "this system has no colour emoji font Pillow can draw")
    glyph = _draw_emoji(path, _emoji_size[0], icon["name"])
    box = glyph.getchannel("A").getbbox() if glyph is not None else None
    if box is None:
        raise DesignError("no_emoji", "this emoji cannot be drawn on this system")
    glyph = glyph.crop(box)
    target = min(size, free[1] - free[0]) * icon["scale"] / 100.0
    k = target / max(glyph.size)
    new = (max(1, round(glyph.size[0] * k)), max(1, round(glyph.size[1] * k)))
    glyph = glyph.resize(new, Image.LANCZOS)
    x = round(size / 2 - new[0] / 2)
    y = round((free[0] + free[1]) / 2 - new[1] / 2)
    img.paste(glyph.convert("RGB"), (x, y), glyph.getchannel("A"))


def render(spec, size=SIZE):
    """The picture of a design: an RGB image, `size` square (rounded corners black)."""
    spec = clean_spec(spec)
    size = max(8, min(int(size), SIZE * 2))
    img = _background(spec["bg"], size)
    free = _draw_text(img, spec["text"], size)
    icon = spec["icon"]
    if icon:
        (_draw_tabler if icon["set"] == "tabler" else _draw_emoji_icon)(img, icon, size, free)
    if spec["shape"] == "rounded":
        k = 4
        mask = Image.new("L", (size * k, size * k), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * k - 1, size * k - 1),
                                               radius=round(CORNER * size * k), fill=255)
        mask = mask.resize((size, size), Image.LANCZOS)
        img = Image.composite(img, Image.new("RGB", (size, size), (0, 0, 0)), mask)
    return img


def _data_url(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def preview(spec, size=PREVIEW_SIZE):
    return {"url": _data_url(render(spec, size))}


# -- storing -----------------------------------------------------------------------

def _out_dir(out_dir):
    if out_dir:
        return out_dir
    from core import images
    return images.output_dir()


def _sidecar(path):
    # The whole file name: a.png and a.gif never share one.
    return path + ".design.json"


def _write(path, data):
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def create(spec, out_dir=None):
    """Draw the design into the library: {path, design}."""
    spec = clean_spec(spec)
    out_dir = _out_dir(out_dir)
    buf = io.BytesIO()
    render(spec).save(buf, "PNG")
    png = buf.getvalue()
    stem = "design-" + hashlib.sha1(png).hexdigest()[:16]
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, stem + ".png")
    side = _sidecar(path)
    doc = {"format": FORMAT, "version": 1, "spec": spec}
    _write(path, png)
    _write(side, json.dumps(doc, ensure_ascii=False, indent=1).encode("utf-8"))
    return {"path": path, "design": side}


def load(path, out_dir=None):
    """The design stored beside a library picture: {spec, error}. `spec` is None
    with error None when the picture has none, and with a code when the file is broken."""
    from core.devices.displaypad import library
    out_dir = _out_dir(out_dir)
    if not isinstance(path, str) or not library.contains(path, out_dir):
        raise DesignError("not_allowed", "only pictures of the library have a design")
    side = _sidecar(os.path.realpath(path))
    if not os.path.isfile(side):
        return {"spec": None, "error": None}
    try:
        if os.path.getsize(side) > MAX_DESIGN_BYTES:
            return {"spec": None, "error": "bad_spec"}
        with open(side, encoding="utf-8") as f:
            doc = json.load(f)
        if not isinstance(doc, dict) or doc.get("format") != FORMAT:
            return {"spec": None, "error": "bad_spec"}
        return {"spec": clean_spec(doc.get("spec")), "error": None}
    except DesignError as e:
        return {"spec": None, "error": e.code}
    except (OSError, ValueError, RecursionError):
        return {"spec": None, "error": "bad_spec"}


def remove_sidecar(picture_path):
    """Called when a library picture is deleted: its design goes too."""
    try:
        os.remove(_sidecar(picture_path))
    except OSError:
        pass


# -- searching symbols ----------------------------------------------------------------

def _thumb(name, entry):
    with _lock:
        url = _thumbs.get(name)
        if url is not None:
            _thumbs.move_to_end(name)
            return url
    font = _icon_font(40)
    ch = chr(int(entry["u"], 16))
    box = font.getbbox(ch)
    m = Image.new("L", (THUMB, THUMB), 0)
    ImageDraw.Draw(m).text((THUMB / 2 - (box[0] + box[2]) / 2, THUMB / 2 - (box[1] + box[3]) / 2),
                           ch, font=font, fill=255)
    im = Image.new("RGBA", (THUMB, THUMB), (255, 255, 255, 0))
    im.putalpha(m)
    im.paste((255, 255, 255), mask=m)
    url = _data_url(im)
    with _lock:
        _thumbs[name] = url
        while len(_thumbs) > _THUMB_CACHE:
            _thumbs.popitem(last=False)
    return url


def _int(value, default, lo, hi):
    try:
        if isinstance(value, bool):
            raise ValueError
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def search_icons(query="", page=0, per_page=120):
    """{items: [{name, url}], total, page, per_page}: the symbols whose name or tags match."""
    idx = icon_index()
    if idx is None or icons_dir() is None:
        raise DesignError("no_icons", "the symbol font is missing in this installation")
    q = query.casefold().strip()[:MAX_QUERY] if isinstance(query, str) else ""
    per_page = _int(per_page, 120, 1, MAX_PER_PAGE)
    page = _int(page, 0, 0, 10 ** 9)
    icons = idx["icons"]
    if not q:
        names = sorted(icons)
    else:
        ranked = []
        for name, e in icons.items():
            tags = e.get("t") or []
            if name == q:
                rank = 0
            elif q in tags:
                rank = 1
            elif name.startswith(q):
                rank = 2
            elif q in name:
                rank = 3
            elif any(q in t for t in tags):
                rank = 4
            else:
                continue
            ranked.append((rank, name))
        names = [n for _r, n in sorted(ranked)]
    chunk = names[page * per_page:(page + 1) * per_page]
    return {"items": [{"name": n, "url": _thumb(n, icons[n])} for n in chunk],
            "total": len(names), "page": page, "per_page": per_page}


# -- ideas -------------------------------------------------------------------------------

def _idea(ident, icon, bg):
    return {"id": ident, "label_key": "kd_idea_" + ident,
            "spec": {"v": 1, "bg": bg, "shape": "rounded", "text": None,
                     "icon": {"set": "tabler", "name": icon, "colour": "#FFFFFF", "scale": 70}}}


IDEAS = [
    _idea("mute", "microphone-off", "#7F1D1D"),
    _idea("mic", "microphone", "#1E293B"),
    _idea("obs_scene", "video", "#312E81"),
    _idea("play", "player-play", "#14532D"),
    _idea("next", "player-skip-forward", "#1E3A5F"),
    _idea("volume", "volume", "#3B0764"),
]


# -- the service ---------------------------------------------------------------------------

def make_service(app, out_dir=None):
    from core.service import Service

    class DesignerService(Service):
        name = "designer"

        def commands(self):
            return {"info": self.info, "render": self.render, "create": self.create,
                    "load": self.load, "icons": self.icons, "ideas": self.ideas}

        @staticmethod
        def _wrap(fn, *a, **kw):
            try:
                return fn(*a, **kw)
            except DesignError as e:
                raise CommandError("%s: %s" % (e.code, e)) from None

        def info(self):
            idx = icon_index() if icons_dir() else None
            return {"icons": idx is not None, "emoji": emoji_font() is not None,
                    "version": str(idx.get("version", "")) if idx else ""}

        def render(self, spec, size=PREVIEW_SIZE):
            return self._wrap(lambda: preview(spec, _int(size, PREVIEW_SIZE, 64, SIZE)))

        def create(self, spec):
            return {"path": self._wrap(create, spec, out_dir=out_dir)["path"]}

        def load(self, path):
            return self._wrap(load, path, out_dir=out_dir)

        def icons(self, query="", page=0, per_page=120):
            return self._wrap(search_icons, query, page, per_page)

        def ideas(self):
            return {"ideas": IDEAS}

    return DesignerService(app)
