"""The dashboard layout: tiles in a grid, stored in `dashboard.json`.

    {"version": 1, "tiles": [{"id": "t1", "kind": "clock", "size": "2x1",
                              "hours": 24, "seconds": false}, ...]}

The tiles are an ordered list; the page places them in a CSS grid in that
order, so the layout works on a wide tablet and on a phone alike. A tile has
an id (unique), a kind and a size:

    clock         the time and the date; options hours (12 or 24), seconds
    pc_info       CPU and GPU load and temperature, RAM
    now_playing   title, artist, cover and the player's buttons
    pad           one virtual pad, pressable; option pad (its id)

`clean_layout` is strict (it raises ValueError with the reason: what a command
takes). `clean_lenient` and `DashboardStore.load` keep what is good of a file
(a hand-edited or older file never costs the user the whole dashboard).
Nothing in a layout is a path or a command line.
"""
import json
import logging
import os
import re

log = logging.getLogger("basecamp.core.dashboard")

VERSION = 1
KINDS = ("clock", "pc_info", "now_playing", "pad")
SIZES = ("1x1", "2x1", "2x2")
MAX_TILES = 24
MAX_FILE = 256 * 1024
FILE_NAME = "dashboard.json"
_TILE_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_PAD_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _tile(raw):
    if not isinstance(raw, dict):
        raise ValueError("a tile must be an object")
    tid = raw.get("id")
    if not isinstance(tid, str) or not _TILE_ID.match(tid):
        raise ValueError("a tile needs an id of 1 to 32 letters, digits, - or _")
    kind = raw.get("kind")
    if kind not in KINDS:
        raise ValueError("unknown tile kind: %r" % (kind,))
    size = raw.get("size", "1x1")
    if size not in SIZES:
        raise ValueError("unknown tile size: %r" % (size,))
    out = {"id": tid, "kind": kind, "size": size}
    if kind == "clock":
        hours = raw.get("hours", 24)
        if isinstance(hours, bool) or hours not in (12, 24):
            raise ValueError("hours must be 12 or 24")
        seconds = raw.get("seconds", False)
        if not isinstance(seconds, bool):
            raise ValueError("seconds must be true or false")
        out["hours"] = hours
        out["seconds"] = seconds
    elif kind == "pad":
        pad = raw.get("pad")
        if not isinstance(pad, str) or not _PAD_ID.match(pad):
            raise ValueError("a pad tile needs a pad")
        out["pad"] = pad
    return out


def clean_layout(data):
    """The layout as it is stored, or ValueError. The input is not changed."""
    if not isinstance(data, dict):
        raise ValueError("the layout must be an object")
    tiles = data.get("tiles")
    if not isinstance(tiles, list):
        raise ValueError("tiles must be a list")
    if len(tiles) > MAX_TILES:
        raise ValueError("at most %d tiles" % MAX_TILES)
    seen, out = set(), []
    for raw in tiles:
        tile = _tile(raw)
        if tile["id"] in seen:
            raise ValueError("two tiles have the id %s" % tile["id"])
        seen.add(tile["id"])
        out.append(tile)
    return {"version": VERSION, "tiles": out}


def clean_lenient(data):
    """What is good of `data`: bad and repeated tiles dropped, the list cut at
    the limit."""
    tiles = data.get("tiles") if isinstance(data, dict) else None
    out, seen = [], set()
    for raw in tiles if isinstance(tiles, list) else []:
        try:
            tile = _tile(raw)
        except ValueError:
            continue
        if tile["id"] in seen:
            continue
        seen.add(tile["id"])
        out.append(tile)
        if len(out) >= MAX_TILES:
            break
    return {"version": VERSION, "tiles": out}


def default_layout(now_playing=False):
    """What a first dashboard shows."""
    tiles = [{"id": "clock", "kind": "clock", "size": "2x1", "hours": 24, "seconds": False},
             {"id": "pcinfo", "kind": "pc_info", "size": "2x2"}]
    if now_playing:
        tiles.append({"id": "playing", "kind": "now_playing", "size": "2x2"})
    return {"version": VERSION, "tiles": tiles}


class DashboardStore:
    def __init__(self, path):
        self.path = path

    def load(self, now_playing=False):
        """The stored layout; the default when there is no usable file."""
        try:
            if os.path.getsize(self.path) > MAX_FILE:
                raise ValueError("too large")
            with open(self.path, encoding="utf-8") as f:
                return clean_lenient(json.load(f))
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            log.warning("dashboard.json is not usable, starting from the default")
        return default_layout(now_playing)

    def save(self, data):
        """Validate (ValueError) and write atomically. Returns what was stored."""
        layout = clean_layout(data)
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(layout, f, indent=1)
            f.write("\n")
        os.replace(tmp, self.path)
        return layout
