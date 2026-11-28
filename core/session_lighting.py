"""Lighting follows the session: dim or switch off while the PC is locked or idle.

Settings, stored in CONFIG_DIR/session_lighting.json (off by default):

    {"enabled": false,
     "lock": {"mode": "dim", "percent": 20},         # nothing | dim | off
     "idle": {"mode": "dim", "minutes": 10, "percent": 20},   # minutes 0 = never
     "devices": {"everest_max": true, "everest60": true, "makalu": false,
                 "macropad": true, "displaypad": true, "openrgb": false}}

"openrgb" is the PC's other lighting through OpenRGB (core/openrgb/service.py)
and "makalu" are off by default. The Makalu's lighting command always saves
to the mouse's flash (core/devices/makalu: "device always saves to flash"),
so dimming it would write its flash on every lock and unlock; the setting
says so when someone ticks it.

"dim" shows `percent` of the brightness the person set. When the lock and the
idle time both apply, the darker one wins.

The service owns no lighting values. A device service offers

    session_dim(percent)   -> {"ok": bool, "reason": str}
    session_restore()      -> {"ok": bool, "reason": str}

dim sends the saved lighting at a lower brightness with the live command of the
app's brightness slider, and saves nothing; restore sends the saved lighting
again, unless the person changed the lighting meanwhile (then their new values
stay). A device that cannot be dimmed that way says why and is left alone.

The lock comes from core/platform/session.py (the watcher the remote access
uses too), the idle time from core/platform/idle.py. All decisions run on the
core scheduler; the idle time is read on a short-lived thread (it calls
gdbus). Events: `session_lighting.changed {settings}` and
`session_lighting.state {status}`.
"""
import copy
import json
import logging
import os
import threading

from core.commands import CommandError
from core.service import Service

log = logging.getLogger("basecamp.core.session_lighting")

MODES = ("nothing", "dim", "off")
DEVICES = ("everest_max", "everest60", "makalu", "macropad", "displaypad", "openrgb")
#: Devices that are not ticked until the person ticks them.
OFF_BY_DEFAULT = ("openrgb", "makalu")
IDLE_MAX_MINUTES = 24 * 60
PERCENT_MIN, PERCENT_MAX = 1, 95
IDLE_POLL_MS = 10_000          # while the person is active
IDLE_POLL_FAST_MS = 2_000      # while dimmed by idleness: input is noticed soon
IDLE_NONE_POLL_MS = 60_000     # no source answers: ask again now and then
BUSY_RETRY_MS = 1_000
BUSY_RETRIES = 3

DEFAULTS = {"enabled": False,
            "lock": {"mode": "dim", "percent": 20},
            "idle": {"mode": "dim", "minutes": 10, "percent": 20},
            "devices": {d: d not in OFF_BY_DEFAULT for d in DEVICES}}


def scale(value, percent):
    """`value` (a brightness 0..100) at `percent` of itself, rounded; 0 stays 0."""
    return max(0, min(100, int(round(int(value) * int(percent) / 100.0))))


def _int(value, default, lo, hi):
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def normalize(data):
    """A complete, valid settings dict from whatever was stored or sent."""
    data = data if isinstance(data, dict) else {}
    lock = data.get("lock") if isinstance(data.get("lock"), dict) else {}
    idle = data.get("idle") if isinstance(data.get("idle"), dict) else {}
    dev = data.get("devices") if isinstance(data.get("devices"), dict) else {}
    d = DEFAULTS
    return {
        "enabled": bool(data.get("enabled", False)),
        "lock": {"mode": lock.get("mode") if lock.get("mode") in MODES else d["lock"]["mode"],
                 "percent": _int(lock.get("percent"), d["lock"]["percent"], PERCENT_MIN, PERCENT_MAX)},
        "idle": {"mode": idle.get("mode") if idle.get("mode") in MODES else d["idle"]["mode"],
                 "minutes": _int(idle.get("minutes"), d["idle"]["minutes"], 0, IDLE_MAX_MINUTES),
                 "percent": _int(idle.get("percent"), d["idle"]["percent"], PERCENT_MIN, PERCENT_MAX)},
        "devices": {k: bool(dev.get(k, k not in OFF_BY_DEFAULT)) for k in DEVICES},
    }


def settings_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "session_lighting.json")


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


def level_of(rule):
    """The brightness percent a rule asks for: None (nothing), percent or 0."""
    if rule["mode"] == "dim":
        return rule["percent"]
    if rule["mode"] == "off":
        return 0
    return None


class SessionLighting(Service):
    """`events` makes the session watcher (core.platform.session), `idle` is an
    object with probe() and seconds() (core.platform.idle.IdleReader), `store`
    is (load, save), `spawn(fn)` runs fn off the scheduler."""

    name = "session_lighting"

    def __init__(self, app, events=None, idle=None, store=None, spawn=None, devices=DEVICES):
        super().__init__(app)
        self._events_factory = events
        self._idle = idle
        self._load, self._save = store or (load_settings, save_settings)
        self._spawn = spawn or self._spawn_thread
        self._devices = tuple(devices)
        self.settings = self._load()
        self.started = False
        self.watcher = None
        self.lock_watching = False
        self.locked = False
        self._heard_lock = False
        self.idle_source = None         # name of the idle source in use, None: none works
        self.idle_probed = False
        self.idle_active = False
        self.level = None               # what is asked now: None, percent or 0
        self.dimmed = {}                # device -> percent it was last dimmed to
        self.skipped = {}               # device -> why it was left alone
        self._idle_handle = None
        self._idle_busy = False
        self._retry = {}                # device -> retries used

    # ── Settings ──────────────────────────────────────────────────────────────

    # ── The switch on Settings > Features (core/features.py) ─────────────
    def feature_enabled(self):
        return bool(self.settings.get("enabled"))

    def set_feature_enabled(self, on):
        self.set_settings(enabled=bool(on))

    def get_settings(self):
        return copy.deepcopy(self.settings)

    def set_settings(self, enabled=None, lock=None, idle=None, devices=None):
        s = copy.deepcopy(self.settings)
        if enabled is not None:
            s["enabled"] = bool(enabled)
        for key, part in (("lock", lock), ("idle", idle), ("devices", devices)):
            if part is None:
                continue
            if not isinstance(part, dict):
                raise CommandError("%s: an object is needed" % key)
            s[key].update(part)
        new = normalize(s)
        self.settings = new
        try:
            self._save(new)
        except OSError as e:
            log.warning("saving session_lighting.json failed: %s", e)
            raise CommandError("the settings could not be saved: %s" % e) from None
        self.app.scheduler.call_soon(self._settings_changed)
        self.publish("changed", settings=self.get_settings())
        return self.get_settings()

    def status(self):
        s = self.settings
        devices = {}
        for name in self._devices:
            if name in self.dimmed:
                devices[name] = {"state": "dimmed", "percent": self.dimmed[name]}
            elif name in self.skipped:
                devices[name] = {"state": "skipped", "reason": self.skipped[name]}
            else:
                devices[name] = {"state": "normal"}
        return {"enabled": s["enabled"], "level": self.level, "locked": self.locked,
                "idle": self.idle_active, "lock_watching": self.lock_watching,
                "idle_available": (self.idle_source is not None) if self.idle_probed else None,
                "idle_source": self.idle_source, "devices": devices}

    def commands(self):
        def get():
            self.probe_idle()
            return {"settings": self.get_settings(), "status": self.status()}
        def set_(enabled=None, lock=None, idle=None, devices=None):
            return {"settings": self.set_settings(enabled, lock, idle, devices),
                    "status": self.status()}
        return {
            "get": get,
            "set": set_,
            "status": lambda: {"status": self.status()},
        }

    # ── Life cycle ────────────────────────────────────────────────────────────

    def start(self):
        self.started = True
        self.app.scheduler.call_soon(self._settings_changed)

    def stop(self):
        """Put the lighting back before the devices are closed."""
        self.started = False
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
        self._unwatch_lock()
        self._stop_idle()
        self.level = None
        self._apply()

    # ── What is wanted ────────────────────────────────────────────────────────

    def _wants_lock(self):
        s = self.settings
        return self.started and s["enabled"] and s["lock"]["mode"] != "nothing"

    def _wants_idle(self):
        s = self.settings
        return (self.started and s["enabled"] and s["idle"]["mode"] != "nothing"
                and s["idle"]["minutes"] > 0)

    def _settings_changed(self):
        """Scheduler: watchers follow the settings, then the level."""
        if self._wants_lock():
            self._watch_lock()
        else:
            self._unwatch_lock()
            self.locked = False
        if self._wants_idle():
            self._start_idle()
        else:
            self._stop_idle()
            self.idle_active = False
        self._evaluate()

    def _evaluate(self):
        s = self.settings
        levels = []
        if self._wants_lock() and self.locked:
            levels.append(level_of(s["lock"]))
        if self._wants_idle() and self.idle_active:
            levels.append(level_of(s["idle"]))
        levels = [x for x in levels if x is not None]
        target = min(levels) if levels else None
        if not (self.started and s["enabled"]):
            target = None
        if target != self.level:
            self.level = target
            self._retry.clear()
        self._apply()
        self.publish("state", status=self.status())

    def _apply(self):
        """Bring every device in line with self.level."""
        for name in self._devices:
            svc = self.app.service(name)
            want = (self.level is not None and svc is not None
                    and self.settings["devices"].get(name, name not in OFF_BY_DEFAULT))
            if want:
                if self.dimmed.get(name) != self.level:
                    self._dim(name, svc)
            elif name in self.dimmed or name in self.skipped:
                self._undim(name, svc)

    @staticmethod
    def _present(svc):
        for attr in ("present", "device_present"):
            if hasattr(svc, attr):
                return bool(getattr(svc, attr))
        return True

    def _dim(self, name, svc):
        if not hasattr(svc, "session_dim"):
            self.skipped[name] = "not supported"
            return
        if not self._present(svc):
            self.skipped[name] = "not connected"
            return
        try:
            r = svc.session_dim(self.level)
        except Exception as e:
            log.warning("%s: dimming failed: %s", name, e)
            r = {"ok": False, "reason": str(e) or "failed"}
        if r.get("ok"):
            self.dimmed[name] = self.level
            self.skipped.pop(name, None)
            return
        if r.get("busy") and self._retry.get(name, 0) < BUSY_RETRIES:
            self._retry[name] = self._retry.get(name, 0) + 1
            self.app.scheduler.call_later(BUSY_RETRY_MS, self._retry_dim, name, self.level)
        self.skipped[name] = r.get("reason") or "not possible"

    def _retry_dim(self, name, level):
        svc = self.app.service(name)
        if svc is not None and self.level == level and name not in self.dimmed:
            self._dim(name, svc)
            self.publish("state", status=self.status())

    def _undim(self, name, svc):
        was_dimmed = name in self.dimmed
        self.dimmed.pop(name, None)
        self.skipped.pop(name, None)
        if not was_dimmed or svc is None or not hasattr(svc, "session_restore"):
            return
        try:
            r = svc.session_restore()
        except Exception as e:
            log.warning("%s: restoring failed: %s", name, e)
            return
        if not r.get("ok") and r.get("busy") and self._retry.get(name, 0) < BUSY_RETRIES:
            self._retry[name] = self._retry.get(name, 0) + 1
            self.app.scheduler.call_later(BUSY_RETRY_MS, self._retry_restore, name)

    def _retry_restore(self, name):
        svc = self.app.service(name)
        if svc is not None and self.level is None:
            try:
                svc.session_restore()
            except Exception as e:
                log.warning("%s: restoring failed: %s", name, e)

    # ── The lock ──────────────────────────────────────────────────────────────

    def _watch_lock(self):
        if self.watcher is not None:
            return
        self._heard_lock = False
        try:
            factory = self._events_factory
            if factory is None:
                from core.platform.session import session_events
                factory = lambda: session_events(self.app.scheduler)    # noqa: E731
            w = factory()
            self.watcher = w
            self.lock_watching = bool(w.start(lambda kind, active: self._heard(w, kind, active)))
        except Exception as e:
            log.warning("cannot follow the session lock: %s", e)
            self.lock_watching = False
        if not self.lock_watching:
            self.watcher = None
            return
        query = getattr(self.watcher, "query_locked", None)
        if query is not None:
            w = self.watcher
            self._spawn(lambda: self._ask_locked(w, query))

    def _ask_locked(self, w, query):
        try:
            got = query()
        except Exception:
            got = None
        if got is None:
            return
        self.app.scheduler.call_soon(self._lock_answer, w, bool(got))

    def _lock_answer(self, w, locked):
        if w is self.watcher and not self._heard_lock:
            self.locked = locked
            self._evaluate()

    def _heard(self, w, kind, active):
        """notify() of the watcher, any thread."""
        if kind != "lock":
            return
        self.app.scheduler.call_soon(self._lock_event, w, bool(active))

    def _lock_event(self, w, locked):
        if w is not self.watcher:
            return
        self._heard_lock = True
        if self.locked != locked:
            self.locked = locked
            self._evaluate()

    def _unwatch_lock(self):
        w, self.watcher = self.watcher, None
        self.lock_watching = False
        if w is not None:
            try:
                w.stop()
            except Exception:
                pass

    # ── Idle ──────────────────────────────────────────────────────────────────

    @staticmethod
    def _spawn_thread(fn):
        threading.Thread(target=fn, daemon=True, name="session-lighting").start()

    def _start_idle(self):
        if self._idle_handle is None and not self._idle_busy:
            self._idle_handle = self.app.scheduler.call_soon(self._poll_idle)

    def _stop_idle(self):
        if self._idle_handle is not None:
            self.app.scheduler.cancel(self._idle_handle)
            self._idle_handle = None

    def _poll_idle(self):
        """Scheduler: read the idle time off the scheduler, then decide."""
        self._idle_handle = None
        if not self._wants_idle() or self._idle is None or self._idle_busy:
            return
        self._idle_busy = True
        reader = self._idle

        def run():
            got = None
            try:
                if not self.idle_probed or self.idle_source is None:
                    src = reader.probe()
                    self.app.scheduler.call_soon(self._probed, src)
                    got = reader.seconds() if src else None
                else:
                    got = reader.seconds()
            except Exception as e:
                log.info("cannot read the idle time: %s", e)
            self.app.scheduler.call_soon(self._idle_heard, got)
        self._spawn(run)

    def _probed(self, source):
        changed = (not self.idle_probed) or source != self.idle_source
        self.idle_probed = True
        self.idle_source = source
        if changed:
            self.publish("state", status=self.status())

    def _idle_heard(self, seconds):
        self._idle_busy = False
        if not self._wants_idle():
            return
        if seconds is not None:
            idle = seconds >= self.settings["idle"]["minutes"] * 60
            if idle != self.idle_active:
                self.idle_active = idle
                self._evaluate()
        if seconds is None:
            wait = IDLE_NONE_POLL_MS
        elif self.idle_active and not self.locked:
            wait = IDLE_POLL_FAST_MS
        else:
            wait = IDLE_POLL_MS
        self._idle_handle = self.app.scheduler.call_later(wait, self._poll_idle)

    def probe_idle(self):
        """Ask once whether any idle source works (the settings page shows
        it); runs off the scheduler, answers through status() and an event."""
        if self._idle is None or self.idle_probed or self._idle_busy:
            return

        def run():
            try:
                src = self._idle.probe()
            except Exception:
                src = None
            self.app.scheduler.call_soon(self._probed, src)
        self._spawn(run)
