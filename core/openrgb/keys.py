"""The "OpenRGB" key action: the PC's other lighting through OpenRGB's SDK server.

A key's action value is one string; for the type "openrgb" it is JSON:

    {"op": "load_profile",   "profile": "Gaming"}
    {"op": "cycle_profiles", "profiles": ["Day", "Night"]}
    {"op": "set_color",      "color": "#ff8800", "target": "all"}
    {"op": "set_color",      "color": "#ff8800", "target": {"device": "ASRock Z790", "zone": "Strip"}}
    {"op": "set_mode",       "device": "Corsair RAM", "mode": "Rainbow", "color": "#00ff00"}
    {"op": "off",            "target": "all"}
    {"op": "on",             "target": "all"}

A target is "all", {"device": name}, or {"device": name, "zone": zone name}.
Devices are found by name; an optional "index" is only a hint for two
devices with the same name (indexes change when hardware changes).

What each op sends (core/openrgb/client.py):

    load_profile    REQUEST_LOAD_PROFILE
    cycle_profiles  REQUEST_LOAD_PROFILE of the next name; the position is kept
                    in memory (a restart begins again at the first name)
    set_color       SETCUSTOMMODE, then UPDATELEDS (a device) or UPDATEZONELEDS.
                    A device without a per LED mode gets its static mode's color.
    set_mode        UPDATEMODE with the mode as the server listed it (and the
                    color in it); a per LED mode gets UPDATELEDS with the color
    off             the controllers are read, mode and colors of each device are
                    kept in memory (not again while kept), then the target is
                    painted black like set_color
    on              UPDATEMODE with the kept mode, UPDATELEDS with the kept
                    colors, for the devices of the target that have something
                    kept; nothing kept is an error

One hub (OpenRgbHub) keeps the connection and the memory, and serializes the
calls. run() blocks (up to a few seconds), so a caller runs it on a thread of
its own (the key action dispatcher does; a macro step runs on the macro's
thread). Every problem is an OpenRgbError with a short message; the key then
flashes red.
"""
import copy
import json
import re
import threading

from core.openrgb import config as _config
from core.openrgb import protocol as P
from core.openrgb.client import OpenRgbClient, OpenRgbError

TYPE = "openrgb"
OPS = ("load_profile", "cycle_profiles", "set_color", "set_mode", "off", "on")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
MAX_NAME = 300
MAX_CYCLE = 64


def _bad(text):
    return OpenRgbError(text, "bad_value")


def _name(d, key, what):
    v = d.get(key)
    if not isinstance(v, str) or not v.strip() or len(v) > MAX_NAME:
        raise _bad("the key has no %s" % what)
    return v.strip()


def parse_color(text):
    if not isinstance(text, str) or not _COLOR.fullmatch(text.strip()):
        raise _bad("the color must look like #rrggbb")
    t = text.strip()
    return (int(t[1:3], 16), int(t[3:5], 16), int(t[5:7], 16))


def parse_target(t):
    """("all",) or (device, index or None, zone or None)."""
    if t is None or t == "all":
        return ("all",)
    if not isinstance(t, dict):
        raise _bad("the target is not set up right")
    device = _name(t, "device", "device")
    zone = t.get("zone")
    if zone not in (None, ""):
        if not isinstance(zone, str) or len(zone) > MAX_NAME:
            raise _bad("the zone is not set up right")
    else:
        zone = None
    return (device, _index(t.get("index")), zone)


def _index(v):
    if v is None or v == "":
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise _bad("the device index must be a number") from None
    return n if n >= 0 else None


def parse(value):
    """The checked fields of an action value (raises OpenRgbError)."""
    if isinstance(value, dict):
        d = dict(value)
    else:
        try:
            d = json.loads(value) if isinstance(value, str) and value.strip() else None
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise _bad("the action is not set up right")
    op = d.get("op")
    if op not in OPS:
        raise _bad("the action has no known operation")
    out = {"op": op}
    if op == "load_profile":
        out["profile"] = _name(d, "profile", "profile")
    elif op == "cycle_profiles":
        names = d.get("profiles")
        if not isinstance(names, list) or not names or len(names) > MAX_CYCLE:
            raise _bad("the key needs a list of profiles")
        out["profiles"] = [_name({"x": n}, "x", "profile") for n in names]
    elif op == "set_color":
        out["color"] = parse_color(d.get("color"))
        out["target"] = parse_target(d.get("target"))
    elif op == "set_mode":
        out["device"] = _name(d, "device", "device")
        out["index"] = _index(d.get("index"))
        out["mode"] = _name(d, "mode", "mode")
        out["color"] = parse_color(d["color"]) if d.get("color") else None
    else:
        out["target"] = parse_target(d.get("target"))
    return out


def build(**fields):
    """The value a key stores."""
    return json.dumps(fields)


def _find(controllers, device, index):
    same = [c for c in controllers if c.name == device]
    if not same:
        low = device.casefold()
        same = [c for c in controllers if c.name.casefold() == low]
    if not same:
        raise OpenRgbError('OpenRGB has no device "%s"' % device, "no_device")
    if index is not None:
        for c in same:
            if c.index == index:
                return c
    return same[0]


def _ident(ctl, controllers):
    """A name that tells two devices of the same name apart."""
    n = sum(1 for c in controllers if c.name == ctl.name and c.index < ctl.index)
    return "%s#%d" % (ctl.name, n)


def _zone(ctl, name):
    low = name.casefold()
    for i, z in enumerate(ctl.zones):
        if z.name.casefold() == low:
            return i, z
    raise OpenRgbError('the device "%s" has no zone "%s"' % (ctl.name, name), "no_zone")


def scale(rgb, percent):
    return tuple(max(0, min(255, int(round(v * percent / 100.0)))) for v in rgb)


class _Snapshot:
    def __init__(self, ctl):
        self.name = ctl.name
        self.mode_idx = ctl.active_mode
        self.mode = copy.deepcopy(ctl.modes[ctl.active_mode]) if ctl.modes else None
        self.colors = list(ctl.colors)
        self.per_led_device = any(m.per_led for m in ctl.modes)


class OpenRgbHub:
    """The connection and the memory. `config()` gives {"host", "port"};
    `factory(host, port)` makes a client (tests)."""

    def __init__(self, config=None, factory=None):
        self._config = config or _config.load
        self._factory = factory or (lambda host, port: OpenRgbClient(host, port))
        self._lock = threading.RLock()
        self._client = None
        self._where = None
        self.cycle = {}
        self.saved = {}
        self.session = {}
        self.live = {}              # lighting_effects: ident -> (snapshot, controller)
        self._live_custom = set()   # idents put in their custom mode by a live frame

    # ── connection ────────────────────────────────────────────────────────
    def client(self):
        cfg = self._config()
        where = (cfg["host"], cfg["port"])
        if self._client is None or where != self._where:
            if self._client is not None:
                self._client.close()
            self._client = self._factory(*where)
            self._where = where
        return self._client

    def close(self):
        with self._lock:
            if self._client is not None:
                self._client.close()
            self._client = None
            self._where = None

    # ── entry ─────────────────────────────────────────────────────────────
    def run(self, value):
        a = parse(value)
        op = a["op"]
        with self._lock:
            c = self.client()
            try:
                if op == "load_profile":
                    c.load_profile(a["profile"])
                elif op == "cycle_profiles":
                    return self._cycle(c, a["profiles"])
                elif op == "set_color":
                    self._set_color(c, a["target"], a["color"])
                elif op == "set_mode":
                    self._set_mode(c, a)
                elif op == "off":
                    self._off(c, a["target"])
                else:
                    self._on(c, a["target"])
            finally:
                if self.live:
                    self._live_rebase(c, a)
        return op

    # ── ops ───────────────────────────────────────────────────────────────
    def _cycle(self, c, names):
        key = tuple(names)
        pos = (self.cycle.get(key, -1) + 1) % len(names)
        c.load_profile(names[pos])
        self.cycle[key] = pos
        return names[pos]

    def _targets(self, controllers, target):
        """[(controller, zone name or None)] of a target."""
        if target[0] == "all":
            return [(c, None) for c in controllers]
        return [(_find(controllers, target[0], target[1]), target[2])]

    def _paint(self, c, ctl, rgb, zone=None):
        """All LEDs of a device (or one zone) to one color."""
        if ctl.modes and not any(m.per_led for m in ctl.modes):
            self._paint_mode_color(c, ctl, rgb)
            return
        if zone is not None:
            zi, z = _zone(ctl, zone)
            if z.leds_count <= 0:
                raise OpenRgbError('the zone "%s" has no LEDs' % z.name, "no_zone")
            c.set_custom_mode(ctl.index)
            c.update_zone_leds(ctl.index, zi, [rgb] * z.leds_count)
            return
        n = len(ctl.colors) or len(ctl.leds)
        if n <= 0:
            return
        c.set_custom_mode(ctl.index)
        c.update_leds(ctl.index, [rgb] * n)

    def _paint_mode_color(self, c, ctl, rgb):
        """A device with no per LED mode: the color of a mode that takes one."""
        for i, m in enumerate(ctl.modes):
            if m.mode_color:
                m = copy.deepcopy(m)
                n = max(m.colors_min, 1)
                if m.colors_max:
                    n = min(n, m.colors_max)
                m.colors = [rgb] * n
                m.color_mode = P.COLOR_MODE_MODE_SPECIFIC
                c.update_mode(ctl.index, i, m)
                return

    def _set_color(self, c, target, rgb):
        controllers = c.controllers()
        for ctl, zone in self._targets(controllers, target):
            self._paint(c, ctl, rgb, zone)

    def _set_mode(self, c, a):
        ctl = _find(c.controllers(), a["device"], a["index"])
        idx, mode = ctl.mode_named(a["mode"])
        if mode is None:
            raise OpenRgbError('the device "%s" has no mode "%s" (it has: %s)'
                               % (ctl.name, a["mode"], ", ".join(m.name for m in ctl.modes)), "no_mode")
        mode = copy.deepcopy(mode)
        rgb = a["color"]
        if rgb is not None and not mode.per_led and mode.mode_color:
            n = max(mode.colors_min, 1)
            if mode.colors_max:
                n = min(n, mode.colors_max)
            mode.colors = [rgb] * n
            mode.color_mode = P.COLOR_MODE_MODE_SPECIFIC
        c.update_mode(ctl.index, idx, mode)
        if rgb is not None and mode.per_led:
            n = len(ctl.colors) or len(ctl.leds)
            if n > 0:
                c.update_leds(ctl.index, [rgb] * n)

    def _off(self, c, target):
        controllers = c.controllers()
        for ctl, zone in self._targets(controllers, target):
            key = _ident(ctl, controllers)
            if key not in self.saved:
                live = self.live.get(key)
                self.saved[key] = live[0] if live else _Snapshot(ctl)
            self._paint(c, ctl, (0, 0, 0), zone)

    def _on(self, c, target):
        controllers = c.controllers()
        chosen = [ctl for ctl, _z in self._targets(controllers, target)]
        done = 0
        for ctl in chosen:
            snap = self.saved.get(_ident(ctl, controllers))
            if snap is None:
                continue
            self._restore(c, ctl, snap)
            del self.saved[_ident(ctl, controllers)]
            done += 1
        if not done:
            raise OpenRgbError("nothing to switch on: the off key has not switched this off",
                               "nothing_saved")

    def _restore(self, c, ctl, snap, factor=100):
        """The mode and the colors a snapshot kept; below 100 percent the
        colors are scaled and a per LED device is put in its custom mode."""
        mode = snap.mode
        if factor == 100:
            if mode is not None:
                c.update_mode(ctl.index, snap.mode_idx, copy.deepcopy(mode))
            if snap.colors and (mode is None or mode.per_led):
                c.update_leds(ctl.index, list(snap.colors))
        elif snap.per_led_device:
            if snap.colors:
                c.set_custom_mode(ctl.index)
                c.update_leds(ctl.index, [scale(x, factor) for x in snap.colors])
        elif mode is not None and mode.colors:
            m = copy.deepcopy(mode)
            m.colors = [scale(x, factor) for x in m.colors]
            c.update_mode(ctl.index, snap.mode_idx, m)

    # ── session lighting ──────────────────────────────────────────────────
    def session_dim(self, percent):
        """Every device to `percent` of its colors (0 is off), from what it
        had before the first call; calling again rescales from that."""
        with self._lock:
            c = self.client()
            controllers = c.controllers()
            for ctl in controllers:
                key = _ident(ctl, controllers)
                if key not in self.session:
                    # A lighting effect running now hands over what was
                    # there before it (core/lighting_effects.py).
                    live = self.live.get(key)
                    self.session[key] = live[0] if live else _Snapshot(ctl)
                snap = self.session[key]
                if percent <= 0:
                    self._paint(c, ctl, (0, 0, 0))
                else:
                    self._restore(c, ctl, snap, factor=percent)
            self.live.clear()
            self._live_custom.clear()

    def session_restore(self):
        """Put every device back as it was before session_dim."""
        with self._lock:
            if not self.session:
                return
            c = self.client()
            controllers = c.controllers()
            for ctl in controllers:
                snap = self.session.get(_ident(ctl, controllers))
                if snap is not None:
                    self._restore(c, ctl, snap)
            self.session.clear()

    # ── lighting effects (core/lighting_effects.py) ───────────────────────
    # Live only: UpdateLEDs, SetCustomMode and UpdateMode, never SaveMode.
    # The first frame keeps a snapshot of every device (and its controller
    # data, so a frame does not read every device again); live_restore puts
    # it back. A key action or scene through run() meanwhile is the new base
    # (_live_rebase), and session_dim takes the snapshot over.
    def live_light(self, color=None, percent=100):
        """Every device in `color` at `percent`, or with no colour at
        `percent` of what it showed before the first frame."""
        with self._lock:
            c = self.client()
            if not self.live:
                controllers = c.controllers()
                self._live_custom.clear()
                for ctl in controllers:
                    self.live[_ident(ctl, controllers)] = (_Snapshot(ctl), ctl)
            rgb = None if color is None else scale(tuple(color), percent)
            for key, (snap, ctl) in self.live.items():
                self._live_frame(c, key, ctl, snap, rgb, percent)

    def _live_frame(self, c, key, ctl, snap, rgb, percent):
        if rgb is None:
            if snap.per_led_device:
                if not snap.colors:
                    return
                colors = [scale(x, percent) for x in snap.colors]
            elif snap.mode is not None and snap.mode.colors:
                m = copy.deepcopy(snap.mode)
                m.colors = [scale(x, percent) for x in m.colors]
                c.update_mode(ctl.index, snap.mode_idx, m)
                return
            else:
                return
        elif not snap.per_led_device:
            if ctl.modes:
                self._paint_mode_color(c, ctl, rgb)
            return
        else:
            n = len(snap.colors) or len(ctl.leds)
            if n <= 0:
                return
            colors = [rgb] * n
        if key not in self._live_custom:
            c.set_custom_mode(ctl.index)
            self._live_custom.add(key)
        c.update_leds(ctl.index, colors)

    def live_restore(self):
        """Every device as it was before the first frame; nothing once
        session_dim took over."""
        with self._lock:
            if not self.live:
                return
            c = self.client()
            for _key, (snap, ctl) in self.live.items():
                self._restore(c, ctl, snap)
            self.live.clear()
            self._live_custom.clear()

    def _live_rebase(self, c, a):
        """After a key action or scene: the devices it touched are kept as
        they are now, so the effect's restore brings this back."""
        try:
            controllers = c.controllers()
            if a["op"] in ("load_profile", "cycle_profiles"):
                touched = controllers
            else:
                touched = [ctl for ctl, _z in self._targets(controllers, a["target"])]
            for ctl in touched:
                key = _ident(ctl, controllers)
                self.live[key] = (_Snapshot(ctl), ctl)
                self._live_custom.discard(key)
        except OpenRgbError:
            self.live.clear()
            self._live_custom.clear()

    # ── reading ───────────────────────────────────────────────────────────
    def test(self):
        with self._lock:
            c = self.client()
            version = c.ping()
            return {"protocol": version, "devices": c.controller_count()}

    def inventory(self):
        """What the editor offers: profiles, devices with zones and modes."""
        with self._lock:
            c = self.client()
            controllers = c.controllers()
            try:
                profiles, supported = c.profiles(), True
            except OpenRgbError as e:
                if e.code != "too_old":
                    raise
                profiles, supported = [], False
            return {"protocol": c.version, "profiles": profiles, "profiles_supported": supported,
                    "devices": [{"index": d.index, "name": d.name, "vendor": d.vendor,
                                 "leds": len(d.colors) or len(d.leds),
                                 "zones": [{"name": z.name, "leds": z.leds_count} for z in d.zones],
                                 "modes": [m.name for m in d.modes]} for d in controllers]}


_hub = None
_hub_lock = threading.Lock()


def set_hub(hub):
    global _hub
    _hub = hub


def get_hub():
    global _hub
    with _hub_lock:
        if _hub is None:
            _hub = OpenRgbHub()
        return _hub


def run(value):
    """Do what the value says. Blocks; raises OpenRgbError."""
    return get_hub().run(value)
