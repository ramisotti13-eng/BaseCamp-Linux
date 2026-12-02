"""Window operations for the "Window" key: next monitor, maximise / restore,
snap left or right, minimise, close, and a screenshot of a region.

    ops().state()        # {"backend": "kwin", "ops": {op: None | reason}}
    ops().do("snap_left")

Backends on Linux:
- kwin: a one-line KWin script that calls a `workspace.slotWindow...` slot,
  loaded and run through org.kde.KWin on the session bus (our own D-Bus
  client, core/platform/dbus_client.py).
- gnome: the shortcut the user has set for the operation (read with
  gsettings) typed through ydotool on Wayland or xdotool on X11.
- other: only "close", as Alt+F4, where an input tool exists.
On Windows window_ops_win.WinWindowOps does the same with Win32 calls.

The screenshot is the desktop portal's interactive Screenshot (the desktop
draws the region picker); a cancelled picker is not an error. The file ends
up in <Pictures>/Screenshots/Screenshot_YYYYMMDD_HHMMSS.png.

Every failure is a WindowOpError whose `code` is a reason the form can show
(wk_why_<code>); nothing here logs a window title.
"""
import ast
import logging
import os
import shutil
import subprocess
import time
import urllib.parse

from core.platform import IS_WINDOWS

log = logging.getLogger("basecamp.core.window_ops")

WINDOW_OPS = ("next_monitor", "maximize", "minimize", "close", "snap_left", "snap_right", "screenshot")
REASONS = ("no_dbus", "kwin_failed", "no_shortcut", "no_input_tool", "desktop_unsupported",
           "no_portal", "portal_failed", "no_window", "win32_failed")

KWIN_SLOTS = {"next_monitor": "slotWindowToNextScreen", "maximize": "slotWindowMaximize",
              "minimize": "slotWindowMinimize", "close": "slotWindowClose",
              "snap_left": "slotWindowQuickTileLeft", "snap_right": "slotWindowQuickTileRight"}
GNOME_KEYS = {"next_monitor": ("org.gnome.desktop.wm.keybindings", "move-to-monitor-right"),
              "maximize": ("org.gnome.desktop.wm.keybindings", "toggle-maximized"),
              "minimize": ("org.gnome.desktop.wm.keybindings", "minimize"),
              "close": ("org.gnome.desktop.wm.keybindings", "close"),
              "snap_left": ("org.gnome.mutter.keybindings", "toggle-tiled-left"),
              "snap_right": ("org.gnome.mutter.keybindings", "toggle-tiled-right")}

KWIN_DEST = "org.kde.KWin"
SCREENSHOT_IFACE = "org.freedesktop.portal.Screenshot"
SCREENSHOT_TIMEOUT_S = 120.0
STATE_CACHE_S = 30.0
GSETTINGS_TIMEOUT_S = 2.5

_MODIFIERS = {"super": "win", "mod4": "win", "shift": "shift", "primary": "ctrl", "control": "ctrl",
              "ctrl": "ctrl", "alt": "alt", "mod1": "alt"}
_KEY_ALIASES = {"page_up": "prior", "page_down": "next"}
_NO_BUS = ("org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner",
           "org.freedesktop.DBus.Error.UnknownMethod", "org.freedesktop.DBus.Error.UnknownObject",
           "org.freedesktop.DBus.Error.UnknownInterface", "org.freedesktop.DBus.Error.UnknownProperty")


class WindowOpError(Exception):
    """An operation could not be done; `code` is one of REASONS."""

    def __init__(self, code, detail=""):
        super().__init__(code if not detail else "%s: %s" % (code, detail))
        self.code = code


def on_windows():
    """Whether this is Windows (for the services that pick a capture or window backend)."""
    return IS_WINDOWS


# ── Which desktop ────────────────────────────────────────────────────────────

def detect(environ=None, has_owner=None):
    """"kwin", "gnome" or "other" ("win32" on Windows). `has_owner(name)` tells
    whether a bus name has an owner (KWin on a desktop that does not say KDE)."""
    if IS_WINDOWS:
        return "win32"
    env = os.environ if environ is None else environ
    names = [d.strip().lower() for d in env.get("XDG_CURRENT_DESKTOP", "").split(":") if d.strip()]
    if "gnome" in names:
        return "gnome"
    if "kde" in names:
        return "kwin"
    if has_owner is not None:
        try:
            if has_owner(KWIN_DEST):
                return "kwin"
        except Exception:
            pass
    return "other"


def accel_to_combo(accel):
    """"<Super><Shift>Right" -> "win+shift+right"; None when empty or a key we
    do not know."""
    from core.platform import input as _input
    accel = (accel or "").strip()
    mods = []
    while accel.startswith("<"):
        end = accel.find(">")
        if end < 0:
            return None
        mod = _MODIFIERS.get(accel[1:end].lower())
        if mod is None:
            return None
        mods.append(mod)
        accel = accel[end + 1:]
    if not accel:
        return None
    key = accel.lower()
    key = _KEY_ALIASES.get(key, key)
    friendly = _input.KEYSYM_TO_FRIENDLY.get(key)
    if friendly is None or friendly.startswith("media_") or friendly.startswith("volume_"):
        return None
    return "+".join(mods + [friendly])


def _child_env():
    from core.platform import launcher
    env = launcher.clean_child_env()
    env["LC_ALL"] = "C"
    return env


def gnome_binding(op, run=subprocess.run):
    """The first binding of the operation as a combo ("alt+f10"), or None."""
    schema, key = GNOME_KEYS[op]
    try:
        r = run(["gsettings", "get", schema, key], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, env=_child_env(), timeout=GSETTINGS_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError):
        return None
    if getattr(r, "returncode", 1) != 0:
        return None
    out = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else str(r.stdout or "")
    out = out.strip()
    if out.startswith("@as"):
        out = out[3:].strip()
    try:
        accels = ast.literal_eval(out)
    except (ValueError, SyntaxError):
        return None
    if isinstance(accels, str):
        accels = [accels]
    for a in accels if isinstance(accels, (list, tuple)) else ():
        combo = accel_to_combo(str(a))
        if combo:
            return combo
    return None


# ── KWin ─────────────────────────────────────────────────────────────────────

def kwin_script(op):
    return "workspace.%s();\n" % KWIN_SLOTS[op]


def _write_script(script_dir, op):
    path = os.path.join(script_dir, "basecamp-window-%s.js" % op)
    text = kwin_script(op)
    try:
        with open(path, "r", encoding="utf-8") as f:
            if f.read() == text and (os.stat(path).st_mode & 0o777) == 0o600:
                return path
    except OSError:
        pass
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, text.encode("utf-8"))
    finally:
        os.close(fd)
    return path


def run_kwin(op, conn, script_dir):
    """Load the op's script into KWin, run it, unload it."""
    from core.platform import dbus_client as D
    path = _write_script(script_dir, op)
    name = "basecamp_window_%s" % op
    scripting = ("/Scripting", "org.kde.kwin.Scripting")
    try:
        try:
            if conn.call(KWIN_DEST, scripting[0], scripting[1], "isScriptLoaded", "s", [name])[0]:
                conn.call(KWIN_DEST, scripting[0], scripting[1], "unloadScript", "s", [name])
            ident = conn.call(KWIN_DEST, scripting[0], scripting[1], "loadScript", "ss", [path, name])[0]
            try:
                conn.call(KWIN_DEST, "/Scripting/Script%d" % ident, "org.kde.kwin.Script", "run")
            except D.DbusError as e:
                if e.name != "org.freedesktop.DBus.Error.UnknownObject":
                    raise
                conn.call(KWIN_DEST, "/%d" % ident, "org.kde.kwin.Script", "run")
        except D.DbusError as e:
            raise WindowOpError("kwin_failed", e.name)
        except (IndexError, TypeError):
            raise WindowOpError("kwin_failed", "odd reply")
    finally:
        try:
            conn.call(KWIN_DEST, scripting[0], scripting[1], "unloadScript", "s", [name])
        except Exception:
            pass


# ── Screenshot ───────────────────────────────────────────────────────────────

def pictures_dir(run=subprocess.run):
    """The user's Pictures folder: xdg-user-dir PICTURES, else ~/Pictures."""
    home = os.path.expanduser("~")
    try:
        r = run(["xdg-user-dir", "PICTURES"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, env=_child_env(), timeout=2)
        out = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else str(r.stdout or "")
        out = out.strip()
        if getattr(r, "returncode", 1) == 0 and out and os.path.isabs(out) and out.rstrip("/") != home.rstrip("/"):
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    return os.path.join(home, "Pictures")


def _portal_code(e):
    return "no_portal" if e.name in _NO_BUS else "portal_failed"


def screenshot(conn, pictures, now=time.time):
    """The portal's interactive screenshot. Returns the file's path, None when
    the picker was cancelled; WindowOpError no_portal / portal_failed."""
    from core.platform import dbus_client as D
    try:
        code, res = D.portal_request(
            conn, D.PORTAL_PATH, SCREENSHOT_IFACE, "Screenshot", "sa{sv}",
            ["", {"interactive": D.Variant("b", True), "modal": D.Variant("b", True)}], {},
            timeout=SCREENSHOT_TIMEOUT_S)
    except D.DbusError as e:
        raise WindowOpError(_portal_code(e), e.name)
    if code == 1:
        return None
    if code != 0:
        raise WindowOpError("portal_failed", "response %s" % code)
    uri = str(res.get("uri", ""))
    parsed = urllib.parse.urlparse(uri)
    if parsed.scheme != "file" or not parsed.path:
        raise WindowOpError("portal_failed", "no file")
    src = urllib.parse.unquote(parsed.path)
    base = os.path.abspath(pictures)
    if os.path.abspath(src).startswith(base.rstrip("/") + "/"):
        return src
    dest_dir = os.path.join(pictures, "Screenshots")
    dest = os.path.join(dest_dir, "Screenshot_%s.png" % time.strftime("%Y%m%d_%H%M%S", time.localtime(now())))
    try:
        os.makedirs(dest_dir, exist_ok=True)
        shutil.copyfile(src, dest)
    except OSError as e:
        raise WindowOpError("portal_failed", type(e).__name__)
    return dest


# ── The operations ───────────────────────────────────────────────────────────

class LinuxWindowOps:
    """The operations on a Linux desktop. The seams are for tests."""

    def __init__(self, environ=None, connect=None, run=subprocess.run, injector=None,
                 script_dir=None, pictures_dir=None, now=time.time):
        self._environ = os.environ if environ is None else environ
        if connect is None:
            from core.platform import dbus_client
            connect = dbus_client.session
        self._connect = connect
        self._run = run
        self._injector = injector or _default_injector
        self._script_dir = script_dir
        self._pictures = pictures_dir
        self._now = now
        self._backend = None
        self._cache = None

    # -- helpers

    def _has_owner(self, name):
        conn = self._connect()
        try:
            return conn.name_has_owner(name)
        finally:
            conn.close()

    @property
    def backend(self):
        if self._backend is None:
            self._backend = detect(self._environ, self._has_owner)
        return self._backend

    def _wayland(self):
        env = self._environ
        return bool(env.get("WAYLAND_DISPLAY")) or env.get("XDG_SESSION_TYPE", "").lower() == "wayland"

    def _input(self):
        """An injector that reaches the compositor's shortcuts, or None."""
        if self._wayland():
            return self._injector("ydotool")
        return self._injector("xdotool") or self._injector("ydotool")

    def _scripts(self):
        if self._script_dir:
            return self._script_dir
        from core.platform import paths
        return paths.runtime_dir() or "/tmp"

    def _pics(self):
        return self._pictures or pictures_dir(self._run)

    def _portal_reason(self):
        """None when the screenshot portal answers, else the reason."""
        try:
            conn = self._connect()
        except Exception:
            return "no_dbus"
        try:
            from core.platform import dbus_client as D
            try:
                conn.get_property(D.PORTAL_DEST, D.PORTAL_PATH, SCREENSHOT_IFACE, "version", timeout=2.0)
            except D.DbusError as e:
                return "no_portal"
            return None
        finally:
            conn.close()

    # -- state

    def state(self):
        now = self._now()
        if self._cache and now - self._cache[0] < STATE_CACHE_S:
            return self._cache[1]
        backend = self.backend
        ops = {}
        bus_reason = None
        if backend == "kwin":
            try:
                self._connect().close()
            except Exception:
                bus_reason = "no_dbus"
        inj = self._input() if backend in ("gnome", "other") else None
        for op in WINDOW_OPS:
            if op == "screenshot":
                ops[op] = bus_reason or self._portal_reason()
            elif backend == "kwin":
                ops[op] = bus_reason
            elif backend == "gnome":
                if inj is None:
                    ops[op] = "no_input_tool"
                else:
                    ops[op] = None if gnome_binding(op, self._run) else "no_shortcut"
            else:
                if op == "close":
                    ops[op] = None if inj is not None else "no_input_tool"
                else:
                    ops[op] = "desktop_unsupported"
        result = {"backend": backend, "ops": ops}
        self._cache = (now, result)
        return result

    # -- doing

    def do(self, op):
        if op not in WINDOW_OPS:
            raise ValueError("unknown window operation")
        if op == "screenshot":
            conn = self._open()
            try:
                return screenshot(conn, self._pics(), self._now)
            finally:
                conn.close()
        backend = self.backend
        if backend == "kwin":
            conn = self._open()
            try:
                run_kwin(op, conn, self._scripts())
            finally:
                conn.close()
            return None
        if backend == "gnome":
            inj = self._input()
            if inj is None:
                raise WindowOpError("no_input_tool")
            combo = gnome_binding(op, self._run)
            if not combo:
                raise WindowOpError("no_shortcut")
            inj.key_combo(combo)
            return None
        if op != "close":
            raise WindowOpError("desktop_unsupported")
        inj = self._input()
        if inj is None:
            raise WindowOpError("no_input_tool")
        inj.key_combo("alt+f4")
        return None

    def _open(self):
        try:
            return self._connect()
        except Exception as e:
            raise WindowOpError("no_dbus", type(e).__name__)


def _default_injector(tool):
    """An injector for `tool` when that program is installed, else None."""
    from core.platform import input as _input
    if shutil.which(tool) is None:
        return None
    return _input.injector_for(tool)


_ops = None


def ops():
    """The operations object of this system, made once."""
    global _ops
    if _ops is None:
        if IS_WINDOWS:
            from core.platform import window_ops_win
            _ops = window_ops_win.WinWindowOps()
        else:
            _ops = LinuxWindowOps()
    return _ops
