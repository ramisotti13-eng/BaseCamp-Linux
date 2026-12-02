"""The weather, calendar and countdown keys drawn as 102 x 102 pictures.

Pure drawing: nothing here reads the clock (`now` is passed in) or the
network. Words come from `tr(key)` (the model's translate), so they follow
the app's language. The DisplayPad writes the picture to a key; a virtual pad
gets the same picture as a PNG data URL, so there is one drawing, in the core.
"""
import base64
import io
import math
import threading
from collections import OrderedDict
from datetime import datetime, timedelta

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from core.devices.displaypad import images as dpi
from core.devices.displaypad.live import _BG, _DIM, _FG, _centered, _fit
from core.devices.displaypad.protocol import ICON_SIZE
from core.livekeys import feeds, ics
from core.timer_keys import FLASH_SECONDS

KINDS = ("weather", "calendar", "countdown")
STALE_S = 3 * 3600
MIN_DELAY = 0.05
FRAMES = 8               # one loop of a weather symbol
FRAME_MS = 160           # about 6 pictures a second

_BLUE = (110, 150, 255)
_RED = (200, 28, 28)
_SUN = (253, 190, 30)
_MOON = (200, 205, 230)
_CLOUD = (150, 156, 175)
_DROP = (70, 140, 255)
_SNOW = (235, 240, 255)
_BOLT = (253, 157, 2)
_FOG = (120, 126, 145)


def _local(local):
    return local or ics.SYSTEM_TZ


# ---- helpers ---------------------------------------------------------------

MAX_TITLE = 120          # characters of a title that are ever drawn
_NOTDEF = "\U0010ffff"


def _covers(font, text):
    """True when `font` has a glyph for every character of `text`. A font draws
    a missing character as its "not defined" box, which is what the check
    compares with."""
    if text.isascii():
        return True
    try:
        notdef = bytes(font.getmask(_NOTDEF))
        return all(ch.isspace() or bytes(font.getmask(ch)) != notdef for ch in set(text))
    except Exception:
        return False


def _prefix(draw, text, font, max_w, tail=""):
    """The longest prefix of `text` that, with `tail`, fits `max_w` (bisection:
    a few measurements, however long the text is)."""
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid] + tail, font=font) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return lo


def _cut(draw, text, font, max_w):
    """`text` shortened with a dot until it fits."""
    text = text[:MAX_TITLE]
    if draw.textlength(text, font=font) <= max_w:
        return text
    n = max(1, _prefix(draw, text, font, max_w, "."))
    return text[:n] + "."


def _wrap(draw, text, font, max_w, lines):
    words = (text or "")[:MAX_TITLE].split()
    out, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
            continue
        if cur:
            out.append(cur)
            cur = ""
        while len(w) > 1 and draw.textlength(w, font=font) > max_w:
            k = max(1, _prefix(draw, w, font, max_w))
            out.append(w[:k])
            w = w[k:]
            if len(out) > lines:
                break
        cur = w
        if len(out) > lines:
            break
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = _cut(draw, out[-1] + "...", font, max_w) if not out[-1].endswith("...") else out[-1]
    return out


def _place_name(place):
    return (place or "").split(",")[0].strip()


def _degrees(temp, unit):
    v = feeds.fahrenheit(temp) if unit == "f" else temp
    n = int(round(v))
    return "%d°" % (0 if n == 0 else n)


def _is_stale(data, now):
    return data is None or now - float(data.get("at") or 0) > STALE_S


def png_data_url(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


# ---- weather symbols -------------------------------------------------------

def _sun(d, cx, cy, r):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_SUN)
    for i in range(8):
        a = math.radians(i * 45)
        d.line([(cx + math.cos(a) * (r + 3), cy + math.sin(a) * (r + 3)),
                (cx + math.cos(a) * (r + 7), cy + math.sin(a) * (r + 7))], fill=_SUN, width=2)


def _moon(d, cx, cy, r):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_MOON)
    d.ellipse([cx - r + 7, cy - r - 4, cx + r + 7, cy + r - 4], fill=_BG)


def _cloud(d, cx, cy, s, color=_CLOUD):
    d.ellipse([cx - s * 1.0, cy - s * 0.2, cx - s * 0.1, cy + s * 0.65], fill=color)
    d.ellipse([cx - s * 0.55, cy - s * 0.75, cx + s * 0.45, cy + s * 0.35], fill=color)
    d.ellipse([cx + s * 0.1, cy - s * 0.35, cx + s * 1.0, cy + s * 0.65], fill=color)
    d.rectangle([cx - s * 0.55, cy + s * 0.05, cx + s * 0.55, cy + s * 0.65], fill=color)


def _drops(d, cx, y, n, length, width):
    for i in range(n):
        x = cx - (n - 1) * 5 + i * 10
        d.line([(x + 2, y), (x - 2, y + length)], fill=_DROP, width=width)


def _flakes(d, cx, y):
    for i in range(3):
        x = cx - 10 + i * 10
        for dy in (0, 7):
            d.ellipse([x - 2, y + dy - 2, x + 2, y + dy + 2], fill=_SNOW)


def _symbol(d, name, day, cx, cy, s):
    if name == "clear":
        (_sun if day else _moon)(d, cx, cy, s * 0.55)
    elif name == "partly":
        (_sun if day else _moon)(d, cx - s * 0.35, cy - s * 0.3, s * 0.38)
        _cloud(d, cx + s * 0.15, cy + s * 0.2, s * 0.62)
    elif name == "cloudy":
        _cloud(d, cx, cy, s * 0.8)
    elif name == "fog":
        _cloud(d, cx, cy - s * 0.2, s * 0.6)
        for i in range(2):
            y = cy + s * 0.55 + i * 6
            d.line([(cx - s * 0.7, y), (cx + s * 0.7, y)], fill=_FOG, width=3)
    elif name in ("drizzle", "rain", "showers"):
        _cloud(d, cx, cy - s * 0.25, s * 0.62)
        _drops(d, cx, cy + s * 0.45, 3 if name == "drizzle" else 4, 5 if name == "drizzle" else 9, 2 if name == "drizzle" else 3)
    elif name == "snow":
        _cloud(d, cx, cy - s * 0.25, s * 0.62)
        _flakes(d, cx, cy + s * 0.4)
    else:  # thunder
        _cloud(d, cx, cy - s * 0.25, s * 0.62)
        x, y = cx, cy + s * 0.2
        d.polygon([(x + 3, y), (x - 6, y + 10), (x, y + 10), (x - 4, y + 21), (x + 8, y + 7), (x + 2, y + 7)], fill=_BOLT)


# ---- animated weather symbols ----------------------------------------------
# A loop of FRAMES pictures per symbol, drawn four times larger and shrunk for
# smooth edges, on a transparent layer of the symbol's box only. Made once and
# cached (symbol_frames); a tick of the key only pastes one of them.

_SS = 4                   # drawing scale before shrinking
_LW, _LH = 80, 56         # the layer, in key pixels
_MID = (40, 28)           # the symbol's centre inside it
_CACHE_MAX = 24
_cache = OrderedDict()
_cache_lock = threading.Lock()


def symbol_origin(top):
    """Where the layer's corner sits on the key, for a symbol drawn at `top`."""
    return ICON_SIZE // 2 - _MID[0], int(top) - _MID[1]


class _Pen:
    """Draws in key pixels on a layer that is _SS times larger."""

    def __init__(self, img):
        self.d = ImageDraw.Draw(img)

    def ellipse(self, cx, cy, rx, ry, fill):
        k = _SS
        self.d.ellipse([(cx - rx) * k, (cy - ry) * k, (cx + rx) * k, (cy + ry) * k], fill=fill)

    def line(self, x0, y0, x1, y1, fill, width):
        k = _SS
        self.d.line([(x0 * k, y0 * k), (x1 * k, y1 * k)], fill=fill, width=max(1, int(round(width * k))))
        for x, y in ((x0, y0), (x1, y1)):        # round ends
            self.ellipse(x, y, width / 2.0, width / 2.0, fill)

    def polygon(self, pts, fill):
        self.d.polygon([(x * _SS, y * _SS) for x, y in pts], fill=fill)

    def rect(self, x0, y0, x1, y1, fill):
        k = _SS
        self.d.rectangle([x0 * k, y0 * k, x1 * k, y1 * k], fill=fill)


def _layer():
    return Image.new("RGBA", (_LW * _SS, _LH * _SS), (0, 0, 0, 0))


def _put(canvas, layer, alpha=1.0):
    """Lay `layer` on `canvas`, faded to `alpha` (a layer of its own, so a
    fade never darkens the edge of what is under it)."""
    if alpha <= 0.01:
        return
    if alpha < 0.99:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    canvas.alpha_composite(layer)


def _mix(a, b, f):
    return tuple(int(round(a[i] + (b[i] - a[i]) * f)) for i in range(3))


def _wave(p, ph=0.0, turns=1):
    return math.sin(2 * math.pi * (p * turns + ph))


def _a_sun(canvas, cx, cy, r, p):
    ly = _layer()
    pen = _Pen(ly)
    breathe = 0.7 * _wave(p)
    turn = math.radians(30.0 * p)               # twelve rays: 30 degrees is one full loop
    for i in range(12):
        a = turn + math.radians(i * 30)
        pen.line(cx + math.cos(a) * (r + 3.5), cy + math.sin(a) * (r + 3.5),
                 cx + math.cos(a) * (r + 6.5 + breathe), cy + math.sin(a) * (r + 6.5 + breathe), _SUN, 2.2)
    pen.ellipse(cx, cy, r, r, _SUN)
    pen.ellipse(cx - r * 0.18, cy - r * 0.18, r * 0.62, r * 0.62, (255, 208, 80))
    _put(canvas, ly)


def _a_moon(canvas, cx, cy, r):
    k = _SS
    size = (_LW * k, _LH * k)
    full = Image.new("L", size, 0)
    ImageDraw.Draw(full).ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=255)
    bite = Image.new("L", size, 0)
    ImageDraw.Draw(bite).ellipse([(cx - r + 7) * k, (cy - r - 4) * k, (cx + r + 7) * k, (cy + r - 4) * k], fill=255)
    ly = Image.new("RGBA", size, _MOON + (255,))
    ly.putalpha(ImageChops.subtract(full, bite))
    return ly


def _a_star(canvas, x, y, r, f):
    """A four pointed star, glowing with `f` (0 to 1)."""
    ly = _layer()
    pen = _Pen(ly)
    r = r * (0.6 + 0.4 * f)
    t = r * 0.28
    pen.polygon([(x, y - r), (x + t, y - t), (x + r, y), (x + t, y + t),
                 (x, y + r), (x - t, y + t), (x - r, y), (x - t, y - t)], (235, 238, 255))
    _put(canvas, ly, 0.25 + 0.75 * f)


def _a_stars(canvas, spots, p):
    for i, (x, y, r) in enumerate(spots):
        _a_star(canvas, x, y, r, 0.5 + 0.5 * _wave(p, i / float(len(spots)) * 0.9))


def _a_cloud(canvas, cx, cy, s, color=_CLOUD, alpha=1.0):
    ly = _layer()
    pen = _Pen(ly)
    pen.ellipse(cx - s * 0.55, cy + s * 0.225, s * 0.45, s * 0.425, color)
    pen.ellipse(cx, cy - s * 0.2, s * 0.5, s * 0.55, color)
    pen.ellipse(cx + s * 0.55, cy + s * 0.15, s * 0.45, s * 0.5, color)
    pen.rect(cx - s * 0.55, cy + s * 0.05, cx + s * 0.55, cy + s * 0.65, color)
    _put(canvas, ly, alpha)


def _a_fall(canvas, p, spots, y0, y1, turns, fade, draw_one):
    """Things falling from y0 to y1, one `spots` entry (x, phase) each; they
    fade in at the top and out at the bottom, so the wrap around is unseen."""
    for x, ph in spots:
        f = (p * turns + ph) % 1.0
        a = max(0.0, min(1.0, f / fade, (1.0 - f) / fade))
        ly = _layer()
        draw_one(_Pen(ly), x, y0 + (y1 - y0) * f, f)
        _put(canvas, ly, a)


def _a_bolt(canvas, x, y, k, f):
    ly = _layer()
    pen = _Pen(ly)
    pts = [(3, 0), (-6, 10), (0, 10), (-4, 21), (8, 7), (2, 7)]
    pen.polygon([(x + a * k, y + b * k) for a, b in pts], _mix(_BOLT, (255, 235, 150), 0.5))
    _put(canvas, ly, f)


_FLASH = (0.0, 0.0, 0.0, 1.0, 0.25, 0.85, 0.0, 0.0)


def _frame(name, day, s, p, i):
    cv = _layer()
    cx, cy = _MID
    if name == "clear":
        if day:
            _a_sun(cv, cx, cy, s * 0.55, p)
        else:
            _put(cv, _a_moon(cv, cx - 3, cy, s * 0.55))
            _a_stars(cv, ((cx + 17, cy - 15, 4.6), (cx + 24, cy + 3, 3.6), (cx - 17, cy - 21, 3.8)), p)
    elif name == "partly":
        sx, sy, sr = cx - s * 0.35, cy - s * 0.3, s * 0.38
        if day:
            _a_sun(cv, sx, sy, sr, p)
        else:
            _put(cv, _a_moon(cv, sx, sy, sr))
            _a_stars(cv, ((cx + 14, cy - 22, 4.2), (cx + 25, cy - 12, 3.4)), p)
        _a_cloud(cv, cx + s * 0.15 + 1.6 * _wave(p), cy + s * 0.2 + 0.5 * _wave(p, 0.25), s * 0.62)
    elif name == "cloudy":
        dx = 2.2 * _wave(p)
        _a_cloud(cv, cx + 12 - dx * 0.7, cy - 8, s * 0.42, (112, 118, 138))
        _a_cloud(cv, cx + dx - 2, cy + 1.5 + 0.6 * _wave(p, 0.25), s * 0.8)
    elif name == "fog":
        _a_cloud(cv, cx + 1.4 * _wave(p), cy - s * 0.2, s * 0.6)
        for n in range(2):
            ly = _layer()
            y = cy + s * 0.55 + n * 6
            dx = 4.0 * _wave(p, n * 0.5)
            _Pen(ly).line(cx - s * 0.6 + dx, y, cx + s * 0.6 + dx, y, _FOG, 3)
            _put(cv, ly, 0.75 + 0.25 * _wave(p, n * 0.5 + 0.25))
    elif name in ("drizzle", "rain", "showers"):
        light = name == "drizzle"
        n, length, width, turns = (3, 5, 1.8, 1) if light else (4, 9, 2.6, 2)
        ph = (0.0, 0.5, 0.25, 0.75)
        spots = [(cx - (n - 1) * 5 + j * 10, ph[(j * 3) % 4] if not light else j / 3.0) for j in range(n)]

        def drop(pen, x, y, f):
            pen.line(x + 1.6, y, x - 1.6, y + length, _DROP, width)
        _a_fall(cv, p, spots, cy + 2, cy + 23 - length, turns, 0.18, drop)
        _a_cloud(cv, cx, cy - s * 0.25 + 0.5 * _wave(p), s * 0.62)
    elif name == "snow":
        spots = [(cx - 15 + j * 10, (0.0, 0.5, 0.25, 0.75)[j]) for j in range(4)]

        def flake(pen, x, y, f):
            pen.ellipse(x + 2.4 * math.sin(2 * math.pi * (f + x * 0.37)), y, 2.6, 2.6, _SNOW)
        _a_fall(cv, p, spots, cy + 1, cy + 22, 1, 0.2, flake)
        _a_cloud(cv, cx, cy - s * 0.25 + 0.5 * _wave(p), s * 0.62)
    else:  # thunder
        f = _FLASH[i % len(_FLASH)]
        glow = _layer()
        _Pen(glow).ellipse(cx, cy - 2, 26, 18, _BOLT)
        glow = glow.filter(ImageFilter.GaussianBlur(7 * _SS))       # a soft flash, not a disc
        _put(cv, glow, 0.45 * f)
        _a_cloud(cv, cx, cy - s * 0.25, s * 0.62, _mix(_CLOUD, (214, 218, 232), 0.5 * f))
        _a_bolt(cv, cx, cy + 3, 0.95, f)
    return cv.resize((_LW, _LH), Image.LANCZOS)


def symbol_frames(name, day, size, n=FRAMES):
    """The `n` RGBA pictures of one weather symbol's loop (the last one leads
    back to the first), made on first use and kept in a small LRU cache: the
    same list comes back every time."""
    key = (name, bool(day), int(size), int(n))
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
            return hit
    frames = [_frame(name, bool(day), float(size), i / float(n), i) for i in range(n)]
    with _cache_lock:
        _cache[key] = frames
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    return frames


# ---- weather ---------------------------------------------------------------

def _weather_state(data, now):
    """("value", dict) | ("loading", None) | ("unknown", None)"""
    if data is None or not data.get("value"):
        return "loading", None
    if _is_stale(data, now):
        return "unknown", None
    return "value", data["value"]


def _weather_img(opts, data, now, tr, symbol=True):
    """The weather key and, for a value, what its symbol is made of: (picture,
    (name, day, size, top)) or (picture, None). With `symbol` False the symbol
    is left out, for the animated key to paste its frames there."""
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _BG)
    d = ImageDraw.Draw(img)
    unit = "f" if opts.get("unit") == "f" else "c"
    place = _place_name(opts.get("place"))
    state, v = _weather_state(data, now)
    minmax = bool(opts.get("minmax")) and state == "value" and v.get("min") is not None and v.get("max") is not None
    info = None
    if state == "value":
        sym = feeds.symbol(v["code"], v["day"])
        top = 26 if minmax else 29
        size = 30 if minmax else 34
        if symbol:
            _symbol(d, sym, v["day"], ICON_SIZE / 2, top, size)
        info = (sym, bool(v["day"]), size, top)
        text = _degrees(v["temp"], unit)
        _centered(d, 59 if minmax else 66, text, _fit(d, text, ICON_SIZE - 12, (30, 27, 24, 21)), _FG)
        if minmax:
            mm = "%s / %s" % (_degrees(v["min"], unit), _degrees(v["max"], unit))
            _centered(d, 77, mm, _fit(d, mm, ICON_SIZE - 8, (13, 12, 11, 10)), _DIM)
    else:
        text = tr("lk_loading") if state == "loading" else "-"
        _centered(d, 40, text, dpi._font(34), _FG if state == "loading" else _DIM)
    if place:
        f = _fit(d, place, ICON_SIZE - 8, (14, 13, 12, 11))
        if not _covers(f, place[:MAX_TITLE]) and opts.get("lat") is not None and opts.get("lon") is not None:
            place = "%.1f,%.1f" % (opts["lat"], opts["lon"])      # a name the font cannot draw: its coordinates
            f = _fit(d, place, ICON_SIZE - 8, (14, 13, 12, 11))
        _centered(d, 91, _cut(d, place, f, ICON_SIZE - 6), f, _DIM)
    return img, info


def render_weather_key(opts, data, now, tr):
    """The still picture of a weather key (the setting "Animations on keys" off)."""
    return _weather_img(opts, data, now, tr)[0]


def weather_anim(opts, data, now, tr):
    """(base, frames, (x, y)) of an animated weather key, or None when there is
    no symbol to move (loading, no value). `base` is the key without its symbol,
    drawn once per change of data; a tick pastes frames[i] at (x, y)."""
    base, info = _weather_img(opts, data, now, tr, symbol=False)
    if info is None:
        return None
    sym, day, size, top = info
    x, y = symbol_origin(top)
    return base, symbol_frames(sym, day, size), (x, y)


def render_weather_frames(opts, data, now, tr):
    """All the frames of an animated weather key as RGB pictures, or just the
    still one in a list when it has nothing to move. Used for the GIF of the
    virtual pads, the phone and the pad windows."""
    a = weather_anim(opts, data, now, tr)
    if a is None:
        return [render_weather_key(opts, data, now, tr)]
    base, frames, at = a
    return [compose(base, f, at) for f in frames]


def compose(base, frame, at):
    """A copy of `base` with the symbol frame pasted on it: all a tick costs."""
    img = base.copy()
    img.paste(frame, at, frame)
    return img


def gif_data_url(frames, ms=FRAME_MS):
    """The frames as an endless animated GIF data URL (one picture: a PNG)."""
    if len(frames) < 2:
        return png_data_url(frames[0])
    buf = io.BytesIO()
    frames[0].save(buf, "GIF", save_all=True, append_images=frames[1:], duration=ms, loop=0, disposal=1)
    return "data:image/gif;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


# ---- countdown -------------------------------------------------------------

def countdown_text(remaining):
    if remaining >= 86400:
        hours = int(math.ceil(remaining / 3600.0))
        days, h = divmod(hours, 24)
        return "%dd %dh" % (days, h), "lk_unit_days"
    if remaining <= 0:
        return "0:00", ""
    s = int(math.ceil(remaining))
    if remaining >= 3600:
        return "%d:%02d" % (s // 3600, (s % 3600) // 60), "lk_unit_hours"
    return "%d:%02d" % (s // 60, s % 60), "lk_unit_minutes"


def countdown_next_change(at, now):
    r = at - now
    if r <= 0:
        return 1.0 if now - at < FLASH_SECONDS else None
    if r >= 86400:
        delay = r - 3600 * (math.ceil(r / 3600.0) - 1)
    else:
        s = int(math.ceil(r))
        if r >= 3600:
            delay = r - (s - s % 60 - 1)
        else:
            delay = r - (s - 1)
    return max(MIN_DELAY, delay)


def _flash_on(at, now):
    return 0 <= now - at < FLASH_SECONDS and int(now - at) % 2 == 0


def _at_label(at):
    try:
        t = datetime.strptime(at[:16], "%Y-%m-%dT%H:%M")
    except (TypeError, ValueError):
        return ""
    return "%02d.%02d. %02d:%02d" % (t.day, t.month, t.hour, t.minute)


def render_countdown_key(opts, at, now, tr):
    flash = at is not None and _flash_on(at, now)
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _RED if flash else _BG)
    d = ImageDraw.Draw(img)
    label = (opts.get("label") or "").strip()
    dim = _FG if flash else _DIM
    if label:
        f = _fit(d, label, ICON_SIZE - 8, (15, 14, 13, 12, 11))
        _centered(d, 13, _cut(d, label, f, ICON_SIZE - 6), f, dim)
    if at is None:
        _centered(d, 52, "-", dpi._font(34), dim)
        return img
    text, unit = countdown_text(at - now)
    _centered(d, 48, text, _fit(d, text, ICON_SIZE - 8, (38, 34, 30, 27, 24, 21, 18)), _FG)
    if unit:
        _centered(d, 72, tr(unit), dpi._font(13), dim)
    when = _at_label(opts.get("at"))
    if when:
        _centered(d, 91, when, dpi._font(12), dim)
    return img


# ---- calendar --------------------------------------------------------------

def _calendar_state(opts, data, now):
    """("setup" | "loading" | "unknown" | "none" | "event", value)"""
    if "source" in opts and not opts["source"] and not opts.get("feed"):
        return "setup", None
    if data is None or (not data.get("value") and not data.get("ok") and not data.get("at")):
        return "loading", None
    if _is_stale(data, now):
        return "unknown", None
    if not data.get("value"):
        return "none", None
    if data["value"]["end"] <= now:
        return "loading", None       # it is over: the service asks again at its end
    return "event", data["value"]


def _day_word(when, now, tr, local):
    """The word for the day of `when` (epoch): "" today, Tomorrow, a weekday, a date."""
    a = datetime.fromtimestamp(when, local)
    b = datetime.fromtimestamp(now, local)
    diff = (a.date() - b.date()).days
    if diff <= 0:
        return ""
    if diff == 1:
        return tr("lk_tomorrow")
    if diff <= 6:
        return tr("lk_wd_%d" % a.weekday())
    return "%02d.%02d." % (a.day, a.month)


def _calendar_when(v, now, tr, local):
    if v["all_day"]:
        if v["start"] <= now < v["end"]:
            return tr("lk_all_day")
        return _day_word(v["start"], now, tr, local) or tr("lk_all_day")
    if v["start"] <= now < v["end"]:
        return tr("lk_now")
    t = datetime.fromtimestamp(v["start"], local)
    word = _day_word(v["start"], now, tr, local)
    return ((word + " ") if word else "") + "%02d:%02d" % (t.hour, t.minute)


def render_calendar_key(opts, data, now, tr, local=None):
    local = _local(local)
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _BG)
    d = ImageDraw.Draw(img)
    state, v = _calendar_state(opts, data, now)
    if state == "event":
        when = _calendar_when(v, now, tr, local)
        f = _fit(d, when, ICON_SIZE - 8, (22, 20, 18, 16, 14, 12))
        _centered(d, 15, when, f, _BLUE)
        font = dpi._font(15)
        lines = _wrap(d, v["title"], font, ICON_SIZE - 10, 3)
        y = 38
        for ln in lines:
            _centered(d, y, ln, font, _FG)
            y += 18
    else:
        words = {"setup": tr("lk_setup"), "loading": tr("lk_loading"), "unknown": "-", "none": tr("lk_no_events")}
        text = words[state]
        font = dpi._font(34) if state in ("loading", "unknown") else dpi._font(15)
        lines = [text] if state in ("loading", "unknown") else _wrap(d, text, font, ICON_SIZE - 10, 3)
        y = 51 - (len(lines) - 1) * 9
        for ln in lines:
            _centered(d, y, ln, font, _DIM if state != "loading" else _FG)
            y += 18
    name = (opts.get("name") or "").strip()
    if name:
        f = dpi._font(12)
        _centered(d, 92, _cut(d, name, f, ICON_SIZE - 6), f, _DIM)
    return img


def _next_midnight(now, local):
    n = datetime.fromtimestamp(now, local)
    nxt = datetime.combine(n.date() + timedelta(days=1), datetime.min.time(), tzinfo=local)
    return nxt.timestamp() - now


def calendar_next_change(data, now, local=None):
    local = _local(local)
    if data is None:
        return None
    cands = []
    at = float(data.get("at") or 0)
    if at and at + STALE_S > now:
        cands.append(at + STALE_S - now)
    v = data.get("value")
    if v:
        for t in (v["start"], v["end"]):
            if t > now:
                cands.append(t - now)
        cands.append(_next_midnight(now, local))
    cands = [c for c in cands if c > 0]
    return max(MIN_DELAY, min(cands)) if cands else None


def weather_next_change(data, now):
    """Seconds until a stale value turns into "-", or None."""
    if data is None or not data.get("value"):
        return None
    left = float(data.get("at") or 0) + STALE_S - now
    return max(MIN_DELAY, left) if left > 0 else None


# ---- one line for a screen reader ------------------------------------------

def key_text(kind, opts, data, now, tr, local=None):
    local = _local(local)
    if kind == "weather":
        state, v = _weather_state(data, now)
        place = _place_name(opts.get("place"))
        if state == "value":
            head = _degrees(v["temp"], "f" if opts.get("unit") == "f" else "c")
        else:
            head = tr("lk_loading") if state == "loading" else "-"
        return (head + " " + place).strip()
    if kind == "calendar":
        state, v = _calendar_state(opts, data, now)
        if state == "setup":
            return tr("lk_setup")
        if state == "loading":
            return tr("lk_loading")
        if state == "unknown":
            return "-"
        if state == "none":
            return tr("lk_no_events")
        return (v["title"] + " " + _calendar_when(v, now, tr, local)).strip()
    at = data
    if at is None:
        return "-"
    text = countdown_text(at - now)[0]
    label = (opts.get("label") or "").strip()
    return (text + " " + label).strip()


def render(kind, opts, data, now, tr, local=None):
    if kind == "weather":
        return render_weather_key(opts, data, now, tr)
    if kind == "calendar":
        return render_calendar_key(opts, data, now, tr, local)
    return render_countdown_key(opts, data, now, tr)
