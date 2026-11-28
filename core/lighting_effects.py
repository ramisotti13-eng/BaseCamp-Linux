"""Lighting effects: notifications make the lighting blink, the lighting follows the music.

Settings, stored in CONFIG_DIR/lighting_effects.json (all off by default):

    {"enabled": false,                                        # the feature (Settings > Features)
     "notify": {"enabled": false,
                "dnd": true,                                  # respect "do not disturb"
                "quiet": {"enabled": false, "from": "22:00", "to": "07:00"},
                "rules": [{"app": "Thunderbird",              # "*": any app
                           "color": "#ff8800",
                           "pattern": "blink2",               # blink2 | pulse3
                           "urgency": "any",                  # any | critical
                           "devices": {"everest_max": true, ..., "openrgb": false}}]},
     "music": {"enabled": false,
               "mode": "brightness",                          # brightness | color
               "sensitivity": 50,                             # 1..100
               "color_quiet": "#0030ff", "color_loud": "#ff0040",
               "keys": "off",                                 # off | a music_visuals effect (Everest Max)
               "ring_vu": false,                              # level meter on the side ring (with a key effect)
               "source": "",                                  # PulseAudio source, "" = the default monitor
               "devices": {"macropad": true, "displaypad": true, "openrgb": false}}}

WHO HAS THE LIGHTING (one rule, highest first; tools/test_lighting_effects.py
checks each line):

1. Session lighting. While the session is locked, or session lighting
   (core/session_lighting.py) has dimmed for the lock or for idleness, no
   effect writes anything. A device session lighting dimmed is left to it
   (it restores it); any other device an effect wrote to is restored here.
   The music reader stops while the session is locked.
2. A notification blink, on the devices of its rule, while its pattern
   runs. A newer notification replaces it and starts the pattern again: one
   blink at a time, never stacked, and no restore in between.
3. The music, on its devices, while sound plays.
4. Nobody: the device shows its own lighting. A device an effect wrote to
   is restored once, with its live call, to the lighting the application has
   saved for it at that moment. So a scene (core/scenes/) or the person
   changing the lighting while an effect runs is what comes back: it is the
   new base. OpenRGB keeps a snapshot of its own; a key action or scene
   through its hub replaces it for the devices it touched.

Only live writes (for each device). A device service offers

    live_light(color=None, percent=100) -> {"ok", "busy"?, "reason"?}
    live_restore()                      -> {"ok", "busy"?, "reason"?}

and saves nothing to the config or the device. The Makalu has no such call
(its lighting command always saves to the mouse) and is left out. The
Everest 60 starts a controller process per write: it blinks for
notifications but is too slow for music. The Everest Max sends its frames
through its live LED stream (core/devices/everest_max/ledstream.py) and
takes part in the music; a device service may offer

    live_caps() -> {"music": bool, "min_ms": int}

to say what it can do right now (the Everest Max without its stream: no
music, one write a second).

One compositor runs on the scheduler, a tick every TICK_MS while anything
runs and nothing otherwise. Per device and tick it works out the wanted
frame and sends it only when it differs from the last one sent, the
device's interval (CAPS min_ms) has passed and the device is not busy. A
busy or too early device is simply asked again on a later tick: nothing is
ever queued.

Notifications come from core/platform/notifications.py: only the app name
and the urgency; the app names seen in this run are kept in memory for the
settings' picker. The sound level comes from core/platform/audio_level.py.
Events: `lighting_effects.changed {settings}`, `lighting_effects.state {status}`.
"""
import copy
import datetime as _dt
import json
import logging
import os
import re
import threading
import time

from core import music_visuals
from core.commands import CommandError
from core.service import Service

log = logging.getLogger("basecamp.core.lighting_effects")

DEVICES = ("everest_max", "everest60", "macropad", "displaypad", "openrgb")
#: What each device can do: notifications, music, colours, and its shortest
#: time between two writes (ms).
CAPS = {
    # min_ms here is the Everest Max without its stream; live_caps() gives the
    # stream's frame interval (everest_max_stream.json `fps`, 25 by default).
    "everest_max": {"notify": True, "music": True, "color": True, "min_ms": 1000},
    "everest60": {"notify": True, "music": False, "color": True, "min_ms": 600},
    "macropad": {"notify": True, "music": True, "color": True, "min_ms": 100},
    "displaypad": {"notify": True, "music": True, "color": False, "min_ms": 100},
    "openrgb": {"notify": True, "music": True, "color": True, "min_ms": 40},
}
MUSIC_DEVICES = tuple(d for d in DEVICES if CAPS[d]["music"])
#: Devices left out of everything, and why (a code the interface words).
LEFT_OUT = {"makalu": "saves"}
RULE_DEVICE_DEFAULTS = {"everest_max": True, "everest60": True, "macropad": True,
                        "displaypad": False, "openrgb": False}
MUSIC_DEVICE_DEFAULTS = {"everest_max": False, "macropad": True, "displaypad": True,
                         "openrgb": False}
PATTERNS = {"blink2": 1100, "pulse3": 3000}
URGENCIES = ("any", "critical")
MUSIC_MODES = ("brightness", "color")
KEY_EFFECTS = ("off",) + tuple(music_visuals.EFFECTS)
#: Devices that can show a key effect (a frame for every key, live_keys).
KEY_DEVICES = ("everest_max",)
MAX_SOURCE = 200
SOURCES_TIMEOUT_S = 3.0
GEOMETRY_CHECK_MS = 1000    # how often a key effect looks at the layout shape again
MAX_RULES = 20
MAX_SEEN = 40
TICK_MS = 40
MUSIC_FLOOR = 10            # the lowest brightness percent the music pulses down to
FAIL_WAIT_MS = 2000         # a device that refused is asked again after this
RESTORE_TRIES = 20

DEFAULTS = {
    "notify": {"enabled": False, "dnd": True,
               "quiet": {"enabled": False, "from": "22:00", "to": "07:00"},
               "rules": []},
    "music": {"enabled": False, "mode": "brightness", "sensitivity": 50,
              "color_quiet": "#0030ff", "color_loud": "#ff0040",
              "keys": "off", "ring_vu": False, "source": "",
              "devices": dict(MUSIC_DEVICE_DEFAULTS)},
}

_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")
_TIME = re.compile(r"^(\d{1,2}):(\d{2})$")


# ── Settings ─────────────────────────────────────────────────────────────────

def _color(value, default):
    m = _HEX.match(value.strip()) if isinstance(value, str) else None
    return "#" + m.group(1).lower() if m else default


def _rgb(text):
    return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))


def _time(value, default):
    m = _TIME.match(value.strip()) if isinstance(value, str) else None
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return default
    return "%02d:%02d" % (int(m.group(1)), int(m.group(2)))


def _int(value, default, lo, hi):
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _bool(value, default):
    """Only a real boolean counts ("false" is not True)."""
    return value if isinstance(value, bool) else default


def _devices(given, defaults):
    given = given if isinstance(given, dict) else {}
    return {d: _bool(given.get(d), on) for d, on in defaults.items()}


def normalize_rule(r):
    r = r if isinstance(r, dict) else {}
    app = r.get("app") if isinstance(r.get("app"), str) else ""
    return {"app": app.strip()[:100],
            "color": _color(r.get("color"), "#ff8800"),
            "pattern": r.get("pattern") if r.get("pattern") in PATTERNS else "blink2",
            "urgency": r.get("urgency") if r.get("urgency") in URGENCIES else "any",
            "devices": _devices(r.get("devices"), RULE_DEVICE_DEFAULTS)}


def normalize(data):
    """A complete, valid settings dict from whatever was stored or sent."""
    data = data if isinstance(data, dict) else {}
    n = data.get("notify") if isinstance(data.get("notify"), dict) else {}
    m = data.get("music") if isinstance(data.get("music"), dict) else {}
    q = n.get("quiet") if isinstance(n.get("quiet"), dict) else {}
    dn, dm = DEFAULTS["notify"], DEFAULTS["music"]
    rules = [normalize_rule(r) for r in (n.get("rules") if isinstance(n.get("rules"), list) else [])
             if isinstance(r, dict)][:MAX_RULES]
    notify_on, music_on = bool(n.get("enabled", False)), bool(m.get("enabled", False))
    # The feature's switch (F8). A file from before it has none: the feature
    # is on when one of the effects is.
    master = data.get("enabled")
    return {
        "enabled": master if isinstance(master, bool) else (notify_on or music_on),
        "notify": {"enabled": notify_on,
                   "dnd": bool(n.get("dnd", dn["dnd"])),
                   "quiet": {"enabled": bool(q.get("enabled", False)),
                             "from": _time(q.get("from"), dn["quiet"]["from"]),
                             "to": _time(q.get("to"), dn["quiet"]["to"])},
                   "rules": rules},
        "music": {"enabled": music_on,
                  "mode": m.get("mode") if m.get("mode") in MUSIC_MODES else dm["mode"],
                  "sensitivity": _int(m.get("sensitivity"), dm["sensitivity"], 1, 100),
                  "color_quiet": _color(m.get("color_quiet"), dm["color_quiet"]),
                  "color_loud": _color(m.get("color_loud"), dm["color_loud"]),
                  "keys": m.get("keys") if m.get("keys") in KEY_EFFECTS else dm["keys"],
                  "ring_vu": _bool(m.get("ring_vu"), dm["ring_vu"]),
                  "source": m["source"][:MAX_SOURCE] if isinstance(m.get("source"), str) else "",
                  "devices": _devices(m.get("devices"), MUSIC_DEVICE_DEFAULTS)},
    }


def settings_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "lighting_effects.json")


def load_settings(path=None):
    try:
        with open(path or settings_file(), encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return normalize(None)


def save_settings(data, path=None):
    path = path or settings_file()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(normalize(data), f, indent=2)
    os.replace(tmp, path)


# ── Rules and patterns ───────────────────────────────────────────────────────

def match_rule(rules, app, urgency):
    """The first rule for this app name ("*" any app) and urgency, or None."""
    name = (app or "").strip().casefold()
    for r in rules:
        want = r["app"].casefold()
        if not want or (want != "*" and want != name):
            continue
        if r["urgency"] == "critical" and urgency < 2:
            continue
        return r
    return None


def pattern_percent(pattern, t_ms):
    """The colour's strength (0..100) `t_ms` into a pattern, None once it is over."""
    if t_ms < 0 or t_ms >= PATTERNS.get(pattern, 0):
        return None
    if pattern == "blink2":
        return 100 if t_ms < 400 or 700 <= t_ms < 1100 else 0
    import math
    return int(round(100 * math.sin(math.pi * (t_ms % 1500) / 1500.0)))


def in_quiet_hours(quiet, now):
    if not quiet["enabled"]:
        return False
    cur = now.hour * 60 + now.minute
    h1, m1 = (int(x) for x in quiet["from"].split(":"))
    h2, m2 = (int(x) for x in quiet["to"].split(":"))
    a, b = h1 * 60 + m1, h2 * 60 + m2
    if a == b:
        return False
    return a <= cur < b if a < b else (cur >= a or cur < b)


# ── The service ──────────────────────────────────────────────────────────────

class LightingEffects(Service):
    """`store` is (load, save); `events` makes the session lock watcher
    (core.platform.session); `watcher(on_notify)` makes the notification
    reader; `reader(meter, on_change)` the sound level reader; `dnd()` says
    whether do-not-disturb is on (True/False/None); `wall()` the local time;
    `spawn(fn)` runs fn off the scheduler; `now()` milliseconds."""

    name = "lighting_effects"

    def __init__(self, app, store=None, events=None, watcher=None, reader=None, dnd=None,
                 wall=None, spawn=None, now=None, sources=None):
        super().__init__(app)
        self._sources = sources
        self._sources_timeout = SOURCES_TIMEOUT_S
        self._load, self._save = store or (load_settings, save_settings)
        self._events_factory = events
        self._watcher_factory = watcher
        self._reader_factory = reader
        self._dnd = dnd
        self._wall = wall or _dt.datetime.now
        self._spawn = spawn or self._spawn_thread
        self._now = now or (lambda: int(time.monotonic() * 1000))
        self.settings = self._load()
        self.started = False
        # the lock
        self.lock_watcher = None
        self.locked = False
        self._heard_lock = False
        # notifications
        self.watcher = None
        self.seen = []                  # app names seen in this run (the picker)
        self.blink = None               # {"rule", "start", "devices"}
        self.dnd_on = None
        # music
        self.meter = None
        self.reader = None
        self.music_tool = None
        self.music_sound = False
        self.music_running = False
        self._applied_source = ""       # the source the reader was last told
        self._effects = {}              # device -> (effect name, shape, Effect)
        self._geo_checked = {}          # device -> when key_geometry() was last asked
        self._geos = {}                 # device -> that answer
        # the compositor
        self.sent = {}                  # device -> the frame last sent (it shows an effect)
        self.last_ms = {}               # device -> when it was last written
        self.skipped = {}               # device -> why it could not take part
        self._restore_tries = {}
        self._tick_handle = None
        self._unsubscribe = None

    # ── Settings and commands ─────────────────────────────────────────────

    # ── The switch on Settings > Features (core/features.py) ─────────────
    def feature_enabled(self):
        return bool(self.settings.get("enabled"))

    def set_feature_enabled(self, on):
        self.set_settings(enabled=bool(on))

    def get_settings(self):
        return copy.deepcopy(self.settings)

    def set_settings(self, notify=None, music=None, enabled=None):
        """`enabled` is the feature's switch; switching an effect on switches
        the feature on too (its page is only shown while it is on)."""
        s = copy.deepcopy(self.settings)
        if enabled is not None:
            s["enabled"] = bool(enabled)
        for key, part in (("notify", notify), ("music", music)):
            if part is None:
                continue
            if not isinstance(part, dict):
                raise CommandError("%s: an object is needed" % key)
            for k, v in part.items():
                if isinstance(v, dict) and isinstance(s[key].get(k), dict):
                    s[key][k].update(v)
                else:
                    s[key][k] = v
            if part.get("enabled") is True:
                s["enabled"] = True
        new = normalize(s)
        try:
            self._save(new)
        except OSError as e:
            log.warning("saving lighting_effects.json failed: %s", e)
            raise CommandError("the settings could not be saved: %s" % e) from None
        self.settings = new
        if self.meter is not None:
            self.meter.set_sensitivity(new["music"]["sensitivity"])
        self.app.scheduler.call_soon(self._follow_settings)
        self.publish("changed", settings=self.get_settings())
        return self.get_settings()

    def _caps(self, d):
        """CAPS of a device, with what its service says it can do right now
        (live_caps(), the Everest Max's stream)."""
        c = CAPS[d]
        svc = self.app.service(d) if self.app is not None else None
        ask = getattr(svc, "live_caps", None) if svc is not None else None
        if ask is None:
            return c
        try:
            live = ask() or {}
        except Exception:
            return c
        out = dict(c)
        out["music"] = bool(c["music"] and live.get("music", c["music"]))
        out["keys"] = bool(live.get("keys", False))
        try:
            out["min_ms"] = max(1, int(live.get("min_ms", c["min_ms"])))
        except (TypeError, ValueError):
            pass
        return out

    def device_info(self):
        out = {}
        for d in DEVICES:
            c = self._caps(d)
            why = None if c["music"] else ("no stream" if CAPS[d]["music"] else "slow")
            out[d] = {"notify": c["notify"], "music": c["music"], "color": c["color"],
                      "reason": None, "reason_music": why}
        for d, why in LEFT_OUT.items():
            out[d] = {"notify": False, "music": False, "color": False, "reason": why,
                      "reason_music": why}
        return out

    def status(self):
        s = self.settings
        if not self._music_on():
            mstate = "off"
        elif self._session_wins():
            mstate = "paused"
        elif self.music_running and self.music_tool is None:
            mstate = "no_tool"
        elif self.music_running and getattr(self.reader, "failed", False):
            mstate = "failed"
        elif self.music_running:
            mstate = "playing" if self.music_sound else "silent"
        else:
            mstate = "off"
        devices = {}
        for d in DEVICES:
            if d in self.sent:
                devices[d] = {"state": "effect"}
            elif d in self.skipped:
                devices[d] = {"state": "skipped", "reason": self.skipped[d]}
            else:
                devices[d] = {"state": "normal"}
        return {"enabled": s["enabled"],
                "notify": {"enabled": s["notify"]["enabled"],
                           "watcher": getattr(self.watcher, "state", "off") if self.watcher else "off",
                           "seen": list(self.seen), "active": self.blink is not None,
                           "dnd": self.dnd_on},
                "music": {"enabled": s["music"]["enabled"], "state": mstate,
                          "tool": self.music_tool, "source": s["music"]["source"],
                          "source_missing": bool(self.music_running and s["music"]["source"]
                                                 and getattr(self.reader, "source_missing", False)),
                          "keys": s["music"]["keys"]},
                "locked": self.locked, "session": self._session_wins(), "devices": devices}

    def commands(self):
        def get():
            return {"settings": self.get_settings(), "status": self.status(),
                    "devices": self.device_info()}

        def set_(notify=None, music=None, enabled=None):
            return {"settings": self.set_settings(notify, music, enabled), "status": self.status()}

        def test(rule=None, color=None, pattern=None, devices=None):
            return self.test(rule, color, pattern, devices)
        return {"get": get, "set": set_, "status": lambda: {"status": self.status()},
                "test": test, "sources": self.sources}

    def sources(self):
        """The sound sources to pick from, {"ok", "sources", "selected", "present"}.
        pactl can be slow: asked on a worker thread, answered "timeout" after
        a few seconds so the scheduler is never held."""
        ask = self._sources
        if ask is None:
            from core.platform.audio_level import list_sources as ask
        box = {}

        def run():
            try:
                box["r"] = ask()
            except Exception as e:
                log.warning("listing the sound sources failed: %s", e)
                box["r"] = {"ok": False, "reason": "failed"}
        th = threading.Thread(target=run, daemon=True, name="lighting-sources")
        th.start()
        th.join(self._sources_timeout)
        if th.is_alive() or "r" not in box:
            return {"ok": False, "reason": "timeout"}
        got = box["r"] if isinstance(box["r"], dict) else {"ok": False}
        out = dict(got)
        out.setdefault("ok", False)
        out.setdefault("sources", [])
        sel = self.settings["music"]["source"]
        out["selected"] = sel
        out["present"] = (not sel) or sel in {x.get("name") for x in out["sources"]}
        return out

    def test(self, rule=None, color=None, pattern=None, devices=None):
        """Play a blink now: rule number `rule`, or the colour, pattern and
        devices given. Do not disturb and quiet hours do not apply."""
        if self._session_wins():
            raise CommandError("the PC is locked or its lighting is dimmed", code="locked")
        if rule is not None:
            rules = self.settings["notify"]["rules"]
            try:
                r = rules[int(rule)]
            except (TypeError, ValueError, IndexError):
                raise CommandError("no such rule: %s" % rule) from None
        else:
            r = normalize_rule({"app": "*", "color": color, "pattern": pattern, "devices": devices})
        self._start_blink(r)
        return {"ok": True}

    # ── Life cycle ────────────────────────────────────────────────────────

    @staticmethod
    def _spawn_thread(fn):
        threading.Thread(target=fn, daemon=True, name="lighting-effects").start()

    def start(self):
        self.started = True
        self._unsubscribe = self.bus.subscribe("session_lighting.state", self._session_state)
        self.app.scheduler.call_soon(self._follow_settings)

    def stop(self):
        """Put the lighting back before the devices are closed."""
        self.started = False
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        sched = self.app.scheduler
        if sched.in_scheduler_thread():
            self._shutdown()
            return
        done = threading.Event()

        def run():
            try:
                self._shutdown()
            finally:
                done.set()
        sched.call_soon(run)
        if not done.wait(3.0):
            self._shutdown()

    def _shutdown(self):
        self.app.scheduler.cancel(self._tick_handle)
        self._tick_handle = None
        self.blink = None
        self._stop_watcher()
        self._stop_music()
        self._unwatch_lock()
        for d in list(self.sent):
            svc = self.app.service(d)
            self.sent.pop(d, None)
            if svc is not None and hasattr(svc, "live_restore"):
                try:
                    svc.live_restore()
                except Exception as e:
                    log.warning("%s: restoring failed: %s", d, e)

    def _follow_settings(self):
        """Scheduler: watchers and readers follow the settings."""
        if not self.started:
            return
        s = self.settings
        on = self._notify_on() or self._music_on()
        if on:
            self._watch_lock()
        else:
            self._unwatch_lock()
            self.locked = False
        if self._notify_on():
            self._start_watcher()
        else:
            self._stop_watcher()
            self.blink = None
        self._follow_music()
        self._kick()
        self._publish_state()

    def _notify_on(self):
        return self.settings["enabled"] and self.settings["notify"]["enabled"]

    def _music_on(self):
        return self.settings["enabled"] and self.settings["music"]["enabled"]

    def _publish_state(self):
        self.publish("state", status=self.status())

    # ── Who wins ──────────────────────────────────────────────────────────

    def _session(self):
        return self.app.service("session_lighting")

    def _session_wins(self):
        if self.locked:
            return True
        sl = self._session()
        return sl is not None and getattr(sl, "level", None) is not None

    def _session_state(self, topic=None, payload=None):
        """Bus (any thread): session lighting changed its level."""
        self.app.scheduler.call_soon(self._session_changed)

    def _session_changed(self):
        self._follow_music()
        self._kick()
        self._publish_state()

    # ── The lock ──────────────────────────────────────────────────────────

    def _watch_lock(self):
        if self.lock_watcher is not None:
            return
        self._heard_lock = False
        try:
            factory = self._events_factory
            if factory is None:
                from core.platform.session import session_events
                factory = lambda: session_events(self.app.scheduler)    # noqa: E731
            w = factory()
            self.lock_watcher = w
            ok = bool(w.start(lambda kind, active: self._heard(w, kind, active)))
        except Exception as e:
            log.warning("cannot follow the session lock: %s", e)
            ok = False
        if not ok:
            self.lock_watcher = None
            return
        query = getattr(self.lock_watcher, "query_locked", None)
        if query is not None:
            w = self.lock_watcher

            def ask():
                try:
                    got = query()
                except Exception:
                    got = None
                if got is not None:
                    self.app.scheduler.call_soon(self._lock_answer, w, bool(got))
            self._spawn(ask)

    def _lock_answer(self, w, locked):
        if w is self.lock_watcher and not self._heard_lock:
            self._set_locked(locked)

    def _heard(self, w, kind, active):
        if kind == "lock":
            self.app.scheduler.call_soon(self._lock_event, w, bool(active))

    def _lock_event(self, w, locked):
        if w is self.lock_watcher:
            self._heard_lock = True
            self._set_locked(locked)

    def _set_locked(self, locked):
        if locked == self.locked:
            return
        self.locked = locked
        if locked:
            self.blink = None
        self._follow_music()
        self._kick()
        self._publish_state()

    def _unwatch_lock(self):
        w, self.lock_watcher = self.lock_watcher, None
        if w is not None:
            try:
                w.stop()
            except Exception:
                pass

    # ── Notifications ─────────────────────────────────────────────────────

    def _start_watcher(self):
        if self.watcher is not None:
            return
        factory = self._watcher_factory
        if factory is None:
            from core.platform.notifications import NotificationWatcher
            factory = NotificationWatcher
        try:
            self.watcher = factory(self._heard_notification)
            self.watcher.start()
        except Exception as e:
            log.warning("cannot read notifications: %s", e)

    def _stop_watcher(self):
        w, self.watcher = self.watcher, None
        if w is not None:
            try:
                w.stop()
            except Exception:
                pass

    def _heard_notification(self, app, urgency):
        """The reader's thread: only the app name and the urgency arrive."""
        self.app.scheduler.call_soon(self._notified, str(app or "")[:100], int(urgency))

    def _notified(self, app, urgency):
        if app and app not in self.seen:
            self.seen.append(app)
            del self.seen[:-MAX_SEEN]
            self._publish_state()
        n = self.settings["notify"]
        if not (self.started and self._notify_on()) or self._session_wins():
            return
        r = match_rule(n["rules"], app, urgency)
        if r is None:
            return
        if in_quiet_hours(n["quiet"], self._wall()):
            return
        if not n["dnd"]:
            self._start_blink(r)
            return
        ask = self._dnd
        if ask is None:
            from core.platform.notifications import dnd_active
            ask = dnd_active

        def run():
            try:
                on = ask()
            except Exception:
                on = None
            self.app.scheduler.call_soon(self._dnd_answer, r, on)
        self._spawn(run)

    def _dnd_answer(self, r, on):
        self.dnd_on = on
        if on:
            return
        self._start_blink(r)

    def _start_blink(self, r):
        if not self.started or self._session_wins():
            return
        devs = {d for d, on in r["devices"].items() if on and CAPS.get(d, {}).get("notify")}
        self.blink = {"rule": r, "start": self._now(), "devices": devs, "rgb": _rgb(r["color"])}
        self._kick()

    # ── Music ─────────────────────────────────────────────────────────────

    def _music_wanted(self):
        m = self.settings["music"]
        return (self.started and self._music_on() and not self._session_wins()
                and any(m["devices"].get(d) for d in MUSIC_DEVICES))

    def _keys_on(self):
        return self.settings["music"]["keys"] != "off"

    def _follow_music(self):
        if self._music_wanted():
            if not self.music_running:
                self._start_music()
            else:
                self._follow_music_settings()
        elif self.music_running:
            self._stop_music()

    def _start_music(self):
        from core.platform.audio_level import LevelMeter
        if self.meter is None:
            self.meter = LevelMeter(self.settings["music"]["sensitivity"])
        if self.reader is None:
            factory = self._reader_factory
            if factory is None:
                from core.platform.audio_level import LevelReader
                factory = LevelReader
            self.reader = factory(self.meter, self._heard_level)
            try:
                self.reader.on_source = self._heard_source
            except Exception:
                pass
            self._applied_source = ""
        self._follow_music_settings()
        self.meter.reset()
        self.music_sound = False
        self.music_running = True
        try:
            self.music_tool = self.reader.start()
        except Exception as e:
            log.warning("cannot read the sound level: %s", e)
            self.music_tool = None

    def _follow_music_settings(self):
        """The key effect and the sound source follow the settings."""
        want = self.settings["music"]["source"]
        if want != self._applied_source and self.reader is not None:
            setter = getattr(self.reader, "set_source", None)
            if setter is None:
                self._applied_source = want
            else:
                try:
                    setter(want)
                    self._applied_source = want
                except Exception as e:
                    log.warning("cannot change the sound source: %s", e)
        self._sync_features()

    def _features_wanted(self):
        """The spectrum is only worth its FFT when a key effect can be shown:
        one is chosen, the Everest Max is ticked and its stream can run."""
        m = self.settings["music"]
        return (self._keys_on() and bool(m["devices"].get("everest_max"))
                and bool(self._caps("everest_max").get("keys")))

    def _sync_features(self):
        if self.meter is not None:
            self.meter.features_on = self._features_wanted()

    def _stop_music(self):
        self.music_running = False
        self.music_sound = False
        self._effects.clear()
        self._geo_checked.clear()
        self._geos.clear()
        if self.meter is not None:
            self.meter.features_on = False
        r = self.reader
        if r is not None:
            try:
                r.stop()
            except Exception:
                pass
        if self.meter is not None:
            self.meter.reset()
        self._kick()

    def _heard_level(self, silent):
        """The reader's thread: the sound started or went silent."""
        self.app.scheduler.call_soon(self._music_changed, bool(silent))

    def _heard_source(self):
        """The reader's thread: the named source came or went."""
        self.app.scheduler.call_soon(self._publish_state)

    def _music_changed(self, silent):
        if not self.music_running:
            return
        sound = not silent
        self._sync_features()
        if sound != self.music_sound:
            self.music_sound = sound
            self._kick()
            self._publish_state()

    def _music_frame(self, dev):
        m = self.settings["music"]
        level = max(0.0, min(1.0, float(self.meter.level))) if self.meter else 0.0
        if m["mode"] == "color":
            if not CAPS[dev]["color"]:
                return None
            q = round(level * 20) / 20.0
            a, b = _rgb(m["color_quiet"]), _rgb(m["color_loud"])
            rgb = tuple(int(round(x + (y - x) * q)) for x, y in zip(a, b))
            return ("color", rgb, 100)
        pct = MUSIC_FLOOR + (100 - MUSIC_FLOOR) * level
        return ("base", None, int(round(pct / 5.0)) * 5)

    def _keys_frame(self, dev, now):
        """("keys", key colours, ring colours or None) for a device that shows
        a key effect, or None when its geometry cannot be had."""
        m = self.settings["music"]
        svc = self.app.service(dev)
        try:
            name = m["keys"]
            have = self._effects.get(dev)
            # key_geometry() reads the layout file: asked at most once a
            # second (the timestamp is set before the call, so a raising one
            # is retried only then too) to see a changed shape; a new effect
            # in between is made from the last geometry.
            if now - self._geo_checked.get(dev, -10 ** 9) >= GEOMETRY_CHECK_MS:
                self._geo_checked[dev] = now
                self._geos[dev] = svc.key_geometry()
            geo = self._geos.get(dev)
            if geo is None:
                return None
            if have is None or have[0] != name or have[1] != geo.get("shape"):
                have = (name, geo.get("shape"), music_visuals.make(name, geo))
                self._effects[dev] = have
            quiet, loud = _rgb(m["color_quiet"]), _rgb(m["color_loud"])
            snap = self.meter.snapshot()
            keys = have[2].frame(snap, quiet, loud, now / 1000.0)
            side = None
            if m["ring_vu"]:
                side = music_visuals.ring_vu(snap["level"], quiet, loud)
        except Exception as e:
            log.warning("%s: the key effect failed: %s", dev, e)
            return None
        return ("keys", tuple(tuple(c) for c in keys), tuple(tuple(c) for c in side) if side else None)

    # ── The compositor ────────────────────────────────────────────────────

    def _kick(self):
        if self._tick_handle is None and self.started:
            self._tick_handle = self.app.scheduler.call_soon(self._tick)

    def _wanted(self, now):
        """{device: frame} that effects want now; a frame is (kind, rgb, percent)."""
        frames = {}
        if self.music_running and self.music_sound and self.meter is not None:
            self._sync_features()
            for d in MUSIC_DEVICES:
                if not self.settings["music"]["devices"].get(d):
                    continue
                caps = self._caps(d)
                keyed = self._keys_on() and d in KEY_DEVICES
                if not caps["music"] or (keyed and not caps["keys"]):
                    if self.skipped.get(d) != "no stream" and d not in self.sent:
                        self.skipped[d] = "no stream"
                        self._publish_state()
                    continue
                f = self._keys_frame(d, now) if keyed else self._music_frame(d)
                if f is not None:
                    frames[d] = f
        b = self.blink
        if b is not None:
            pct = pattern_percent(b["rule"]["pattern"], now - b["start"])
            if pct is None:
                self.blink = None
                self._publish_state()
            else:
                for d in b["devices"]:
                    frames[d] = ("color", b["rgb"], pct)
        return frames

    def _tick(self):
        self._tick_handle = None
        if not self.started:
            return
        now = self._now()
        if self._session_wins():
            self.blink = None
            frames = {}
            sl = self._session()
            dimmed = set(getattr(sl, "dimmed", None) or {}) if sl is not None else set()
            for d in list(self.sent):
                if d in dimmed:
                    self.sent.pop(d, None)          # session lighting restores it
        else:
            frames = self._wanted(now)
        for d in DEVICES:
            want = frames.get(d)
            if want is None:
                if d in self.sent:
                    self._restore(d, now)
            elif self.sent.get(d) != want:
                self._send(d, want, now)
        if frames or self.sent or (self.music_running and self.music_sound and not self._session_wins()):
            self._tick_handle = self.app.scheduler.call_later(TICK_MS, self._tick)

    def _due(self, d, now):
        return now - self.last_ms.get(d, -10 ** 9) >= self._caps(d)["min_ms"]

    def _send(self, d, frame, now):
        svc = self.app.service(d)
        if svc is None or not hasattr(svc, "live_keys" if frame[0] == "keys" else "live_light"):
            self.skipped[d] = "not available"
            return
        if not self._due(d, now):
            return
        try:
            if frame[0] == "keys":
                r = svc.live_keys(list(frame[1]), list(frame[2]) if frame[2] else None)
            else:
                kind, rgb, pct = frame
                r = svc.live_light(rgb if kind == "color" else None, pct)
        except Exception as e:
            log.warning("%s: live lighting failed: %s", d, e)
            r = {"ok": False, "reason": "failed"}
        if r.get("ok"):
            first = d not in self.sent
            self.sent[d] = frame
            self.last_ms[d] = now
            if self.skipped.pop(d, None) is not None or first:
                self._publish_state()
        elif r.get("busy"):
            return
        else:
            reason = r.get("reason") or "not possible"
            self.last_ms[d] = now + FAIL_WAIT_MS - self._caps(d)["min_ms"]
            if self.skipped.get(d) != reason:
                self.skipped[d] = reason
                self._publish_state()

    def _restore(self, d, now):
        svc = self.app.service(d)
        if svc is None or not hasattr(svc, "live_restore"):
            self.sent.pop(d, None)
            return
        if not self._due(d, now):
            return
        try:
            r = svc.live_restore()
        except Exception as e:
            log.warning("%s: restoring failed: %s", d, e)
            r = {"ok": False}
        tries = self._restore_tries.get(d, 0) + 1
        if r.get("ok") or not r.get("busy") or tries >= RESTORE_TRIES:
            self.sent.pop(d, None)
            self._restore_tries.pop(d, None)
            self.last_ms[d] = now
            self._publish_state()
        else:
            self._restore_tries[d] = tries
