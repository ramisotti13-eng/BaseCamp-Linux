"""System check: the outside programs the application needs, and the udev rule.

Keys, status keys, plugins and the lock screen call programs the
application does not ship (xdotool, pactl, playerctl, gdbus, xdg-open). When
one is missing the feature used to fail without a word. This module knows
them (TOOLS), what uses them (FEATURES), which of them the user's
configuration actually uses (scan_uses), and how to install them on the
four distribution families (dnf, apt-get, pacman, zypper).

The recorder (parec or pw-record) is needed only while the lighting
follows the music (lighting_effects.json, core/lighting_effects.py).

OpenRGB is one of them, with two differences. It is needed only when an
"openrgb" key (or macro step) exists or the session lighting ticks it. It is
missing when its program is not found or when its SDK server cannot be reached
(the check connects to the saved host and port, only then, for 1 s at most;
a reachable server counts as present, a Flatpak install has no program on the
PATH). A missing server has nothing to install: the row says to switch the
server on. Debian and Ubuntu have no package: the row has `hint: "get"` (openrgb.org
or Flathub) and no install command. Neither case opens the start window.

Service `system`:

    system.check {startup}       -> {distro, session, pkexec, can_install,
                                     tools: [{id, name, present, path,
                                              features, needed_by, packages,
                                              command, can_install, dismissed}],
                                     udev: {status, found, ...},
                                     daemon: {...}, prompt: [ids], job}
    system.install {tools}       -> {job}     background job, "udev" allowed
    system.install_udev_rule     -> {job}
    system.setup_daemon          -> {job}     ydotoold as a user service
    system.dismiss {tools, mode} mode "later" (7 days) or "never"
    system.reset_dismissed

`services` lists programs the app talks to over the network rather than
runs: [{id, name, needed, present, hint}]. Only "companion" (Bitfocus
Companion, core/companion): needed while Companion is turned on and a page
or pad is given to it, missing when nothing answers on its host and port
(asked only while needed). There is nothing to install from here (the hint
says where to get it), so it is never in the start window: the given page
says itself that Companion is not connected. "homeassistant" (the MQTT
broker of core/homeassistant.py) is listed only while it is turned on:
missing when the broker does not answer or refused the login; never in the
start window either.

`prompt` is only filled for `startup: true`, at most once per run: the tools
that are missing, needed by something the user set up and not dismissed,
and "udev" when the rule is missing or outdated while a Mountain device is
plugged in or its access was denied.

What is checked depends on the system (core/platform/syscheck_items.py); the
above is Linux. On Windows there are no programs to install, no udev rule and
no ydotoold. The report there is

    {distro: {id: "windows", name, family: None, immutable: False},
     session: None, pkexec: False, can_install: False, tools: [], services,
     uses, later: [features], later_used: [features], missing: {feature: ["later"]},
     hid: {ok, notice, dismissed}, webview2: {version},
     winpkgs: {missing: [{id: "audio"|"media", packages}]} (only when some are),
     mountain: {running: [names], notice, dismissed,
                service: {installed, status, start_type}, can_stop, can_restore},
     job: None, prompt}

`later` are the functions that need the platform work still to come (W2):
they are off, and a key of one says once per run `system.tool_missing {tool:
"later", name, feature, later: true}`. `prompt` can hold "hid" (no device
library, no device works) and "mountain" (Mountain Base Camp's service runs
and talks to the same devices); both dismiss like the udev rule (later: 7
days, never). install, install_udev_rule and setup_daemon are refused there
(code "unsupported").

Mountain's Base Camp can be stopped from Settings > System there (W3, unit M):

    system.mountain_stop       -> {job}   stop its service and processes, service to Manual
    system.mountain_restore    -> {job}   its service back to Automatic, started

Each is a job (kind "mountain_stop" / "mountain_restore", tools ["mountain"])
whose one step is core/platform/mountain_win.run(): an elevated helper (the
UAC prompt) with a fixed script. A "No" in the UAC prompt ends the job as
"cancelled" (code "cancelled"); afterwards the report is read again
(system.changed). `can_stop`: something of Mountain's runs; `can_restore`:
its service is installed and does not start automatically. Refused where the
system has no "mountain" check (Linux: "unsupported") and in the demo ("demo").

Installing never runs a shell with user text: the argv is pkexec, the
package manager and package names from TOOLS. The udev rule and the uinput
rule are one `pkexec /bin/sh -c` each with a fixed script; the only
variable parts are paths we made, through shlex.quote. Immutable systems
(ostree, SteamOS, Bazzite ...) never install: they get the command to copy.

Events: `system.job {id, kind, tools, state, code, message}` (state running,
done, failed, cancelled), `system.changed {...check without prompt}` after a
job or a reset, `system.tool_missing {tool, name, feature}` once per tool
per run when a key needs a missing program.
"""
import glob
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

from core import brand
from core.commands import CommandError
from core.platform import syscheck_items
# parse_os_release() and family_of() live in core/platform/osrelease.py (the
# update's AppImage variant reads os-release the same way); the names stay here.
from core.platform.osrelease import FAMILY_IDS as _FAMILY_IDS     # noqa: F401
from core.platform.osrelease import family_of, parse_os_release   # noqa: F401
from core.service import Service

log = logging.getLogger("basecamp.core.system_check")

FAMILIES = ("fedora", "debian", "arch", "opensuse")


def _same(pkg):
    return {f: [pkg] for f in FAMILIES}


#: The outside programs. `binaries`: any one of them will do. `packages`:
#: per family; `packages_wayland` replaces it in a Wayland session.
TOOLS = {
    "input": {"binaries": ("xdotool", "ydotool"), "name": "xdotool", "name_wayland": "ydotool",
              "packages": _same("xdotool"), "packages_wayland": _same("ydotool")},
    "audio": {"binaries": ("wpctl", "pactl"), "name": "pactl",
              "packages": {"fedora": ["pulseaudio-utils"], "debian": ["pulseaudio-utils"],
                           "arch": ["libpulse"], "opensuse": ["pulseaudio-utils"]}},
    "playerctl": {"binaries": ("playerctl",), "name": "playerctl", "packages": _same("playerctl")},
    "gdbus": {"binaries": ("gdbus",), "name": "gdbus",
              "packages": {"fedora": ["glib2"], "debian": ["libglib2.0-bin"],
                           "arch": ["glib2"], "opensuse": ["glib2-tools"]}},
    "opener": {"binaries": ("xdg-open",), "name": "xdg-open", "packages": _same("xdg-utils")},
    # No package in Debian's and Ubuntu's own repositories.
    "openrgb": {"binaries": ("openrgb",), "name": "OpenRGB",
                "packages": {"fedora": ["openrgb"], "debian": [], "arch": ["openrgb"],
                             "opensuse": ["OpenRGB"]}},
    # Lighting that follows the music records the sink's monitor with either
    # one (core/platform/audio_level.py); parec comes with pactl's package,
    # pw-record with PipeWire (pipewire-utils, pipewire-bin, pipewire-tools).
    "recorder": {"binaries": ("parec", "pw-record"), "name": "parec",
                 "packages": {"fedora": ["pulseaudio-utils"], "debian": ["pulseaudio-utils"],
                              "arch": ["libpulse"], "opensuse": ["pulseaudio-utils"]}},
}
TOOL_ORDER = ("input", "audio", "playerctl", "gdbus", "opener", "openrgb", "recorder")
UDEV_ID = "udev"
#: Start window notices of other systems (core/platform/syscheck_items.py), in this order.
HID_ID = "hid"
MOUNTAIN_ID = "mountain"
NOTICE_IDS = (HID_ID, MOUNTAIN_ID)
#: The "tool" of a function that is not available yet on this system.
LATER_ID = "later"

#: Feature -> the tools it needs. A tuple inside is "one of these".
FEATURES = {
    "keypress": ("input",),
    "text": ("input",),
    "macro": ("input",),
    "status_lock": ("input",),
    "status_audio": ("audio",),
    "now_playing": ("playerctl",),
    "open": ("opener",),
    "spotify": ("audio", ("playerctl", "gdbus"), "opener"),
    "lock_screen": ("gdbus",),
    "openrgb": ("openrgb",),
    "music_lighting": ("recorder",),
}
FEATURE_ORDER = ("keypress", "text", "macro", "status_lock", "status_audio", "now_playing",
                 "open", "spotify", "lock_screen", "openrgb", "music_lighting")

#: The ydotoold daemon packages where it is not in the ydotool package.
DAEMON_PACKAGES = {"fedora": ["ydotool"], "debian": ["ydotoold"], "arch": ["ydotool"],
                   "opensuse": ["ydotool"]}

LATER_SECONDS = 7 * 24 * 3600
INSTALL_TIMEOUT_S = 900
PKEXEC_TIMEOUT_S = 180
STATE_FILE = "system_check.json"

UDEV_DEST = "/etc/udev/rules.d/99-mountain.rules"
RULES_DIRS = ("/etc/udev/rules.d", "/usr/lib/udev/rules.d", "/lib/udev/rules.d")
USB_ROOT = "/sys/bus/usb/devices"
MOUNTAIN_VID = "3282"

# ── Distribution ─────────────────────────────────────────────────────────────

_IMMUTABLE_IDS = ("steamos", "bazzite", "bluefin", "aurora", "silverblue", "kinoite",
                  "endless", "vanilla")
_IMMUTABLE_VARIANTS = ("silverblue", "kinoite", "sericea", "onyx", "cosmic-atomic", "coreos",
                       "iot")
_IMMUTABLE_PREFIXES = ("opensuse-microos", "opensuse-aeon", "opensuse-kalpa")

_PACKAGE_MANAGERS = {
    "fedora": (("dnf", "dnf5"), ["install", "-y"]),
    "debian": (("apt-get",), ["install", "-y"]),
    "arch": (("pacman",), ["-S", "--needed", "--noconfirm"]),
    "opensuse": (("zypper",), ["--non-interactive", "install"]),
}
_COMMAND_TEXT = {
    "fedora": "sudo dnf install -y",
    "debian": "sudo apt-get install -y",
    "arch": "sudo pacman -S --needed",
    "opensuse": "sudo zypper install",
}



def is_immutable(osr, ostree_booted=False):
    """True on a system whose /usr is read-only (ostree, SteamOS, MicroOS)."""
    if ostree_booted:
        return True
    ident = str(osr.get("ID", "")).lower()
    variant = str(osr.get("VARIANT_ID", "")).lower()
    if ident in _IMMUTABLE_IDS or variant in _IMMUTABLE_VARIANTS:
        return True
    return ident.startswith(_IMMUTABLE_PREFIXES)


def detect_session(environ):
    if environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    return "wayland" if str(environ.get("XDG_SESSION_TYPE", "")).lower() == "wayland" else "x11"


def tool_name(tid, session="x11"):
    tool = TOOLS[tid]
    if session == "wayland" and tool.get("name_wayland"):
        return tool["name_wayland"]
    return tool.get("name") or tid


def packages_for(tid, family, session="x11"):
    """Package names from our table, [] for an unknown family."""
    tool = TOOLS[tid]
    table = tool.get("packages_wayland") if session == "wayland" and tool.get("packages_wayland") else tool["packages"]
    return list(table.get(family) or [])


def command_text(packages, family, immutable=False):
    """The command a person can copy, or None (unknown family, nothing to do)."""
    if not packages or family not in FAMILIES:
        return None
    pk = " ".join(shlex.quote(p) for p in packages)
    if immutable and family == "fedora":
        return "rpm-ostree install " + pk
    if immutable and family == "opensuse":
        return "sudo transactional-update pkg install " + pk
    return _COMMAND_TEXT[family] + " " + pk


def install_argv(packages, family, which):
    """[pkexec, package manager, its install words, packages...] or None."""
    if family not in _PACKAGE_MANAGERS or not packages:
        return None
    pkexec = which("pkexec")
    if not pkexec:
        return None
    names, words = _PACKAGE_MANAGERS[family]
    pm = next((p for p in (which(n) for n in names) if p), None)
    if not pm:
        return None
    return [pkexec, pm] + list(words) + list(packages)


# ── udev ─────────────────────────────────────────────────────────────────────

UDEV_SCRIPT = ("set -e; install -D -m 0644 -o root -g root {src} {dst}; "
               "udevadm control --reload-rules; udevadm trigger")

UINPUT_RULE = 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"'
UINPUT_SCRIPT = ("set -e; "
                 "printf '%s\\n' '" + UINPUT_RULE + "' > /etc/udev/rules.d/80-basecamp-uinput.rules; "
                 "chmod 0644 /etc/udev/rules.d/80-basecamp-uinput.rules; "
                 "printf 'uinput\\n' > /etc/modules-load.d/basecamp-uinput.conf; "
                 "chmod 0644 /etc/modules-load.d/basecamp-uinput.conf; "
                 "modprobe uinput || true; "
                 "udevadm control --reload-rules; "
                 "udevadm trigger --subsystem-match=misc --sysname-match=uinput")
DAEMON_UNIT = "basecamp-ydotoold.service"
_SAFE_PATH = re.compile(r"/[A-Za-z0-9._/+-]+")


def udev_script(src, dst=UDEV_DEST):
    """The fixed script that installs the rule at `src` as `dst`."""
    return UDEV_SCRIPT.format(src=shlex.quote(src), dst=shlex.quote(dst))


def rule_lines(text):
    """The lines of a rules file that do something (no comments, no blanks),
    with runs of blanks made one."""
    out = []
    for line in str(text or "").splitlines():
        line = " ".join(line.split())
        if line and not line.startswith("#"):
            out.append(line)
    return out


def udev_status(bundled_text, dirs=RULES_DIRS):
    """{"status": "current" | "outdated" | "missing", "found": [paths],
    "current": path or None}. Any *mountain*.rules counts as found; it is
    current when it holds every line of the bundled rules."""
    want = rule_lines(bundled_text)
    found, current = [], None
    for d in dirs:
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for name in names:
            if not name.endswith(".rules") or "mountain" not in name.lower():
                continue
            path = os.path.join(d, name)
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    have = set(rule_lines(f.read()))
            except OSError:
                continue
            found.append(path)
            if current is None and want and all(line in have for line in want):
                current = path
    status = "current" if current else ("outdated" if found else "missing")
    return {"status": status, "found": found, "current": current}


def mountain_plugged(usb_root=USB_ROOT):
    """True when a device with Mountain's vendor id is on the USB bus."""
    for path in glob.glob(os.path.join(usb_root, "*", "idVendor")):
        try:
            with open(path) as f:
                if f.read().strip().lower() == MOUNTAIN_VID:
                    return True
        except OSError:
            continue
    return False


# ── What the configuration uses ──────────────────────────────────────────────

_MAX_BYTES = 2 * 1024 * 1024
_MAX_FILES = 400
_MAX_DEPTH = 12
_CONFIG_FILES = ("buttons.json", "macropad_actions.json", "displaypad_actions.json",
                 "displaypad_pages.json", "macros.json", "everest_max_dock.json",
                 "everest_max_keybindings.json")
_MACRO_INPUT_STEPS = ("key_down", "key_up", "key_tap", "mouse_click", "mouse_move",
                      "mouse_path", "mouse_scroll")
_NO_VALUE_TYPES = ("now_playing", "spotify")


def _read_json(path):
    try:
        if os.path.getsize(path) > _MAX_BYTES:
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return None


def feature_of(type_id, value):
    """The feature a key action or macro step of this type and value is, or None."""
    t = str(type_id or "")
    v = value.strip() if isinstance(value, str) else ""
    if not v and t not in _NO_VALUE_TYPES:
        return None
    if t == "keypress":
        return "keypress"
    if t == "text":
        return "text"
    if t in _MACRO_INPUT_STEPS:
        return "macro"
    if t in ("url", "folder"):
        return "open"
    if t == "openrgb":
        return "openrgb"
    if t == "os" and v == "explorer":
        return "open"
    if t in _NO_VALUE_TYPES:
        return t
    if t == "status":
        kind = v
        if v.startswith("{"):
            try:
                kind = str((json.loads(v) or {}).get("kind") or "")
            except (ValueError, AttributeError):
                kind = ""
        if kind in ("mic_mute", "speaker_mute"):
            return "status_audio"
        if kind in ("caps_lock", "num_lock"):
            return "status_lock"
    return None


def _walk(obj, uses, depth=0):
    if depth > _MAX_DEPTH:
        return
    if isinstance(obj, dict):
        t = obj.get("type")
        if not isinstance(t, str):
            t = obj.get("function")
        if isinstance(t, str):
            v = obj.get("action")
            if not isinstance(v, str):
                v = obj.get("value")
            f = feature_of(t, v)
            if f:
                uses.add(f)
            if t == "set_key" and isinstance(v, str) and v.strip().startswith("{"):
                try:
                    _walk(json.loads(v), uses, depth + 1)
                except ValueError:
                    pass
        for val in obj.values():
            if isinstance(val, (dict, list)):
                _walk(val, uses, depth + 1)
    elif isinstance(obj, list):
        for val in obj:
            if isinstance(val, (dict, list)):
                _walk(val, uses, depth + 1)


def scan_uses(config_dir):
    """The features the user's live configuration uses: a set of FEATURES
    ids. Reads the key, macro and pad files; a broken file is skipped."""
    uses = set()
    paths = [os.path.join(config_dir, n) for n in _CONFIG_FILES]
    paths += sorted(glob.glob(os.path.join(config_dir, "displaypad_pages", "*.json")))
    paths += sorted(glob.glob(os.path.join(config_dir, "virtual_pads", "*", "pad.json")))
    for path in paths[:_MAX_FILES]:
        data = _read_json(path)
        if data is not None:
            try:
                _walk(data, uses)
            except RecursionError:
                pass
    if "now_playing" in uses:
        disabled = _read_json(os.path.join(config_dir, "plugins_disabled.json"))
        if isinstance(disabled, list) and "now_playing" in disabled:
            uses.discard("now_playing")
    sl = _read_json(os.path.join(config_dir, "session_lighting.json"))
    if isinstance(sl, dict) and sl.get("enabled") is True:
        lock = sl.get("lock") if isinstance(sl.get("lock"), dict) else {}
        if lock.get("mode", "dim") != "nothing":
            uses.add("lock_screen")
    if isinstance(sl, dict) and sl.get("enabled") is True:
        dev = sl.get("devices") if isinstance(sl.get("devices"), dict) else {}
        if dev.get("openrgb") is True:
            uses.add("openrgb")
    fx = _read_json(os.path.join(config_dir, "lighting_effects.json"))
    if isinstance(fx, dict) and fx.get("enabled") is not False:
        music = fx.get("music") if isinstance(fx.get("music"), dict) else {}
        notify = fx.get("notify") if isinstance(fx.get("notify"), dict) else {}
        if music.get("enabled") is True:
            uses.add("music_lighting")
        if music.get("enabled") is True or notify.get("enabled") is True:
            uses.add("lock_screen")
    pw = _read_json(os.path.join(config_dir, "displaypad_power.json"))
    if isinstance(pw, dict) and isinstance(pw.get("lock"), dict):
        if pw["lock"].get("mode") not in (None, "", "none"):
            uses.add("lock_screen")
    return uses


def macro_needs_input(config_dir, macro_id):
    """True when the macro has a key, text or mouse step (or cannot be read)."""
    data = _read_json(os.path.join(config_dir, "macros.json"))
    try:
        steps = data["macros"][macro_id]["actions"]
    except (TypeError, KeyError):
        return False
    return any(isinstance(s, dict) and (s.get("type") in _MACRO_INPUT_STEPS or s.get("type") == "text")
               for s in steps)


# ── Dismissed hints ──────────────────────────────────────────────────────────

class DismissStore:
    """"Später" and "Nicht mehr fragen", per tool, in CONFIG_DIR/system_check.json.

    later: not again for 7 days, unless a feature needs the tool that did not
    need it when the person said later. never: not again until reset().
    """

    def __init__(self, path, clock=time.time):
        self.path = path
        self._clock = clock
        self._lock = threading.Lock()

    def _load(self):
        data = _read_json(self.path)
        d = data.get("dismissed") if isinstance(data, dict) else None
        return d if isinstance(d, dict) else {}

    def _save(self, dismissed):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"dismissed": dismissed}, f, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            log.warning("could not save %s", self.path)

    def dismiss(self, tools, mode, features=None):
        if mode not in ("later", "never"):
            raise ValueError("mode must be later or never")
        features = features or {}
        with self._lock:
            d = self._load()
            now = self._clock()
            for tid in tools:
                d[tid] = {"mode": mode, "since": now,
                          "until": now + LATER_SECONDS if mode == "later" else None,
                          "features": sorted(set(features.get(tid) or []))}
            self._save(d)

    def mode(self, tid):
        rec = self._load().get(tid)
        return rec.get("mode") if isinstance(rec, dict) and rec.get("mode") in ("later", "never") else None

    def blocked(self, tid, features=()):
        """True when the start window must not ask for `tid` now."""
        rec = self._load().get(tid)
        if not isinstance(rec, dict):
            return False
        if rec.get("mode") == "never":
            return True
        if rec.get("mode") != "later":
            return False
        try:
            until = float(rec.get("until") or 0)
        except (TypeError, ValueError):
            until = 0
        if self._clock() >= until:
            return False
        known = set(rec.get("features") or [])
        return set(features or ()) <= known

    def reset(self):
        with self._lock:
            self._save({})


# ── The probe ────────────────────────────────────────────────────────────────

class SystemCheck:
    """Looks at this machine. Every path and lookup can be replaced (tests)."""

    def __init__(self, config_dir, environ=None, which=None, os_release="/etc/os-release",
                 ostree_flag="/run/ostree-booted", rules_dirs=RULES_DIRS, usb_root=USB_ROOT,
                 bundled_rules=None, tmp_dir="/tmp", openrgb_probe=None,
                 mountain_probe=None, hid_probe=None, webview2_probe=None,
                 packages_probe=None, mountain_service_probe=None):
        self.config_dir = config_dir
        self.environ = os.environ if environ is None else environ
        self._which = which
        self.os_release_path = os_release
        self.ostree_flag = ostree_flag
        self.rules_dirs = tuple(rules_dirs)
        self.usb_root = usb_root
        self.bundled_rules = bundled_rules if bundled_rules is not None else _bundled_rules()
        self.tmp_dir = tmp_dir
        self._openrgb_probe = openrgb_probe
        self._mountain_probe = mountain_probe
        self._hid_probe = hid_probe
        self._webview2_probe = webview2_probe
        self._packages_probe = packages_probe
        self._mountain_service_probe = mountain_service_probe

    # Windows (core/platform/winsys.py); asked only where the system's checks list them.
    def mountain(self):
        """The names of Mountain Base Camp's services and processes that run."""
        from core.platform import winsys
        try:
            return list((self._mountain_probe or winsys.mountain_services)())
        except Exception:
            log.exception("looking for Mountain's service failed")
            return []

    def mountain_service(self):
        """{"installed", "status", "start_type"} of Mountain's service."""
        from core.platform import mountain_win
        try:
            return dict((self._mountain_service_probe or mountain_win.service_state)())
        except Exception:
            log.exception("reading Mountain's service failed")
            return {"installed": False, "status": None, "start_type": None}

    def hid_ok(self):
        """True when the device library (a `hid` module) is usable."""
        from core.platform import winsys
        try:
            return bool((self._hid_probe or winsys.hid_module_ok)())
        except Exception:
            return False

    def webview2(self):
        """The WebView2 runtime's version, or None."""
        from core.platform import winsys
        try:
            return (self._webview2_probe or winsys.webview2_version)()
        except Exception:
            return None

    def win_packages(self):
        """The Windows function groups whose Python packages are missing."""
        from core.platform import winsys
        try:
            return list((self._packages_probe or winsys.missing_packages)())
        except Exception:
            return []

    def openrgb_server(self):
        """{"host", "port", "reachable"}: is OpenRGB's SDK server there (a
        connection, 1 s at most)."""
        from core.openrgb import config as orgb_config
        from core.openrgb.client import probe
        cfg = orgb_config.load(self.config_dir)
        try:
            reachable = bool((self._openrgb_probe or probe)(cfg["host"], cfg["port"]))
        except Exception:
            reachable = False
        return {"host": cfg["host"], "port": cfg["port"], "reachable": reachable}

    def which(self, name):
        if self._which is not None:
            return self._which(name)
        return shutil.which(name, path=self.environ.get("PATH"))

    def distro(self):
        try:
            with open(self.os_release_path, encoding="utf-8", errors="replace") as f:
                osr = parse_os_release(f.read())
        except OSError:
            osr = {}
        return {"id": osr.get("ID", ""), "name": osr.get("PRETTY_NAME") or osr.get("NAME") or "",
                "family": family_of(osr),
                "immutable": is_immutable(osr, os.path.exists(self.ostree_flag))}

    def session(self):
        return detect_session(self.environ)

    def tool_path(self, tid):
        for b in TOOLS[tid]["binaries"]:
            p = self.which(b)
            if p:
                return p
        return None

    def uses(self):
        try:
            return scan_uses(self.config_dir)
        except Exception:
            log.exception("reading the configuration for the system check failed")
            return set()

    def bundled_text(self):
        try:
            with open(self.bundled_rules, encoding="utf-8") as f:
                return f.read()
        except (OSError, TypeError):
            return None

    def udev(self):
        text = self.bundled_text()
        out = udev_status(text or "", self.rules_dirs)
        out["bundled"] = text is not None
        # Only /usr/lib (a package's) is outdated: ours goes to /etc and wins there.
        etc = self.rules_dirs[0] if self.rules_dirs else "/etc/udev/rules.d"
        in_etc = [p for p in out["found"] if os.path.dirname(p) == etc]
        out["shadow_package"] = out["status"] == "outdated" and not in_etc
        out["dest"] = UDEV_DEST
        return out

    def plugged(self):
        return mountain_plugged(self.usb_root)

    def ydotool_socket(self):
        cands = []
        if self.environ.get("YDOTOOL_SOCKET"):
            cands.append(self.environ["YDOTOOL_SOCKET"])
        if self.environ.get("XDG_RUNTIME_DIR"):
            cands.append(os.path.join(self.environ["XDG_RUNTIME_DIR"], ".ydotool_socket"))
        cands.append(os.path.join(self.tmp_dir, ".ydotool_socket"))
        return next((c for c in cands if os.path.exists(c)), None)

    def daemon(self, family=None):
        """The ydotoold step: relevant when ydotool is the input tool."""
        ydotool = self.which("ydotool")
        relevant = bool(ydotool) and not self.which("xdotool")
        binary = self.which("ydotoold")
        return {"relevant": relevant, "ydotool": bool(ydotool), "binary": bool(binary),
                "running": bool(self.ydotool_socket()) if ydotool else False,
                "packages": list(DAEMON_PACKAGES.get(family) or []),
                "command": command_text(DAEMON_PACKAGES.get(family) or [], family)}


def _bundled_rules():
    """The 99-mountain.rules we ship: beside core/ (source, overlay), else in
    the PyInstaller bundle."""
    import sys
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(here, "99-mountain.rules")
    if os.path.exists(path) or not getattr(sys, "frozen", False):
        return path
    return os.path.join(getattr(sys, "_MEIPASS", here), "99-mountain.rules")


def _need_tools(need):
    return need if isinstance(need, tuple) else (need,)


def missing_for(feature, present):
    """The tools a feature lacks, given {tool: bool}: for a "one of" need, its
    first tool when all of them are missing."""
    out = []
    for need in FEATURES.get(feature, ()):
        group = _need_tools(need)
        if not any(present.get(t) for t in group):
            out.append(group[0])
    return out


def needed_by(tid, uses, present):
    """The features in `uses` that use `tid`: when it is missing, those that
    lack it; when it is there, those that use it."""
    out = []
    for f in FEATURE_ORDER:
        if f not in uses:
            continue
        for need in FEATURES[f]:
            group = _need_tools(need)
            if tid not in group:
                continue
            if present.get(tid):
                out.append(f)
            elif not any(present.get(t) for t in group) and group[0] == tid:
                out.append(f)
            break
    return out


# ── The service ──────────────────────────────────────────────────────────────

def _run(argv, timeout, env=None):
    """(returncode, output) of a command; raises subprocess.TimeoutExpired."""
    from core.platform.launcher import clean_child_env
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                       env=env or clean_child_env())
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def _spawn(fn, *args):
    t = threading.Thread(target=fn, args=args, daemon=True, name="system-check")
    t.start()
    return t


class SystemCheckService(Service):
    name = "system"

    def __init__(self, app, config_dir, checker=None, runner=None, spawn=None, demo=False,
                 clock=time.time, registry_state=None, system=None, mountain=None):
        super().__init__(app)
        self.config_dir = config_dir
        self.checker = checker or SystemCheck(config_dir)
        self._runner = runner or _run
        self._spawn = spawn or _spawn
        self.demo = demo
        self.store = DismissStore(os.path.join(config_dir, STATE_FILE), clock=clock)
        self._registry_state = registry_state
        # Stopping and giving back Mountain's Base Camp: (action) -> result
        # (core/platform/mountain_win.run); tests pass a fake.
        self._mountain = mountain
        # What is checked here and what is not there yet (core/platform/syscheck_items.py);
        # `system` ("linux", "windows") picks another system's list (tests).
        self.system = system or syscheck_items.system()
        self.items = tuple(syscheck_items.checks(self.system))
        self.later = tuple(syscheck_items.later_features(self.system))
        self._prompted = False
        self._noted = set()
        self._job = None
        self._lock = threading.Lock()

    # ── wiring ────────────────────────────────────────────────────────────
    def start(self):
        macros = self.app.service("macros")
        actions = getattr(macros, "actions", None)
        if actions is not None and hasattr(actions, "set_tool_check"):
            actions.set_tool_check(self.note_action)
        keys = self.app.service("statuskeys")
        if keys is not None:
            keys.tool_check = lambda kind: self.note_action("status", kind)

    def commands(self):
        return {
            "check": self.check,
            "install": self.install,
            "install_udev_rule": self.install_udev_rule,
            "setup_daemon": self.setup_daemon,
            "dismiss": self.dismiss,
            "reset_dismissed": self.reset_dismissed,
            "mountain_stop": self.mountain_stop,
            "mountain_restore": self.mountain_restore,
        }

    # ── the report ────────────────────────────────────────────────────────
    def _devices_need_rule(self):
        state = None
        if self._registry_state is not None:
            state = self._registry_state()
        else:
            reg = self.app.service("devices")
            if reg is not None:
                try:
                    state = reg.state()
                except Exception:
                    state = None
        if isinstance(state, dict) and state.get("denied"):
            return True
        return self.checker.plugged()

    def _report(self):
        if "tools" not in self.items:
            return self._system_report()
        c = self.checker
        distro = c.distro()
        session = c.session()
        fam, imm = distro["family"], distro["immutable"]
        pkexec = bool(c.which("pkexec"))
        uses = c.uses()
        paths = {tid: c.tool_path(tid) for tid in TOOL_ORDER}
        present = {tid: bool(p) for tid, p in paths.items()}
        # Probed when used, or when the program is missing (a Flatpak install has none).
        server = c.openrgb_server() if ("openrgb" in uses or not paths["openrgb"]) else None
        orgb_missing = None
        if server is not None:
            if server["reachable"]:
                present["openrgb"] = True
            else:
                present["openrgb"] = False
                orgb_missing = "server" if paths["openrgb"] else "binary"
        elif not present["openrgb"]:
            orgb_missing = "binary"
        tools = []
        for tid in TOOL_ORDER:
            pk = packages_for(tid, fam, session)
            argv = install_argv(pk, fam, c.which) if not imm else None
            tools.append({
                "id": tid, "name": tool_name(tid, session), "binaries": list(TOOLS[tid]["binaries"]),
                "present": present[tid], "path": paths[tid],
                "features": [f for f in FEATURE_ORDER
                             if any(tid in _need_tools(n) for n in FEATURES[f])],
                "needed_by": needed_by(tid, uses, present),
                "packages": pk, "command": command_text(pk, fam, imm),
                "can_install": bool(argv) and not present[tid] and (tid != "openrgb" or orgb_missing == "binary"),
                "dismissed": self.store.mode(tid)})
            if tid == "openrgb":
                row = tools[-1]
                row["server"] = server
                row["missing_what"] = orgb_missing if not present[tid] else None
                row["hint"] = ("get" if not present[tid] and orgb_missing == "binary" and not pk
                               else "server" if orgb_missing == "server" else None)
                # Nothing to install, or only to switch on: not worth the start window.
                row["no_prompt"] = row["missing_what"] == "server" or not pk
        udev = c.udev()
        udev["needed"] = udev["status"] != "current" and self._devices_need_rule()
        udev["dismissed"] = self.store.mode(UDEV_ID)
        udev["can_install"] = pkexec and udev["bundled"]
        udev["command"] = ("sudo install -D -m 0644 99-mountain.rules %s && sudo udevadm control "
                           "--reload-rules && sudo udevadm trigger" % UDEV_DEST)
        daemon = c.daemon(fam)
        daemon["can_setup"] = pkexec and daemon["binary"] and daemon["ydotool"]
        missing_features = {f: missing_for(f, present) for f in FEATURE_ORDER}
        return {"distro": distro, "session": session, "pkexec": pkexec,
                "can_install": pkexec and fam is not None and not imm,
                "tools": tools, "services": self._services(),
                "udev": udev, "daemon": daemon, "uses": sorted(uses),
                "missing": {f: m for f, m in missing_features.items() if m},
                "job": dict(self._job) if self._job else None}

    def _system_report(self):
        """The report of a system without the programs, udev and daemon checks
        (Windows): its own checks and the functions that come later."""
        c = self.checker
        uses = c.uses()
        later = [f for f in FEATURE_ORDER if f in self.later]
        report = {"distro": {"id": self.system, "name": syscheck_items.system_name(self.system),
                             "family": None, "immutable": False},
                  "session": None, "pkexec": False, "can_install": False,
                  "tools": [], "services": self._services(), "uses": sorted(uses),
                  "later": later, "later_used": [f for f in later if f in uses],
                  "missing": {f: [LATER_ID] for f in later}}
        if HID_ID in self.items:
            ok = c.hid_ok()
            report[HID_ID] = {"ok": ok, "notice": not ok, "dismissed": self.store.mode(HID_ID)}
        if "webview2" in self.items:
            report["webview2"] = {"version": c.webview2()}
        if "winpkgs" in self.items:
            lost = c.win_packages()
            if lost:                 # shown only when something is missing; no start window
                report["winpkgs"] = {"missing": lost}
        if MOUNTAIN_ID in self.items:
            running = c.mountain()
            service = c.mountain_service()
            report[MOUNTAIN_ID] = {"running": running, "notice": bool(running),
                                   "dismissed": self.store.mode(MOUNTAIN_ID),
                                   "service": service, "can_stop": bool(running),
                                   "can_restore": bool(service.get("installed"))
                                   and service.get("start_type") != "automatic"}
        report["job"] = dict(self._job) if self._job else None
        return report

    def _services(self):
        """Programs reached over the network (see the module docstring)."""
        out = []
        comp = self.app.service("companion")
        if comp is not None:
            needed = comp.needed()
            present = None
            if needed:
                try:
                    present = bool(comp.reachable())
                except Exception:
                    present = False
            out.append({"id": "companion", "name": "Companion", "needed": needed,
                        "present": present, "hint": "sys_companion_hint"})
        ha = self.app.service("homeassistant")
        if ha is not None and ha.needed():
            try:
                present = bool(ha.reachable())
            except Exception:
                present = False
            out.append({"id": "homeassistant", "name": "Home Assistant (MQTT)", "needed": True,
                        "present": present, "hint": "sys_homeassistant_hint",
                        "for": "sys_homeassistant_for"})
        return out

    def _prompt(self, report):
        out = []
        for row in report["tools"]:
            if row.get("no_prompt"):
                continue
            if not row["present"] and row["needed_by"] and not self.store.blocked(row["id"], row["needed_by"]):
                out.append(row["id"])
        udev = report.get("udev")
        if udev and udev["needed"] and not self.store.blocked(UDEV_ID, ["devices"]):
            out.append(UDEV_ID)
        for nid in NOTICE_IDS:
            row = report.get(nid)
            if nid in self.items and row and row.get("notice") and not self.store.blocked(nid, ["devices"]):
                out.append(nid)
        return out

    def feature_on(self):
        """The feature "system_check" (core/features.py, on by default). Off:
        no start window and nothing said on a key press; the report is
        still there for Settings > System."""
        from core import features
        return features.is_on("system_check", self.app)

    def check(self, startup=False):
        report = self._report()
        prompt = []
        if startup and not self.demo and self.feature_on():
            with self._lock:
                if not self._prompted:
                    prompt = self._prompt(report)
                    if prompt:
                        self._prompted = True
        report["prompt"] = prompt
        return report

    def _changed(self):
        try:
            report = self._report()
        except Exception:
            log.exception("system check failed")
            return
        self.publish("changed", **report)

    # ── dismissing ────────────────────────────────────────────────────────
    def _ids(self, tools, allow_udev=True):
        if not isinstance(tools, (list, tuple)) or not tools:
            raise CommandError("tools must be a list of tool ids", code="bad_tools")
        out = []
        tools_here = "tools" in self.items
        udev_here = allow_udev and "udev" in self.items
        for tid in tools:
            ok = isinstance(tid, str) and ((tools_here and tid in TOOLS) or (udev_here and tid == UDEV_ID)
                                           or (tid in NOTICE_IDS and tid in self.items))
            if not ok:
                raise CommandError("unknown tool: %r" % (tid,), code="unknown_tool")
            if tid not in out:
                out.append(tid)
        return out

    def dismiss(self, tools, mode):
        ids = self._ids(tools)
        if mode not in ("later", "never"):
            raise CommandError("mode must be later or never", code="bad_mode")
        report = self._report()
        feats = {r["id"]: r["needed_by"] for r in report["tools"]}
        feats[UDEV_ID] = ["devices"]
        for nid in NOTICE_IDS:
            feats[nid] = ["devices"]
        self.store.dismiss(ids, mode, feats)
        return {"dismissed": ids, "mode": mode}

    def reset_dismissed(self):
        self.store.reset()
        self._changed()
        return {"reset": True}

    # ── key presses ───────────────────────────────────────────────────────
    def note_action(self, type_id, value=""):
        """A key ran an action: say once per tool and run when it lacks one."""
        if not self.feature_on():
            return
        try:
            feature = feature_of(type_id, value if isinstance(value, str) else "")
            if type_id == "macro" and value:
                if "macro" in self.later:
                    if not macro_needs_input(self.config_dir, value):
                        return
                elif "tools" not in self.items:
                    return          # no outside programs on this system (Windows sends keys itself)
                elif self.checker.tool_path("input") or not macro_needs_input(self.config_dir, value):
                    return
                feature = "macro"
            if not feature or feature == "openrgb":
                return              # the key flashes with its own message; a server is not a program
            if feature in self.later:
                self._note_later(feature)
                return
            if "tools" not in self.items:
                return              # no outside programs on this system (Windows opens with os.startfile)
            groups = [_need_tools(n) for n in FEATURES[feature]]
            session = None
            for group in groups:
                if group[0] in self._noted:
                    continue
                if any(self.checker.tool_path(t) for t in group):
                    continue
                self._noted.add(group[0])
                session = session or self.checker.session()
                self.publish("tool_missing", tool=group[0], name=tool_name(group[0], session),
                             feature=feature)
        except Exception:
            log.exception("system check of a key press failed")

    def _note_later(self, feature):
        """A key of a function that is not there yet on this system: once per run."""
        key = LATER_ID + ":" + feature
        if key in self._noted:
            return
        self._noted.add(key)
        self.publish("tool_missing", tool=LATER_ID, name=feature, feature=feature, later=True)

    # ── installing ────────────────────────────────────────────────────────
    def _only_with(self, item):
        """Refuses a command of a check this system does not have."""
        if item not in self.items:
            raise CommandError("nothing is installed from here on this system", code="unsupported")

    def _start_job(self, kind, tools, steps, cleanup=None):
        """steps: [(argv, timeout)] run one after the other; a user step is
        a callable instead of argv. A callable that returns (state, code,
        message) with a state other than "done" ends the job with it."""
        with self._lock:
            if self._job and self._job.get("state") == "running":
                raise CommandError("an installation is running", code="busy")
            job = {"id": uuid.uuid4().hex[:8], "kind": kind, "tools": list(tools),
                   "state": "running", "code": None, "message": ""}
            self._job = job
        self.publish("job", **job)
        self._spawn(self._run_job, job, steps, cleanup)
        return {"job": job["id"], "kind": kind}

    def _run_job(self, job, steps, cleanup):
        state, code, message = "done", None, ""
        try:
            for step in steps:
                if callable(step):
                    res = step()
                    if res and res[0] != "done":
                        state, code, message = res
                        break
                    continue
                argv, timeout = step
                try:
                    rc, out = self._runner(list(argv), timeout)
                except subprocess.TimeoutExpired:
                    state, code = "failed", "timeout"
                    break
                except OSError as e:
                    state, code, message = "failed", "not_started", str(e)
                    break
                if rc == 0:
                    continue
                if argv and os.path.basename(argv[0]) == "pkexec" and rc in (126, 127):
                    state, code = "cancelled", "not_authorized"
                else:
                    state, code = "failed", "exit_%d" % rc
                    message = (out or "").strip()[-400:]
                break
        except Exception as e:
            log.exception("system job %s failed", job["kind"])
            state, code, message = "failed", "error", str(e)
        finally:
            if cleanup:
                try:
                    cleanup()
                except Exception:
                    pass
        with self._lock:
            job.update(state=state, code=code, message=message)
        self.publish("job", **job)
        self._changed()

    def _install_steps(self, ids):
        """[(argv, timeout)] for the tools in `ids` that are missing; raises
        CommandError when this system cannot install them."""
        c = self.checker
        distro = c.distro()
        fam, imm = distro["family"], distro["immutable"]
        session = c.session()
        missing = [tid for tid in ids if not c.tool_path(tid)]
        if not missing:
            return [], []
        packages = []
        for tid in missing:
            for p in packages_for(tid, fam, session):
                if p not in packages:
                    packages.append(p)
        command = command_text(packages, fam, imm)
        if imm:
            raise CommandError("this system is immutable: install with the command shown",
                               code="immutable", command=command)
        if fam is None:
            raise CommandError("unknown distribution", code="unknown_distro")
        if not packages:
            raise CommandError("there is no package for this system: see the hint", code="no_package")
        if not c.which("pkexec"):
            raise CommandError("pkexec is not installed", code="no_pkexec", command=command)
        argv = install_argv(packages, fam, c.which)
        if not argv:
            raise CommandError("no package manager found", code="no_package_manager",
                               command=command)
        return [(argv, INSTALL_TIMEOUT_S)], missing

    def install(self, tools):
        self._only_with("tools")
        ids = self._ids(tools)
        tool_ids = [t for t in ids if t in TOOLS]
        steps, missing = self._install_steps(tool_ids) if tool_ids else ([], [])
        cleanup = None
        if UDEV_ID in ids:
            udev_steps, cleanup = self._udev_steps()
            steps += udev_steps
            missing.append(UDEV_ID)
        if not steps:
            return {"job": None, "nothing": True}
        return self._start_job("install", missing, steps, cleanup)

    def _udev_steps(self):
        src = self.checker.bundled_rules
        try:
            with open(src, "rb") as f:
                want = f.read()
        except (OSError, TypeError):
            raise CommandError("the bundled udev rules are missing", code="no_rules")
        pkexec = self.checker.which("pkexec")
        if not pkexec:
            raise CommandError("pkexec is not installed", code="no_pkexec")
        tmpdir = tempfile.mkdtemp(prefix="basecamp-udev-")
        tmp = os.path.join(tmpdir, "99-mountain.rules")
        try:
            shutil.copyfile(src, tmp)
            with open(tmp, "rb") as f:
                same = f.read() == want
            os.chmod(tmp, 0o644)
            os.chmod(tmpdir, 0o755)
        except OSError as e:
            shutil.rmtree(tmpdir, ignore_errors=True)
            raise CommandError("could not copy the rules: %s" % e, code="copy_failed")
        if not same:
            shutil.rmtree(tmpdir, ignore_errors=True)
            raise CommandError("the copy of the rules differs", code="copy_failed")
        argv = [pkexec, "/bin/sh", "-c", udev_script(tmp, UDEV_DEST)]
        return [(argv, PKEXEC_TIMEOUT_S)], (lambda: shutil.rmtree(tmpdir, ignore_errors=True))

    def install_udev_rule(self):
        self._only_with("udev")
        steps, cleanup = self._udev_steps()
        return self._start_job("udev", [UDEV_ID], steps, cleanup)

    def _unit_path(self):
        home = self.checker.environ.get("HOME") or os.path.expanduser("~")
        return os.path.join(home, ".config", "systemd", "user", DAEMON_UNIT)

    def setup_daemon(self):
        """ydotoold as a user service, with /dev/uinput for the logged-in
        user (one password prompt). Only on a request of its own."""
        self._only_with("daemon")
        c = self.checker
        fam = c.distro()["family"]
        if not c.which("ydotool"):
            raise CommandError("ydotool is not installed", code="no_ydotool")
        daemon = c.which("ydotoold")
        if not daemon:
            raise CommandError("ydotoold is not installed", code="no_daemon",
                               command=command_text(DAEMON_PACKAGES.get(fam) or [], fam))
        if not _SAFE_PATH.fullmatch(daemon):
            raise CommandError("unusual path of ydotoold", code="bad_path")
        pkexec = c.which("pkexec")
        if not pkexec:
            raise CommandError("pkexec is not installed", code="no_pkexec")
        systemctl = c.which("systemctl") or "systemctl"
        unit = self._unit_path()

        def write_unit():
            os.makedirs(os.path.dirname(unit), exist_ok=True)
            with open(unit, "w", encoding="utf-8") as f:
                f.write("[Unit]\nDescription=ydotool daemon for %s (key presses on Wayland)\n\n"
                        "[Service]\nExecStart=%s\nRestart=on-failure\n\n"
                        "[Install]\nWantedBy=default.target\n" % (brand.NAME, daemon))

        steps = [([pkexec, "/bin/sh", "-c", UINPUT_SCRIPT], PKEXEC_TIMEOUT_S),
                 write_unit,
                 ([systemctl, "--user", "daemon-reload"], 30),
                 ([systemctl, "--user", "enable", "--now", DAEMON_UNIT], 30)]
        return self._start_job("daemon", ["input"], steps)

    # ── Mountain's Base Camp (Windows) ────────────────────────────────────
    def _mountain_job(self, kind, action):
        self._only_with(MOUNTAIN_ID)
        if self.demo:
            raise CommandError("not in the demo", code="demo")
        run = self._mountain
        if run is None:
            from core.platform import mountain_win
            run = mountain_win.run

        def step():
            res = run(action) or {}
            return res.get("state") or "failed", res.get("code"), res.get("message") or ""
        return self._start_job(kind, [MOUNTAIN_ID], [step])

    def mountain_stop(self):
        """Stops Mountain's service and processes and sets the service to
        Manual (an elevated helper: the UAC prompt)."""
        return self._mountain_job("mountain_stop", "stop")

    def mountain_restore(self):
        """Mountain's service back to Automatic, and started (UAC prompt)."""
        return self._mountain_job("mountain_restore", "restore")


def make_service(app, config_dir=None, **kw):
    if config_dir is None:
        from shared.config import CONFIG_DIR
        config_dir = CONFIG_DIR
    return SystemCheckService(app, config_dir, **kw)
