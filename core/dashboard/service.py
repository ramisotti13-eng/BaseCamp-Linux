"""The `dashboard` service: the tablet dashboard's layout and its data.

Commands: get, set, open, close, snapshot, media_control.

Who is watching: a dashboard page (a phone, a tablet, the PC's own editor)
calls `open(client)` with a random id of its own when it comes up and again
every few seconds (the call is the heartbeat), and `close(client)` when it
goes. Each call renews a lease of LEASE_S seconds, so a phone that fell
asleep or lost the network is not counted for long. While no lease lives
nothing is built, read or scheduled; the service holds no timer at all.

While one or more live, a tick once a second on the core scheduler gathers
what the layout shows and publishes it (events `dashboard.*`, which phones
with pads rights hear):

    sample {cpu, cpu_temp, gpu, gpu_temp, ram, ram_used, ram_total}
        every second, only when the layout has a PC info tile
    media {title, artist, status, player, cover}
        when it changed, asked every second tick, only when the layout has a
        Now Playing tile and the Now Playing plugin is installed; the player
        is asked off the scheduler thread (playerctl may take two seconds)
    changed {}
        the layout was saved (every open dashboard reads it again)

The clock needs no data: the page has its own. The layout lives in
CONFIG_DIR/dashboard.json (core/dashboard/model.py) and holds nothing secret,
so viewing, pressing and editing all need only the pads right.

While the feature "dashboard" is switched off (core/features.py) open and
media_control refuse (code "feature_off") and an open dashboard is let go:
nothing is read or scheduled.
"""
import logging
import os
import re
import threading
import time

from core.commands import CommandError
from core.dashboard import model
from core.service import Service

log = logging.getLogger("basecamp.core.dashboard")

_CLIENT = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PLUGIN_ID = "now_playing"
MAX_CLIENTS = 32


def _thread(fn):
    threading.Thread(target=fn, name="dashboard-media", daemon=True).start()


class DashboardService(Service):
    name = "dashboard"

    #: A lease (an open dashboard) ends this long after its last call.
    LEASE_S = 20.0
    #: The player is asked every this many ticks.
    MEDIA_EVERY = 2

    def __init__(self, app, root, sampler_factory=None, media=None, clock=None,
                 plugin_ok=None, spawn=None):
        super().__init__(app)
        self.store = model.DashboardStore(os.path.join(root, model.FILE_NAME))
        self._sampler_factory = sampler_factory or _default_sampler
        self._media = media
        self._now = clock or time.monotonic
        self._plugin_ok = plugin_ok or self._plugin_installed
        self._spawn = spawn or _thread
        self._layout_cache = None
        self._leases = {}               # client -> when its lease ends
        self._sampler = None
        self._handle = None
        self._ticks = 0
        self._busy = False              # a player question is out
        self._last_sample = None
        self._last_media = None

    # ── Plumbing ──────────────────────────────────────────────────────────────

    def _plugin_installed(self):
        host = self.app.service("plugins")
        manager = getattr(host, "manager", None)
        if manager is None:
            return False
        return PLUGIN_ID in getattr(manager, "_manifests", {}) and not manager.is_disabled(PLUGIN_ID)

    def _on_scheduler(self, fn, *args, timeout=5.0):
        if self.app.scheduler.in_scheduler_thread():
            return fn(*args)
        done = threading.Event()
        box = {}

        def run():
            try:
                box["result"] = fn(*args)
            except Exception as e:       # handed back to the caller
                box["error"] = e
            finally:
                done.set()
        self.app.scheduler.call_soon(run)
        if not done.wait(timeout):
            raise CommandError("the dashboard did not answer in time")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def _player(self):
        if self._media is None:
            from core.platform import media as platform_media
            self._media = platform_media.player()
        return self._media

    def _layout(self):
        if self._layout_cache is None:
            self._layout_cache = self.store.load(now_playing=bool(self._plugin_ok()))
        return self._layout_cache

    def _kinds(self):
        return {t["kind"] for t in self._layout()["tiles"]}

    def open_count(self):
        """How many dashboards are open (their lease has not run out)."""
        now = self._now()
        return sum(1 for end in self._leases.values() if end > now)

    # ── Commands ──────────────────────────────────────────────────────────────

    def get(self):
        def run():
            return {"layout": self._layout(), "plugin": bool(self._plugin_ok())}
        return self._on_scheduler(run)

    def set(self, layout):
        def run():
            try:
                saved = self.store.save(layout)
            except ValueError as e:
                raise CommandError("the dashboard layout is not valid: %s" % e) from None
            except OSError as e:
                raise CommandError("the dashboard could not be saved: %s" % e) from None
            self._layout_cache = saved
            self.publish("changed")
            return {"layout": saved}
        return self._on_scheduler(run)

    def snapshot(self):
        return self._on_scheduler(self._snapshot)

    def _snapshot(self):
        return {"sample": self._last_sample, "media": self._last_media,
                "plugin": bool(self._plugin_ok()), "open": self.open_count()}

    def open(self, client):
        self._refuse_off()

        def run():
            if not isinstance(client, str) or not _CLIENT.match(client):
                raise CommandError("a dashboard needs a client id of 1 to 64 letters, digits, - or _")
            self._expire()
            if client not in self._leases and len(self._leases) >= MAX_CLIENTS:
                raise CommandError("too many dashboards are open")
            self._leases[client] = self._now() + self.LEASE_S
            if self._handle is None:
                self._handle = self.app.scheduler.call_soon(self._tick)
            return self._snapshot()
        return self._on_scheduler(run)

    def close(self, client):
        def run():
            if isinstance(client, str):
                self._leases.pop(client, None)
            self._expire()
            if not self._leases:
                self._release()
            return {}
        return self._on_scheduler(run)

    def media_control(self, action):
        from core.dashboard.media import ACTIONS
        self._refuse_off()
        if action not in ACTIONS:
            raise CommandError("the player takes play_pause, next or previous")
        if not self._plugin_ok():
            raise CommandError("the Now Playing plugin is not installed")
        if action == "play_pause" and self._plugin_handler():
            self._plugin_handler()("")
        else:
            self._player().control(action)
        # The tile should show the new state soon.
        self._ticks = 0
        return {}

    def _plugin_handler(self):
        host = self.app.service("plugins")
        manager = getattr(host, "manager", None)
        try:
            return manager.get_action_handler(PLUGIN_ID) if manager is not None else None
        except Exception:
            return None

    def commands(self):
        return {n: getattr(self, n) for n in ("get", "set", "open", "close", "snapshot",
                                              "media_control")}

    # ── Gathering ─────────────────────────────────────────────────────────────

    def _expire(self):
        now = self._now()
        for client in [c for c, end in self._leases.items() if end <= now]:
            del self._leases[client]

    def _release(self):
        """The last dashboard went: no timer, no sampler, nothing kept."""
        self.app.scheduler.cancel(self._handle)
        self._handle = None
        sampler, self._sampler = self._sampler, None
        if sampler is not None:
            try:
                sampler.stop()
            except Exception:
                log.exception("stopping the dashboard sampler failed")
        self._ticks = 0
        self._last_sample = None
        self._last_media = None

    def _tick(self):
        self._handle = None
        self._expire()
        if not self._leases:
            self._release()
            return
        kinds = self._kinds()
        if "pc_info" in kinds:
            if self._sampler is None:
                self._sampler = self._sampler_factory()
            try:
                sample = self._sampler.read()
            except Exception:
                log.exception("reading the PC's numbers failed")
                sample = None
            if sample is not None:
                self._last_sample = sample
                self.publish("sample", **sample)
        if "now_playing" in kinds and self._plugin_ok():
            if self._ticks % self.MEDIA_EVERY == 0:
                self._ask_player()
        self._ticks += 1
        self._handle = self.app.scheduler.call_later(1000, self._tick)

    def _ask_player(self):
        if self._busy:
            return
        self._busy = True

        def work():
            try:
                info = self._player().read()
            except Exception:
                log.exception("asking the player failed")
                info = None
            self.app.scheduler.call_soon(self._media_done, info)
        self._spawn(work)

    def _media_done(self, info):
        self._busy = False
        if not self._leases:
            return
        keep = ("title", "artist", "status", "player", "cover")
        media = {k: str((info or {}).get(k) or "") for k in keep}
        if media != self._last_media:
            self._last_media = media
            self.publish("media", **media)

    # ── The feature's switch (core/features.py) ───────────────────────────────

    def feature_on(self):
        from core import features
        return features.is_on("dashboard", self.app)

    def _refuse_off(self):
        if not self.feature_on():
            raise CommandError("the dashboard is switched off (Settings > Features)",
                               code="feature_off")

    def start(self):
        self._unsub_feature = self.bus.subscribe("features.changed", self._feature_changed)

    def _feature_changed(self, _topic=None, _payload=None):
        self.app.scheduler.call_soon(self._follow_feature)

    def _follow_feature(self):
        if not self.feature_on():
            self._leases.clear()
            self._release()

    def stop(self):
        unsub, self._unsub_feature = getattr(self, "_unsub_feature", None), None
        if unsub is not None:
            unsub()
        self._leases.clear()
        self._release()


def _default_sampler():
    from core.dashboard.sensors import Sensors
    return Sensors()
