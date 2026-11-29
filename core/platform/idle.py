"""How long the user has not touched the keyboard or mouse (the session's idle time).

    reader = IdleReader()
    reader.probe()        # name of the source that answers, or None
    reader.seconds()      # idle seconds, or None when it cannot be read

Wayland has no universal idle API, so several D-Bus sources are tried, each
with `gdbus call`, and the first that answers is kept:

  mutter    org.gnome.Mutter.IdleMonitor GetIdletime (milliseconds), GNOME
  saver     org.freedesktop.ScreenSaver GetSessionIdleTime (seconds), KDE
  logind    the session's IdleHint and IdleSinceHint. Last, because the
            desktop sets the hint at its own idle delay, not at ours.

Every call blocks up to TIMEOUT_S: call these off the scheduler. `run` and
`which` are seams for the tests.

Windows has one source, GetLastInputInfo (idle_win.py):

  lastinput the tick count of the session's last input. `last_input` is
            its seam for the tests (a function giving idle seconds or None).

`sources` picks the sources to try (default: this system's).
"""
import os
import re
import shutil
import subprocess
import time

from core.platform import IS_WINDOWS
from core.platform.session import LOGIN1, SCREENSAVER, own_session_path

TIMEOUT_S = 2.0
_UINT = re.compile(r"^\((?:uint(?:32|64)\s+)?(\d+),\)$")
_BOOL = re.compile(r"^\(<(true|false)>,\)$")
_NUM = re.compile(r"^\(<(?:uint(?:32|64)\s+)?(\d+)>,\)$")


def _gdbus(run, gdbus, bus, dest, path, method, args=(), environ=None, timeout=TIMEOUT_S):
    """Stdout of one `gdbus call`, or None."""
    from core.platform.launcher import clean_child_env
    argv = [gdbus, "call", "--" + bus, "--dest", dest, "--object-path", path,
            "--timeout", str(max(1, int(timeout))), "--method", method] + list(args)
    try:
        env = clean_child_env(os.environ if environ is None else environ)
        env["LC_ALL"] = "C"
        r = run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, env=env, timeout=timeout)
    except Exception:
        return None
    if getattr(r, "returncode", 1) != 0:
        return None
    out = r.stdout
    return (out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out or "")).strip()


LINUX_SOURCES = ("mutter", "saver", "logind")
WINDOWS_SOURCES = ("lastinput",)


class IdleReader:
    SOURCES = WINDOWS_SOURCES if IS_WINDOWS else LINUX_SOURCES

    def __init__(self, run=subprocess.run, which=shutil.which, environ=None,
                 session_path=None, now=time.time, sources=None, last_input=None):
        self.sources = tuple(self.SOURCES if sources is None else sources)
        self._last_input = last_input
        self._run = run
        self._which = which
        self._environ = os.environ if environ is None else environ
        self.session_path = (session_path if session_path is not None
                             else own_session_path(self._environ))
        self._now = now
        self.source = None          # the name that answered at the last probe

    def _gdbus_path(self):
        try:
            return self._which("gdbus")
        except Exception:
            return None

    def _read(self, name):
        """Idle seconds from source `name`, or None."""
        if name == "lastinput":
            read = self._last_input
            if read is None:
                from core.platform.idle_win import idle_seconds as read
            try:
                got = read()
            except Exception:
                return None
            return None if got is None else max(0.0, float(got))
        gdbus = self._gdbus_path()
        if not gdbus:
            return None
        env = self._environ
        if name == "mutter":
            out = _gdbus(self._run, gdbus, "session", "org.gnome.Mutter.IdleMonitor",
                         "/org/gnome/Mutter/IdleMonitor/Core",
                         "org.gnome.Mutter.IdleMonitor.GetIdletime", environ=env)
            m = _UINT.match(out) if out else None
            return int(m.group(1)) / 1000.0 if m else None
        if name == "saver":
            out = _gdbus(self._run, gdbus, "session", SCREENSAVER, "/org/freedesktop/ScreenSaver",
                         "org.freedesktop.ScreenSaver.GetSessionIdleTime", environ=env)
            m = _UINT.match(out) if out else None
            return float(m.group(1)) if m else None
        if name == "logind":
            if not self.session_path:
                return None
            get = "org.freedesktop.DBus.Properties.Get"
            hint = _gdbus(self._run, gdbus, "system", LOGIN1, self.session_path, get,
                          ["org.freedesktop.login1.Session", "IdleHint"], environ=env)
            m = _BOOL.match(hint) if hint else None
            if not m:
                return None
            if m.group(1) == "false":
                return 0.0
            since = _gdbus(self._run, gdbus, "system", LOGIN1, self.session_path, get,
                           ["org.freedesktop.login1.Session", "IdleSinceHint"], environ=env)
            m = _NUM.match(since) if since else None
            if not m or int(m.group(1)) == 0:
                return None
            return max(0.0, self._now() - int(m.group(1)) / 1e6)
        return None

    def probe(self):
        """Try the sources in order; keep and return the first that answers."""
        self.source = None
        for name in self.sources:
            if self._read(name) is not None:
                self.source = name
                break
        return self.source

    def seconds(self):
        """Idle seconds from the source found by probe(), or None."""
        if self.source is None:
            return None
        return self._read(self.source)
