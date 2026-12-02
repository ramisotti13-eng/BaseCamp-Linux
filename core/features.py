"""Optional features: one switch each, on Settings > Features (F8).

Every optional feature is in FEATURES. One line registers a new one:

    Feature("spotify", "integrations", types=("spotify",),
            commands=("spotifykeys.",), in_use=_types_in_use),

    id        the feature's name (strings: feat_<id>, feat_<id>_desc)
    group     integrations, light, keys or other (the page's sections)
    types     key action and macro step types of the feature
    service   the service that keeps the switch in its own settings
              (Companion, Home Assistant ...): it has feature_enabled() and
              set_feature_enabled(on), and that file is the one source of
              truth. Without it the switch is in CONFIG_DIR/features.json.
    commands  command prefixes a phone may not call while it is off
    default   the state on a new install
    in_use    (config_dir) -> bool: the feature is already used. Asked once,
              on the first run that knows the feature; the answer is stored
              and never asked again.
    route, el where its own settings are (the page's "Settings" link)
    check     () -> "" or a reason code: this system cannot do what the
              feature needs. The row says "available": false and "reason";
              the switch cannot be turned on.

What "off" means is up to each feature's code; what they share is here:

- type_allowed(type_id): may a key or macro step of this type run now?
  False for a type of a feature that is off; the first refusal of each
  feature in a run publishes `features.blocked {feature, type}` (the
  interface shows one toast). Without a running FeaturesService (a test that
  builds services directly, the classic interface) every type is allowed.
- is_on(feature, app=None): the switch, True without a FeaturesService.
- Events: `features.changed {features: {id: bool}}` whenever a switch moved
  (here or on a feature's own page), `features.blocked {feature, type}`.

Commands: features.get -> {features: [...], off_types: [...]},
features.set {feature, on} -> the same.

A feature that needs platform work still to come on this system
(core/platform/syscheck_items.later_switches(); on Windows the
notification keys) is off and not available:
features.get gives it "available": false and "later": true, features.set
refuses it (code "later").
"""
import glob
import json
import logging
import os
import threading
from collections import namedtuple

from core.commands import CommandError
from core.platform import focus_watch, syscheck_items
from core.service import Service

log = logging.getLogger("basecamp.core.features")

STORE_FILE = "features.json"
GROUPS = ("integrations", "light", "keys", "other")

Feature = namedtuple("Feature", "id group types service commands default in_use route el check")
Feature.__new__.__defaults__ = ((), None, (), False, None, None, None, None)


# ── What the configuration already uses ──────────────────────────────────────

_MAX_BYTES = 2 * 1024 * 1024
_MAX_FILES = 600
_MAX_DEPTH = 14
_KEY_FILES = ("buttons.json", "macropad_actions.json", "displaypad_actions.json",
              "displaypad_pages.json", "macros.json", "everest_max_dock.json",
              "everest_max_keybindings.json")


def _read_json(path):
    try:
        if os.path.getsize(path) > _MAX_BYTES:
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _walk(obj, found, depth=0):
    """Every string under a "type" key in `obj`, set_key targets included."""
    if depth > _MAX_DEPTH:
        return
    if isinstance(obj, dict):
        t = obj.get("type")
        if isinstance(t, str):
            found.add(t)
            v = obj.get("action")
            if t == "set_key" and isinstance(v, str) and v.strip().startswith("{"):
                try:
                    _walk(json.loads(v), found, depth + 1)
                except ValueError:
                    pass
        for val in obj.values():
            if isinstance(val, (dict, list)):
                _walk(val, found, depth + 1)
    elif isinstance(obj, list):
        for val in obj:
            if isinstance(val, (dict, list)):
                _walk(val, found, depth + 1)


def config_files(config_dir):
    """The files that hold key actions: the key, macro and pad files and the
    profiles' copies of them (at most _MAX_FILES, in a stable order)."""
    paths = [os.path.join(config_dir, n) for n in _KEY_FILES]
    paths += sorted(glob.glob(os.path.join(config_dir, "displaypad_pages", "*.json")))
    paths += sorted(glob.glob(os.path.join(config_dir, "virtual_pads", "*", "pad.json")))
    paths += sorted(glob.glob(os.path.join(config_dir, "profiles", "**", "*.json"), recursive=True))
    return paths[:_MAX_FILES]


def used_types(config_dir):
    """The key action and macro step types in the user's configuration: the
    key, macro and pad files and the profiles' copies of them."""
    found = set()
    for path in config_files(config_dir):
        data = _read_json(path)
        if data is not None:
            try:
                _walk(data, found)
            except RecursionError:
                pass
    return found


class _Scan:
    """The configuration, read at most once for all features."""

    def __init__(self, config_dir):
        self.config_dir = config_dir
        self._types = None

    @property
    def types(self):
        if self._types is None:
            self._types = used_types(self.config_dir)
        return self._types

    def file(self, name):
        return _read_json(os.path.join(self.config_dir, name))

    def exists(self, name):
        return os.path.exists(os.path.join(self.config_dir, name))


def _types_in_use(feature, scan):
    return bool(set(feature.types) & scan.types)


def _openrgb_in_use(feature, scan):
    if _types_in_use(feature, scan) or scan.exists("openrgb.json"):
        return True
    sl = scan.file("session_lighting.json")
    return (isinstance(sl, dict) and sl.get("enabled") is True
            and isinstance(sl.get("devices"), dict) and sl["devices"].get("openrgb") is True)


def _scenes_in_use(feature, scan):
    if _types_in_use(feature, scan):
        return True
    data = scan.file("scenes.json")
    return isinstance(data, dict) and isinstance(data.get("scenes"), list) and bool(data["scenes"])


def _dashboard_in_use(_feature, scan):
    return scan.exists("dashboard.json")


def _focus_unavailable():
    """Why the focused window cannot be followed on this desktop, or ""."""
    return focus_watch.available()[1] or focus_watch.last_failure


# ── The registry ─────────────────────────────────────────────────────────────

FEATURES = [
    Feature("spotify", "integrations", types=("spotify",), commands=("spotifykeys.",),
            in_use=_types_in_use),
    Feature("discord", "integrations", types=("discord",), commands=("discord.",),
            in_use=_types_in_use, route="settings/discord"),
    Feature("steam", "integrations", types=("steam",), commands=("steam.",), in_use=_types_in_use),
    Feature("openrgb", "integrations", types=("openrgb",), commands=("openrgb.",),
            in_use=_openrgb_in_use, route="settings", el="settings-openrgb"),
    Feature("companion", "integrations", service="companion", commands=("companion.",),
            route="settings/companion"),
    Feature("homeassistant", "integrations", service="homeassistant",
            commands=("homeassistant.",), route="settings/homeassistant"),
    Feature("session_lighting", "light", service="session_lighting",
            commands=("session_lighting.",), route="settings", el="settings-session-lighting"),
    Feature("effects", "light", service="lighting_effects", commands=("lighting_effects.",),
            route="settings/effects"),
    Feature("scenes", "light", types=("scene",), commands=("scenes.",),
            in_use=_scenes_in_use, route="settings/scenes"),
    Feature("net_keys", "keys", types=("http", "mqtt"), in_use=_types_in_use),
    Feature("timer_keys", "keys", types=("timer", "stopwatch", "counter", "countdown"),
            in_use=_types_in_use),
    Feature("info_keys", "keys", types=("weather", "calendar"), commands=("livekeys.",),
            in_use=_types_in_use),
    Feature("window_keys", "keys", types=("window",), commands=("windowkeys.",),
            in_use=_types_in_use),
    Feature("notify_keys", "keys", commands=("notify_keys.",), route="settings/notify-keys"),
    Feature("status_keys", "keys", types=("status",), commands=("statuskeys.",),
            in_use=_types_in_use),
    Feature("profile_keys", "keys", types=("profile",), in_use=_types_in_use),
    Feature("soundboard_mic", "keys", service="virtual_mic", commands=("virtual_mic.",),
            route="settings", el="settings-sound-keys"),
    Feature("game_mode", "other", service="game_mode", commands=("game_mode.",),
            route="settings", el="settings-game-mode"),
    Feature("everest_live", "other", service="everest_live", commands=("everest_live.",),
            route="everest_max/display", el="ev-card"),
    Feature("profile_focus", "other", check=_focus_unavailable),
    Feature("downloads", "other", commands=("downloads.",), route="settings/downloads"),
    Feature("dashboard", "other", commands=("dashboard.",), in_use=_dashboard_in_use,
            route="displaypad/pads", el="vp-dashboard"),
    Feature("pad_mirror", "other", commands=("mirror.",), route="displaypad/settings", el="mirror-card"),
    Feature("remote", "other", service="remote", route="settings/remote"),
    Feature("system_check", "other", default=True, route="settings/system"),
]


#: Plain names for the core's messages (the interface has its own strings).
NAMES = {"spotify": "Spotify", "discord": "Discord", "steam": "Steam", "openrgb": "OpenRGB", "companion": "Companion",
         "homeassistant": "Home Assistant", "session_lighting": "Session lighting",
         "effects": "Lighting effects", "scenes": "Scenes", "net_keys": "HTTP and MQTT keys",
         "timer_keys": "Timer keys", "info_keys": "Weather and calendar keys", "window_keys": "Window keys", "status_keys": "Status keys",
         "profile_keys": "Switch profile keys", "profile_focus": "Profiles follow the focused window", "notify_keys": "Notification keys", "downloads": "Downloads",
         "soundboard_mic": "Sound keys into the microphone", "game_mode": "Game mode",
         "dashboard": "The dashboard", "pad_mirror": "Window on the DisplayPad", "remote": "Remote access",
         "system_check": "The system check"}


def name_of(fid):
    return NAMES.get(fid, fid)


def types_in(obj):
    """Every action or step type in `obj` (a key action with its chain,
    double press and set_key target, a macro, a list of them)."""
    found = set()
    try:
        _walk(obj, found)
    except RecursionError:
        pass
    return found


def by_id(fid):
    for f in FEATURES:
        if f.id == fid:
            return f
    return None


def feature_of_type(type_id):
    """The feature a key action or macro step type belongs to, or None."""
    for f in FEATURES:
        if type_id in f.types:
            return f.id
    return None


def feature_of_command(cmd):
    """The feature a command belongs to, or None."""
    cmd = str(cmd or "")
    for f in FEATURES:
        if any(cmd.startswith(p) for p in f.commands):
            return f.id
    return None


# ── The store (features.json) ────────────────────────────────────────────────

def load_store(path):
    data = _read_json(path)
    raw = data.get("features") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, bool)}


def save_store(path, states):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"version": 1, "features": dict(sorted(states.items()))}, f, indent=2)
    os.replace(tmp, path)


def decide(config_dir, stored, features=None):
    """The stored switches with every stored feature (one without `service`)
    that is not in `stored` decided by its migration rule. Returns (states,
    the ids decided now)."""
    states = dict(stored)
    new = []
    scan = _Scan(config_dir)
    for f in features if features is not None else FEATURES:
        if f.service or f.id in states:
            continue
        on = bool(f.default)
        if not on and f.in_use is not None:
            try:
                on = bool(f.in_use(f, scan))
            except Exception:
                log.exception("the migration rule of %s failed", f.id)
        states[f.id] = on
        new.append(f.id)
    return states, new


# ── Without a service: everything is on ──────────────────────────────────────

_active = None


def active():
    """The running FeaturesService, or None."""
    return _active


def is_on(fid, app=None):
    svc = app.service("features") if app is not None else _active
    return True if svc is None else svc.is_on(fid)


def is_type_on(type_id):
    svc = _active
    return True if svc is None else svc.is_type_on(type_id)


def type_allowed(type_id):
    """May a key or step of this type run now? (Tells the interface once.)"""
    svc = _active
    return True if svc is None else svc.type_allowed(type_id)


# ── The service ──────────────────────────────────────────────────────────────

class FeaturesService(Service):
    name = "features"

    def __init__(self, app, config_dir, features=None, later=None):
        super().__init__(app)
        self.config_dir = config_dir
        self.path = os.path.join(config_dir, STORE_FILE)
        self.features = list(features if features is not None else FEATURES)
        # Off until this system has what they need (core/platform/syscheck_items.py).
        self.later = frozenset(syscheck_items.later_switches() if later is None else later)
        self._lock = threading.Lock()
        self._told = set()
        self._unsubs = []
        self._last = None
        stored = load_store(self.path)
        self._states, new = decide(config_dir, stored, self.features)
        if new:
            try:
                save_store(self.path, self._states)
            except OSError as e:
                log.warning("saving %s failed: %s", STORE_FILE, e)

    # ── Reading ───────────────────────────────────────────────────────────
    def _feature(self, fid):
        for f in self.features:
            if f.id == fid:
                return f
        return None

    def _own(self, f):
        return self.app.service(f.service) if f.service else None

    def is_on(self, fid):
        f = self._feature(fid)
        if f is None:
            return True
        if fid in self.later:
            return False
        if f.service:
            svc = self._own(f)
            if svc is None or not hasattr(svc, "feature_enabled"):
                return False
            try:
                return bool(svc.feature_enabled())
            except Exception:
                log.exception("%s: reading the switch failed", f.id)
                return False
        with self._lock:
            return bool(self._states.get(fid, f.default))

    @staticmethod
    def _reason(f):
        if f.check is None:
            return ""
        try:
            return f.check() or ""
        except Exception:
            log.exception("%s: the availability check failed", f.id)
            return ""

    def is_type_on(self, type_id):
        for f in self.features:
            if type_id in f.types:
                return self.is_on(f.id)
        return True

    def type_allowed(self, type_id):
        for f in self.features:
            if type_id in f.types:
                if self.is_on(f.id):
                    return True
                with self._lock:
                    first = f.id not in self._told
                    self._told.add(f.id)
                if first:
                    self.publish("blocked", feature=f.id, type=type_id)
                return False
        return True

    def states(self):
        return {f.id: self.is_on(f.id) for f in self.features}

    def off_types(self):
        return [t for f in self.features if not self.is_on(f.id) for t in f.types]

    def get(self):
        out = []
        for f in self.features:
            available = (not f.service or self._own(f) is not None) and f.id not in self.later
            reason = self._reason(f)
            row = {"id": f.id, "group": f.group, "on": self.is_on(f.id),
                   "default": bool(f.default), "types": list(f.types),
                   "own": bool(f.service), "available": available,
                   "route": f.route, "el": f.el}
            if f.id in self.later:
                row["later"] = True
            if reason:
                row["available"] = False
                row["reason"] = reason
            out.append(row)
        return {"features": out, "groups": list(GROUPS), "off_types": self.off_types()}

    # ── Switching ─────────────────────────────────────────────────────────
    def set(self, feature, on):
        f = self._feature(feature)
        if f is None:
            raise CommandError("no such feature: %s" % feature, code="unknown")
        if not isinstance(on, bool):
            raise CommandError("on must be true or false")
        if f.id in self.later:
            raise CommandError("%s is not available yet on this system" % f.id, code="later")
        if on and self._reason(f):
            raise CommandError("%s is not available on this desktop (%s)" % (f.id, self._reason(f)),
                               code="unavailable")
        if f.service:
            svc = self._own(f)
            if svc is None or not hasattr(svc, "set_feature_enabled"):
                raise CommandError("%s is not available here" % f.id, code="unavailable")
            svc.set_feature_enabled(on)
        else:
            with self._lock:
                states = dict(self._states)
                states[f.id] = on
                try:
                    save_store(self.path, states)
                except OSError as e:
                    raise CommandError("the settings could not be saved: %s" % e) from None
                self._states = states
            if on:
                with self._lock:
                    self._told.discard(f.id)
        self._changed(force=True)
        return self.get()

    def _changed(self, force=False):
        now = self.states()
        if not force and now == self._last:
            return
        self._last = now
        self.publish("changed", features=now)

    # ── Life ──────────────────────────────────────────────────────────────
    def start(self):
        global _active
        _active = self
        self._last = self.states()
        for f in self.features:
            if f.service:
                self._unsubs.append(self.bus.subscribe(
                    f.service + ".changed", lambda _t, _p: self._changed()))

    def stop(self):
        global _active
        if _active is self:
            _active = None
        for u in self._unsubs:
            u()
        self._unsubs = []

    def commands(self):
        return {"get": self.get,
                "set": lambda feature, on: self.set(feature, on)}
