"""Service `companion`: DisplayPad pages and virtual pads as Companion surfaces.

A page or a pad "given to Companion" is one device in Companion, through its
Satellite API (core/companion/client.py): Companion draws its keys, and a
press on one of them goes to Companion instead of running the key's own
action. Everything else in BaseCamp stays as it is.

Settings, in CONFIG_DIR/companion.json:
  enabled           false; while false there is no thread and no socket,
                    and every given page is the page it was before
  host, port        127.0.0.1, 16622
  brightness        false; true: Companion's BRIGHTNESS sets the pad's
                    backlight while its page is on the pad (not stored)
  leave_long_press  true: holding key 1 of a given DisplayPad page for
                    LEAVE_MS leaves it (displaypad service)
  dp_pages, vpads   the given DisplayPad page ids and virtual pad ids

Devices: `basecamp-dp-<page>` (12 keys, 6 a row, 102 px) and
`basecamp-vp-<pad>` (rows x cols, 96 px). Only pages and pads that exist.

Pictures: the worker turns a KEY-STATE into a picture (render.py) and files
it; the scheduler takes the newest picture of each key at most every
FLUSH_MS, keeps it (`tiles`) and hands on only keys that changed: to the
DisplayPad while that page is on the pad (it uploads the key like a live
key), to the virtual pads as a frame (vpads.key_live). While Companion is
not connected a given page shows dark keys, key 1 saying so.

Presses: displaypad calls dp_key()/dp_key_up() (hardware press and release),
vpads calls vp_tap() (a tap: press, release TAP_MS later).

Commands: config, set_config, state, given, give, test. Event
`companion.changed {enabled, status, connected, version, api, message,
dp_pages, vpads}`. `status`: off, connecting, connected, unreachable, error,
disconnected.
"""
import json
import logging
import os
import socket
import threading
import time

from core import brand
from core.commands import CommandError
from core.companion import render
from core.companion.client import SatelliteClient, probe
from core.companion.protocol import (
    DEFAULT_HOST, DEFAULT_PORT, clean_host, clean_port, format_line)
from core.service import Service

log = logging.getLogger("basecamp.core.companion")

DP_KEYS, DP_COLS, DP_SIZE = 12, 6, 102
VP_SIZE = 96
#: Virtual pad keys are numbered row * 8 + col (core/vpads/model.py).
VP_GRID = 8

_ENGLISH = {"companion_not_connected": "Companion not connected"}


def defaults():
    return {"enabled": False, "host": DEFAULT_HOST, "port": DEFAULT_PORT,
            "brightness": False, "leave_long_press": True, "dp_pages": [], "vpads": []}


def normalize(data):
    d = defaults()
    if not isinstance(data, dict):
        return d
    d["enabled"] = data.get("enabled") is True
    d["host"] = clean_host(data.get("host")) or DEFAULT_HOST
    d["port"] = clean_port(data.get("port")) or DEFAULT_PORT
    d["brightness"] = data.get("brightness") is True
    d["leave_long_press"] = data.get("leave_long_press") is not False
    pages = data.get("dp_pages")
    if isinstance(pages, list):
        d["dp_pages"] = sorted({p for p in pages if isinstance(p, int)
                                and not isinstance(p, bool) and p >= 0})
    pads = data.get("vpads")
    if isinstance(pads, list):
        d["vpads"] = sorted({p for p in pads if isinstance(p, str) and 0 < len(p) <= 64})
    return d


def settings_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "companion.json")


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


def dp_device(page):
    return "basecamp-dp-%d" % page


def vp_device(pad):
    return "basecamp-vp-%s" % pad


class Device:
    __slots__ = ("id", "kind", "ref", "keys", "cols", "size", "name")

    def __init__(self, kind, ref, keys, cols, size, name):
        self.kind, self.ref, self.keys, self.cols, self.size = kind, ref, keys, cols, size
        self.id = dp_device(ref) if kind == "dp" else vp_device(ref)
        self.name = name

    def sig(self):
        return (self.keys, self.cols, self.size)

    def add_line(self):
        return format_line("ADD-DEVICE", DEVICEID=self.id, PRODUCT_NAME=self.name,
                           KEYS_TOTAL=self.keys, KEYS_PER_ROW=self.cols,
                           BITMAPS=self.size, COLORS=True, TEXT=True)

    def as_dict(self):
        return {"id": self.id, "kind": self.kind, "ref": self.ref, "keys": self.keys,
                "cols": self.cols, "name": self.name}


def _product_name(prefix, name):
    name = " ".join(str(name or "").replace('"', "'").split())[:48]
    return "%s: %s" % (prefix, name) if name else prefix


class CompanionService(Service):
    name = "companion"

    FLUSH_MS = 100
    TAP_MS = 150

    def __init__(self, app, store=None, client_factory=None, prober=None,
                 backoff=None, clock=time.monotonic):
        super().__init__(app)
        self._load, self._save = store or (load_settings, save_settings)
        self._client_factory = client_factory or SatelliteClient
        self._prober = prober or probe
        self._backoff = backoff
        self._clock = clock
        self.settings = self._load()
        self.client = None
        self._gen = 0
        self.status = "off"
        self.connected = False
        self.version = ""
        self.api = ""
        self.message = ""
        self.devices = {}           # id -> Device (what we want in Companion)
        self.added = {}             # id -> Device.sig() sent with ADD-DEVICE
        self.errors = {}            # id -> Companion's message for a refused ADD-DEVICE
        self.tiles = {}             # id -> {key: (image, bytes)} as Companion drew them
        self.brightness_of = {}     # id -> last BRIGHTNESS value
        self._sizes = {}            # id -> (size, keys) for the worker
        self._lock = threading.Lock()
        self._pending = {}          # (id, key) -> image, filed by the worker
        self._flush_posted = False
        self._last_flush = 0.0
        self._held = {}             # DisplayPad key -> device id it was pressed for
        self._bright_set = False    # we changed the pad's backlight
        self._unsubs = []
        self._started = False
        self._last_pub = None       # (status, message) last told, while not connected
        self.flushed = 0            # keys handed on (tests)

    # ── Plumbing ──────────────────────────────────────────────────────────
    def _post(self, fn, *args):
        if self.app.scheduler.in_scheduler_thread():
            fn(*args)
        else:
            self.app.scheduler.call_soon(fn, *args)

    def _on_scheduler(self, fn, *args, timeout=5.0):
        if self.app.scheduler.in_scheduler_thread() or not self.app.started:
            return fn(*args)
        done = threading.Event()
        box = {}

        def run():
            try:
                box["result"] = fn(*args)
            except Exception as e:
                box["error"] = e
            finally:
                done.set()
        self.app.scheduler.call_soon(run)
        if not done.wait(timeout):
            raise CommandError("Companion did not answer in time")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def _tr(self, key):
        i18n = self.app.service("i18n")
        if i18n is not None and key in getattr(i18n, "strings", {}):
            return i18n.T(key)
        return _ENGLISH.get(key, key)

    # ── The switch on Settings > Features (core/features.py) ─────────────
    def feature_enabled(self):
        return bool(self.settings.get("enabled"))

    def set_feature_enabled(self, on):
        self.set_config(enabled=bool(on))

    @property
    def enabled(self):
        return bool(self.settings.get("enabled"))

    # ── Life ──────────────────────────────────────────────────────────────
    def start(self):
        self._started = True
        for topic, fn in (("displaypad.page_switched", self._dp_switched),
                          ("displaypad.pages_changed", self._pages_changed),
                          ("displaypad.page_deleted", self._dp_page_deleted),
                          ("vpads.changed", self._vpads_changed)):
            self._unsubs.append(self.bus.subscribe(topic, fn))
        self.app.scheduler.call_soon(self._apply)

    def stop(self):
        self._started = False
        for u in self._unsubs:
            u()
        self._unsubs = []
        self._stop_client()

    def _start_client(self):
        if self.client is not None:
            return
        self._gen += 1
        gen = self._gen
        kw = {"backoff": self._backoff} if self._backoff else {}
        self.client = self._client_factory(
            self.settings["host"], self.settings["port"],
            lambda kind, *a: self._on_client(gen, kind, *a), **kw)
        self.status = "connecting"
        self.client.start()

    def _stop_client(self):
        c, self.client = self.client, None
        self._gen += 1
        if c is not None:
            c.stop()
        was = self.connected
        self.connected = False
        self.added = {}
        self.tiles = {}
        self.brightness_of = {}
        self._held = {}
        with self._lock:
            self._pending = {}
        self.status = "off"
        self.version = self.api = ""
        return was

    def _apply(self):
        """Bring the connection and the devices in line with the settings."""
        if not self._started:
            return
        if self.enabled:
            self._start_client()
        else:
            self._stop_client()
        self._sync_devices()
        self._publish()

    # ── What is given ─────────────────────────────────────────────────────
    def owns_dp(self, page):
        """Is DisplayPad page `page` Companion's now (given and turned on)?"""
        s = self.settings
        return bool(s.get("enabled")) and page in s.get("dp_pages", ())

    def owns_vp(self, pad):
        s = self.settings
        return bool(s.get("enabled")) and pad in s.get("vpads", ())

    def _owned(self):
        s = self.settings
        if not s.get("enabled"):
            return set(), set()
        return set(s["dp_pages"]), set(s["vpads"])

    def _wanted(self):
        out = {}
        if not self.enabled:
            return out
        dp = self.app.service("displaypad")
        if dp is not None and self.settings["dp_pages"]:
            try:
                ids = set(dp.model.available_pages())
            except Exception:
                ids = set()
            for p in self.settings["dp_pages"]:
                if p in ids:
                    d = Device("dp", p, DP_KEYS, DP_COLS, DP_SIZE,
                               _product_name(brand.NAME + " DisplayPad", dp.model.page_name(p)))
                    out[d.id] = d
        vp = self.app.service("vpads")
        if vp is not None:
            for pad in self.settings["vpads"]:
                info = vp.grid_info(pad)
                if info is None:
                    continue
                rows, cols, name = info
                d = Device("vp", pad, rows * cols, cols, VP_SIZE,
                           _product_name(brand.NAME + " Virtual Pad", name))
                out[d.id] = d
        return out

    def _sync_devices(self):
        """Tell Companion which devices there are (connected), else only note them."""
        wanted = self._wanted()
        self.devices = wanted
        self._sizes = {i: (d.size, d.keys) for i, d in wanted.items()}
        for i in list(self.tiles):
            if i not in wanted or self.added.get(i) not in (None, wanted[i].sig()):
                self.tiles.pop(i, None)
        if not self.connected or self.client is None:
            return
        for i in list(self.added):
            if i not in wanted or self.added[i] != wanted[i].sig():
                self.client.send(format_line("REMOVE-DEVICE", DEVICEID=i))
                del self.added[i]
        for i, d in wanted.items():
            if i not in self.added:
                self.errors.pop(i, None)
                if self.client.send(d.add_line()):
                    self.added[i] = d.sig()

    def _set(self, new):
        """Save new settings and follow them: connection, devices, the pads."""
        old_owned = self._owned()
        old = self.settings
        new = dict(old, **new)
        new = {k: new[k] for k in defaults()}
        try:
            self._save(new)
        except OSError as e:
            raise CommandError("the settings could not be saved: %s" % e) from None
        self.settings = new
        if (old["host"], old["port"]) != (new["host"], new["port"]) or not new["enabled"]:
            self._stop_client()
        if new["enabled"]:
            self._start_client()
        self._sync_devices()
        self._ownership_changed(old_owned)
        self._publish()

    def _ownership_changed(self, old_owned):
        new_dp, new_vp = self._owned()
        old_dp, old_vp = old_owned
        dp = self.app.service("displaypad")
        if dp is not None and dp.running and dp.model.current_page in (old_dp ^ new_dp):
            self._release_dp()
            dp.given_changed()
        vp = self.app.service("vpads")
        if vp is not None:
            for pad in sorted(old_vp ^ new_vp):
                vp.given_changed(pad)

    # ── Events from the pads ──────────────────────────────────────────────
    def _pages_changed(self, _topic, _payload):
        self._post(self._sync_and_publish)

    def _sync_and_publish(self):
        before = {i: d.name for i, d in self.devices.items()}
        self._sync_devices()
        if before != {i: d.name for i, d in self.devices.items()}:
            self._publish()

    def _dp_page_deleted(self, _topic, payload):
        page = payload.get("page")
        if page in self.settings.get("dp_pages", ()):
            def drop():
                pages = [p for p in self.settings["dp_pages"] if p != page]
                try:
                    self._set({"dp_pages": pages})
                except CommandError:
                    pass
            self._post(drop)
        else:
            self._post(self._sync_and_publish)

    def _vpads_changed(self, _topic, payload):
        if payload.get("what") not in ("list", "grid", "pages", None):
            return

        def run():
            vp = self.app.service("vpads")
            gone = [p for p in self.settings.get("vpads", ())
                    if vp is not None and vp.grid_info(p) is None]
            if gone:
                try:
                    self._set({"vpads": [p for p in self.settings["vpads"] if p not in gone]})
                except CommandError:
                    pass
            else:
                self._sync_and_publish()
        self._post(run)

    def _dp_switched(self, _topic, payload):
        """The pad left a given page: let go of its held keys and put the
        backlight back. It came to one: Companion's last brightness."""
        def run():
            dp = self.app.service("displaypad")
            prev, page = payload.get("prev"), payload.get("page")
            if prev is not None and self.owns_dp(prev):
                self._release_dp()
            if self._bright_set and dp is not None and not self.owns_dp(page):
                self._bright_set = False
                dp.companion_brightness(None)
            if dp is not None and self.owns_dp(page) and self.settings["brightness"]:
                val = self.brightness_of.get(dp_device(page))
                if val is not None:
                    self._bright_set = True
                    dp.companion_brightness(val)
        self._post(run)

    # ── The worker's events ───────────────────────────────────────────────
    def _on_client(self, gen, kind, *args):
        """On the worker thread: pictures are made here, the rest is posted."""
        if gen != self._gen:
            return
        if kind == "state":
            self.app.scheduler.call_soon(self._on_state, gen, *args)
        elif kind == "begin":
            self.app.scheduler.call_soon(self._on_begin, gen, *args)
        elif kind == "line":
            cmd, fields = args
            if cmd == "KEY-STATE":
                self._key_state(fields)
            elif cmd == "KEYS-CLEAR":
                self._keys_clear(fields)
            elif cmd in ("ADD-DEVICE", "BRIGHTNESS", "REMOVE-DEVICE", "ERROR"):
                self.app.scheduler.call_soon(self._on_line, gen, cmd, fields)

    def _on_state(self, gen, status, message):
        if gen != self._gen:
            return
        was = self.connected
        self.connected = False
        self.status, self.message = status, message
        if was:
            self.added = {}
            self.tiles = {}
            self.brightness_of = {}
            with self._lock:
                self._pending = {}
            self._release_dp()
            self._redraw_all()
            self._last_pub = (status, message)
            self._publish()
        elif status != "connecting" and (status, message) != self._last_pub:
            # a retry that fails the same way again is not news
            self._last_pub = (status, message)
            self._publish()

    def _on_begin(self, gen, version, api):
        if gen != self._gen:
            return
        self.connected = True
        self._last_pub = None
        self.status, self.version, self.api, self.message = "connected", version, api, ""
        self.added = {}
        self._sync_devices()
        self._publish()

    def _on_line(self, gen, cmd, fields):
        if gen != self._gen:
            return
        dev = fields.get("DEVICEID", "")
        if cmd == "ADD-DEVICE" and "ERROR" in fields:
            self.added.pop(dev, None)
            self.errors[dev] = fields.get("MESSAGE", "") or "refused"
            log.warning("Companion refused %s: %s", dev, self.errors[dev])
            self._publish()
        elif cmd == "ADD-DEVICE" and "OK" in fields:
            # Key 1 said "not connected": dark until Companion draws it.
            d = self.devices.get(dev)
            if d is not None and 0 not in self.tiles.get(dev, {}):
                self._deliver(d, 0, render.calm_image(d.size))
        elif cmd == "ERROR":
            log.info("Companion: %s", fields.get("MESSAGE", ""))
        elif cmd == "BRIGHTNESS":
            self._brightness(dev, fields.get("VALUE"))

    def _brightness(self, dev, value):
        try:
            val = max(0, min(100, int(float(value))))
        except (TypeError, ValueError):
            return
        d = self.devices.get(dev)
        if d is None:
            return
        self.brightness_of[dev] = val
        if d.kind != "dp" or not self.settings["brightness"]:
            return
        dp = self.app.service("displaypad")
        if dp is not None and dp.model.current_page == d.ref and self.owns_dp(d.ref):
            self._bright_set = True
            dp.companion_brightness(val)

    # ── Pictures ──────────────────────────────────────────────────────────
    @staticmethod
    def _key_of(value, cols, keys):
        """KEY as an index: a number, or "row/col" (newer servers)."""
        s = str(value or "").strip()
        try:
            if "/" in s:
                r, c = s.split("/", 1)
                n = int(r) * cols + int(c)
            else:
                n = int(s)
        except ValueError:
            return None
        return n if 0 <= n < keys else None

    def _key_state(self, fields):
        dev = fields.get("DEVICEID", "")
        d = self.devices.get(dev)
        size = self._sizes.get(dev)
        if d is None or size is None:
            return
        key = self._key_of(fields.get("KEY"), d.cols, size[1])
        if key is None:
            return
        try:
            img = render.key_image(fields, size[0])
        except Exception:
            log.exception("Companion key picture failed")
            return
        self._queue({(dev, key): img})

    def _keys_clear(self, fields):
        dev = fields.get("DEVICEID", "")
        size = self._sizes.get(dev)
        if size is None:
            return
        black = render.calm_image(size[0])
        self._queue({(dev, k): black for k in range(size[1])})

    def _queue(self, items):
        with self._lock:
            self._pending.update(items)
            if self._flush_posted:
                return
            self._flush_posted = True
            delay = max(0.0, self._last_flush + self.FLUSH_MS / 1000.0 - self._clock())
        self.app.scheduler.call_later(int(delay * 1000), self._flush)

    def _flush(self):
        with self._lock:
            items, self._pending = self._pending, {}
            self._flush_posted = False
            self._last_flush = self._clock()
        for (dev, key), img in sorted(items.items(), key=lambda kv: kv[0]):
            d = self.devices.get(dev)
            if d is None:
                continue
            data = img.tobytes()
            have = self.tiles.setdefault(dev, {})
            old = have.get(key)
            if old is not None and old[1] == data:
                continue                # the same picture: nothing goes out
            have[key] = (img, data)
            self._deliver(d, key, img)

    def _deliver(self, d, key, img):
        if d.kind == "dp":
            dp = self.app.service("displaypad")
            if dp is not None and dp.show_given_key(d.ref, key, img):
                self.flushed += 1
        else:
            vp = self.app.service("vpads")
            if vp is not None:
                from core.vpads.frames import frame_url
                url = frame_url(img, d.size)
                if url and vp.show_given(d.ref, self._vp_index(key, d.cols), url):
                    self.flushed += 1

    @staticmethod
    def _vp_index(key, cols):
        return (key // cols) * VP_GRID + key % cols

    def _calm(self, d, key):
        if not self.connected and key == 0:
            return render.calm_image(d.size, self._tr("companion_not_connected"))
        return render.calm_image(d.size)

    def dp_tiles(self, page):
        """{key: picture} of a given page's twelve keys (scheduler): what
        Companion drew, else the calm look."""
        d = self.devices.get(dp_device(page)) or Device("dp", page, DP_KEYS, DP_COLS, DP_SIZE, "")
        have = self.tiles.get(d.id, {})
        return {k: (have[k][0] if k in have else self._calm(d, k)) for k in range(DP_KEYS)}

    def vp_frames(self, pad):
        """{pad key index: PNG data URL} of a given pad (scheduler)."""
        from core.vpads.frames import frame_url
        d = self.devices.get(vp_device(pad))
        if d is None:
            return {}
        have = self.tiles.get(d.id, {})
        out = {}
        for k in range(d.keys):
            img = have[k][0] if k in have else self._calm(d, k)
            out[self._vp_index(k, d.cols)] = frame_url(img, d.size)
        return out

    def _redraw_all(self):
        """Companion came or went: the given pages show the calm look."""
        dp = self.app.service("displaypad")
        if dp is not None and dp.running and self.owns_dp(dp.model.current_page):
            dp.given_changed()
        vp = self.app.service("vpads")
        if vp is not None:
            for d in self.devices.values():
                if d.kind == "vp":
                    vp.given_changed(d.ref)

    # ── Presses ───────────────────────────────────────────────────────────
    def _press(self, dev, key, pressed):
        if self.client is None or not self.connected or dev not in self.added:
            return False
        return self.client.send(format_line("KEY-PRESS", DEVICEID=dev, KEY=key, PRESSED=pressed))

    def dp_key(self, page, idx, pressed=True):
        """A key of the given page `page` went down (scheduler)."""
        dev = dp_device(page)
        if pressed:
            if self._press(dev, idx, True):
                self._held[idx] = dev
        else:
            self.dp_key_up(idx)

    def dp_key_up(self, idx):
        """A DisplayPad key went up: Companion hears it if it heard it go down."""
        dev = self._held.pop(idx, None)
        if dev is not None:
            self._press(dev, idx, False)

    def _release_dp(self):
        for idx in sorted(self._held):
            self.dp_key_up(idx)

    def vp_tap(self, pad, idx):
        """A key of a given virtual pad was pressed: down now, up TAP_MS later."""
        d = self.devices.get(vp_device(pad))
        if d is None:
            return False
        row, col = divmod(idx, VP_GRID)
        if col >= d.cols:
            return False
        key = row * d.cols + col
        if key >= d.keys or not self._press(d.id, key, True):
            return False
        self.app.scheduler.call_later(self.TAP_MS, self._press, d.id, key, False)
        return True

    @property
    def leave_long_press(self):
        return bool(self.settings.get("leave_long_press"))

    # ── Asked by the system check ─────────────────────────────────────────
    def needed(self):
        return self.enabled and bool(self.devices or self.settings["dp_pages"]
                                     or self.settings["vpads"])

    def reachable(self, timeout=1.0):
        """Does something answer on host:port? Connected counts; else a
        plain TCP connect, closed at once."""
        if self.connected:
            return True
        try:
            s = socket.create_connection((self.settings["host"], self.settings["port"]), timeout)
        except OSError:
            return False
        try:
            s.close()
        except OSError:
            pass
        return True

    # ── Commands ──────────────────────────────────────────────────────────
    def _state(self):
        return {"enabled": self.enabled, "status": self.status, "connected": self.connected,
                "version": self.version, "api": self.api, "message": self.message,
                "dp_pages": list(self.settings["dp_pages"]),
                "vpads": list(self.settings["vpads"])}

    def _publish(self):
        self.publish("changed", **self._state())

    def commands(self):
        return {"config": self.config, "set_config": self.set_config, "state": self.state,
                "given": self.given, "give": self.give, "test": self.test}

    def config(self):
        s = self.settings
        return {"enabled": s["enabled"], "host": s["host"], "port": s["port"],
                "brightness": s["brightness"], "leave_long_press": s["leave_long_press"]}

    def set_config(self, enabled=None, host=None, port=None, brightness=None,
                   leave_long_press=None):
        new = {}
        for key, val in (("enabled", enabled), ("brightness", brightness),
                         ("leave_long_press", leave_long_press)):
            if val is None:
                continue
            if not isinstance(val, bool):
                raise CommandError("%s must be true or false" % key)
            new[key] = val
        if host is not None:
            h = clean_host(host)
            if h is None:
                raise CommandError("not a host name or IP address", code="bad_host")
            new["host"] = h
        if port is not None:
            p = clean_port(port)
            if p is None:
                raise CommandError("the port must be 1 to 65535", code="bad_port")
            new["port"] = p
        self._on_scheduler(self._set, new)
        return dict(self.config(), **self._state())

    def state(self):
        out = self._on_scheduler(self._state)
        out["host"], out["port"] = self.settings["host"], self.settings["port"]
        out["devices"] = [dict(d.as_dict(), added=d.id in self.added,
                               error=self.errors.get(d.id, ""))
                          for d in self._on_scheduler(lambda: list(self.devices.values()))]
        return out

    def given(self):
        s = self.settings
        return {"enabled": s["enabled"], "connected": self.connected,
                "dp_pages": list(s["dp_pages"]), "vpads": list(s["vpads"])}

    def give(self, kind, id, given=True):
        """Give a DisplayPad page (kind "dp", id the page id) or a virtual pad
        (kind "vp", id the pad id) to Companion, or take it back."""
        if kind not in ("dp", "vp"):
            raise CommandError("kind must be dp or vp")
        if not isinstance(given, bool):
            raise CommandError("given must be true or false")

        def run():
            s = self.settings
            if kind == "dp":
                if isinstance(id, bool) or not isinstance(id, int):
                    raise CommandError("a page id is needed")
                dp = self.app.service("displaypad")
                if given and (dp is None or id not in dp.model.available_pages()):
                    raise CommandError("no such page")
                pages = set(s["dp_pages"])
                (pages.add if given else pages.discard)(id)
                self._set({"dp_pages": sorted(pages)})
            else:
                vp = self.app.service("vpads")
                if not isinstance(id, str) or (given and (vp is None or vp.grid_info(id) is None)):
                    raise CommandError("no such pad")
                pads = set(s["vpads"])
                (pads.add if given else pads.discard)(id)
                self._set({"vpads": sorted(pads)})
            return self.given()
        return self._on_scheduler(run)

    def test(self, host=None, port=None):
        """Ask Companion for its version: {reachable: true, version, api} or
        {reachable: false, error, message} (error: refused, timeout,
        unreachable, no_begin). Uses the open link when it goes to the same
        place; else one short connection (blocks up to 3 s, not on the
        scheduler)."""
        h = clean_host(host) if host is not None else self.settings["host"]
        if h is None:
            raise CommandError("not a host name or IP address", code="bad_host")
        p = clean_port(port) if port is not None else self.settings["port"]
        if p is None:
            raise CommandError("the port must be 1 to 65535", code="bad_port")
        if self.connected and (h, p) == (self.settings["host"], self.settings["port"]):
            return {"reachable": True, "version": self.version, "api": self.api}
        r = dict(self._prober(h, p))
        r["reachable"] = bool(r.pop("ok", False))
        return r


def make_service(app, **kw):
    return CompanionService(app, **kw)

