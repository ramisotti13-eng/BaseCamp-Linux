"""Service `openrgb`: where the SDK server is, a test, the inventory, the hooks
of the session lighting.

    openrgb.get        -> {host, port}
    openrgb.set        {host, port} -> {host, port}     saves openrgb.json
    openrgb.test       -> {protocol, devices, host, port}   uses the saved settings
    openrgb.inventory  -> {profiles, devices: [{index, name, zones, modes, ...}], ...}   read only

test and inventory block for up to a few seconds (they open a connection):
the commands run on the caller's thread, never on the scheduler. A server
that is not there is a CommandError with code "unreachable" and the plain
message "OpenRGB is not reachable on 127.0.0.1:6742: start OpenRGB and its SDK
server".

Session lighting (core/session_lighting.py) treats this service as a device:
session_dim(percent) and session_restore() queue the work for a thread of
this service and answer {"ok": True} at once, so the scheduler never waits for
the network. A server that is gone is logged once and never an error there.
The queue is drained (3 s at most) when the service stops, so a dimmed PC
lighting is put back at quit.

The hub (core/openrgb/keys.py) is the one the key actions use too.

While the feature "openrgb" is switched off (core/features.py) nothing talks
to the server: the session lighting and effect calls answer {"ok": False,
"reason": "switched off"}, test and inventory refuse (code "feature_off"),
and switching it off puts back what was dimmed and closes the connection.
"""
import logging
import queue
import threading
import time

from core.commands import CommandError
from core.openrgb import config as _config
from core.openrgb.client import OpenRgbError
from core.openrgb.keys import OpenRgbHub, set_hub
from core.service import Service

log = logging.getLogger("basecamp.core.openrgb")

DRAIN_SECONDS = 3.0
LIVE_RETRY_S = 5.0


def _refuse(e):
    return CommandError(str(e), code=getattr(e, "code", "error"))


class OpenRgbService(Service):
    name = "openrgb"

    def __init__(self, app, store=None, hub=None):
        super().__init__(app)
        self._load, self._save = store or (_config.load, _config.save)
        self.settings = self._load()
        self.hub = hub or OpenRgbHub(config=lambda: dict(self.settings))
        self._queue = queue.Queue()
        self._worker = None
        self._worker_lock = threading.Lock()
        self._noted = False
        self._live_item = None          # the newest waiting live frame (lighting_effects)
        self._live_quiet_until = 0.0
        set_hub(self.hub)

    # ── the feature's switch (core/features.py) ───────────────────────────
    def feature_on(self):
        from core import features
        return features.is_on("openrgb", self.app)

    def _refuse_off(self):
        if not self.feature_on():
            raise CommandError("OpenRGB is switched off (Settings > Features)", code="feature_off")

    def start(self):
        self._unsub_feature = self.bus.subscribe("features.changed", self._feature_changed)

    def _feature_changed(self, _topic=None, _payload=None):
        if self.feature_on():
            return
        hub = self.hub
        if getattr(hub, "session", None) or getattr(hub, "live", None):
            self._enqueue(hub.session_restore)
            self._enqueue(hub.live_restore)
            self._enqueue(hub.close)
        else:
            hub.close()

    # ── settings ──────────────────────────────────────────────────────────
    def get_settings(self):
        return dict(self.settings)

    def set_settings(self, host=None, port=None):
        cur = dict(self.settings)
        if host is not None:
            cur["host"] = host
        if port is not None:
            cur["port"] = port
        new = _config.normalize(cur)
        try:
            self._save(new)
        except OSError as e:
            raise CommandError("the settings could not be saved: %s" % e) from None
        self.settings = new
        self.publish("changed", **new)
        return dict(new)

    def commands(self):
        return {"get": self.get_settings, "set": self.set_settings,
                "test": self.test, "inventory": self.inventory}

    # ── reading ───────────────────────────────────────────────────────────
    def test(self):
        self._refuse_off()
        try:
            r = self.hub.test()
        except OpenRgbError as e:
            raise _refuse(e) from None
        return dict(r, **self.get_settings())

    def inventory(self):
        self._refuse_off()
        try:
            r = self.hub.inventory()
        except OpenRgbError as e:
            raise _refuse(e) from None
        return dict(r, **self.get_settings())

    # ── session lighting ──────────────────────────────────────────────────
    def session_dim(self, percent):
        if not self.feature_on():
            return {"ok": False, "reason": "switched off"}
        self._enqueue(self.hub.session_dim, int(percent))
        return {"ok": True}

    def session_restore(self):
        if not self.feature_on():
            return {"ok": False, "reason": "switched off"}
        self._enqueue(self.hub.session_restore)
        return {"ok": True}

    # ── lighting effects (core/lighting_effects.py) ───────────────────────
    def live_light(self, color=None, percent=100):
        """A live frame (OpenRgbHub.live_light) on the service's thread; a
        frame not sent yet is replaced by a newer one, never queued."""
        if not self.feature_on():
            return {"ok": False, "reason": "switched off"}
        if time.monotonic() < self._live_quiet_until:
            return {"ok": False, "reason": "OpenRGB is not reachable"}
        self._live_put(self.hub.live_light, (color, int(percent)))
        return {"ok": True}

    def live_restore(self):
        if not self.feature_on():
            return {"ok": False, "reason": "switched off"}
        self._live_put(self.hub.live_restore, ())
        return {"ok": True}

    def _live_put(self, fn, args):
        with self._worker_lock:
            waiting = self._live_item is not None
            self._live_item = (fn, args)
        if not waiting:
            self._enqueue(self._live_take)

    def _live_take(self):
        with self._worker_lock:
            item, self._live_item = self._live_item, None
        if item is not None:
            fn, args = item
            try:
                fn(*args)
            except OpenRgbError:
                # Not reachable: no frame for a while instead of one
                # connection attempt per frame.
                self._live_quiet_until = time.monotonic() + LIVE_RETRY_S
                raise

    def _enqueue(self, fn, *args):
        with self._worker_lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._loop, daemon=True, name="openrgb")
                self._worker.start()
        self._queue.put((fn, args))

    def _loop(self):
        while True:
            item = self._queue.get()
            if item is None:
                self._queue.task_done()
                return
            fn, args = item
            try:
                fn(*args)
                self._noted = False
            except OpenRgbError as e:
                if not self._noted:
                    log.info("OpenRGB session lighting: %s", e)
                    self._noted = True
            except Exception:
                log.exception("OpenRGB session lighting failed")
            finally:
                self._queue.task_done()

    def stop(self):
        """Let the queued dim or restore finish, then close the connection."""
        unsub, self._unsub_feature = getattr(self, "_unsub_feature", None), None
        if unsub is not None:
            unsub()
        w = self._worker
        if w is not None and w.is_alive():
            done = threading.Event()

            def mark():
                done.set()
            self._queue.put((mark, ()))
            done.wait(DRAIN_SECONDS)
            self._queue.put(None)
        self.hub.close()
