"""What a clock key and a PC info key show on a virtual pad (C4).

The DisplayPad draws these keys as pictures (core/devices/displaypad/live.py).
A virtual pad sends text and the browser draws it, so the same options and the
same words are turned into a small dict here:

  clock_view(t, options)     {text, sub, style, state, kind: "clock"}
  pc_view(name, value)       {text, sub, pct, state, kind: "pc_info"}

`text` is what the tile says, `sub` the small line (the date, or CPU, RAM...).
An analog clock sends its time as 24h numbers ("14:05" or "14:05:09") for the
tile's hands. `pct` is 0 to 100 for a bar, None for a rate (net) or unknown;
`state` is "unavailable" when the value could not be read, else "".
"""
import math
import time

from core.devices.displaypad.live import (
    _PC_LABELS, _clock_parts, _date, _rate, parse_clock, parse_pc_info,
)

KINDS = ("clock", "pc_info", "weather", "calendar", "countdown")


def clock_view(t, opts):
    lt = time.localtime(t)
    seconds = bool(opts.get("seconds"))
    hours = opts.get("hours", 24)
    if opts.get("style") == "analog":
        text, hours = "%02d:%02d" % (lt.tm_hour, lt.tm_min), 24
        if seconds:
            text += ":%02d" % lt.tm_sec
        style = "analog"
    else:
        text, ampm = _clock_parts(lt, hours, seconds)
        if ampm:
            text += " " + ampm
        style = "digital"
    return {"kind": "clock", "text": text, "sub": _date(lt, hours), "style": style, "state": ""}


def pc_view(name, value):
    label = _PC_LABELS.get(name, name.upper())
    if value is None:
        return {"kind": "pc_info", "text": "-", "sub": label, "pct": None, "state": "unavailable"}
    if name == "net":
        num, unit = _rate(max(0.0, float(value)))
        return {"kind": "pc_info", "text": "%s %s" % (num, unit), "sub": label, "pct": None, "state": ""}
    pct = max(0, min(100, int(round(float(value)))))
    if name == "cpu_temp":
        return {"kind": "pc_info", "text": "%d \u00b0C" % int(round(float(value))), "sub": label,
                "pct": pct, "state": ""}
    return {"kind": "pc_info", "text": "%d%%" % pct, "sub": label, "pct": pct, "state": ""}


def clock_options(value):
    return parse_clock(value)


def pc_name(value):
    return parse_pc_info(value)


def info_options(kind, value):
    """The options of a weather, calendar or countdown key: its feed id
    ("feed", for the two network kinds) or the zero time ("epoch")."""
    from core.livekeys import feeds
    if kind == "weather":
        opts = feeds.parse_weather(value)
        opts["feed"] = feeds.weather_feed(opts)
    elif kind == "calendar":
        opts = feeds.parse_calendar(value)
        opts["feed"] = feeds.calendar_feed(opts)
    else:
        opts = feeds.parse_countdown(value)
        opts["epoch"] = feeds.countdown_epoch(opts["at"]) if opts["at"] else None
    return opts


def info_view(kind, opts, data, now, tr, animate=False):
    """The DisplayPad's picture of such a key (core/livekeys/draw.py) as a PNG
    data URL for the tile, with a line of text for a screen reader. `data` is
    the feed's data (weather, calendar), unused for a countdown. A weather key
    with `animate` (the setting "Animations on keys") is an endless animated
    GIF instead, sent once per change: the browser plays it, no frame stream."""
    from core.livekeys import draw
    shown = opts.get("epoch") if kind == "countdown" else data
    if kind == "weather" and animate:
        frame = draw.gif_data_url(draw.render_weather_frames(opts, shown, now, tr))
    else:
        frame = draw.png_data_url(draw.render(kind, opts, shown, now, tr))
    return {"kind": "frame", "text": draw.key_text(kind, opts, shown, now, tr), "state": "",
            "frame": frame}


def info_next_change(kind, opts, data, now):
    """Seconds until the picture of a weather, calendar or countdown key changes."""
    from core.livekeys import draw
    if kind == "countdown":
        return draw.countdown_next_change(opts["epoch"], now) if opts.get("epoch") is not None else None
    if kind == "weather":
        return draw.weather_next_change(data, now)
    return draw.calendar_next_change(data, now)


def next_clock_change(t, opts):
    """Seconds until the clock's text changes (to the next full second, or minute)."""
    step = 1.0 if opts.get("seconds") else 60.0
    return (math.floor(t / step + 1e-9) + 1) * step - t
