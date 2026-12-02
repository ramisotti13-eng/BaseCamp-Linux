"""Live DisplayPad keys: a clock and PC info, drawn by the application.

Five action types draw their key themselves and keep it up to date:

  clock     the time. The value is a list of options, e.g. "digital,24h" or
            "analog,12h,seconds": digital or analog, 24h or 12h, with or
            without seconds. Drawn again at each minute, or each second with
            seconds on.
  pc_info   one number of the computer: cpu, ram, disk (the disk holding /),
            net (MB/s sent and received), or gpu where the driver tells it.
            Read every two seconds (core/metrics.py) and sent only when the
            picture changed.
  timer, stopwatch, counter
            the state in core/timer_keys.py (kept across page switches),
            drawn like the clock: text on the key. Redrawn each second only
            while one runs (a timer or stopwatch) or flashes (a finished
            timer); a key that waits is drawn once.

They take the path the widget plugins take (see pages.py and service.py): a
frame is written to the frame directory under a widget's name,
dp_live_p<page>_k<key>.png, put into the live image map (so the editor
shows it and a full page upload sends it), and queued for the device worker,
which sends it while it holds the pad. So the frame stays out of the stored
configuration, a page switch keeps it on its own key and nowhere else, and a
GIF animation on the same page takes it along. A GIF of its own would not do:
its frames are drawn in advance, and a clock is not.

LiveKeys runs on the core scheduler, as everything of the service does: one
timer, armed for the next key that is due, and only for the keys of the page
on the pad. Nothing is drawn for a page that is not shown, and nothing at
all while paused (the pad dark or showing its lock screen) or after stop().

Also here, the pictures the lock screen spreads across the pad (612 x 204,
split into the twelve keys): a large clock, the user's own picture, and the
BaseCamp Linux logo.
"""
import math
import os
import re
import time

from PIL import Image, ImageDraw, ImageOps

from core.devices.displaypad import images as dpi
from core.devices.displaypad.actions import LIVE_TYPES  # noqa: F401 (named here too)
from core.devices.displaypad.protocol import ICON_SIZE, KEYS_PER_ROW, NUM_KEYS
from core.spotify_keys import is_song_info
from core.status_keys import ALERT_KINDS, LABELS, parse_value as parse_status
from core.timer_keys import KINDS as COUNT_KINDS, KeyStates

PC_INFO_NAMES = ("cpu", "ram", "disk", "net", "gpu", "cpu_temp")
#: Weather, the next calendar event and a countdown (core/livekeys/draw.py).
INFO_KINDS = ("weather", "calendar", "countdown")

SCREEN_W = ICON_SIZE * KEYS_PER_ROW                 # 612
SCREEN_H = ICON_SIZE * (NUM_KEYS // KEYS_PER_ROW)   # 204

_BG = (12, 14, 20)
_FG = (255, 255, 255)
_DIM = (150, 156, 175)
_ACCENT = (0, 56, 226)          # the logo's blue
_TRACK = (44, 48, 62)
_SECOND = (253, 157, 2)         # the penguin's beak


# ── Options ───────────────────────────────────────────────────────────────────

def parse_clock(value):
    """{style: digital|analog, hours: 24|12, seconds: bool} from a clock key's
    value; anything not understood keeps its default (digital, 24h, none)."""
    toks = {t for t in re.split(r"[,;\s]+", str(value or "").lower()) if t}
    return {"style": "analog" if "analog" in toks else "digital",
            "hours": 12 if toks & {"12h", "12"} else 24,
            "seconds": bool(toks & {"seconds", "sec"})}


def clock_value(style="digital", hours=24, seconds=False):
    """The stored value for those options (the inverse of parse_clock)."""
    return ",".join([("analog" if style == "analog" else "digital"),
                     "12h" if int(hours) == 12 else "24h"]
                    + (["seconds"] if seconds else []))


def parse_pc_info(value):
    """Which number a PC-info key shows; cpu when the value says none."""
    v = str(value or "").strip().lower()
    return v if v in PC_INFO_NAMES else "cpu"


def key_spec(action):
    """("clock", options) or ("pc_info", name) for a live key's action dict,
    else None."""
    if not isinstance(action, dict):
        return None
    kind = action.get("type")
    if kind == "clock":
        return ("clock", parse_clock(action.get("action")))
    if kind == "pc_info":
        return ("pc_info", parse_pc_info(action.get("action")))
    if kind in COUNT_KINDS:
        return (kind, str(action.get("action") or ""))
    if kind == "status":
        return ("status", parse_status(action.get("action")))
    if kind == "spotify" and is_song_info(action.get("action")):
        return ("spotify", {})
    if kind == "discord":
        from core import discord_keys
        sk = discord_keys.state_kind(action.get("action"))
        if sk:
            return ("status", {"kind": sk, "on": "", "off": ""})
    if kind == "steam":
        from core import steam_keys
        if steam_keys.is_now(action.get("action")):
            return ("steam", {})
    if kind in INFO_KINDS:
        from core.livekeys import feeds
        if kind == "weather":
            opts = feeds.parse_weather(action.get("action"))
            opts["feed"] = feeds.weather_feed(opts)
        elif kind == "calendar":
            opts = feeds.parse_calendar(action.get("action"))
            opts["feed"] = feeds.calendar_feed(opts)
        else:
            opts = feeds.parse_countdown(action.get("action"))
            opts["epoch"] = feeds.countdown_epoch(opts["at"]) if opts["at"] else None
        return (kind, opts)
    return None


def period(spec):
    """Seconds between two drawings of a key."""
    if spec[0] == "clock":
        return 1.0 if spec[1]["seconds"] else 60.0
    if spec[0] in COUNT_KINDS:
        return 1.0
    if spec[0] in INFO_KINDS or spec[0] == "steam":
        return 90000.0           # they follow their own next change (core/livekeys/draw.py)
    return LiveKeys.PC_INFO_SECONDS


def next_due(spec, t):
    """When a key drawn at `t` is to be drawn next. A clock follows the
    clock on the wall: the next full second or minute."""
    if spec[0] == "clock":
        step = period(spec)
        return (math.floor(t / step + 1e-9) + 1) * step
    return t + LiveKeys.PC_INFO_SECONDS


# ── Drawing a key ─────────────────────────────────────────────────────────────

def _fit(draw, text, max_w, sizes):
    """The largest of `sizes` at which `text` is at most `max_w` wide."""
    font = None
    for size in sizes:
        font = dpi._font(size)
        if draw.textlength(text, font=font) <= max_w:
            return font
    return font


def _centered(draw, cy, text, font, fill, width=ICON_SIZE, x0=0):
    """Draw `text` centered on x and on the line y = cy."""
    box = draw.textbbox((0, 0), text, font=font)
    w, h = box[2] - box[0], box[3] - box[1]
    draw.text((x0 + (width - w) / 2 - box[0], cy - h / 2 - box[1]), text,
              font=font, fill=fill)


def _clock_parts(lt, hours, seconds):
    """("14:05[:09]", None) or ("2:05[:09]", "PM")."""
    h = lt.tm_hour
    ampm = None
    if hours == 12:
        ampm = "AM" if h < 12 else "PM"
        h = h % 12 or 12
        text = "%d:%02d" % (h, lt.tm_min)
    else:
        text = "%02d:%02d" % (h, lt.tm_min)
    if seconds:
        text += ":%02d" % lt.tm_sec
    return text, ampm


def _date(lt, hours, year=False):
    if hours == 12:
        return "%02d/%02d" % (lt.tm_mon, lt.tm_mday) + ("/%d" % lt.tm_year if year else "")
    return "%02d.%02d." % (lt.tm_mday, lt.tm_mon) + ("%d" % lt.tm_year if year else "")


def render_clock_key(t, opts):
    """A clock key showing the local time at epoch seconds `t`."""
    lt = time.localtime(t)
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _BG)
    draw = ImageDraw.Draw(img)
    if opts.get("style") == "analog":
        _analog(draw, lt, opts.get("seconds"))
        return img
    text, ampm = _clock_parts(lt, opts.get("hours", 24), opts.get("seconds"))
    font = _fit(draw, text, ICON_SIZE - 8, (38, 34, 30, 27, 24, 21, 18))
    _centered(draw, 42 if ampm else 46, text, font, _FG)
    if ampm:
        _centered(draw, 70, ampm, dpi._font(15), (110, 150, 255))
    _centered(draw, 90, _date(lt, opts.get("hours", 24)), dpi._font(12), _DIM)
    return img


def _analog(draw, lt, seconds):
    cx = cy = ICON_SIZE / 2
    r = ICON_SIZE / 2 - 5
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(20, 22, 30),
                 outline=(80, 86, 104), width=2)

    def point(deg, length):
        a = math.radians(deg)
        return cx + length * math.sin(a), cy - length * math.cos(a)

    for i in range(12):
        quarter = i % 3 == 0
        draw.line([point(i * 30, r - (12 if quarter else 8)), point(i * 30, r - 3)],
                  fill=_FG if quarter else _DIM, width=3 if quarter else 2)
    sec = lt.tm_sec if seconds else 0
    minute = lt.tm_min + sec / 60.0
    hour = (lt.tm_hour % 12) + minute / 60.0
    draw.line([(cx, cy), point(hour * 30, r * 0.52)], fill=_FG, width=5)
    draw.line([(cx, cy), point(minute * 6, r * 0.80)], fill=_FG, width=3)
    if seconds:
        draw.line([point(lt.tm_sec * 6 + 180, r * 0.18), point(lt.tm_sec * 6, r * 0.86)],
                  fill=_SECOND, width=1)
    draw.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=_SECOND if seconds else _FG)


_PC_LABELS = {"cpu": "CPU", "ram": "RAM", "disk": "DISK", "net": "NET", "gpu": "GPU",
               "cpu_temp": "TEMP"}


def _rate(mbs):
    """("1.2", "MB/s") for a rate in MB/s."""
    if mbs < 1.0:
        return "%d" % round(mbs * 1000), "KB/s"
    if mbs < 10.0:
        return "%.1f" % mbs, "MB/s"
    return "%d" % round(mbs), "MB/s"


def render_pc_info_key(name, value):
    """A PC-info key: what it shows, the number, and a bar for a percentage.
    `value` is a percentage (MB/s for net), or None when unknown. Numbers
    are rounded as shown, so the picture changes only when they do."""
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _BG)
    draw = ImageDraw.Draw(img)
    _centered(draw, 15, _PC_LABELS.get(name, name.upper()), dpi._font(15), _DIM)
    if value is None:
        _centered(draw, 52, "\u2013", dpi._font(34), _FG)
        return img
    if name == "net":
        text, unit = _rate(max(0.0, float(value)))
        _centered(draw, 50, text, _fit(draw, text, ICON_SIZE - 10, (36, 32, 28, 24)), _FG)
        _centered(draw, 82, unit, dpi._font(14), _DIM)
        return img
    pct = max(0, min(100, int(round(float(value)))))
    text = ("%d \u00b0C" % int(round(float(value)))) if name == "cpu_temp" else "%d%%" % pct
    _centered(draw, 50, text, _fit(draw, text, ICON_SIZE - 10, (36, 32, 28)), _FG)
    x0, x1, y0, y1 = 12, ICON_SIZE - 12, 78, 86
    draw.rectangle([x0, y0, x1, y1], fill=_TRACK)
    if pct:
        draw.rectangle([x0, y0, x0 + round((x1 - x0) * pct / 100), y1], fill=_ACCENT)
    return img


_ERROR_RED = (200, 28, 28)


def render_error_key():
    """The red tile a key flashes when its HTTP request or MQTT publish
    failed: a white exclamation mark on red."""
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _ERROR_RED)
    draw = ImageDraw.Draw(img)
    _centered(draw, ICON_SIZE / 2, "!", dpi._font(64), _FG)
    return img


_RING_TRACK = (60, 60, 60)
_RING_FILL = (255, 255, 255)
_RING_WIDTH = 4
_RING_INSET = 5


def draw_progress_ring(img, fraction):
    """A copy of the key tile `img` (102x102) with THE progress ring of a key:
    a grey track all round and a white arc from 12 o'clock clockwise over
    `fraction` (0..1) of the circle; None means the whole ring (a sound of
    unknown length). 4 px wide, its outer edge 5 px inside the tile. Grey and
    white read the same in BGR and RGB. Drawn for a running step list and for
    a playing sound alike (core/key_ring.py decides which one shows)."""
    out = img.convert("RGB").copy()
    draw = ImageDraw.Draw(out)
    box = [_RING_INSET, _RING_INSET, ICON_SIZE - 1 - _RING_INSET, ICON_SIZE - 1 - _RING_INSET]
    draw.ellipse(box, outline=_RING_TRACK, width=_RING_WIDTH)
    if fraction is None:
        f = 1.0
    else:
        try:
            f = max(0.0, min(1.0, float(fraction)))
        except (TypeError, ValueError):
            f = 0.0
    if f >= 1.0:
        draw.ellipse(box, outline=_RING_FILL, width=_RING_WIDTH)
    elif f > 0:
        draw.arc(box, -90, -90 + 360.0 * f, fill=_RING_FILL, width=_RING_WIDTH)
    return out


_COUNT_LABELS = {"timer": "TIMER", "stopwatch": "STOP", "counter": "COUNT"}
_RUN_GREEN = (70, 210, 120)
_PAUSE_AMBER = (253, 157, 2)


def render_count_key(kind, view):
    """A timer, stopwatch or counter key from core.timer_keys' view: its name
    above, the time (or the count) large, a bar for a timer and a small
    mark for running, paused or done. A timer that has finished flashes red."""
    flash_on = bool(view.get("flash_on"))
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _ERROR_RED if flash_on else _BG)
    draw = ImageDraw.Draw(img)
    state = view.get("state")
    _centered(draw, 14, _COUNT_LABELS.get(kind, kind.upper()), dpi._font(13),
              _FG if flash_on else _DIM)
    text = str(view.get("text", ""))
    _centered(draw, 50, text, _fit(draw, text, ICON_SIZE - 8, (38, 34, 30, 27, 24, 21, 18, 15)), _FG)
    if state == "running":
        draw.polygon([(46, 70), (46, 82), (57, 76)], fill=_RUN_GREEN)
    elif state == "paused":
        draw.rectangle([46, 70, 50, 82], fill=_PAUSE_AMBER)
        draw.rectangle([55, 70, 59, 82], fill=_PAUSE_AMBER)
    elif state == "done":
        _centered(draw, 76, "!", dpi._font(18), _FG)
    if kind == "timer":
        x0, x1, y0, y1 = 12, ICON_SIZE - 12, 90, 96
        draw.rectangle([x0, y0, x1, y1], fill=_TRACK)
        frac = float(view.get("frac", 0.0))
        if frac > 0:
            draw.rectangle([x0, y0, x0 + round((x1 - x0) * frac), y1],
                           fill=_FG if flash_on else _ACCENT)
    return img


# ── Status keys (B7) ─────────────────────────────────────────────────────────

_ST_RED = (235, 64, 64)
_ST_GREEN = (70, 210, 120)
_ST_GREY = (110, 114, 128)
_ST_NEUTRAL = (150, 156, 175)


def status_color(kind, state):
    """The ring colour: red for muted, recording or streaming, green for the
    other state (and for a lock that is on), grey when unavailable, neutral
    for a lock that is off."""
    if state not in ("on", "off"):
        return _ST_GREY
    alert = kind in ALERT_KINDS
    if state == "on":
        return _ST_RED if alert else _ST_GREEN
    return _ST_GREEN if alert else _ST_NEUTRAL


def _status_symbol(draw, kind, col, slash):
    """A simple symbol inside the ring (centre 51, 42)."""
    if kind in ("mic_mute", "discord_mute"):
        draw.rounded_rectangle([45, 27, 57, 47], radius=6, fill=col)
        draw.arc([39, 34, 63, 56], 0, 180, fill=col, width=3)
        draw.line([51, 56, 51, 60], fill=col, width=3)
    elif kind == "discord_deaf":
        # a headset: the band over two ear cups
        draw.arc([36, 27, 66, 57], 180, 360, fill=col, width=4)
        draw.rounded_rectangle([33, 42, 42, 56], radius=3, fill=col)
        draw.rounded_rectangle([60, 42, 69, 56], radius=3, fill=col)
    elif kind == "speaker_mute":
        draw.polygon([(34, 37), (42, 37), (52, 29), (52, 55), (42, 47), (34, 47)], fill=col)
        if not slash:
            draw.arc([50, 33, 62, 51], -55, 55, fill=col, width=3)
            draw.arc([53, 28, 69, 56], -55, 55, fill=col, width=3)
    elif kind == "caps_lock":
        draw.polygon([(51, 27), (66, 43), (58, 43), (58, 51), (44, 51), (44, 43), (36, 43)], fill=col)
        draw.rectangle([44, 55, 58, 58], fill=col)
    elif kind == "num_lock":
        _centered(draw, 42, "1", dpi._font(34), col)
    elif kind == "obs_record":
        draw.ellipse([39, 30, 63, 54], fill=col)
    elif kind == "obs_stream":
        draw.ellipse([46, 37, 56, 47], fill=col)
        for r in (13, 21):
            draw.arc([51 - r, 42 - r, 51 + r, 42 + r], -45, 45, fill=col, width=3)
            draw.arc([51 - r, 42 - r, 51 + r, 42 + r], 135, 225, fill=col, width=3)
    if slash:
        draw.line([33, 24, 69, 60], fill=col, width=5)


def _picture(path):
    """The user's picture as a key image, or None when it cannot be read."""
    if not path:
        return None
    try:
        with Image.open(path) as im:
            return ImageOps.fit(im.convert("RGB"), (ICON_SIZE, ICON_SIZE))
    except Exception:
        return None


def render_status_key(kind, state, on_path="", off_path=""):
    """A status key: the user's own picture for its state when there is one
    (not for unavailable), else a coloured ring with a symbol and a label."""
    if state in ("on", "off"):
        pic = _picture(on_path if state == "on" else off_path)
        if pic is not None:
            return pic
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _BG)
    draw = ImageDraw.Draw(img)
    col = status_color(kind, state)
    draw.ellipse([21, 12, 81, 72], outline=col, width=5)
    _status_symbol(draw, kind, col, state == "on" and kind in (
        "mic_mute", "speaker_mute", "discord_mute", "discord_deaf"))
    label = LABELS.get(kind, "?")
    _centered(draw, 90, label, dpi._font(15), _DIM if state == "unavailable" else _FG)
    return img


_SP_GREEN = (29, 185, 84)
_SP_GREY = (70, 76, 92)


def _wrap(draw, text, font, max_w, max_lines):
    """`text` broken at spaces into at most `max_lines` lines of at most
    `max_w` pixels. A word too long for a line is cut; a text that does not
    fit ends in "..."."""
    words = str(text or "").split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
            cur = ""
        while draw.textlength(w, font=font) > max_w and len(w) > 1:
            n = len(w)
            while n > 1 and draw.textlength(w[:n], font=font) > max_w:
                n -= 1
            lines.append(w[:n])
            w = w[n:]
        cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and draw.textlength(last + "...", font=font) > max_w:
            last = last[:-1]
        lines[-1] = last + "..."
    return lines


def _cover_picture(data_url):
    """The cover (a data URL of core/dashboard/media.py) as a key-sized image,
    or None."""
    if not data_url or "," not in data_url:
        return None
    try:
        import base64
        import io
        with Image.open(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1]))) as im:
            return ImageOps.fit(im.convert("RGB"), (ICON_SIZE, ICON_SIZE))
    except Exception:
        return None


def render_spotify_key(state):
    """A song_info key: the cover as the background (darkened), the title and
    the artist over it. Spotify closed, or nothing playing: a neutral dark key
    with a note and the word Spotify. `state` is SpotifyKeys.state()."""
    state = state or {}
    title, artist = state.get("title") or "", state.get("artist") or ""
    up = bool(state.get("running"))
    running = up and bool(title or artist)
    cover = _cover_picture(state.get("cover")) if running else None
    if cover is not None:
        img = Image.blend(cover, Image.new("RGB", (ICON_SIZE, ICON_SIZE), (0, 0, 0)), 0.55)
    else:
        img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _BG)
    draw = ImageDraw.Draw(img)
    if not running:
        col = _SP_GREEN if up else _SP_GREY
        draw.ellipse([33, 38, 52, 54], fill=col)
        draw.rectangle([48, 14, 53, 46], fill=col)
        draw.polygon([(53, 14), (68, 20), (68, 28), (53, 22)], fill=col)
        _centered(draw, 78, "Spotify", dpi._font(15), _FG if up else _DIM)
        return img
    tf, af = dpi._font(14), dpi._font(12)
    lines = _wrap(draw, title, tf, ICON_SIZE - 10, 2)
    alines = _wrap(draw, artist, af, ICON_SIZE - 10, 1)
    if state.get("status") == "Paused":
        draw.rectangle([ICON_SIZE - 20, 8, ICON_SIZE - 16, 20], fill=_FG)
        draw.rectangle([ICON_SIZE - 11, 8, ICON_SIZE - 7, 20], fill=_FG)
    y = ICON_SIZE - 6 - (len(lines) * 17 + (15 if alines else 0))
    for line in lines:
        _centered(draw, y + 8, line, tf, _FG)
        y += 17
    for line in alines:
        _centered(draw, y + 7, line, af, _SP_GREEN)
    return img


def render_steam_key(cover_path, name, seconds, none_text="No game"):
    """A "Steam now playing" key: the game's cover (centre cropped, darker at
    the bottom) with the play time in a bar at the foot, "1:23" from an hour
    on and "23 min" before. No game (`seconds` None): a quiet dark card with
    a controller and `none_text`. Without a cover the name stands in."""
    if seconds is None:
        img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), _BG)
        d = ImageDraw.Draw(img)
        col = _DIM
        d.rounded_rectangle([26, 30, 76, 56], radius=12, outline=col, width=3)
        d.line([36, 43, 44, 43], fill=col, width=3)
        d.line([40, 39, 40, 47], fill=col, width=3)
        d.ellipse([57, 38, 61, 42], fill=col)
        d.ellipse([63, 43, 67, 47], fill=col)
        _centered(d, 78, none_text, _fit(d, none_text, ICON_SIZE - 10, (15, 13, 11)), _DIM)
        return img
    from core.steam_keys import play_time_text
    cover = None
    if cover_path:
        try:
            with Image.open(cover_path) as im:
                cover = ImageOps.fit(im.convert("RGB"), (ICON_SIZE, ICON_SIZE))
        except Exception:
            cover = None
    img = cover if cover is not None else Image.new("RGB", (ICON_SIZE, ICON_SIZE), _BG)
    d = ImageDraw.Draw(img)
    if cover is None:
        font = dpi._font(14)
        lines = _wrap(d, name, font, ICON_SIZE - 10, 3)
        y = 14
        for line in lines:
            _centered(d, y + 8, line, font, _FG)
            y += 18
    bar = Image.new("RGB", (ICON_SIZE, 26), (0, 0, 0))
    img.paste(Image.blend(img.crop((0, ICON_SIZE - 26, ICON_SIZE, ICON_SIZE)), bar, 0.7),
              (0, ICON_SIZE - 26))
    d = ImageDraw.Draw(img)
    _centered(d, ICON_SIZE - 13, play_time_text(seconds), dpi._font(15), _FG)
    return img


def render_key(spec, t, values):
    if spec[0] == "clock":
        return render_clock_key(t, spec[1])
    return render_pc_info_key(spec[1], values.get(spec[1]))


# ── The lock screen: one picture across the pad ───────────────────────────────

def render_clock_screen(t, hours=24):
    """The time across the upper row of keys, the date across the lower."""
    lt = time.localtime(t)
    img = Image.new("RGB", (SCREEN_W, SCREEN_H), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    text, ampm = _clock_parts(lt, hours, False)
    if ampm:
        text += " " + ampm
    font = _fit(draw, text, SCREEN_W - 40, (84, 76, 68, 60, 52, 44))
    _centered(draw, ICON_SIZE / 2, text, font, _FG, width=SCREEN_W)
    _centered(draw, ICON_SIZE * 1.5, _date(lt, hours, year=True), dpi._font(40), _DIM,
              width=SCREEN_W)
    return img


_LOGO_CACHE = {}


def _logo_mark(path):
    """The wedge and penguin of resources/logo.png, without the word under
    them: the rows down to the first fully clear row after the drawing
    starts. The whole picture if there is no such gap."""
    key = (path, os.path.getmtime(path))
    if key in _LOGO_CACHE:
        return _LOGO_CACHE[key]
    logo = Image.open(path).convert("RGBA")
    alpha = logo.getchannel("A")
    box = alpha.getbbox() or (0, 0, logo.width, logo.height)
    bottom = box[3]
    seen = False
    for y in range(box[1], box[3]):
        filled = alpha.crop((0, y, logo.width, y + 1)).getbbox() is not None
        if filled:
            seen = True
        elif seen:
            bottom = y
            break
    mark = logo.crop((box[0], box[1], box[2], bottom))
    mark = mark.crop(mark.getchannel("A").getbbox() or (0, 0, mark.width, mark.height))
    _LOGO_CACHE.clear()
    _LOGO_CACHE[key] = mark
    return mark


def logo_path(res_path):
    return os.path.join(res_path, "resources", "logo.png")


def render_logo_screen(res_path):
    """The BaseCamp Linux logo (the penguin on the wedge), centered on black."""
    img = Image.new("RGB", (SCREEN_W, SCREEN_H), (0, 0, 0))
    try:
        mark = _logo_mark(logo_path(res_path))
    except Exception:
        return img
    mark = mark.copy()
    mark.thumbnail((SCREEN_W - 40, SCREEN_H - 24), Image.LANCZOS)
    img.paste(mark, ((SCREEN_W - mark.width) // 2, (SCREEN_H - mark.height) // 2), mark)
    return img


def render_startup_logo(res_path, size=(800, 240), margin=20):
    """resources/logo.png (the whole logo) centred on black, scaled to fit
    inside `size` with `margin` pixels all round: the start-up picture."""
    img = Image.new("RGB", size, (0, 0, 0))
    logo = Image.open(logo_path(res_path)).convert("RGBA")
    logo = logo.crop(logo.getchannel("A").getbbox() or (0, 0, logo.width, logo.height))
    logo.thumbnail((size[0] - 2 * margin, size[1] - 2 * margin), Image.LANCZOS)
    img.paste(logo, ((size[0] - logo.width) // 2, (size[1] - logo.height) // 2), logo)
    return img


def render_picture_screen(path):
    """The user's picture filling the pad, cut to its shape (not stretched);
    None if it cannot be read."""
    try:
        with Image.open(path) as im:
            im.seek(0)
            pic = im.convert("RGB")
    except Exception:
        return None
    return ImageOps.fit(pic, (SCREEN_W, SCREEN_H), Image.LANCZOS)


def split_screen(img):
    """The twelve key pictures of a 612 x 204 picture, key 0 top left."""
    tiles = []
    for idx in range(NUM_KEYS):
        x = (idx % KEYS_PER_ROW) * ICON_SIZE
        y = (idx // KEYS_PER_ROW) * ICON_SIZE
        tiles.append(img.crop((x, y, x + ICON_SIZE, y + ICON_SIZE)))
    return tiles


def save_png(img, path):
    """Write a picture so that a reader never finds it half written."""
    tmp = path + ".tmp"
    img.save(tmp, "PNG")
    os.replace(tmp, path)


# ── Keeping the keys up to date ───────────────────────────────────────────────

class _Anim:
    """A moving weather key: its still base (drawn once per change of data) and
    the symbol's cached frames; picture() pastes the current one."""

    def __init__(self, base, frames, at):
        self.base, self.frames, self.at = base, frames, at
        self.step = 0

    def picture(self):
        from core.livekeys import draw
        return draw.compose(self.base, self.frames[self.step], self.at)


class LiveKeys:
    """The clock and PC-info keys of the page on the pad.

    `model` is the PageModel, `scheduler` the core scheduler (every method
    runs there), `push(idx, image, send)` the service's part: announce the
    frame and, if `send`, queue it for the pad. `now()` is the wall clock in
    epoch seconds and `sampler` a core.metrics.SystemSampler (made when the
    first PC-info key needs one); both are seams for the tests.
    """

    PC_INFO_SECONDS = 2.0
    #: A timer this early still draws the time it was armed for.
    EARLY = 0.05
    #: Fired this long after a key is due, so a clock lands past the boundary.
    SLACK_MS = 15
    #: One tick for every animated key together (about 6 pictures a second).
    ANIM_MS = 160
    #: While the pad cannot take pictures (an upload, a mirror), look again this often.
    ANIM_WAIT_MS = 1000

    def __init__(self, model, scheduler, push, now=time.time, sampler=None,
                 frame_dir=None, states=None):
        self.model = model
        # The state of the timer, stopwatch and counter keys, by ("dp", page, key).
        self.states = states or KeyStates(scheduler, now=now, on_finish=self._finished)
        self.scheduler = scheduler
        self.push = push
        self.now = now
        self._sampler = sampler
        self.frame_dir = frame_dir
        self.page = None
        self.specs = {}          # key -> spec, of the page on the pad
        self.due = {}            # key -> wall time it is to be drawn again
        self.last = {}           # key -> bytes of the picture last filed
        self.handle = None
        self.paused = False
        self.stopped = False
        self.drawn = 0           # pictures drawn (for the tests)
        self.sent = 0            # pictures that changed and were filed
        # Status keys (core/status_keys.py): status(kind) -> on|off|unavailable,
        # and on_shown(kinds) is told which kinds the page on the pad shows.
        self.status = None
        self.on_shown = None
        # Song info keys (core/spotify_keys.py): spotify() -> the state dict,
        # and spotify_shown(bool) is told whether the page shows such a key.
        self.spotify = None
        self.spotify_shown = None
        # Weather and calendar keys (core/livekeys): feeds(feed id) -> the
        # feed's data or None, feeds_shown({feed id: {kind, ...}}) is told which
        # feeds the page on the pad needs (a calendar's source is in it, for
        # the service only).
        self.feeds = None
        self.feeds_shown = None
        # "Steam now playing" keys (core/steam_keys.py): steam() -> the state
        # dict, steam_shown(bool) is told whether the page shows such a key.
        self.steam = None
        self.steam_shown = None
        # A pop-up menu's live items (set_overlay): while it is a dict, these
        # are the specs and no key of the page is drawn.
        self.overlay = None
        self.overlay_kid = None
        self.overlay_images = {}     # str(key) -> frame file of an item
        # Moving weather symbols ("Animations on keys"): `animations` is the
        # setting, `anim` the keys that move now (key -> _Anim), drawn by one
        # timer (anim_handle) for all of them. The service sets `gate` (False
        # while the pad cannot take pictures) and `busy(key)` (True while the
        # last picture of the key still waits in the upload queue).
        self.animations = True
        self.anim = {}
        self.anim_handle = None
        self.gate = None
        self.busy = None
        self.ticking = False         # True while a tick files its picture (the service stays quiet)
        self.ticks = 0               # animation ticks run (for the tests)

    def set_overlay(self, specs, kid_of=None):
        """Draw `specs` ({key: spec}) instead of the page's live keys, or the
        page's again (None). Their frames go to dp_live_menu_k<key>.png and
        into `overlay_images`, never into the page's image map; a timer,
        stopwatch or counter item keeps its state under kid_of(key). Nothing
        is drawn here: the caller calls refresh()."""
        self.last.clear()
        if specs is None:
            self.overlay = self.overlay_kid = None
            self.overlay_images = {}
            return
        self.overlay = dict(specs)
        self.overlay_kid = kid_of
        self.overlay_images = {}

    # ── What there is ─────────────────────────────────────────────────────────

    @property
    def sampler(self):
        if self._sampler is None:
            from core.metrics import shared_sampler
            self._sampler = shared_sampler()
        return self._sampler

    def pc_info_names(self):
        """The numbers this computer can show (gpu only where it is read)."""
        try:
            return [n for n in PC_INFO_NAMES if n in self.sampler.available()]
        except Exception:
            return list(PC_INFO_NAMES[:4])

    def _page_specs(self):
        if self.overlay is not None:
            return dict(self.overlay)
        given = getattr(self.model, "given", None)
        if given is not None and given(self.model.current_page):
            return {}            # Companion draws every key of this page
        acts = self.model.page_actions.get(self.model.current_page) or []
        out = {}
        for idx, act in enumerate(acts[:NUM_KEYS]):
            if idx in self.model.fullscreen_group:
                continue         # a fullscreen GIF covers the key
            spec = key_spec(act)
            if spec is not None:
                out[idx] = spec
        return out

    def frame_path(self, page, idx):
        if self.frame_dir is None:
            from shared.config import FRAME_DIR
            self.frame_dir = FRAME_DIR
        return os.path.join(self.frame_dir, "dp_live_p%d_k%d.png" % (page, idx))

    # ── Following the page ────────────────────────────────────────────────────

    def refresh(self, push=True):
        """Read the page's live keys again and draw them now. `push` False
        when the whole page is about to be sent anyway."""
        if self.stopped:
            return
        if self.model.current_page != self.page:
            self.page = self.model.current_page
            self.last.clear()    # the frames on file are another page's
        self.specs = self._page_specs()
        for idx in list(self.last):
            if idx not in self.specs:
                del self.last[idx]
        self.due = {}
        self.anim = {}
        self._cancel()
        self._report()
        if not self.specs or self.paused:
            self._anim_sync()
            return
        self._draw(sorted(self.specs), self.now(), push)
        self._arm()
        self._anim_sync()

    def _report(self):
        """Tell the state source which status kinds are on show: those of the
        page on the pad, none while it is dark or stopped."""
        if self.spotify_shown is not None:
            shown = not (self.paused or self.stopped) and any(
                s[0] == "spotify" for s in self.specs.values())
            if shown != getattr(self, "_spotify_reported", None):
                self._spotify_reported = shown
                self.spotify_shown(shown)
        if self.steam_shown is not None:
            shown = not (self.paused or self.stopped) and any(
                s[0] == "steam" for s in self.specs.values())
            if shown != getattr(self, "_steam_reported", None):
                self._steam_reported = shown
                self.steam_shown(shown)
        if self.feeds_shown is not None:
            need = {}
            if not (self.paused or self.stopped):
                for kind, opts in self.specs.values():
                    if kind == "weather" and opts["feed"]:
                        need[opts["feed"]] = {"kind": "weather", "lat": opts["lat"], "lon": opts["lon"]}
                    elif kind == "calendar" and opts["feed"]:
                        need[opts["feed"]] = {"kind": "calendar", "source": opts["source"]}
            if need != getattr(self, "_feeds_reported", None):
                self._feeds_reported = need
                self.feeds_shown(dict(need))
        if self.on_shown is None:
            return
        kinds = set()
        if not (self.paused or self.stopped):
            kinds = {s[1]["kind"] for s in self.specs.values()
                     if s[0] == "status" and s[1]["kind"]}
        if kinds != getattr(self, "_reported", None):
            self._reported = kinds
            self.on_shown(set(kinds))

    def status_changed(self, kind):
        """The state of a status kind changed: draw the keys that show it."""
        if self.stopped or self.paused:
            return
        for idx in sorted(self.specs):
            spec = self.specs[idx]
            if spec[0] == "status" and spec[1]["kind"] == kind:
                self._draw([idx], self.now(), True)

    def feeds_changed(self, feed_id):
        """A feed's data changed: draw the weather and calendar keys that show it."""
        if self.stopped or self.paused:
            return
        hit = [i for i in sorted(self.specs)
               if self.specs[i][0] in ("weather", "calendar") and self.specs[i][1].get("feed") == feed_id]
        if hit:
            self._draw(hit, self.now(), True)
            self._arm()
            self._anim_sync()

    def spotify_changed(self):
        """The song changed: draw the song info keys of the page."""
        if self.stopped or self.paused:
            return
        for idx in sorted(self.specs):
            if self.specs[idx][0] == "spotify":
                self._draw([idx], self.now(), True)

    def steam_changed(self):
        """The running game changed: draw the Steam keys of the page."""
        if self.stopped or self.paused:
            return
        hit = [i for i in sorted(self.specs) if self.specs[i][0] == "steam"]
        if hit:
            self._draw(hit, self.now(), True)
            self._arm()

    def touch(self, idx, push=True):
        """A press changed key `idx`: draw it now and arm the timer for it."""
        if self.stopped or self.paused or idx not in self.specs:
            return
        self._draw([idx], self.now(), push)
        self._arm()

    def _finished(self, kid):
        """A timer reached zero: when its page is shown, it flashes now."""
        if self.overlay is not None:
            for idx in self.overlay:
                if self._kid(idx, self.model.current_page) == kid:
                    self.touch(idx)
            return
        if kid[1] == self.model.current_page and kid[2] in self.specs:
            self.touch(kid[2])

    def pause(self):
        """Draw nothing until resume(): the pad is dark or locked."""
        self.paused = True
        self._cancel()
        self._anim_sync()
        self._report()

    def resume(self, push=True):
        if self.stopped or not self.paused:
            return
        self.paused = False
        self.refresh(push=push)

    def stop(self):
        self.stopped = True
        self._cancel()
        self._anim_sync()
        self._report()
        if self._sampler is not None:
            try:
                self._sampler.stop()
            except Exception:
                pass

    # ── The timer ─────────────────────────────────────────────────────────────

    def _cancel(self):
        if self.handle is not None:
            self.scheduler.cancel(self.handle)
            self.handle = None

    def _arm(self):
        self._cancel()
        if self.paused or self.stopped or not self.due:
            return
        now = self.now()
        for idx, due in list(self.due.items()):
            # The wall clock was set back: start that key over from now.
            if due - now > period(self.specs[idx]) + 1.0:
                self.due[idx] = now
        delay = min(self.due.values()) - now
        self.handle = self.scheduler.call_later(
            max(0, int(round(delay * 1000))) + self.SLACK_MS, self._tick)

    def _tick(self):
        self.handle = None
        if self.paused or self.stopped:
            return
        now = self.now()
        due = sorted(i for i, d in self.due.items() if d <= now + self.EARLY)
        if due:
            self._draw(due, now, True)
        self._arm()

    # ── Moving weather symbols ────────────────────────────────────────────────

    def set_animations(self, on):
        """The setting changed: the weather keys are drawn again, moving or still."""
        on = bool(on)
        if on == self.animations:
            return
        self.animations = on
        self.last.clear()            # the still and the first frame differ
        self.refresh()

    def _anim_wanted(self):
        return bool(self.animations and self.anim and self.overlay is None
                    and not self.paused and not self.stopped)

    def _anim_sync(self):
        """Run the animation timer exactly while some key moves."""
        if self._anim_wanted():
            if self.anim_handle is None:
                self.anim_handle = self.scheduler.call_later(self.ANIM_MS, self._anim_tick)
        elif self.anim_handle is not None:
            self.scheduler.cancel(self.anim_handle)
            self.anim_handle = None

    def _anim_tick(self):
        self.anim_handle = None
        if not self._anim_wanted():
            return
        wait = self.ANIM_MS
        try:
            if self.page != self.model.current_page:
                pass                         # the page moved on: a refresh is on its way, file nothing
            elif self.gate is not None and not self.gate():
                wait = self.ANIM_WAIT_MS     # nothing is drawn while the pad is not ours
            else:
                self.ticks += 1
                self.ticking = True
                try:
                    for idx in sorted(self.anim):
                        if self.busy is not None and self.busy(idx):
                            continue         # its last picture has not gone out: never let the line grow
                        a = self.anim[idx]
                        a.step = (a.step + 1) % len(a.frames)
                        try:
                            self._file(idx, self.page, a.picture(), True, disk=False)
                        except Exception as e:       # one bad key must not stop the others
                            print(f"[DisplayPad] animated key {idx + 1}: {e}", flush=True)
                finally:
                    self.ticking = False
        finally:
            if self._anim_wanted():
                self.anim_handle = self.scheduler.call_later(wait, self._anim_tick)

    # ── Drawing ───────────────────────────────────────────────────────────────

    def _kid(self, idx, page):
        """The id a timer, stopwatch or counter key keeps its state under."""
        if self.overlay is not None and self.overlay_kid is not None:
            return self.overlay_kid(idx)
        return ("dp", page, idx)

    def _draw(self, keys, now, push):
        names = sorted({self.specs[i][1] for i in keys if self.specs[i][0] == "pc_info"})
        values = {}
        if names:
            try:
                values = self.sampler.sample(names)
            except Exception:
                values = {}
        page = self.model.current_page
        for idx in keys:
            spec = self.specs[idx]
            prev = self.due.get(idx)
            t = now if prev is None else max(now, prev)   # a hair early: its time
            if spec[0] == "spotify":
                self.due.pop(idx, None)                   # it changes by event
                state = self.spotify() if self.spotify is not None else None
                self._file(idx, page, render_spotify_key(state), push)
                continue
            if spec[0] == "steam":
                self._file(idx, page, self._steam_image(idx, t), push)
                continue
            if spec[0] == "status":
                opts = spec[1]
                state = "unavailable"
                if self.status is not None and opts["kind"]:
                    state = self.status(opts["kind"])
                self.due.pop(idx, None)                   # it changes by event
                self._file(idx, page, render_status_key(opts["kind"], state, opts["on"], opts["off"]), push)
                continue
            if spec[0] in INFO_KINDS:
                self._file(idx, page, self._info_image(idx, spec, t), push)
                continue
            if spec[0] in COUNT_KINDS:
                kid = self._kid(idx, page)
                view = self.states.view(kid, spec[0], spec[1])
                nxt = self.states.next_change(kid, spec[0], spec[1])
                if nxt is None:
                    self.due.pop(idx, None)               # it waits: no timer for it
                else:
                    self.due[idx] = now + nxt
                self._file(idx, page, render_count_key(spec[0], view), push)
                continue
            if spec[0] == "pc_info" and prev is not None and now - prev < period(spec):
                self.due[idx] = prev + period(spec)       # keep the beat
            else:
                self.due[idx] = next_due(spec, t)
            try:
                img = render_key(spec, t, values)
            except Exception as e:
                print(f"[DisplayPad] live key {idx + 1}: {e}", flush=True)
                continue
            self._file(idx, page, img, push)

    def _steam_image(self, idx, t):
        """The "now playing" key at epoch `t`; while a game runs it is drawn
        again at each full minute of play time (that is what it shows)."""
        st = (self.steam() if self.steam is not None else None) or {}
        since = st.get("since") if st.get("appid") else None
        tr = getattr(self.model, "translate", None) or (lambda key: key)
        none = tr("steam_none")
        if since is None:
            self.due.pop(idx, None)               # no game: it changes by event
            return render_steam_key(None, "", None, none)
        elapsed = max(0.0, t - since)
        self.due[idx] = t + (60.0 - elapsed % 60.0)
        return render_steam_key(st.get("cover"), st.get("name") or "", elapsed, none)

    def _info_image(self, idx, spec, t):
        """A weather, calendar or countdown key at epoch `t`; its next change
        becomes the key's due time (none: nothing to wait for)."""
        from core.livekeys import draw
        kind, opts = spec
        tr = getattr(self.model, "translate", None) or (lambda key: key)
        if kind == "countdown":
            at = opts.get("epoch")
            img = draw.render_countdown_key(opts, at, t, tr)
            nxt = draw.countdown_next_change(at, t) if at is not None else None
        else:
            data = self.feeds(opts["feed"]) if self.feeds is not None and opts.get("feed") else None
            img = None
            self.anim.pop(idx, None)
            if kind == "weather" and self.animations and self.overlay is None:
                moving = draw.weather_anim(opts, data, t, tr)
                if moving is not None:
                    self.anim[idx] = _Anim(*moving)
                    img = self.anim[idx].picture()
            if img is None:
                img = draw.render(kind, opts, data, t, tr)
            nxt = (draw.weather_next_change(data, t) if kind == "weather"
                   else draw.calendar_next_change(data, t))
        if nxt is None:
            self.due.pop(idx, None)
        else:
            self.due[idx] = t + nxt
        return img

    def _file(self, idx, page, img, push, disk=True):
        """File a drawn picture and queue it when it changed. A frame of a
        moving key (`disk` False) is not written: the file of the last change
        stands for the editor and a whole page upload, and 6 writes a second
        would be waste."""
        self.drawn += 1
        data = img.tobytes()
        shown = self.overlay_images if self.overlay is not None else self.model.images
        if self.overlay is not None:
            if self.frame_dir is None:
                from shared.config import FRAME_DIR
                self.frame_dir = FRAME_DIR
            path = os.path.join(self.frame_dir, "dp_live_menu_k%d.png" % idx)
        else:
            path = self.frame_path(page, idx)
        if (self.last.get(idx) == data and shown.get(str(idx)) == path
                and (not disk or os.path.exists(path))):
            return           # the same picture is already up
        if disk:
            try:
                save_png(img, path)
            except OSError as e:
                print(f"[DisplayPad] live key {idx + 1}: {e}", flush=True)
                return
        self.last[idx] = data
        shown[str(idx)] = path
        self.sent += 1
        self.push(idx, img, push)
