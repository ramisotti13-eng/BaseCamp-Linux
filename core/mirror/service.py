"""The `mirror` service: a window or a screen region across the DisplayPad's keys.

    mirror.state                    what is shown, and whether it can be (reasons: off, no_pad, no_portal, no_gstreamer)
    mirror.sources                  Windows: the windows and monitors to pick; Linux: the portal picks
    mirror.start {kind, ...}        "window" or "region"; the desktop's own picker (Linux) or our list (Windows)
    mirror.set_region {rect, lock}  crop a monitor's picture to a region (kept 10:3 with lock)
    mirror.preview                  the newest source frame, to drag a region on
    mirror.stop

PC only (core/remote/policy.py): the picker appears on the PC. Behind the
"pad_mirror" switch (core/features.py), off by default. Linux: the
ScreenCast portal asks the user (nothing is accepted on their behalf), the
PipeWire stream is read through a kept gst-launch-1.0 child (core/mirror/
gst.py); Windows: GDI (core/mirror/gdi_win.py). Frames are composed onto the
key windows (frames.compose) and handed to the DisplayPad service as the
newest frame only (frames.LatestFrame); its upload worker writes the changed
rectangles (service.py of the DisplayPad, _run_mirror).

The mirror stops, with `state.reason` set and the pad showing its page again,
when: the user stops it, the pipeline ends or the window is gone
(source_gone), the portal session closes (closed), the pad is unplugged
(pad_gone), the switch goes off (off), or the application quits. The portal's
choice is remembered in CONFIG_DIR/pad_mirror.json (a restore token: 0600,
never in a reply, an event or a log line) so "Start again" needs no picker.
"""
import json
import logging
import os
import threading
import time

from core import features
from core.commands import CommandError
from core.mirror import frames as fr
from core.platform import window_ops
from core.service import Service

log = logging.getLogger("basecamp.core.mirror")

STORE = "pad_mirror.json"
DEFAULT_FPS = 10
MAX_FPS = 10
TICK_MS = 1000
PROBE_S = 30
KINDS = ("window", "region")


def _fresh(kind):
    return {"kind": kind}


class MirrorService(Service):
    name = "mirror"

    def __init__(self, app, screencast=None, gst=None, gdi=None, windows=None, now=time.time,
                 spawn=None, store_dir=None, tick_ms=TICK_MS):
        super().__init__(app)
        self._screencast_factory = screencast
        self._gst = gst
        self._gdi = gdi
        self._windows = window_ops.on_windows() if windows is None else windows
        self._now = now
        self._spawn = spawn or self._thread
        self._store_dir = store_dir
        self._tick_ms = tick_ms
        self._lock = threading.RLock()
        self._starting = threading.Lock()
        self._gen = 0
        self._unsubs = []
        self._tick_handle = None
        self._stopping = False                # set when the application quits: nothing starts any more
        self._probe = None                    # (time, why, missing, install)
        self._reset_run()
        self._reason = None
        self._store = None

    # ── pieces that may be replaced by tests ─────────────────────────────
    @staticmethod
    def _thread(fn, *args):
        threading.Thread(target=fn, args=args, daemon=True, name="mirror").start()

    def _gst_mod(self):
        if self._gst is None:
            from core.mirror import gst
            self._gst = gst
        return self._gst

    def _gdi_mod(self):
        if self._gdi is None:
            from core.mirror import gdi_win
            self._gdi = gdi_win
        return self._gdi

    def _new_screencast(self):
        if self._screencast_factory is not None:
            return self._screencast_factory()
        from core.platform import screencast
        return screencast.ScreenCast()

    def _dp(self):
        return self.app.service("displaypad")

    # ── run state ─────────────────────────────────────────────────────────
    def _reset_run(self):
        self._running = False
        self._kind = None
        self._size = None
        self._region = None
        self._lock_aspect = True
        self._fps = DEFAULT_FPS
        self._sc = None
        self._cap = None
        self._node = None
        self._feed = None
        self._preview = None
        self._win_stop = None
        self._win_target = None
        self._src_size = None

    # ── persistence ───────────────────────────────────────────────────────
    def _path(self):
        d = self._store_dir
        if d is None:
            from shared.config import CONFIG_DIR
            d = CONFIG_DIR
        return os.path.join(d, STORE)

    def _load(self):
        if self._store is None:
            try:
                with open(self._path(), encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {}
            self._store = data if isinstance(data, dict) else {}
        return self._store

    def _save(self, **changes):
        data = self._load()
        data.update(changes)
        path = self._path()
        tmp = path + ".tmp"
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, path)
        except OSError:
            log.warning("mirror: the choice could not be saved")

    # ── availability ──────────────────────────────────────────────────────
    def _on(self):
        return features.is_on("pad_mirror", self.app)

    def _pad_present(self):
        dp = self._dp()
        return bool(dp is not None and getattr(dp, "device_present", False))

    def _probe_system(self):
        """(why, missing, install) of what this system lacks, cached for PROBE_S."""
        now = self._now()
        if self._probe and now - self._probe[0] < PROBE_S:
            return self._probe[1:]
        why, missing, install = None, [], {}
        if not self._windows:
            miss = self._gst_mod().check()
            if miss:
                why, missing, install = "no_gstreamer", list(miss["missing"]), dict(miss["install"])
            else:
                from core.platform import screencast
                sc = None
                try:
                    sc = self._new_screencast()
                    sc.info()
                except screencast.PortalError:
                    why = "no_portal"
                except Exception:
                    why = "no_portal"
                finally:
                    if sc is not None:
                        try:
                            sc.close()
                        except Exception:
                            pass
        self._probe = (now, why, missing, install)
        return why, missing, install

    def _availability(self):
        if not self._on():
            return "off", [], {}
        if not self._pad_present():
            return "no_pad", [], {}
        return self._probe_system()

    def state(self):
        with self._lock:
            running = self._running
            if running:
                why, missing, install = None, [], {}
            else:
                why, missing, install = self._availability()
            store = self._load()
            return {"on": self._on(), "running": running, "kind": self._kind if running else None,
                    "size": list(self._size) if running and self._size else None,
                    "region": list(self._region) if running and self._region else None,
                    "fps": self._fps, "reason": self._reason,
                    "available": why is None, "why": why, "missing": missing, "install": install,
                    "can_restore": (not self._windows) and bool(store.get("restore_token"))}

    def _announce(self):
        self.publish("state", **self.state())

    # ── commands ──────────────────────────────────────────────────────────
    def commands(self):
        return {"state": self.cmd_state, "sources": self.cmd_sources, "start": self.cmd_start,
                "stop": self.cmd_stop, "set_region": self.cmd_set_region, "preview": self.cmd_preview}

    def cmd_state(self):
        return self.state()

    def cmd_sources(self):
        if self._windows:
            gdi = self._gdi_mod()
            return {"windows": gdi.list_windows(), "monitors": gdi.monitors()}
        return {"portal": True}

    def cmd_start(self, kind="window", hwnd=None, monitor=None, fps=DEFAULT_FPS, restore=False):
        if kind not in KINDS:
            raise CommandError("unknown kind", code="bad_kind")
        why, _m, _i = self._availability()
        if why:
            raise CommandError("the mirror is not available: %s" % why, code=why)
        try:
            fps = max(1, min(MAX_FPS, int(fps)))
        except (TypeError, ValueError):
            fps = DEFAULT_FPS
        if not self._starting.acquire(blocking=False):
            raise CommandError("a start is already waiting", code="busy")
        try:
            self.stop_now(None)
            with self._lock:
                self._reason = None
            if self._windows:
                self._start_windows(kind, hwnd, monitor, fps)
            else:
                self._start_linux(kind, fps, bool(restore))
        finally:
            self._starting.release()
        self._announce()
        return self.state()

    def cmd_stop(self):
        self.stop_now(None)
        return self.state()

    def cmd_set_region(self, rect=None, lock=True):
        with self._lock:
            if not self._running or self._kind != "region":
                raise CommandError("no region is being picked", code="no_region")
            if rect is not None:
                try:
                    rect = [int(round(float(v))) for v in rect]
                    if len(rect) != 4:
                        raise ValueError
                except (TypeError, ValueError):
                    raise CommandError("the region is not four numbers", code="bad_region")
            self._lock_aspect = bool(lock)
            src = self._src_size
            new = fr.clamp_region(rect, src, bool(lock)) if rect is not None and src else None
            if self._windows:
                self._set_region_windows(new)
            else:
                self._set_region_linux(new)
            self._region = list(new) if new else None
            self._save(region=self._region, lock=bool(lock))
        self._announce()
        return self.state()

    def cmd_preview(self):
        with self._lock:
            img = self._preview
        if img is None:
            return {"image": None, "size": None}
        return {"image": fr.preview_url(img), "size": [img.width, img.height]}

    # ── Linux ─────────────────────────────────────────────────────────────
    def _start_linux(self, kind, fps, restore):
        from core.platform import screencast as scmod
        store = self._load()
        token = store.get("restore_token") if restore and store.get("kind") == kind else None
        src_kind = "window" if kind == "window" else "monitor"
        sc = self._new_screencast()
        try:
            try:
                got = sc.start(src_kind, token)
            except scmod.PortalError as e:
                if e.code == "failed" and token:
                    got = sc.start(src_kind, None)      # a refused token: the picker once more
                else:
                    raise
            fd = sc.open_remote()
        except scmod.PortalError as e:
            try:
                sc.close()
            except Exception:
                pass
            with self._lock:
                self._reason = "cancelled" if e.code == "cancelled" else None
            self._announce()
            code = {"cancelled": "cancelled", "no_portal": "no_portal"}.get(e.code, "failed")
            raise CommandError("the desktop did not share: %s" % e.code, code=code)
        # The picker can wait for minutes: the world may have changed meanwhile.
        why = self._interrupted()
        if why:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                sc.close()
            except Exception:
                pass
            with self._lock:
                self._reason = why
            self._announce()
            raise CommandError("the mirror was switched off while the picker was open", code=why)
        size = got.get("size")
        region = None
        if kind == "region" and restore and token and store.get("region") and size:
            region = fr.clamp_region(store["region"], size, bool(store.get("lock", True)))
        self._save(kind=kind, restore_token=got.get("restore_token") or store.get("restore_token"),
                   region=list(region) if region else None)
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._running, self._kind, self._sc, self._node = True, kind, sc, got["node"]
            self._fps = fps
            self._src_size = tuple(size) if size else None
            self._size = self._src_size
            self._region = list(region) if region else None
            self._lock_aspect = bool(store.get("lock", True))
            self._feed = fr.LatestFrame()
            try:
                self._spawn_capture(fd, gen, region)
            except Exception as e:
                log.warning("mirror: the capture did not start (%s)", type(e).__name__)
                self.stop_now("source_gone")
                raise CommandError("the capture could not be started", code="failed") from e
            dp = self._dp()
            if dp is not None:
                dp.set_mirror(self._feed, fps)
            self._arm_tick()

    def _interrupted(self):
        """Why a start that waited must not go on, or None."""
        if self._stopping:
            return "quit"
        if not self._on():
            return "off"
        if not self._pad_present():
            return "pad_gone"
        return None

    def _out_size(self, region):
        """The pipeline's output size: the pad's for a window or a cropped region,
        a preview of the whole monitor while a region is being picked."""
        if self._kind == "region" and not region:
            w, h = self._src_size or (fr.PREVIEW_W, 540)
            return (fr.PREVIEW_W, max(2, int(round(fr.PREVIEW_W * h / float(w)))) & ~1)
        return fr.PANEL

    def _spawn_capture(self, fd, gen, region):
        gst = self._gst_mod()
        cap = gst.GstCapture(fd, self._node, self._out_size(region), lambda img: self._on_frame(gen, img),
                             lambda rc, err: self._on_end(gen, rc, err), fps=self._fps,
                             crop=tuple(region) if region else None, src_size=self._src_size,
                             target=gst.target_property())
        self._cap = cap
        cap.start()

    def _set_region_linux(self, new):
        old, self._cap = self._cap, None
        if old is not None:
            old.stop()
        self._gen += 1
        gen = self._gen
        try:
            fd = self._sc.open_remote()
        except Exception as e:
            self._spawn(self._stop_with, gen, "closed")
            raise CommandError("the stream could not be reopened", code="failed") from e
        try:
            self._spawn_capture(fd, gen, new)
        except Exception as e:
            log.warning("mirror: the capture did not restart (%s)", type(e).__name__)
            self.stop_now("source_gone")
            raise CommandError("the capture could not be started", code="failed") from e

    def _on_frame(self, gen, img):
        if gen != self._gen:
            return
        self._preview = img
        feed = self._feed
        if feed is not None:
            dp = self._dp()
            feed.put(fr.compose(img, int(getattr(dp, "rotation", 0) or 0) % 360))

    def _on_end(self, gen, rc, err):
        if gen == self._gen:
            log.info("mirror: the pipeline ended (%s)", rc)
            self._spawn(self._stop_with, gen, "source_gone")

    # ── Windows ───────────────────────────────────────────────────────────
    def _start_windows(self, kind, hwnd, monitor, fps):
        gdi = self._gdi_mod()
        if kind == "window":
            if hwnd is None:
                raise CommandError("no window picked", code="bad_source")
            target = {"kind": "window", "hwnd": int(hwnd)}
        else:
            mons = gdi.monitors()
            idx = int(monitor if monitor is not None else 0)
            if idx < 0 or idx >= len(mons):
                raise CommandError("no such monitor", code="bad_source")
            target = {"kind": "region", "monitor": idx, "rect": [0, 0] + list(mons[idx]["rect"][2:])}
        cap = gdi.GdiCapture(target)
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._running, self._kind, self._fps = True, kind, fps
            self._cap = cap
            self._win_target = target
            try:
                with cap.aware():
                    self._src_size = tuple(cap.size())
            except Exception:
                self._src_size = None
            self._size = self._src_size
            self._region = None
            self._feed = fr.LatestFrame()
            self._win_stop = threading.Event()
            threading.Thread(target=self._grab_loop, args=(gen, cap, self._win_stop, self._feed, fps),
                             daemon=True, name="mirror-gdi").start()
            dp = self._dp()
            if dp is not None:
                dp.set_mirror(self._feed, fps)

    def _set_region_windows(self, new):
        t = self._win_target
        if new is not None:
            t["rect"] = list(new)
        else:
            mons = self._gdi_mod().monitors()
            idx = t["monitor"]
            if idx < len(mons):
                t["rect"] = [0, 0] + list(mons[idx]["rect"][2:])

    def _grab_loop(self, gen, cap, stop, feed, fps):
        gdi = self._gdi_mod()
        period = 1.0 / max(1, fps)
        try:
            with cap.aware():                   # the DPI context belongs to this thread
                while not stop.is_set() and gen == self._gen:
                    t0 = time.monotonic()
                    img = cap.grab()
                    if img is not None:
                        self._on_frame(gen, img)
                    stop.wait(max(0.0, period - (time.monotonic() - t0)))
        except gdi.SourceGone:
            if gen == self._gen:
                self._spawn(self._stop_with, gen, "source_gone")
        except Exception:
            log.exception("mirror: capture failed")
            if gen == self._gen:
                self._spawn(self._stop_with, gen, "source_gone")
        finally:
            try:
                cap.close()
            except Exception:
                pass

    # ── stopping ──────────────────────────────────────────────────────────
    def _stop_with(self, gen, reason):
        with self._lock:
            if gen != self._gen or not self._running:
                return
        self.stop_now(reason)

    def stop_now(self, reason):
        """End what runs (nothing: a no-op). `reason` is what the card says
        (None for the user's own Stop)."""
        with self._lock:
            if not self._running:
                return
            self._gen += 1
            cap, sc, feed, win_stop = self._cap, self._sc, self._feed, self._win_stop
            self._reset_run()
            self._reason = reason
            if self._tick_handle is not None:
                self.app.scheduler.cancel(self._tick_handle)
                self._tick_handle = None
        if win_stop is not None:
            win_stop.set()
        dp = self._dp()
        if dp is not None:
            dp.set_mirror(None)
        if cap is not None and hasattr(cap, "stop"):
            try:
                cap.stop()
            except Exception:
                log.exception("mirror: the capture did not stop cleanly")
        if sc is not None:
            try:
                sc.close()
            except Exception:
                pass
        if feed is not None:
            feed.close()
        self._announce()

    # ── watching ──────────────────────────────────────────────────────────
    def _arm_tick(self):
        if self._tick_handle is None:
            self._tick_handle = self.app.scheduler.call_later(self._tick_ms, self._tick)

    def _tick(self):
        with self._lock:
            self._tick_handle = None
            if not self._running:
                return
            sc, gen = self._sc, self._gen
            self._arm_tick()
        if sc is not None and getattr(sc, "closed", None) and sc.closed():
            self._spawn(self._stop_with, gen, "closed")

    def start(self):
        self._stopping = False
        self._unsubs = [self.bus.subscribe("displaypad.mirror_ended", self._pad_ended),
                        self.bus.subscribe("features.changed", self._features_changed)]

    def _pad_ended(self, _topic=None, payload=None):
        gen = self._gen
        self._spawn(self._stop_with, gen, (payload or {}).get("reason", "pad_gone"))

    def _features_changed(self, _topic=None, _payload=None):
        if not self._on():
            gen = self._gen
            self._spawn(self._stop_with, gen, "off")
        self._probe = None

    def stop(self):
        self._stopping = True
        for u in self._unsubs:
            u()
        self._unsubs = []
        try:
            self.stop_now("quit")
        except Exception:
            log.exception("mirror: stop failed")
