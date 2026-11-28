"""What a scene is, the schedule, and where they are kept (scenes.json).

    {"version": 1,
     "scenes":   [{"id": "a1b2c3", "name": "Evening",
                   "devices": {"everest_max": {"mode": "color", "color": "#ff8800", "brightness": 40},
                               "makalu": {"mode": "off"},
                               "displaypad": {"mode": "profile", "profile": "3fa9c1"}},
                   "openrgb": {"mode": "profile", "profile": "Night"}}],
     "schedule": {"catchup": false,
                  "entries": [{"id": "d4e5f6", "scene": "a1b2c3", "enabled": true,
                               "days": [0, 1, 2, 3, 4, 5, 6],
                               "kind": "time", "time": "21:30", "offset": 0}]},
     "location": {"lat": 52.52, "lon": 13.4}}

A device without an entry is left alone when the scene is applied. An entry:

    {"mode": "off"}
    {"mode": "color", "color": "#rrggbb", "brightness": 1..100}     not for the DisplayPad
    {"mode": "lighting", "lighting": {...}}      what "capture current" read
    {"mode": "profile", "profile": "<id>"}       Everest Max, Makalu, DisplayPad

The OpenRGB entry (the PC's other lighting) takes off, color and profile (the
name of an OpenRGB profile). A schedule entry's kind is "time" (at `time`),
"sunrise" or "sunset" (plus `offset` minutes, -180 to 180); `days` are the
weekdays it runs on, Monday 0 to Sunday 6.

normalize() cleans whatever was stored or sent, so a hand edited file or a
bad request cannot break a later apply.
"""
import json
import os
import re
import secrets

DEVICES = ("everest_max", "everest60", "makalu", "macropad", "displaypad")
PROFILE_DEVICES = ("everest_max", "makalu", "displaypad")
MAX_SCENES = 100
MAX_ENTRIES = 100
MAX_NAME = 60
OFFSET_MAX = 180
KINDS = ("time", "sunrise", "sunset")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_TIME = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")
_ID = re.compile(r"[0-9a-f]{6}")
#: What a captured lighting may hold (the services' own field names).
LIGHTING_KEYS = ("effect", "speed", "brightness", "color_mode", "color1", "color2", "direction")


def new_id():
    return secrets.token_hex(3)


def _int(value, default, lo, hi):
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _color(value):
    if isinstance(value, str) and _COLOR.fullmatch(value.strip()):
        return value.strip().lower()
    return None


def _rgb(value):
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            return [max(0, min(255, int(c))) for c in value]
        except (TypeError, ValueError):
            return None
    if isinstance(value, str) and _COLOR.fullmatch(value.strip()):
        h = value.strip()[1:]
        return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
    return None


def _lighting(device, data):
    if not isinstance(data, dict):
        return None
    if device == "displaypad":
        return {"brightness": _int(data.get("brightness"), 100, 0, 100)}
    out = {}
    for key in LIGHTING_KEYS:
        if key not in data:
            continue
        v = data[key]
        if key in ("color1", "color2"):
            v = _rgb(v)
            if v is None:
                continue
        elif key in ("speed", "brightness"):
            if isinstance(v, bool):
                continue
            if isinstance(v, str):
                num = v.strip().rstrip("%")
                if num.isdigit():
                    v = _int(num, 50, 0, 100)
                elif key != "speed" or len(v) > 20:      # the Makalu's speed is a word
                    continue
            elif isinstance(v, (int, float)):
                v = _int(v, 50, 0, 100)
            else:
                continue
        elif isinstance(v, bool) or not isinstance(v, (str, int)):
            continue
        elif isinstance(v, str) and len(v) > 40:
            continue
        out[key] = v
    return out if out.get("effect") is not None else None


def normalize_entry(device, entry):
    """A clean entry for a device ("openrgb" included), or None (unchanged)."""
    if not isinstance(entry, dict):
        return None
    mode = entry.get("mode")
    if mode == "off":
        return {"mode": "off"}
    if mode == "color" and device != "displaypad":
        c = _color(entry.get("color"))
        if c is None:
            return None
        return {"mode": "color", "color": c,
                "brightness": _int(entry.get("brightness"), 100, 1, 100)}
    if mode == "lighting" and device != "openrgb":
        light = _lighting(device, entry.get("lighting"))
        return {"mode": "lighting", "lighting": light} if light else None
    if mode == "profile" and (device in PROFILE_DEVICES or device == "openrgb"):
        p = entry.get("profile")
        if isinstance(p, str) and p.strip() and len(p) <= 300:
            return {"mode": "profile", "profile": p.strip()}
    return None


def normalize_scene(data, existing_ids=()):
    """A clean scene; a missing or taken id gets a new one. None when it is
    not a scene at all."""
    if not isinstance(data, dict):
        return None
    name = str(data.get("name") or "").strip()[:MAX_NAME] or "Scene"
    sid = data.get("id")
    if not (isinstance(sid, str) and _ID.fullmatch(sid)) or sid in existing_ids:
        sid = new_id()
        while sid in existing_ids:
            sid = new_id()
    devices = {}
    raw = data.get("devices") if isinstance(data.get("devices"), dict) else {}
    for dev in DEVICES:
        e = normalize_entry(dev, raw.get(dev))
        if e is not None:
            devices[dev] = e
    return {"id": sid, "name": name, "devices": devices,
            "openrgb": normalize_entry("openrgb", data.get("openrgb"))}


def normalize_entry_row(data, scene_ids, existing_ids=()):
    """A clean schedule entry, or None (not an entry, or no such scene)."""
    if not isinstance(data, dict) or data.get("scene") not in scene_ids:
        return None
    kind = data.get("kind") if data.get("kind") in KINDS else "time"
    days = data.get("days")
    days = sorted({int(d) for d in days if isinstance(d, int) and not isinstance(d, bool)
                   and 0 <= d <= 6}) if isinstance(days, list) else list(range(7))
    eid = data.get("id")
    if not (isinstance(eid, str) and _ID.fullmatch(eid)) or eid in existing_ids:
        eid = new_id()
        while eid in existing_ids:
            eid = new_id()
    t = data.get("time")
    t = t if isinstance(t, str) and _TIME.fullmatch(t.strip()) else "08:00"
    return {"id": eid, "scene": data["scene"], "enabled": bool(data.get("enabled", True)),
            "days": days, "kind": kind, "time": t.strip(),
            "offset": _int(data.get("offset"), 0, -OFFSET_MAX, OFFSET_MAX)}


def _coord(value, lo, hi):
    if value is None or value == "":
        return None
    try:
        n = float(str(value).replace(",", "."))
    except ValueError:
        return None
    return n if lo <= n <= hi else None


def normalize_location(data):
    data = data if isinstance(data, dict) else {}
    return {"lat": _coord(data.get("lat"), -90, 90), "lon": _coord(data.get("lon"), -180, 180)}


def normalize_schedule(data, scene_ids):
    data = data if isinstance(data, dict) else {}
    entries = []
    ids = set()
    for row in (data.get("entries") if isinstance(data.get("entries"), list) else [])[:MAX_ENTRIES]:
        e = normalize_entry_row(row, scene_ids, ids)
        if e is not None:
            ids.add(e["id"])
            entries.append(e)
    return {"catchup": bool(data.get("catchup", False)), "entries": entries}


def normalize(data):
    """A complete, valid store from whatever was read."""
    data = data if isinstance(data, dict) else {}
    scenes, ids = [], set()
    for row in (data.get("scenes") if isinstance(data.get("scenes"), list) else [])[:MAX_SCENES]:
        s = normalize_scene(row, ids)
        if s is not None:
            ids.add(s["id"])
            scenes.append(s)
    return {"version": 1, "scenes": scenes,
            "schedule": normalize_schedule(data.get("schedule"), ids),
            "location": normalize_location(data.get("location"))}


def store_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "scenes.json")


def load(path=None):
    try:
        with open(path or store_file(), encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return normalize(None)


def save(data, path=None):
    """Write the store, whole, through a temporary file."""
    path = path or store_file()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(normalize(data), f, indent=2)
    os.replace(tmp, path)
