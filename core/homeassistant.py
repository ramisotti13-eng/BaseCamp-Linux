"""Service `homeassistant`: BaseCamp in Home Assistant through MQTT discovery.

BaseCamp connects to an MQTT broker (Home Assistant's Mosquitto add-on, or any
broker HA's MQTT integration uses) with core/mqtt_client.py and announces its
entities there, retained, the way HA's MQTT discovery expects them:

    <prefix>/<component>/<node>/<object>/config

<prefix> is "homeassistant" by default, <node> is the base topic with every
character but letters, digits, "_" and "-" made "_" (base "basecamp/pc" gives
node "basecamp_pc"). One HA device per Mountain device and one hub device
"BaseCamp Linux":

  light          per lit device (Everest Max, Everest 60, Makalu, MacroPad):
                 JSON schema, on/off, brightness, rgb colour, the device's
                 effects by name. DisplayPad: brightness only.
                 <base>/<dev>/light/state, <base>/<dev>/light/set
  select         "Profile" per device with profiles (Everest Max, Makalu,
                 DisplayPad): options are the profile names.
                 <base>/<dev>/profile/state, <base>/<dev>/profile/set
  scene          per BaseCamp scene, on the hub. <base>/scene/<id>/set
  binary_sensor  "PC locked" on the hub (only where the lock can be followed),
                 <base>/locked; "Connected" per device, <base>/<dev>/available
                 (also the light's availability).

Every entity is available while <base>/status is "online"; the client's Last
Will sets it "offline" (retained) when the connection breaks, and stop()
publishes "offline" itself. States are retained and published on connect, when
HA says "online" on <prefix>/status, and on the core's events.

Safety (hard rules). From MQTT only these commands are taken:

  - <base>/<dev>/light/set: a JSON object of at most 4 KB with "state" "ON" or
    "OFF", "brightness" an int 0..255, "color" {"r", "g", "b"} ints 0..255,
    "effect" one of the device's effect names. Anything else in it is ignored;
    a known field with a bad value refuses the whole message. It ends in the
    lighting call the device's screen uses (everest_max.apply_rgb,
    everest60.apply_lighting, makalu.set_lighting, macropad.update_lighting
    and apply_lighting, displaypad.set_brightness): live effects and the
    brightness, never per-key colours (the keyboards save those to their
    flash). A brightness change while a device shows per-key colours is
    refused; a colour then switches to the Static effect. Bursts (a slider)
    are merged: at most one write per device every COALESCE_MS, the newest
    values win.
  - <base>/<dev>/profile/set: a profile name of that device (profiles.activate).
  - <base>/scene/<id>/set: "ON" for a scene that exists (scenes.apply).
  - <prefix>/status "online": the states and the discovery again.
  - <prefix>/<component>/<node>/<object>/config of our own node that we do not
    announce any more (a deleted scene): removed with an empty retained payload.

A command that arrives retained is ignored (an old command is never replayed).
Nothing from MQTT ever runs a shell command, a macro, a key action or a plugin,
installs anything, changes a setting or touches remote access. Unknown topics
and payloads are dropped and logged at debug level.

Settings in CONFIG_DIR/homeassistant.json (written 0600): enabled (false),
host, port (1883), username, password, tls, tls_insecure, prefix, base. The
password never leaves the PC: `config` says "<hidden>", `state` and the event
carry neither it nor the user name, and remote/policy.py keeps config,
set_config and test away from phones.

Commands: config, set_config, state, test. Event `homeassistant.changed
{enabled, status, connected, message, base, entities}`; status: off,
connecting, connected, refused, unreachable, error, disconnected.
"""
import json
import logging
import os
import re
import socket
import threading
import time

from core import brand
from core.commands import CommandError
from core.companion.protocol import clean_host, clean_port
from core.service import Service

log = logging.getLogger("basecamp.core.homeassistant")

HIDDEN = "<hidden>"
DEFAULT_PORT = 1883
DEFAULT_PREFIX = "homeassistant"
COALESCE_MS = 300
#: The Makalu saves every lighting change to its flash, so Home Assistant
#: (an automation may switch it often) writes to it at most this often.
SLOW_DEVICES_MS = {"makalu": 5000}
BUSY_RETRIES = 5
MAX_LIGHT_PAYLOAD = 4096
MAX_TEXT_PAYLOAD = 256

LIGHT_DEVICES = ("everest_max", "everest60", "makalu", "macropad", "displaypad")
PROFILE_DEVICES = ("everest_max", "makalu", "displaypad")
DEVICE_NAMES = {"everest_max": "Everest Max", "everest60": "Everest 60", "makalu": "Makalu 67",
                "macropad": "MacroPad", "displaypad": "DisplayPad"}

_TOPIC_PART = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$")
_SCENE_ID = re.compile(r"^[0-9a-f]{6}$")

_ENGLISH = {"ha_ent_profile": "Profile", "ha_ent_locked": "PC locked",
            "ha_ent_connected": "Connected"}


def host_id(name=None):
    """A short id of this PC for the default base topic."""
    if name is None:
        try:
            name = socket.gethostname()
        except OSError:
            name = ""
    s = re.sub(r"[^a-z0-9_-]+", "-", str(name or "").lower()).strip("-")[:32]
    return s or "pc"


def default_base():
    return "basecamp/" + host_id()


def node_of(base):
    return re.sub(r"[^A-Za-z0-9_-]", "_", base)


def clean_topic(value, limit):
    """A topic prefix of letters, digits, _ and -, levels split by /, or None."""
    if not isinstance(value, str):
        return None
    v = value.strip().strip("/")
    if not v or len(v) > limit or not _TOPIC_PART.match(v):
        return None
    return v


def defaults():
    return {"enabled": False, "host": "", "port": DEFAULT_PORT, "username": "", "password": "",
            "tls": False, "tls_insecure": False, "prefix": DEFAULT_PREFIX, "base": default_base()}


def normalize(data):
    d = defaults()
    if not isinstance(data, dict):
        return d
    d["enabled"] = data.get("enabled") is True
    d["host"] = clean_host(data.get("host")) or ""
    d["port"] = clean_port(data.get("port")) or DEFAULT_PORT
    for key in ("username", "password"):
        v = data.get(key)
        d[key] = v if isinstance(v, str) and len(v) <= 256 and v != HIDDEN else ""
    d["tls"] = data.get("tls") is True
    d["tls_insecure"] = data.get("tls_insecure") is True
    d["prefix"] = clean_topic(data.get("prefix"), 64) or DEFAULT_PREFIX
    d["base"] = clean_topic(data.get("base"), 96) or default_base()
    return d


def settings_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "homeassistant.json")


def load_settings(path=None):
    try:
        with open(path or settings_file(), encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return normalize(None)


def save_settings(data, path=None):
    """Written through a temporary file that only the user can read."""
    path = path or settings_file()
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        json.dump(normalize(data), f, indent=2)
    os.replace(tmp, path)


def _present(svc):
    for attr in ("present", "device_present"):
        if hasattr(svc, attr):
            return bool(getattr(svc, attr))
    return getattr(svc, "_present", True) is not False


def _int_0_255(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255


def parse_light_command(payload, effects=(), rgb=True):
    """The checked fields of a JSON light command, or None to refuse it."""
    if not isinstance(payload, (bytes, bytearray)) or len(payload) > MAX_LIGHT_PAYLOAD:
        return None
    try:
        data = json.loads(bytes(payload).decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    out = {}
    if "state" in data:
        if data["state"] not in ("ON", "OFF"):
            return None
        out["state"] = data["state"]
    if "brightness" in data:
        if not _int_0_255(data["brightness"]):
            return None
        out["brightness"] = data["brightness"]
    if "color" in data:
        c = data["color"]
        if not rgb or not isinstance(c, dict) or not all(_int_0_255(c.get(k)) for k in "rgb"):
            return None
        out["color"] = (c["r"], c["g"], c["b"])
    if "effect" in data:
        if not rgb or data["effect"] not in effects:
            return None
        out["effect"] = data["effect"]
    return out or None


def _pct(b255):
    return max(0, min(100, int(round(b255 * 100 / 255.0))))


def _b255(pct):
    try:
        return max(0, min(255, int(round(int(pct) * 255 / 100.0))))
    except (TypeError, ValueError):
        return 255


def _rgb3(c, default=(255, 255, 255)):
    try:
        r, g, b = (max(0, min(255, int(v))) for v in c)
        return (r, g, b)
    except (TypeError, ValueError):
        return default


def _hex(rgb):
    return "%02x%02x%02x" % tuple(rgb)


# ── The lit devices ─────────────────────────────────────────────────────────
#
# Each adapter reads the saved lighting as {on, custom, effect (id), brightness
# (0..100), color (r, g, b)} and writes (effect id, brightness, colour) through
# the device's own command. effects() lists (id, name, has colour) without
# "off" and the per-key "custom".

class _EverestMax:
    off = "off"
    static = "static"

    def __init__(self, app):
        self.app = app

    def effects(self):
        from core.devices.everest_max import protocol as P
        return [(e[0], e[1], e[4]) for e in P.RGB_EFFECTS if e[0] != "off"]

    def read(self):
        s = self.app.call("everest_max.rgb_settings")
        svc = self.app.service("everest_max")
        custom = getattr(svc, "_lighting", "effect") == "custom"
        return {"on": s["effect"] != "off", "custom": custom, "effect": s["effect"],
                "brightness": s["brightness"], "color": _rgb3(s["color1"]), "raw": s}

    def write(self, cur, effect, brightness, color):
        s = cur["raw"]
        self.app.call("everest_max.apply_rgb", effect=effect, speed=s.get("speed", 50),
                      brightness=brightness, color1=_hex(color),
                      color2=_hex(_rgb3(s.get("color2"), (0, 0, 255))),
                      direction=s.get("direction", 0))
        return True


class _Everest60:
    off = "off"
    static = "static"

    def __init__(self, app):
        self.app = app

    def effects(self):
        from core.devices.everest60 import protocol as P
        return [(e.id, e.name, "single" in e.color_modes or "dual" in e.color_modes)
                for e in P.RGB_EFFECTS if e.id not in ("off", "custom")]

    def read(self):
        s = self.app.call("everest60.lighting")
        return {"on": s["effect"] != "off", "custom": s["effect"] == "custom",
                "effect": s["effect"], "brightness": s["brightness"],
                "color": _rgb3(s["color1"]), "raw": s}

    def write(self, cur, effect, brightness, color):
        from core.devices.everest60 import protocol as P
        s = dict(cur["raw"], effect=effect, brightness=brightness, color1=list(color))
        spec = P.effect(effect)
        if cur.get("new_color") and spec is not None and "single" in spec.color_modes:
            s["color_mode"] = "single"
        res = self.app.call("everest60.apply_lighting", settings=s)
        return not (isinstance(res, dict) and res.get("sent") is False and effect != "off")


class _Makalu:
    off = "off"
    static = "static"

    def __init__(self, app):
        self.app = app

    def effects(self):
        from core.devices.makalu import protocol as P
        return [(e.id, e.name, e.has_color1) for e in P.RGB_EFFECTS if e.id != "off"]

    def read(self):
        s = self.app.call("makalu.lighting")
        svc = self.app.service("makalu")
        custom = getattr(svc, "_lighting_mode", "effect") == "custom"
        return {"on": s["effect"] != "off", "custom": custom, "effect": s["effect"],
                "brightness": s["brightness"], "color": _rgb3(s["color1"]), "raw": s}

    def write(self, cur, effect, brightness, color):
        s = dict(cur["raw"], effect=effect, brightness=brightness, color1=list(color))
        res = self.app.call("makalu.set_lighting", settings=s)
        if isinstance(res, dict) and res.get("busy"):
            return None                 # try again a little later
        return True


class _MacroPad:
    def __init__(self, app):
        self.app = app
        import devices.macropad.controller as mp
        self.mp = mp
        self.off = mp.EFFECT_OFF
        self.static = mp.EFFECT_STATIC

    def effects(self):
        from core.devices.macropad.service import EFFECT_CONTROLS
        mp = self.mp
        out = []
        for number, key in mp.EFFECTS:
            if number in (mp.EFFECT_OFF, mp.EFFECT_CUSTOM):
                continue
            name = " ".join(w.capitalize() if len(w) > 1 else w.upper() for w in key.split("_"))
            out.append((number, name, EFFECT_CONTROLS.get(number, (True, True))[1]))
        return out

    def read(self):
        light = self.app.call("macropad.lighting")["lighting"]
        try:
            effect = int(light.get("effect", self.static))
        except (TypeError, ValueError):
            effect = self.static
        return {"on": effect != self.off, "custom": effect == self.mp.EFFECT_CUSTOM,
                "effect": effect, "brightness": light.get("brightness", 100),
                "color": _rgb3(light.get("color1")), "raw": light}

    def write(self, cur, effect, brightness, color):
        self.app.call("macropad.update_lighting", effect=effect, brightness=brightness,
                      color1=list(color))
        try:
            self.app.call("macropad.apply_lighting")
        except CommandError:
            pass                        # not connected: saved, sent when it comes
        return True


# ── The service ─────────────────────────────────────────────────────────────

class HomeAssistantService(Service):
    name = "homeassistant"

    def __init__(self, app, store=None, client_factory=None, prober=None, backoff=None,
                 events=None, spawn=None, clock=time.monotonic, version="", keepalive=30):
        super().__init__(app)
        self._load, self._save = store or (load_settings, save_settings)
        self._client_factory = client_factory
        self._prober = prober
        self._backoff = backoff
        self._events_factory = events
        self._spawn = spawn or self._spawn_thread
        self._clock = clock
        self.version = version
        self.keepalive = keepalive
        self.settings = self._load()
        self.client = None
        self._gen = 0
        self.status = "off"
        self.connected = False
        self.message = ""
        self._started = False
        self._unsubs = []
        self._adapters = None
        self._sent = {}             # state topic -> payload last published
        self._configs = {}          # config topic -> payload published while connected
        self._wanted = {}           # config topic -> payload we announce now
        self._pending = {}          # device -> merged light command waiting
        self._timers = {}           # device -> scheduler handle of its flush
        self._last_write = {}       # device -> clock of its last write
        self._retries = {}          # device -> busy retries used
        self._last_on = {}          # device -> effect it had before "off"
        self._dp_last = 100         # DisplayPad brightness before "off"
        self.watcher = None
        self.lock_watching = False
        self.locked = False
        self._last_pub = None
        self.ignored = 0            # messages dropped (tests)
        self.applied = []           # (device, effect, brightness, color) written (tests)

    # ── Plumbing ──────────────────────────────────────────────────────────
    @staticmethod
    def _spawn_thread(fn, *args):
        threading.Thread(target=fn, args=args, daemon=True, name="homeassistant").start()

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
            raise CommandError("Home Assistant did not answer in time")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def _tr(self, key):
        i18n = self.app.service("i18n")
        if i18n is not None and key in getattr(i18n, "strings", {}):
            return i18n.T(key)
        return _ENGLISH.get(key, key)

    @property
    def enabled(self):
        return bool(self.settings.get("enabled")) and bool(self.settings.get("host"))

    # ── The switch on Settings > Features (core/features.py) ─────────────
    def feature_enabled(self):
        return bool(self.settings.get("enabled"))

    def set_feature_enabled(self, on):
        # The feature can be on before a broker is set: then it waits.
        self._on_scheduler(self._set, dict(self.settings, enabled=bool(on)))

    @property
    def base(self):
        return self.settings["base"]

    @property
    def prefix(self):
        return self.settings["prefix"]

    @property
    def node(self):
        return node_of(self.base)

    def adapters(self):
        if self._adapters is None:
            self._adapters = {"everest_max": _EverestMax(self.app), "everest60": _Everest60(self.app),
                              "makalu": _Makalu(self.app), "macropad": _MacroPad(self.app)}
        return self._adapters

    # ── Life ──────────────────────────────────────────────────────────────
    def start(self):
        self._started = True
        for topic, fn in (("devices.changed", self._ev_devices),
                          ("everest_max.rgb_applied", self._ev_light),
                          ("everest60.rgb_applied", self._ev_light),
                          ("everest60.presence", self._ev_light),
                          ("makalu.result", self._ev_light),
                          ("makalu.presence", self._ev_light),
                          ("macropad.lighting_changed", self._ev_light),
                          ("macropad.presence", self._ev_light),
                          ("displaypad.settings_changed", self._ev_light),
                          ("displaypad.device_connected", self._ev_devices),
                          ("displaypad.device_disconnected", self._ev_devices),
                          ("profiles.changed", self._ev_profiles),
                          ("profiles.activated", self._ev_profiles),
                          ("scenes.changed", self._ev_scenes)):
            self._unsubs.append(self.bus.subscribe(topic, fn))
        self.app.scheduler.call_soon(self._apply)

    def stop(self):
        self._started = False
        for u in self._unsubs:
            u()
        self._unsubs = []
        self._unwatch_lock()
        self._stop_client()

    def _make_client(self, gen):
        from core import mqtt_client
        s = self.settings
        tls = mqtt_client.tls_context(s["tls_insecure"]) if s["tls"] else None
        kw = dict(client_id="basecamp-" + self.node[-40:], username=s["username"] or None,
                  password=s["password"] or None, keepalive=self.keepalive,
                  will=(self.base + "/status", "offline", True), tls=tls,
                  subscriptions=self._subscriptions(),
                  on_event=lambda kind, *a: self._on_client(gen, kind, *a))
        if self._backoff:
            kw["backoff"] = self._backoff
        factory = self._client_factory or mqtt_client.MqttClient
        return factory(s["host"], s["port"], **kw)

    def _subscriptions(self):
        b, p = self.base, self.prefix
        subs = ["%s/%s/light/set" % (b, d) for d in LIGHT_DEVICES]
        subs += ["%s/%s/profile/set" % (b, d) for d in PROFILE_DEVICES]
        subs += ["%s/scene/+/set" % b, "%s/status" % p, "%s/+/%s/+/config" % (p, self.node)]
        return subs

    def _start_client(self):
        if self.client is not None:
            return
        self._gen += 1
        try:
            self.client = self._make_client(self._gen)
        except Exception as e:
            log.warning("Home Assistant: no MQTT client: %s", e)
            self.status, self.message = "error", str(e)
            return
        self.status, self.message = "connecting", ""
        self.client.start()

    def _stop_client(self):
        c, self.client = self.client, None
        self._gen += 1
        if c is not None:
            if self.connected:
                try:
                    c.publish(self.base + "/status", "offline", retain=True)
                except Exception:
                    pass
            c.stop()
        self.connected = False
        self._sent = {}
        self._configs = {}
        self.status = "off"
        self.message = ""

    def _apply(self):
        """The connection and the lock watcher follow the settings."""
        if not self._started:
            return
        if self.enabled:
            self._watch_lock()
            self._start_client()
        else:
            self._stop_client()
            self._unwatch_lock()
        self._publish_changed()

    # ── The client's events (worker thread) ───────────────────────────────
    def _on_client(self, gen, kind, *args):
        if gen != self._gen:
            return
        if kind == "state":
            self.app.scheduler.call_soon(self._on_state, gen, *args)
        elif kind == "message":
            self.app.scheduler.call_soon(self._on_message, gen, *args)

    def _on_state(self, gen, status, message):
        if gen != self._gen:
            return
        was = self.connected
        self.connected = status == "connected"
        self.status, self.message = status, message
        if self.connected:
            self._sent = {}
            self._configs = {}
            self._publish_all()
        # A retry that fails the same way again is not news.
        if self.connected != was or (status != "connecting" and (status, message) != self._last_pub):
            self._last_pub = (status, message)
            self._publish_changed()

    # ── Publishing ────────────────────────────────────────────────────────
    def _send(self, topic, payload, retain=True, force=False):
        if not self.connected or self.client is None:
            return False
        if isinstance(payload, (dict, list)):
            payload = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        if not force and self._sent.get(topic) == payload:
            return True
        try:
            ok = self.client.publish(topic, payload, retain=retain)
        except Exception as e:
            log.warning("Home Assistant: cannot publish %s: %s", topic, e)
            return False
        if ok:
            self._sent[topic] = payload
        return ok

    def _publish_all(self):
        self._send(self.base + "/status", "online", force=True)
        self._discovery()
        for dev in LIGHT_DEVICES:
            self._publish_device(dev)
        for dev in PROFILE_DEVICES:
            self._publish_profile(dev)
        self._publish_locked()

    def _origin(self):
        o = {"name": brand.NAME}
        if self.version:
            o["sw_version"] = str(self.version)
        return o

    def _hub(self):
        d = {"identifiers": [self.node], "name": "%s (%s)" % (brand.NAME, self.base.split("/")[-1]),
             "manufacturer": brand.NAME, "model": brand.NAME}
        if self.version:
            d["sw_version"] = str(self.version)
        return d

    def _device(self, dev):
        name = model = DEVICE_NAMES[dev]
        if dev in ("everest60", "makalu"):
            m = getattr(self.app.service(dev), "model", None)
            m = getattr(m, "name", m)
            if isinstance(m, str) and m:
                model = m
        return {"identifiers": ["%s_%s" % (self.node, dev)], "name": name,
                "manufacturer": "Mountain", "model": model, "via_device": self.node}

    def _avail(self, dev=None):
        out = [{"topic": self.base + "/status"}]
        if dev is not None:
            out.append({"topic": "%s/%s/available" % (self.base, dev),
                        "payload_available": "online", "payload_not_available": "offline"})
        return out

    def _cfg_topic(self, component, obj):
        return "%s/%s/%s/%s/config" % (self.prefix, component, self.node, obj)

    def _entities(self):
        """{config topic: config} of everything we announce now."""
        out = {}
        b, node = self.base, self.node
        for dev in LIGHT_DEVICES:
            if self.app.service(dev) is None:
                continue
            cfg = {"name": None, "unique_id": "%s_%s_light" % (node, dev), "schema": "json",
                   "command_topic": "%s/%s/light/set" % (b, dev),
                   "state_topic": "%s/%s/light/state" % (b, dev),
                   "brightness": True, "brightness_scale": 255,
                   "availability": self._avail(dev), "availability_mode": "all",
                   "device": self._device(dev), "origin": self._origin()}
            if dev == "displaypad":
                cfg["supported_color_modes"] = ["brightness"]
            else:
                cfg["supported_color_modes"] = ["rgb"]
                cfg["effect"] = True
                cfg["effect_list"] = [name for _i, name, _c in self.adapters()[dev].effects()]
            out[self._cfg_topic("light", dev)] = cfg
            out[self._cfg_topic("binary_sensor", dev + "_connected")] = {
                "name": self._tr("ha_ent_connected"),
                "unique_id": "%s_%s_connected" % (node, dev),
                "state_topic": "%s/%s/available" % (b, dev),
                "payload_on": "online", "payload_off": "offline",
                "device_class": "connectivity", "entity_category": "diagnostic",
                "availability": self._avail(), "device": self._device(dev),
                "origin": self._origin()}
        for dev in PROFILE_DEVICES:
            names = self._profile_names(dev)
            if not names:
                continue
            out[self._cfg_topic("select", dev + "_profile")] = {
                "name": self._tr("ha_ent_profile"), "unique_id": "%s_%s_profile" % (node, dev),
                "command_topic": "%s/%s/profile/set" % (b, dev),
                "state_topic": "%s/%s/profile/state" % (b, dev),
                "options": [n for n, _id in names], "icon": "mdi:account-switch",
                "availability": self._avail(), "device": self._device(dev),
                "origin": self._origin()}
        for sid, sname in self._scenes():
            out[self._cfg_topic("scene", "scene_" + sid)] = {
                "name": sname, "unique_id": "%s_scene_%s" % (node, sid),
                "command_topic": "%s/scene/%s/set" % (b, sid), "payload_on": "ON",
                "icon": "mdi:palette", "availability": self._avail(), "device": self._hub(),
                "origin": self._origin()}
        if self.lock_watching:
            out[self._cfg_topic("binary_sensor", "locked")] = {
                "name": self._tr("ha_ent_locked"), "unique_id": "%s_locked" % node,
                "state_topic": b + "/locked", "payload_on": "ON", "payload_off": "OFF",
                "icon": "mdi:monitor-lock", "availability": self._avail(),
                "device": self._hub(), "origin": self._origin()}
        return out

    def _discovery(self):
        """Announce what is there; take back what we announced and is gone."""
        try:
            wanted = self._entities()
        except Exception:
            log.exception("Home Assistant: the entity list failed")
            return
        gone = [t for t in self._wanted if t not in wanted]
        self._wanted = wanted
        if not self.connected:
            return
        for topic in gone:
            self._send(topic, "", force=True)
            self._configs.pop(topic, None)
        for topic, cfg in wanted.items():
            payload = json.dumps(cfg, separators=(",", ":"), ensure_ascii=False)
            if self._configs.get(topic) != payload:
                if self._send(topic, payload, force=True):
                    self._configs[topic] = payload

    def _profile_names(self, dev):
        """[(name, id)] of a device's profiles, [] when it has none."""
        if self.app.service("profiles") is None or self.app.service(dev) is None:
            return []
        try:
            r = self.app.call("profiles.names", device=dev)
        except Exception:
            return []
        seen, out = set(), []
        for p in r.get("profiles", []):
            name = p.get("name")
            if isinstance(name, str) and name and name not in seen:
                seen.add(name)
                out.append((name, p.get("id")))
        return out

    def _active_profile(self, dev):
        try:
            r = self.app.call("profiles.names", device=dev)
        except Exception:
            return None
        for p in r.get("profiles", []):
            if p.get("id") == r.get("active"):
                return p.get("name")
        return None

    def _scenes(self):
        if self.app.service("scenes") is None:
            return []
        try:
            rows = self.app.call("scenes.names").get("scenes", [])
        except Exception:
            return []
        return [(s["id"], s["name"]) for s in rows
                if isinstance(s.get("id"), str) and _SCENE_ID.match(s["id"])]

    def light_state(self, dev):
        """The light's state payload (dict) from the saved lighting."""
        if dev == "displaypad":
            b = self._dp_brightness()
            if b is None:
                return None
            if b <= 0:
                return {"state": "OFF"}
            return {"state": "ON", "brightness": _b255(b), "color_mode": "brightness"}
        ad = self.adapters()[dev]
        cur = ad.read()
        if not cur["on"]:
            return {"state": "OFF"}
        names = {i: n for i, n, _c in ad.effects()}
        r, g, b = cur["color"]
        return {"state": "ON", "brightness": _b255(cur["brightness"]), "color_mode": "rgb",
                "color": {"r": r, "g": g, "b": b},
                "effect": None if cur["custom"] else names.get(cur["effect"])}

    def _dp_brightness(self):
        try:
            st = self.app.call("displaypad.status")
            return int(st["settings"]["brightness"])
        except Exception:
            return None

    def _publish_device(self, dev):
        svc = self.app.service(dev)
        if svc is None:
            return
        self._send("%s/%s/available" % (self.base, dev), "online" if _present(svc) else "offline")
        try:
            st = self.light_state(dev)
        except Exception as e:
            log.debug("Home Assistant: no %s light state: %s", dev, e)
            st = None
        if st is not None:
            self._send("%s/%s/light/state" % (self.base, dev), st)

    def _publish_profile(self, dev):
        if self._profile_names(dev):
            name = self._active_profile(dev)
            if name:
                self._send("%s/%s/profile/state" % (self.base, dev), name)

    def _publish_locked(self):
        if self.lock_watching:
            self._send(self.base + "/locked", "ON" if self.locked else "OFF")

    # ── The core's events (any thread) ────────────────────────────────────
    def _ev_light(self, topic, _payload):
        dev = topic.split(".", 1)[0]
        if dev in LIGHT_DEVICES:
            self._post(self._if_connected, self._publish_device, dev)

    def _ev_devices(self, _topic, _payload):
        def run():
            for dev in LIGHT_DEVICES:
                self._publish_device(dev)
        self._post(self._if_connected, run)

    def _ev_profiles(self, _topic, payload):
        dev = (payload or {}).get("device")

        def run():
            self._discovery()
            if dev in PROFILE_DEVICES:
                self._publish_profile(dev)
        self._post(self._if_connected, run)

    def _ev_scenes(self, _topic, _payload):
        self._post(self._if_connected, self._discovery)

    def _if_connected(self, fn, *args):
        if self.connected:
            fn(*args)

    # ── Messages from the broker (scheduler) ──────────────────────────────
    def _ignore(self, why, topic):
        self.ignored += 1
        log.debug("Home Assistant: ignored %s (%s)", topic, why)

    def _on_message(self, gen, topic, payload, retain):
        if gen != self._gen or not self.connected:
            return
        b, p = self.base + "/", self.prefix + "/"
        if topic == p + "status":
            if payload == b"online":
                self._sent = {}
                self._configs = {}
                self._publish_all()
            return
        if topic.startswith(p) and topic.endswith("/config"):
            parts = topic[len(p):].split("/")
            if len(parts) == 4 and parts[1] == self.node and payload and topic not in self._wanted:
                self._send(topic, "", force=True)       # ours, but gone: take it back
            return
        if retain:
            return self._ignore("retained command", topic)
        if not topic.startswith(b):
            return self._ignore("unknown topic", topic)
        parts = topic[len(b):].split("/")
        if len(parts) == 3 and parts[1] == "light" and parts[2] == "set" and parts[0] in LIGHT_DEVICES:
            return self._light_command(parts[0], payload)
        if len(parts) == 3 and parts[1] == "profile" and parts[2] == "set" \
                and parts[0] in PROFILE_DEVICES:
            return self._profile_command(parts[0], payload)
        if len(parts) == 3 and parts[0] == "scene" and parts[2] == "set":
            return self._scene_command(parts[1], payload)
        return self._ignore("unknown topic", topic)

    def _light_command(self, dev, payload):
        if self.app.service(dev) is None:
            return self._ignore("no such device", dev)
        if dev == "displaypad":
            cmd = parse_light_command(payload, rgb=False)
        else:
            names = [n for _i, n, _c in self.adapters()[dev].effects()]
            cmd = parse_light_command(payload, names)
        if cmd is None:
            return self._ignore("bad light command", dev)
        merged = self._pending.get(dev, {})
        merged.update(cmd)
        self._pending[dev] = merged
        if dev in self._timers:
            return
        last = self._last_write.get(dev)
        now = self._clock()
        gap = SLOW_DEVICES_MS.get(dev, COALESCE_MS)
        wait = 0 if last is None else max(0.0, last + gap / 1000.0 - now)
        self._timers[dev] = self.app.scheduler.call_later(int(round(wait * 1000)),
                                                          self._flush_light, dev)

    def _flush_light(self, dev):
        self._timers.pop(dev, None)
        cmd = self._pending.pop(dev, None)
        if not cmd:
            return
        self._last_write[dev] = self._clock()
        try:
            done = self._write_light(dev, cmd)
        except Exception as e:
            log.info("Home Assistant: %s lighting: %s", dev, e)
            done = True
        if done is None and self._retries.get(dev, 0) < BUSY_RETRIES:
            self._retries[dev] = self._retries.get(dev, 0) + 1
            if dev not in self._pending:
                self._pending[dev] = cmd
            self._timers[dev] = self.app.scheduler.call_later(COALESCE_MS, self._flush_light, dev)
            return
        self._retries.pop(dev, None)
        self._publish_device(dev)

    def _write_light(self, dev, cmd):
        """Write a merged command. True: done (or refused), None: busy."""
        if dev == "displaypad":
            cur = self._dp_brightness() or 0
            if cmd.get("state") == "OFF" or cmd.get("brightness") == 0:
                if cur > 0:
                    self._dp_last = cur
                pct = 0
            elif "brightness" in cmd:
                pct = max(1, _pct(cmd["brightness"]))
            else:
                pct = cur if cur > 0 else (self._dp_last or 100)
            self.app.call("displaypad.set_brightness", percent=pct)
            self.applied.append((dev, None, pct, None))
            return True
        ad = self.adapters()[dev]
        cur = ad.read()
        effects = ad.effects()
        by_name = {n: (i, c) for i, n, c in effects}
        has_color = {i: c for i, _n, c in effects}
        if cmd.get("state") == "OFF" or cmd.get("brightness") == 0:
            if cur["on"] and not cur["custom"]:
                self._last_on[dev] = cur["effect"]
            if not cur["on"]:
                return True
            effect, bright, color = ad.off, cur["brightness"], cur["color"]
        else:
            if "effect" in cmd:
                effect = by_name[cmd["effect"]][0]
            elif cur["on"] and not cur["custom"]:
                effect = cur["effect"]
            elif cur["custom"] and "color" not in cmd:
                if "brightness" in cmd:
                    log.info("Home Assistant: %s shows per-key colours; the brightness "
                             "is not changed from Home Assistant", dev)
                return True
            else:
                effect = self._last_on.get(dev, ad.static)
            if "color" in cmd and "effect" not in cmd and not has_color.get(effect, False):
                effect = ad.static
            if effect not in has_color:
                effect = ad.static
            bright = _pct(cmd["brightness"]) if "brightness" in cmd else cur["brightness"]
            if not bright:
                bright = 100
            color = cmd.get("color", cur["color"])
            cur["new_color"] = "color" in cmd
        ok = ad.write(cur, effect, bright, color)
        if ok is None:
            return None
        self.applied.append((dev, effect, bright, tuple(color)))
        return True

    def _profile_command(self, dev, payload):
        if not isinstance(payload, (bytes, bytearray)) or len(payload) > MAX_TEXT_PAYLOAD:
            return self._ignore("bad profile", dev)
        try:
            name = bytes(payload).decode("utf-8")
        except UnicodeDecodeError:
            return self._ignore("bad profile", dev)
        pid = dict(self._profile_names(dev)).get(name)
        if pid is None:
            return self._ignore("no such profile", dev)

        def run():
            try:
                self.app.call("profiles.activate", device=dev, id=pid)
            except Exception as e:
                log.info("Home Assistant: profile %s/%s: %s", dev, pid, e)
            self._post(self._if_connected, self._publish_profile, dev)
        self._spawn(run)

    def _scene_command(self, sid, payload):
        if payload != b"ON" or not _SCENE_ID.match(sid):
            return self._ignore("bad scene command", sid)
        if sid not in dict(self._scenes()):
            return self._ignore("no such scene", sid)
        try:
            self.app.call("scenes.apply", scene=sid)
        except Exception as e:
            log.info("Home Assistant: scene %s: %s", sid, e)

    # ── The lock ──────────────────────────────────────────────────────────
    def _watch_lock(self):
        if self.watcher is not None:
            return
        try:
            factory = self._events_factory
            if factory is None:
                from core.platform.session import session_events
                factory = lambda: session_events(self.app.scheduler)    # noqa: E731
            w = factory()
            self.watcher = w
            self.lock_watching = bool(w.start(lambda kind, active: self._heard(w, kind, active)))
        except Exception as e:
            log.info("Home Assistant: cannot follow the session lock: %s", e)
            self.lock_watching = False
        if not self.lock_watching:
            self.watcher = None
            return
        query = getattr(self.watcher, "query_locked", None)
        if query is not None:
            w = self.watcher

            def ask():
                try:
                    got = query()
                except Exception:
                    got = None
                if got is not None:
                    self.app.scheduler.call_soon(self._lock_event, w, bool(got))
            self._spawn(ask)

    def _heard(self, w, kind, active):
        if kind == "lock":
            self.app.scheduler.call_soon(self._lock_event, w, bool(active))

    def _lock_event(self, w, locked):
        if w is not self.watcher:
            return
        self.locked = locked
        self._publish_locked()

    def _unwatch_lock(self):
        w, self.watcher = self.watcher, None
        self.lock_watching = False
        if w is not None:
            try:
                w.stop()
            except Exception:
                pass

    # ── Asked by the system check ─────────────────────────────────────────
    def needed(self):
        return self.enabled

    def reachable(self, timeout=1.0):
        """Connected, or does something answer on host:port (a TCP connect,
        closed at once)? A refused login counts as not reachable."""
        if self.connected:
            return True
        if self.status == "refused":
            return False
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
                "message": self.message, "base": self.base, "prefix": self.prefix,
                "entities": len(self._wanted) if self.connected else 0,
                "lock_watching": self.lock_watching}

    def _publish_changed(self):
        self.publish("changed", **self._state())

    def commands(self):
        return {"config": self.config, "set_config": self.set_config, "state": self.state,
                "test": self.test}

    def config(self):
        """The settings for the PC's form; the password only as "<hidden>"."""
        s = self.settings
        return {"enabled": s["enabled"], "host": s["host"], "port": s["port"],
                "username": s["username"], "password": HIDDEN if s["password"] else "",
                "password_set": bool(s["password"]), "tls": s["tls"],
                "tls_insecure": s["tls_insecure"], "prefix": s["prefix"], "base": s["base"],
                "default_base": default_base()}

    def state(self):
        return self._on_scheduler(self._state)

    @staticmethod
    def _bool(key, val):
        if not isinstance(val, bool):
            raise CommandError("%s must be true or false" % key)
        return val

    def _merge(self, host=None, port=None, username=None, password=None, tls=None,
               tls_insecure=None):
        """The connection settings with these changes; a password that is
        None or "<hidden>" stays only while host, port and user stay."""
        cur = self.settings
        new = {}
        if host is not None:
            h = clean_host(host) if str(host).strip() else ""
            if h is None:
                raise CommandError("not a host name or IP address", code="bad_host")
            new["host"] = h
        if port is not None:
            p = clean_port(port)
            if p is None:
                raise CommandError("the port must be 1 to 65535", code="bad_port")
            new["port"] = p
        if username is not None:
            if not isinstance(username, str) or len(username) > 256:
                raise CommandError("bad user name", code="bad_user")
            new["username"] = username.strip()
        for key, val in (("tls", tls), ("tls_insecure", tls_insecure)):
            if val is not None:
                new[key] = self._bool(key, val)
        out = dict(cur, **new)
        if password is None or password == HIDDEN:
            same = all(out[k] == cur[k] for k in ("host", "port", "username"))
            out["password"] = cur["password"] if same else ""
        else:
            if not isinstance(password, str) or len(password) > 256:
                raise CommandError("bad password", code="bad_password")
            out["password"] = password
        return out

    def set_config(self, enabled=None, host=None, port=None, username=None, password=None,
                   tls=None, tls_insecure=None, prefix=None, base=None):
        new = self._merge(host, port, username, password, tls, tls_insecure)
        if enabled is not None:
            new["enabled"] = self._bool("enabled", enabled)
        if prefix is not None:
            v = clean_topic(prefix, 64)
            if v is None:
                raise CommandError("bad discovery prefix", code="bad_prefix")
            new["prefix"] = v
        if base is not None:
            v = clean_topic(base, 96) if str(base).strip() else default_base()
            if v is None:
                raise CommandError("bad base topic", code="bad_base")
            new["base"] = v
        if new["enabled"] and not new["host"]:
            raise CommandError("a broker address is needed", code="bad_host")
        self._on_scheduler(self._set, new)
        return dict(self.config(), **self.state())

    def _set(self, new):
        old = self.settings
        new = {k: new[k] for k in defaults()}
        try:
            self._save(new)
        except OSError as e:
            raise CommandError("the settings could not be saved: %s" % e) from None
        conn = ("host", "port", "username", "password", "tls", "tls_insecure", "prefix", "base")
        if any(old[k] != new[k] for k in conn) or not new["enabled"]:
            if self.connected and (old["base"], old["prefix"]) != (new["base"], new["prefix"]):
                for topic in list(self._configs):
                    self._send(topic, "", force=True)   # the old node goes away
            self._stop_client()
            self._wanted = {}
        self.settings = new
        self._apply()

    def test(self, host=None, port=None, username=None, password=None, tls=None,
             tls_insecure=None):
        """Connect once with these settings (the saved ones where a field is
        missing): {reachable: true} or {reachable: false, error, message}.
        Blocks up to 5 s, not on the scheduler."""
        s = self._merge(host, port, username, password, tls, tls_insecure)
        if not s["host"]:
            raise CommandError("a broker address is needed", code="bad_host")
        from core import mqtt_client
        ctx = mqtt_client.tls_context(s["tls_insecure"]) if s["tls"] else None
        probe = self._prober or mqtt_client.probe
        r = dict(probe(s["host"], s["port"], s["username"] or None, s["password"] or None, ctx))
        r["reachable"] = bool(r.pop("ok", False))
        return r


def make_service(app, **kw):
    return HomeAssistantService(app, **kw)
