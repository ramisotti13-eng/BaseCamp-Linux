"""Game mode: extras while a profile's program (a game) runs.

The profiles already switch by program (core/profiles.py, ProgramWatcher).
Game mode adds options to a profile, kept in the profile's index entry:

    "game_mode": {"lock_super": false, "dnd": false, "scene": null}

lock_super  the Super key no longer opens the launcher (desktop side, see
            core/platform/desktop_tweaks.py; the keyboards have no live
            command for it, and a key remap would be written to the keyboard)
dnd         desktop notifications stay away
scene       a scene (core/scenes) applied once when the game starts

The one global switch is `enabled` in CONFIG_DIR/game_mode.json (default
false; this is the setting a "Features" page picks up: command `game_mode.set
enabled`). While it is off the options are kept and nothing is done.

The program watcher calls `games(entries)` on every poll with the profiles
whose game runs now (empty when none). Any game wanting an option keeps it on;
the options go off when the last one ends, when the person switches the
device's profile by hand, when the switch is turned off, and when the app
stops. After a crash the next start restores from the state file.

Commands (class menu): `game_mode.get`, `game_mode.set`, `game_mode.status`.
Event `game_mode.state {active, games, results}` (the web UI shows a toast
once when `active` turns true). The effects pause of the lighting effects (F4)
is not hooked up: that service did not exist when this was written.
"""
import copy
import json
import logging
import os
import threading

from core.commands import CommandError
from core.service import Service

log = logging.getLogger("basecamp.core.game_mode")

OPTIONS = ("lock_super", "dnd")
MAX_SCENE = 64


def normalize_options(data):
    """{lock_super, dnd, scene} from whatever was sent or stored."""
    data = data if isinstance(data, dict) else {}
    scene = data.get("scene")
    if not isinstance(scene, str) or not scene.strip() or len(scene) > MAX_SCENE:
        scene = None
    return {"lock_super": data.get("lock_super") is True,
            "dnd": data.get("dnd") is True,
            "scene": scene}


def any_option(opts):
    return bool(opts["lock_super"] or opts["dnd"] or opts["scene"])


def settings_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "game_mode.json")


def state_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "game_mode_state.json")


def load_settings(path=None):
    try:
        with open(path or settings_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return {"enabled": isinstance(data, dict) and data.get("enabled") is True}


def save_settings(data, path=None):
    path = path or settings_file()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"enabled": bool(data.get("enabled"))}, f, indent=2)
    os.replace(tmp, path)


class GameMode(Service):
    """`tweaks` is a core.platform.desktop_tweaks.DesktopTweaks, `store` is
    (load, save)."""

    name = "game_mode"

    def __init__(self, app, tweaks=None, store=None):
        super().__init__(app)
        self._tweaks = tweaks
        self._load, self._save = store or (load_settings, save_settings)
        self.settings = self._load()
        self._lock = threading.RLock()
        self.started = False
        self._games = {}            # (device, id) -> entry
        self._wanted = (False, False)
        self.results = {}

    @property
    def tweaks(self):
        if self._tweaks is None:
            from core.platform.desktop_tweaks import DesktopTweaks
            self._tweaks = DesktopTweaks(state_file())
        return self._tweaks

    # ── Settings ──────────────────────────────────────────────────────────────
    # ── The switch on Settings > Features (core/features.py) ─────────────
    def feature_enabled(self):
        return bool(self.settings.get("enabled"))

    def set_feature_enabled(self, on):
        self.set_settings(enabled=bool(on))

    def get_settings(self):
        return copy.deepcopy(self.settings)

    def set_settings(self, enabled=None):
        if enabled is not None:
            if not isinstance(enabled, bool):
                raise CommandError("enabled must be true or false")
            new = {"enabled": enabled}
            try:
                self._save(new)
            except OSError as e:
                log.warning("saving game_mode.json failed: %s", e)
                raise CommandError("the settings could not be saved: %s" % e) from None
            with self._lock:
                self.settings = new
            if not enabled:
                self.games([])
            self._wake_watcher()
            self.publish("changed", settings=self.get_settings())
        return self.get_settings()

    def _wake_watcher(self):
        prof = self.app.service("profiles")
        w = getattr(prof, "watcher", None)
        if w is not None:
            try:
                w.wake()
            except Exception:
                pass

    def status(self):
        with self._lock:
            games = [g["name"] for g in self._games.values()]
            results = dict(self.results)
        return {"enabled": self.settings["enabled"], "active": bool(games), "games": games,
                "results": results}

    def capabilities(self):
        try:
            return self.tweaks.capabilities()
        except Exception:
            log.exception("capabilities failed")
            return {"desktop": "other", "super_lock": False, "dnd": False}

    def commands(self):
        return {
            "get": lambda: {"settings": self.get_settings(), "status": self.status(),
                            "capabilities": self.capabilities()},
            "set": lambda enabled=None: {"settings": self.set_settings(enabled),
                                         "status": self.status()},
            "status": lambda: {"status": self.status()},
        }

    # ── Life cycle ────────────────────────────────────────────────────────────
    def start(self):
        self.started = True
        try:
            if self.tweaks.recover():
                log.info("game mode: put back what an earlier run left")
        except Exception:
            log.exception("game mode recovery failed")

    def stop(self):
        self.started = False
        self.games([])

    # ── What the program watcher tells ────────────────────────────────────────
    def games(self, entries):
        """`entries`: dicts {device, id, name, lock_super, dnd, scene} of the
        profiles whose game runs now. Called on every poll."""
        if not (self.started and self.settings["enabled"]):
            entries = []
        now = {(e["device"], e["id"]): e for e in entries}
        with self._lock:
            started = [e for k, e in now.items() if k not in self._games]
            changed = set(now) != set(self._games)
            self._games = now
            wanted = (any(e.get("lock_super") for e in now.values()),
                      any(e.get("dnd") for e in now.values()))
            if wanted != self._wanted or (changed and wanted != (False, False)):
                results = self.tweaks.set(super_lock=wanted[0], dnd=wanted[1])
                self._wanted = wanted
                self.results = {k: v for k, v in results.items()
                                if (wanted[0] if k == "super_lock" else wanted[1])}
            elif not now:
                self.results = {}
            names = [e["name"] for e in now.values()]
        for e in started:
            if e.get("scene"):
                self._apply_scene(e["scene"])
        if changed:
            self.publish("state", active=bool(now), games=names, results=dict(self.results))

    def _apply_scene(self, scene):
        svc = self.app.service("scenes")
        if svc is None:
            return
        try:
            svc.apply(scene, source="game_mode")
        except Exception as e:
            log.warning("game mode: scene %r not applied: %s", scene, e)
