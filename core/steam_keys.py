"""The "Steam" key action: start a game, or show the game that runs.

A key's action value is one string; for the type "steam" it is JSON:

    {"op": "launch", "app": "1245620"}   starts the game (steam://rungameid/<id>)
    {"op": "now"}                        a live key: the cover of the running
                                         game and how long it has run

`app` is a Steam app id (digits only: it ends up in an address). A "now" key
does nothing when pressed. The value holds no path: the pictures come from
core/steam.py and are copied into the DisplayPad library by `steam.picture`
before a key shows them, so the image bridge never reads a path from a key.

The service `steamkeys` knows the game that runs. The interfaces say whether
they show a "now" key (set_shown); only then, and while the feature "steam"
is on, it looks at the processes every POLL_MS and publishes
`steamkeys.changed {appid, name, since}` when the game changes.

Commands (registered without the service's prefix, as the feature's `steam.`):
steam.games, steam.picture {appid, kind}, steam.state.
"""
import json
import logging
import os
import threading
import time

from core import steam
from core.commands import CommandError
from core.service import Service

log = logging.getLogger("basecamp.core.steamkeys")

TYPE = "steam"
OPS = ("launch", "now")
POLL_MS = 3000
#: Side of a cover copied into the library (a key is 102 px; the editor shows more).
PICTURE_SIDE = 204


class SteamKeyError(Exception):
    pass


def build(op, app=None):
    d = {"op": op}
    if app:
        d["app"] = str(app)
    return json.dumps(d, separators=(",", ":"))


def parse(value):
    """{"op", "app"?} of an action value; raises SteamKeyError."""
    if isinstance(value, dict):
        d = value
    else:
        try:
            d = json.loads(value) if isinstance(value, str) and value.strip() else None
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise SteamKeyError("the action is not set up right")
    op = d.get("op")
    if op not in OPS:
        raise SteamKeyError("the action has no known operation")
    out = {"op": op}
    if op == "launch":
        app = d.get("app")
        if isinstance(app, int) and not isinstance(app, bool):
            app = str(app)
        if not steam.valid_appid(app):
            raise SteamKeyError("the key has no game")
        out["app"] = app
    return out


def is_now(value):
    """True for a key that shows the running game (drawn by the interface)."""
    try:
        return parse(value)["op"] == "now"
    except SteamKeyError:
        return False


def run(value, opener=None):
    """Do what the key says. `opener(url)` is for the tests; by default the
    desktop's own handler (the one the URL key uses) starts Steam."""
    spec = parse(value)
    if spec["op"] != "launch":
        return
    url = steam.launch_url(spec["app"])
    if opener is None:
        from core.platform.launcher import open_target
        opener = open_target
    opener(url)


def play_time_text(seconds):
    """"1:23" from an hour on, else "23 min"."""
    minutes = max(0, int(seconds)) // 60
    if minutes >= 60:
        return "%d:%02d" % (minutes // 60, minutes % 60)
    return "%d min" % minutes


class SteamKeys(Service):
    """The running game, for the "now" keys, and Steam's lists for the editors."""
    name = "steamkeys"

    def __init__(self, app, running=None, roots=None, spawn=None, now=time.time,
                 library_dir=None, started=None):
        super().__init__(app)
        # `roots` and `running` are what a test replaces (a fake Steam folder, a fake /proc).
        self._roots = roots or steam.roots
        self._running = running or steam.running
        # when the game really started (its reaper process); None: the first time it was seen
        self._started = started or (steam.started_at if running is None else (lambda: None))
        self._spawn = spawn or self._thread
        self._now = now
        self._library_dir = library_dir
        self._shown = set()
        self._state = {"appid": None, "name": "", "since": None, "cover": None}
        self._handle = None
        self._busy = False
        self._stopped = False
        self._unsub_feature = None

    @staticmethod
    def _thread(fn, *args):
        threading.Thread(target=fn, args=args, name="steam-keys", daemon=True).start()

    def start(self):
        self._stopped = False
        self._unsub_feature = self.app.bus.subscribe("features.changed", self._feature_changed)

    def stop(self):
        self._stopped = True
        unsub, self._unsub_feature = self._unsub_feature, None
        if unsub is not None:
            unsub()
        self._cancel()

    def aliases(self):
        return {"steam.games": self.cmd_games, "steam.picture": self.cmd_picture,
                "steam.state": self.cmd_state}

    # ── The feature's switch ─────────────────────────────────────────

    def _idle(self):
        from core import features
        return self._stopped or not features.is_on("steam", self.app)

    def _feature_changed(self, _topic=None, _payload=None):
        self.app.scheduler.call_soon(self._follow_feature)

    def _follow_feature(self):
        if self._idle():
            self._cancel()
            self._apply(None)           # off: no game is "running" any more, the keys go quiet
        elif self._shown and self._handle is None:
            self._poll()
            self._arm()

    # ── What is shown ────────────────────────────────────────────────

    def state(self):
        return dict(self._state)

    def set_shown(self, owner, shown):
        before = bool(self._shown)
        if shown:
            self._shown.add(owner)
        else:
            self._shown.discard(owner)
        if not self._shown:
            self._cancel()
            return
        if not before:
            self._poll()
        if self._handle is None and not self._idle():
            self._arm()

    def _arm(self):
        self._handle = self.app.scheduler.call_later(POLL_MS, self._tick)

    def _cancel(self):
        if self._handle is not None:
            self.app.scheduler.cancel(self._handle)
            self._handle = None

    def _tick(self):
        self._handle = None
        if not self._shown or self._idle():
            return
        self._poll()
        self._arm()

    def _poll(self):
        if self._busy or self._idle():
            return
        self._busy = True
        self._spawn(self._work)

    @staticmethod
    def _name_of(appid, roots, force=False):
        return next((g["name"] for g in steam.games(roots, force=force) if g["appid"] == appid), "")

    def _work(self):
        """On a worker thread: look at the processes, apply on the scheduler."""
        try:
            appid = self._running()
            info = None
            if appid:
                roots = self._roots()
                name = self._name_of(appid, roots)
                if not name:            # a stale list: read the libraries again, and again next poll
                    name = self._name_of(appid, roots, force=True)
                info = (appid, name, steam.picture(appid, "cover", roots), self._started())
        except Exception:
            log.debug("reading the running Steam game failed", exc_info=True)
            info = None
        finally:
            self._busy = False
        sched = self.app.scheduler
        if sched.in_scheduler_thread():
            self._apply(info)
        else:
            sched.call_soon(self._apply, info)

    def _apply(self, info):
        if info and self._idle():
            info = None                 # switched off while the worker looked
        old = self._state["appid"]
        new = info[0] if info else None
        if new == old:
            if info and info[1] and not self._state["name"]:
                self._state["name"] = info[1]           # the name arrived later: say so
                self._state["cover"] = info[2]
                self.publish("changed", appid=new, name=info[1], since=self._state["since"])
            elif info and self._state["cover"] != info[2]:
                self._state["cover"] = info[2]          # a cover that arrived later: no event
            return
        if info:
            self._state = {"appid": new, "name": info[1], "since": info[3] or self._now(), "cover": info[2]}
        else:
            self._state = {"appid": None, "name": "", "since": None, "cover": None}
        self.publish("changed", appid=new, name=self._state["name"], since=self._state["since"])

    # ── Commands ─────────────────────────────────────────────────────

    def cmd_games(self, force=False):
        """The installed games for an editor. `steam` is false when no Steam
        folder was found (the editor says why the list is empty)."""
        roots = self._roots()
        out = [{"appid": g["appid"], "name": g["name"],
                "picture": steam.picture(g["appid"], "cover", roots) is not None}
               for g in steam.games(roots, force=bool(force))]
        return {"steam": bool(roots), "games": out}

    def cmd_state(self):
        st = self._state
        return {"on": not self._idle(), "appid": st["appid"], "name": st["name"], "since": st["since"],
                "installed": bool(self._roots())}

    def _library(self):
        if self._library_dir:
            return self._library_dir
        from core.devices.displaypad import library
        return library.default_dir()

    def cmd_picture(self, appid, kind="cover"):
        """A game's cover (or header) copied into the DisplayPad library as a
        square picture, for a key to use. Only Steam's own cache is read."""
        if not steam.valid_appid(appid):
            raise CommandError("picture: not a Steam app id")
        if kind not in ("cover", "header"):
            raise CommandError("picture: kind is cover or header")
        src = steam.picture(appid, kind, self._roots())
        if not src:
            raise CommandError("picture: Steam has no picture of this game", code="none")
        folder = self._library()
        dst = os.path.join(folder, "steam_%s_%s.png" % (appid, kind))
        try:
            if not (os.path.isfile(dst) and os.path.getmtime(dst) >= os.path.getmtime(src)):
                from PIL import Image, ImageOps
                os.makedirs(folder, exist_ok=True)
                with Image.open(src) as im:
                    sq = ImageOps.fit(im.convert("RGB"), (PICTURE_SIDE, PICTURE_SIDE))
                tmp = dst + ".tmp"
                sq.save(tmp, "PNG")
                os.replace(tmp, dst)
        except Exception as e:
            raise CommandError("picture: the picture could not be read (%s)" % type(e).__name__) from None
        return {"path": dst}


def install(app):
    return app.add_service(SteamKeys(app))
