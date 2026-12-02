"""Status keys (B7): toggle keys that show their state on the key.

One key action type, `status`, with six kinds (the two Discord kinds,
discord_mute and discord_deaf, are the drawing of a `discord` key
(core/discord_keys.py): fed by the Discord service's events, never polled, and
read while the feature "discord" is on whatever "status_keys" says):

  mic_mute, speaker_mute   the default source and sink of PipeWire (`wpctl`),
                           else PulseAudio (`pactl`); on Windows the default
                           capture and render endpoint (core/platform/audio.mixer())
  caps_lock, num_lock      the keyboard LEDs, /sys/class/leds/*::capslock and
                           *::numlock (GetKeyState on Windows); a press sends the key
  obs_record, obs_stream   the OBS connection (core/obs.py)

The state of a kind is "on" (muted, recording, streaming, the lock is active),
"off" or "unavailable" (no tool, no LED file, OBS not connected). The value of
a key is the kind, or a JSON object {"kind", "on", "off"} with the paths of
the user's own pictures for the two states.

StatusKeys (service `statuskeys`) has no drawing. The interfaces tell it which
kinds they show (set_shown); it reads them once a second only while some are
shown (one scheduler timer, the reads on a worker thread; OBS every second
tick) and publishes `statuskeys.changed {kind, state}` when a state differs
from the last one. While the feature "status_keys" is switched off
(core/features.py) nothing is read and a press does nothing. A press (toggle) does the command and reads again at once
and 0.4 s later. A kind that cannot be read is logged once, at info level.
"""
import glob
import json
import logging
import os
import subprocess
import threading

from core.platform import audio
from core.platform.audio import parse_pactl_mute
from core.service import Service

log = logging.getLogger("basecamp.core.status_keys")

KINDS = ("mic_mute", "speaker_mute", "caps_lock", "num_lock", "obs_record", "obs_stream",
         "discord_mute", "discord_deaf")
LABELS = {"mic_mute": "MIC", "speaker_mute": "SPK", "caps_lock": "CAPS",
          "num_lock": "NUM", "obs_record": "REC", "obs_stream": "LIVE",
          "discord_mute": "DC MIC", "discord_deaf": "DC DEAF"}
ON, OFF, UNAVAILABLE = "on", "off", "unavailable"
#: Kinds where "on" is the alarming state (red); for the others "on" is green.
ALERT_KINDS = ("mic_mute", "speaker_mute", "obs_record", "obs_stream",
               "discord_mute", "discord_deaf")
#: Kinds that Discord's service feeds with events (never polled), and the
#: switch they follow instead of "status_keys".
DISCORD_KINDS = {"discord_mute": "mute", "discord_deaf": "deaf"}
KIND_FEATURE = {"discord_mute": "discord", "discord_deaf": "discord"}

LED_ROOT = "/sys/class/leds"
_LED_NAME = {"caps_lock": "capslock", "num_lock": "numlock"}
_KEY_NAME = {"caps_lock": "capslock", "num_lock": "numlock"}   # core.platform.input names
_OBS_KEY = {"obs_record": "record", "obs_stream": "stream"}
# wpctl target, pactl getter, pactl setter, pactl target
_AUDIO = {
    "mic_mute": ("@DEFAULT_AUDIO_SOURCE@", "get-source-mute", "set-source-mute", "@DEFAULT_SOURCE@"),
    "speaker_mute": ("@DEFAULT_AUDIO_SINK@", "get-sink-mute", "set-sink-mute", "@DEFAULT_SINK@"),
}
# The device of the system's mixer API (core/platform/audio.mixer()).
_DEVICE = {"mic_mute": "mic", "speaker_mute": "speaker"}


# ── Values ─────────────────────────────────────────────────────────

def parse_value(value):
    """{"kind": kind or None, "on": path, "off": path} from a key's value."""
    text = str(value or "").strip()
    kind, on, off = text, "", ""
    if text.startswith("{"):
        try:
            d = json.loads(text)
        except ValueError:
            d = None
        if isinstance(d, dict):
            kind = str(d.get("kind") or "")
            on = d.get("on") if isinstance(d.get("on"), str) else ""
            off = d.get("off") if isinstance(d.get("off"), str) else ""
        else:
            kind = ""
    return {"kind": kind if kind in KINDS else None, "on": on, "off": off}


def status_value(kind, on="", off=""):
    """The stored value: the bare kind, or JSON when a picture is set."""
    if not (on or off):
        return kind
    return json.dumps({"kind": kind, "on": on or "", "off": off or ""}, separators=(",", ":"))


# ── Sources ────────────────────────────────────────────────────────

def parse_wpctl_mute(text):
    """True (muted) or False from `wpctl get-volume` output, None if unknown."""
    if not text or not str(text).startswith("Volume:"):
        return None
    return "[MUTED]" in text


def _run(cmd):
    """stdout of a command, or None when it is missing or fails."""
    from core.platform.audio import _run as run
    return run(cmd)


def _call(cmd):
    """True when a command ran and succeeded."""
    try:
        from core.platform.audio import _child_env
        done = subprocess.run(cmd, capture_output=True, timeout=2, env=_child_env())
    except Exception:
        return False
    return done.returncode == 0


def read_audio(kind, run=None):
    """True when the default microphone or speaker is muted, None if it
    cannot be read. With the system's mixer API (Windows, audio.mixer()) it
    asks that; else wpctl, then pactl (the pactl line is read only when it
    is English, as the volume code does). A given `run` (a test's stand-in
    for the commands) always takes the commands."""
    if run is None:
        native = audio.mixer()
        if native is not None:
            return native.muted(_DEVICE[kind])
        run = _run
    wp, pa_get, _pa_set, pa_target = _AUDIO[kind]
    muted = parse_wpctl_mute(run(["wpctl", "get-volume", wp]))
    if muted is not None:
        return muted
    return parse_pactl_mute(run(["pactl", pa_get, pa_target]))


def toggle_audio(kind, call=None):
    """Toggle the mute through the system's mixer API (Windows), else with
    wpctl, else pactl. True when one of them worked. A given `call` (a
    test's stand-in) always takes the commands."""
    if call is None:
        native = audio.mixer()
        if native is not None:
            return bool(native.toggle_mute(_DEVICE[kind]))
        call = _call
    wp, _pa_get, pa_set, pa_target = _AUDIO[kind]
    if call(["wpctl", "set-mute", wp, "toggle"]):
        return True
    return bool(call(["pactl", pa_set, pa_target, "toggle"]))


def read_led(kind, root=LED_ROOT):
    """True when a keyboard LED of that lock is lit (any input device), False
    when they are all dark, None when there is no readable LED file."""
    seen = False
    for path in glob.glob(os.path.join(root, "*::" + _LED_NAME[kind], "brightness")):
        try:
            with open(path, encoding="utf-8") as f:
                value = int(f.read().strip())
        except (OSError, ValueError):
            continue
        if value > 0:
            return True
        seen = True
    return False if seen else None


# ── The service ────────────────────────────────────────────────────

class StatusKeys(Service):
    name = "statuskeys"

    #: Seconds between reads while a key is shown.
    POLL_MS = 1000
    #: A press reads again after this long (a LED or OBS needs a moment).
    AFTER_PRESS_MS = 400

    def __init__(self, app, run=None, call=None, led_root=None, spawn=None, keypress=None):
        super().__init__(app)
        self._run = run             # None: the system's mixer, else the commands
        self._call = call
        self._led_root = led_root or LED_ROOT
        self._led_given = led_root is not None
        self._spawn = spawn or self._thread
        self._keypress = keypress
        self._led = None            # (kind) -> bool or None; a test or demo's stand-in for the files
        self._shown = {}            # owner -> set of kinds
        self._states = {}           # kind -> on|off|unavailable
        self._logged = set()
        self._handle = None
        self._ticks = 0
        self._unsub = None
        self._stopped = False

    @staticmethod
    def _thread(fn, *args):
        threading.Thread(target=fn, args=args, name="status-keys", daemon=True).start()

    @property
    def _obs(self):
        return self.app.service("obs")

    def start(self):
        self._stopped = False
        self._unsub = self.app.bus.subscribe("obs.changed", self._obs_changed)
        self._unsub_feature = self.app.bus.subscribe("features.changed", self._feature_changed)
        self._unsub_discord = self.app.bus.subscribe("discord.changed", self._discord_changed)

    def stop(self):
        self._stopped = True
        for name in ("_unsub", "_unsub_feature", "_unsub_discord"):
            unsub = getattr(self, name, None)
            setattr(self, name, None)
            if unsub is not None:
                try:
                    unsub()
                except Exception:
                    pass
        self._cancel()

    # ── The feature's switch (core/features.py) ─────────────────────

    def _idle(self):
        """Stopped, or the feature is switched off: nothing is read."""
        from core import features
        return self._stopped or not features.is_on('status_keys', self.app)

    def _feature_changed(self, _topic=None, _payload=None):
        self.app.scheduler.call_soon(self._follow_feature)
        self.app.scheduler.call_soon(self._apply_discord)

    # ── Discord's kinds: fed by its events, never polled ────────────

    def _discord_changed(self, _topic=None, _payload=None):
        self.app.scheduler.call_soon(self._apply_discord)

    def _apply_discord(self, only=None):
        """The shown Discord kinds take what the Discord service knows now;
        with its switch off, or the service gone, they are unavailable."""
        from core import features
        kinds = {k for k in self._wanted() if k in DISCORD_KINDS}
        if only is not None:
            kinds &= set(only)
        if not kinds:
            return
        svc = self.app.service("discord")
        on = svc is not None and features.is_on("discord", self.app)
        voice = svc.voice() if on else {}
        self._apply({k: voice.get(DISCORD_KINDS[k]) for k in kinds})

    def _follow_feature(self):
        if self._idle():
            self._cancel()
        elif self._wanted() and self._handle is None:
            self._poll(self._wanted())
            self._arm()

    # ── What is shown ────────────────────────────────────────────────

    def _wanted(self):
        out = set()
        for kinds in self._shown.values():
            out |= kinds
        return out

    def set_shown(self, owner, kinds):
        """`owner` (a string) shows these kinds now; an empty set says none."""
        before = self._wanted()
        kinds = {k for k in (kinds or ()) if k in KINDS}
        if kinds:
            self._shown[owner] = kinds
        else:
            self._shown.pop(owner, None)
        after = self._wanted()
        if not after:
            self._cancel()
            return
        if not before:
            self._ticks = 0
        new = after - before
        if new:
            self._poll(new)
            self._apply_discord(new)
        if self._handle is None and not self._idle():
            self._arm()

    def state(self, kind):
        return self._states.get(kind, UNAVAILABLE)

    # ── Polling ──────────────────────────────────────────────────────

    def _arm(self):
        self._handle = self.app.scheduler.call_later(self.POLL_MS, self._tick)

    def _cancel(self):
        if self._handle is not None:
            self.app.scheduler.cancel(self._handle)
            self._handle = None

    def _tick(self):
        self._handle = None
        wanted = self._wanted()
        if not wanted or self._idle():
            return
        self._ticks += 1
        if self._ticks % 2:                  # OBS is asked every second tick
            wanted = {k for k in wanted if k not in _OBS_KEY}
        self._poll(wanted)
        self._arm()

    def _obs_changed(self, _topic, _payload):
        self.app.scheduler.call_soon(self._poll_obs)

    def _poll_obs(self):
        kinds = {k for k in self._wanted() if k in _OBS_KEY}
        if kinds:
            self._poll(kinds)

    def _poll(self, kinds):
        kinds = (set(kinds) & self._wanted()) - set(DISCORD_KINDS)   # a kind nobody shows any more is not read; Discord's come as events
        if kinds and not self._idle():
            self._spawn(self._work, kinds)

    def _work(self, kinds):
        """On a worker thread: read, then apply on the scheduler."""
        self._deliver(self._apply, self._read(kinds))

    def _deliver(self, fn, *args):
        sched = self.app.scheduler
        if sched.in_scheduler_thread():
            fn(*args)
        else:
            sched.call_soon(fn, *args)

    def _read(self, kinds):
        out, outputs = {}, None
        for kind in kinds:
            try:
                if kind in _AUDIO:
                    out[kind] = read_audio(kind, self._run)
                elif kind in _LED_NAME:
                    from core.platform.input import native_lock_reader
                    reader = self._led or (None if self._led_given else native_lock_reader()) or (lambda k: read_led(k, self._led_root))
                    out[kind] = reader(kind)
                else:
                    if outputs is None:
                        obs = self._obs
                        outputs = (obs.read_outputs() if obs is not None else None) or {}
                    out[kind] = outputs.get(_OBS_KEY[kind])
            except Exception:
                log.debug("reading %s failed", kind, exc_info=True)
                out[kind] = None
        return out

    def _apply(self, results):
        for kind, value in results.items():
            new = UNAVAILABLE if value is None else (ON if value else OFF)
            if new == UNAVAILABLE and kind not in self._logged:
                self._logged.add(kind)
                log.info("status key %s: not available on this system right now", kind)
            if self._states.get(kind) != new:
                self._states[kind] = new
                self.publish("changed", kind=kind, state=new)

    # ── A press ──────────────────────────────────────────────────────

    #: fn(kind), told of every press (core/system_check.py: a missing pactl).
    tool_check = None

    def toggle(self, kind):
        check = self.tool_check
        if check is not None and kind in KINDS:
            try:
                check(kind)
            except Exception:
                log.exception("the tool check of %s failed", kind)
        if kind in KINDS and kind not in DISCORD_KINDS and not self._idle():
            self._spawn(self._do_toggle, kind)

    def _do_toggle(self, kind):
        try:
            if kind in _AUDIO:
                toggle_audio(kind, self._call)
            elif kind in _LED_NAME:
                self._press_key(_KEY_NAME[kind])
            else:
                obs = self._obs
                if obs is not None and obs.is_connected():
                    obs.execute_action(_OBS_KEY[kind], wait=True)
        except Exception:
            log.exception("status key %s: the press failed", kind)
        self._deliver(self._apply, self._read({kind}))
        self.app.scheduler.call_later(self.AFTER_PRESS_MS, self._poll, {kind})

    def _press_key(self, name):
        press = self._keypress
        if press is None:
            from core.actions import ActionEnv
            press = ActionEnv().keypress
        press(name)
