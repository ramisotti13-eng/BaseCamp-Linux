"""Live values on the Everest Max's display: a timer, the mic mute, Spotify.

The display has no live text and no live pictures (those are flash writes, and
nothing here ever does one). What it does take live are the numbers Monitor
Mode streams, one byte per slot (CPU, GPU, HD, NETWORK, RAM, APM), shown with
the keyboard's own label. This service gives some of those slots our own
values instead of the PC's, through the stream file of
core/devices/everest_max/live.py, which the Monitor Mode controller reads.

Settings, in CONFIG_DIR/everest_live.json (off by default):

    {"enabled": false,
     "sources": {"timer":   {"on": false, "slot": "apm"},
                 "mic":     {"on": false, "slot": "gpu"},
                 "spotify": {"on": false, "slot": "hd"}}}

`enabled` is the one switch. Values: timer = percent of the running timer
that is left (the key that ends first, virtual pads and DisplayPad); mic = 100
when the microphone is muted, else 0; spotify = percent of the track played.
A source with no value (no timer running, Spotify not running) leaves its
slot to the PC's value.

It writes only while it is on, the PC is not locked and Monitor Mode runs.
Otherwise the stream file is removed. It never starts or stops Monitor Mode
(starting it writes the D-key icons to the keyboard's flash). Events:
`everest_live.changed {settings}`, `everest_live.state {status}`.
"""
import copy
import json
import logging
import os
import threading

from core.commands import CommandError
from core.devices.everest_max import live as L
from core.service import Service

log = logging.getLogger("basecamp.core.everest_live")

SOURCES = ("timer", "mic", "spotify")
DEFAULT_SLOTS = {"timer": "apm", "mic": "gpu", "spotify": "hd"}
TICK_MS = 1000
READ_EVERY_MS = 2000

DEFAULTS = {"enabled": False,
            "sources": {s: {"on": False, "slot": DEFAULT_SLOTS[s]} for s in SOURCES}}


def normalize(data):
    """A complete, valid settings dict from whatever was stored or sent."""
    data = data if isinstance(data, dict) else {}
    src = data.get("sources") if isinstance(data.get("sources"), dict) else {}
    out = {"enabled": bool(data.get("enabled", False)), "sources": {}}
    for s in SOURCES:
        d = src.get(s) if isinstance(src.get(s), dict) else {}
        slot = d.get("slot")
        out["sources"][s] = {"on": bool(d.get("on", False)),
                             "slot": slot if slot in L.SLOTS else DEFAULT_SLOTS[s]}
    return out


def settings_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "everest_live.json")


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


def default_stream_path():
    from shared.config import CONFIG_DIR
    return L.stream_path(CONFIG_DIR)


def percent_left(left, total):
    if not total or total <= 0:
        return 0
    return max(0, min(100, int(round(left * 100.0 / total))))


class EverestLive(Service):
    """`store` is (load, save); `events` makes the session lock watcher;
    `stream` is the stream file's path; `timer()` gives (left, total) seconds
    of the running timer that ends first or None; `mic()` True/False/None
    (muted); `spotify()` percent or None; `spawn(fn)` runs fn off the
    scheduler."""

    name = "everest_live"

    def __init__(self, app, store=None, events=None, stream=None, timer=None, mic=None,
                 spotify=None, spawn=None):
        super().__init__(app)
        self._load, self._save = store or (load_settings, save_settings)
        self._events_factory = events
        self._stream = stream
        self._timer = timer or self._app_timer
        self._mic = mic or self._real_mic
        self._spotify = spotify or self._real_spotify
        self._spawn = spawn or self._spawn_thread
        self.settings = self._load()
        self.started = False
        self.locked = False
        self._heard_lock = False
        self.lock_watcher = None
        self._handle = None
        self._cache = {}                # source -> last value read off the scheduler
        self._reading = False
        self._since_read = READ_EVERY_MS
        self.reason = "off"
        self.values = {}
        self.writes = 0

    # ── Where the values come from ───────────────────────────────────────

    def _app_timer(self):
        best = None
        for owner, attr in (("vpads", "live"), ("displaypad", None)):
            svc = self.app.service(owner)
            states = getattr(svc, "live", None) if svc is not None else None
            if attr is None and states is not None:
                states = getattr(states, "states", None)
            fn = getattr(states, "running_timer", None)
            r = fn() if fn else None
            if r is not None and (best is None or r[0] < best[0]):
                best = r
        return best

    @staticmethod
    def _real_mic():
        from core import status_keys
        return status_keys.read_audio("mic_mute")

    @staticmethod
    def _real_spotify():
        from core.spotify_keys import Spotify
        return Spotify().read_progress()

    @staticmethod
    def _spawn_thread(fn):
        threading.Thread(target=fn, daemon=True, name="everest-live").start()

    # ── Settings and commands ────────────────────────────────────────────

    # The switch on Settings > Features (core/features.py) is `enabled`.
    def feature_enabled(self):
        return bool(self.settings.get("enabled"))

    def set_feature_enabled(self, on):
        self.set_settings(enabled=bool(on))

    def get_settings(self):
        return copy.deepcopy(self.settings)

    def set_settings(self, enabled=None, sources=None):
        s = copy.deepcopy(self.settings)
        if enabled is not None:
            s["enabled"] = bool(enabled)
        if sources is not None:
            if not isinstance(sources, dict):
                raise CommandError("sources: an object is needed")
            for k, v in sources.items():
                if k not in SOURCES or not isinstance(v, dict):
                    raise CommandError("sources: unknown source %s" % k)
                s["sources"][k].update(v)
        new = normalize(s)
        taken = {}
        for k in SOURCES:
            if new["sources"][k]["on"]:
                slot = new["sources"][k]["slot"]
                if slot in taken:
                    raise CommandError("two sources use the slot %s" % slot, code="slot_taken")
                taken[slot] = k
        try:
            self._save(new)
        except OSError as e:
            log.warning("saving everest_live.json failed: %s", e)
            raise CommandError("the settings could not be saved: %s" % e) from None
        self.settings = new
        self.app.scheduler.call_soon(self._follow_settings)
        self.publish("changed", settings=self.get_settings())
        return self.get_settings()

    def status(self):
        return {"enabled": self.settings["enabled"], "reason": self.reason,
                "values": dict(self.values), "locked": self.locked}

    def commands(self):
        def get():
            return {"settings": self.get_settings(), "status": self.status(),
                    "labels": dict(L.LABELS)}

        def set_(enabled=None, sources=None):
            return {"settings": self.set_settings(enabled, sources), "status": self.status()}
        return {"get": get, "set": set_, "status": lambda: {"status": self.status()}}

    # ── Life cycle ───────────────────────────────────────────────────────

    def _path(self):
        return self._stream or default_stream_path()

    def start(self):
        self.started = True
        self.app.scheduler.call_soon(self._follow_settings)

    def stop(self):
        self.started = False
        self._stop_ticks()
        self._unwatch_lock()
        L.clear_stream(self._path())

    def _follow_settings(self):
        if not self.started:
            return
        if self.settings["enabled"]:
            self._watch_lock()
            if self._handle is None:
                self._since_read = READ_EVERY_MS
                self._tick()
                return
        else:
            self._stop_ticks()
            self._unwatch_lock()
            self.locked = False
            self._cache = {}
            self._off("off")

    def _stop_ticks(self):
        h, self._handle = self._handle, None
        if h is not None:
            self.app.scheduler.cancel(h)

    def _off(self, reason):
        """Nothing is streamed: remove the file so the PC's values show."""
        L.clear_stream(self._path())
        self.values = {}
        if reason != self.reason:
            self.reason = reason
            self.publish("state", status=self.status())

    def _monitor_on(self):
        em = self.app.service("everest_max")
        return bool(em is not None and getattr(em, "monitor_running", False))

    def _tick(self):
        self._handle = None
        if not self.started or not self.settings["enabled"]:
            return
        self._handle = self.app.scheduler.call_later(TICK_MS, self._tick)
        if self.locked:
            self._off("locked")
            return
        if not self._monitor_on():
            self._off("monitor_off")
            return
        src = self.settings["sources"]
        self._since_read += TICK_MS
        if self._since_read >= READ_EVERY_MS and (src["mic"]["on"] or src["spotify"]["on"]):
            self._since_read = 0
            self._start_read()
        values = {}
        if src["timer"]["on"]:
            try:
                t = self._timer()
            except Exception as e:
                log.debug("timer read failed: %s", e)
                t = None
            if t is not None:
                values["timer"] = percent_left(t[0], t[1])
        if src["mic"]["on"] and self._cache.get("mic") is not None:
            values["mic"] = 100 if self._cache["mic"] else 0
        if src["spotify"]["on"] and self._cache.get("spotify") is not None:
            values["spotify"] = int(self._cache["spotify"])
        self.values = values
        slots = {src[k]["slot"]: v for k, v in values.items()}
        try:
            L.write_stream(self._path(), slots)
            self.writes += 1
        except OSError as e:
            log.warning("writing the live values failed: %s", e)
        if self.reason != "running":
            self.reason = "running"
            self.publish("state", status=self.status())

    def _start_read(self):
        if self._reading:
            return
        self._reading = True
        src = self.settings["sources"]
        want = [k for k in ("mic", "spotify") if src[k]["on"]]

        def run():
            try:
                for k in want:
                    try:
                        self._cache[k] = (self._mic if k == "mic" else self._spotify)()
                    except Exception as e:
                        log.debug("%s read failed: %s", k, e)
                        self._cache[k] = None
            finally:
                self._reading = False
        self._spawn(run)

    # ── The session lock ─────────────────────────────────────────────────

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

    def _heard(self, w, kind, active):
        if kind == "lock":
            self.app.scheduler.call_soon(self._lock_event, w, bool(active))

    def _lock_event(self, w, locked):
        if w is self.lock_watcher:
            self._heard_lock = True
            self._set_locked(locked)

    def _lock_answer(self, w, locked):
        if w is self.lock_watcher and not self._heard_lock:
            self._set_locked(locked)

    def _set_locked(self, locked):
        if locked == self.locked:
            return
        self.locked = locked
        if locked:
            self._off("locked")         # at once, not at the next tick
        self.publish("state", status=self.status())

    def _unwatch_lock(self):
        w, self.lock_watcher = self.lock_watcher, None
        if w is not None:
            try:
                w.stop()
            except Exception:
                pass
