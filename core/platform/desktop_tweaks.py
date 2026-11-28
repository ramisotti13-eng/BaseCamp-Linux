"""Desktop settings that game mode changes, and puts back exactly.

    tweaks = DesktopTweaks(state_path)
    tweaks.recover()                  # at start: undo what a crash left behind
    tweaks.capabilities()             # what this desktop allows
    tweaks.set(super_lock=True, dnd=False)   # per item: "on" "off" "unsupported" "failed"

Two items, each on KDE Plasma and GNOME only:

  super_lock  The Super key no longer opens the launcher or the overview. It
              does not swallow the key: a game still sees it, and shortcuts
              like Super+D keep working.
              KDE    kwinrc, group ModifierOnlyShortcuts, key Meta, set empty,
                     then KWin is asked to reload (qdbus, or gdbus).
              GNOME  org.gnome.mutter overlay-key set to ''.
  dnd         Notifications stay away.
              KDE    org.freedesktop.Notifications.Inhibit, held by a small
                     helper process (core/platform/inhibit_helper.py): the
                     inhibition lives as long as the helper's D-Bus
                     connection, so it ends by itself if the app dies.
                     Needs PyGObject in the system python3.
              GNOME  org.gnome.desktop.notifications show-banners set to false.

Only these keys are touched. Before a change, what to put back is written to
the state file; it is removed after the restore. recover() restores from it
when the app was killed in between. A value is only put back while it still is
what we set: if the person changed it meanwhile, their value stays.

Nothing is done as root (the session bus and the user's settings are not
reachable there). `run`, `popen`, `which`, `environ` and `euid` are seams for
the tests; no test touches a real desktop.
"""
import json
import logging
import os
import shutil
import subprocess
import threading

log = logging.getLogger("basecamp.core.desktop_tweaks")

ITEMS = ("super_lock", "dnd")
TIMEOUT_S = 5.0
HELPER_WAIT_S = 4.0
#: What kreadconfig prints for a key that is not in the file.
UNSET = "__basecamp_unset__"

NOT_SUPPORTED = "not supported here"


def detect_desktop(environ=None):
    """"kde", "gnome" or "other" from XDG_CURRENT_DESKTOP (a colon list)."""
    env = os.environ if environ is None else environ
    parts = {p.strip().upper() for p in (env.get("XDG_CURRENT_DESKTOP") or "").split(":")}
    if "KDE" in parts:
        return "kde"
    if "GNOME" in parts:
        return "gnome"
    return "other"


def _text(out):
    return (out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out or ""))


class _Tools:
    """Runs programs: one place for the environment, timeout and errors."""

    def __init__(self, run, which, environ):
        self.run_ = run
        self.which = which
        self.environ = environ

    def env(self):
        from core.platform.launcher import clean_child_env
        env = clean_child_env(self.environ)
        env["LC_ALL"] = "C"
        return env

    def run(self, argv):
        """(returncode, stdout) or (None, "") when it could not run."""
        try:
            r = self.run_(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, env=self.env(), timeout=TIMEOUT_S)
        except Exception:
            return None, ""
        return getattr(r, "returncode", 1), _text(getattr(r, "stdout", ""))

    def first(self, *names):
        for n in names:
            if self.which(n):
                return n
        return None


# ── KDE: the Meta key's launcher shortcut ────────────────────────────────────

class _KwinMeta:
    """kwinrc [ModifierOnlyShortcuts] Meta=. Empty means no launcher."""
    kind = "kwin_meta"
    GROUP, KEY, FILE = "ModifierOnlyShortcuts", "Meta", "kwinrc"

    def __init__(self, tools):
        self.t = tools

    def _suffix(self):
        for s in ("6", "5"):
            if self.t.which("kreadconfig" + s) and self.t.which("kwriteconfig" + s):
                return s
        return None

    def supported(self):
        return self._suffix() is not None

    def _cfg(self, s, tool, *rest):
        return [tool + s, "--file", self.FILE, "--group", self.GROUP, "--key", self.KEY] + list(rest)

    def _read(self, s):
        rc, out = self.t.run(self._cfg(s, "kreadconfig", "--default", UNSET))
        if rc != 0:
            return False, None
        value = out[:-1] if out.endswith("\n") else out
        return True, (None if value == UNSET else value)

    def _reload(self):
        q = self.t.first("qdbus6", "qdbus-qt6", "qdbus", "qdbus-qt5")
        if q:
            rc, _ = self.t.run([q, "org.kde.KWin", "/KWin", "reconfigure"])
            if rc == 0:
                return True
        g = self.t.which("gdbus")
        if g:
            rc, _ = self.t.run([g, "call", "--session", "--dest", "org.kde.KWin",
                                "--object-path", "/KWin", "--method", "org.kde.KWin.reconfigure"])
            return rc == 0
        return False

    def before(self):
        """The state to write down before the change, or None."""
        s = self._suffix()
        if s is None:
            return None
        ok, prev = self._read(s)
        if not ok:
            return None
        return {"kind": self.kind, "suffix": s, "prev": prev, "set": ""}

    def apply(self, st):
        rc, _ = self.t.run(self._cfg(st["suffix"], "kwriteconfig", st["set"]))
        if rc != 0:
            return False
        self._reload()
        return True

    def restore(self, st):
        s = st.get("suffix") or self._suffix()
        if s is None:
            return False
        ok, cur = self._read(s)
        if not ok:
            return False
        if cur != st["set"]:
            return True                     # changed by the person: theirs stays
        if st["prev"] is None:
            rc, _ = self.t.run(self._cfg(s, "kwriteconfig", "--delete"))
        else:
            rc, _ = self.t.run(self._cfg(s, "kwriteconfig", st["prev"]))
        self._reload()
        return rc == 0


# ── GNOME: gsettings keys ────────────────────────────────────────────────────

class _GSetting:
    """One gsettings key set to a value and put back (to its default when the
    person had never set it)."""

    def __init__(self, tools, kind, schema, key, dconf_path, value):
        self.t = tools
        self.kind = kind
        self.schema, self.key, self.dconf_path, self.value = schema, key, dconf_path, value
        self._ok = None

    def _gs(self):
        return self.t.which("gsettings")

    def _get(self):
        rc, out = self.t.run([self._gs(), "get", self.schema, self.key])
        return out.strip() if rc == 0 and out.strip() else None

    def supported(self):
        if self._ok is None:
            self._ok = bool(self._gs()) and self._get() is not None
        return self._ok

    def _user_set(self):
        """True when the key has a value of the person's own in dconf. Without
        dconf we cannot tell: then the raw text is written back."""
        d = self.t.which("dconf")
        if not d:
            return True
        rc, out = self.t.run([d, "read", self.dconf_path])
        return rc != 0 or bool(out.strip())

    def before(self):
        if not self.supported():
            return None
        prev = self._get()
        if prev is None:
            return None
        return {"kind": self.kind, "prev": prev, "user_set": self._user_set(), "set": self.value}

    def apply(self, st):
        rc, _ = self.t.run([self._gs(), "set", self.schema, self.key, st["set"]])
        return rc == 0

    def restore(self, st):
        if not self._gs():
            return False
        cur = self._get()
        if cur != st["set"]:
            return cur is not None          # changed by the person: theirs stays
        if st.get("user_set", True):
            rc, _ = self.t.run([self._gs(), "set", self.schema, self.key, st["prev"]])
        else:
            rc, _ = self.t.run([self._gs(), "reset", self.schema, self.key])
        return rc == 0


# ── KDE: notifications inhibited by a helper process ─────────────────────────

class _Inhibit:
    kind = "inhibit"

    def __init__(self, tools, popen, helper_path):
        self.t = tools
        self._popen = popen
        self._helper = helper_path
        self._ok = None
        self.proc = None

    def _python(self):
        return self.t.which("python3")

    def supported(self):
        if self._ok is None:
            py = self._python()
            rc = None
            if py:
                rc, _ = self.t.run([py, "-c", "import gi; from gi.repository import Gio"])
            self._ok = rc == 0
        return self._ok

    def start(self):
        if self.proc is not None and self.proc.poll() is None:
            return True
        box = []
        try:
            proc = self._popen([self._python(), self._helper], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               env=self.t.env())
        except Exception:
            return False

        def read():
            try:
                box.append(_text(proc.stdout.readline()).strip())
            except Exception:
                box.append("")
        th = threading.Thread(target=read, daemon=True)
        th.start()
        th.join(HELPER_WAIT_S)
        if not box or not box[0].startswith("ok"):
            self._kill(proc)
            return False
        self.proc = proc
        return True

    @staticmethod
    def _kill(proc):
        try:
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def stop(self):
        proc, self.proc = self.proc, None
        if proc is not None:
            self._kill(proc)

    def held(self):
        return self.proc is not None


# ── The façade ───────────────────────────────────────────────────────────────

class DesktopTweaks:
    def __init__(self, state_path, run=subprocess.run, popen=subprocess.Popen,
                 which=shutil.which, environ=None, euid=None, helper_path=None):
        self.state_path = state_path
        self.environ = os.environ if environ is None else environ
        self.desktop = detect_desktop(self.environ)
        self._root = (euid if euid is not None else getattr(os, "geteuid", lambda: 1)()) == 0
        self._lock = threading.RLock()
        t = _Tools(run, which, self.environ)
        self._held = {}                     # item -> the state written down
        helper = helper_path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                             "inhibit_helper.py")
        self._inhibit = _Inhibit(t, popen, helper)
        self._tools = t
        self._kwin = _KwinMeta(t)
        self._gnome_super = _GSetting(t, "gnome_overlay", "org.gnome.mutter", "overlay-key",
                                      "/org/gnome/mutter/overlay-key", "''")
        self._gnome_dnd = _GSetting(t, "gnome_banners", "org.gnome.desktop.notifications",
                                    "show-banners", "/org/gnome/desktop/notifications/show-banners",
                                    "false")
        self._by_kind = {s.kind: s for s in (self._kwin, self._gnome_super, self._gnome_dnd)}

    # ── What is possible ──────────────────────────────────────────────────────
    def _strategy(self, item):
        """The object for `item` on this desktop, or None."""
        if self._root:
            return None
        if item == "super_lock":
            return {"kde": self._kwin, "gnome": self._gnome_super}.get(self.desktop)
        if item == "dnd":
            return {"kde": self._inhibit, "gnome": self._gnome_dnd}.get(self.desktop)
        return None

    def supported(self, item):
        s = self._strategy(item)
        try:
            return s is not None and bool(s.supported())
        except Exception:
            log.exception("checking %s failed", item)
            return False

    def capabilities(self):
        return {"desktop": self.desktop,
                "super_lock": self.supported("super_lock"),
                "dnd": self.supported("dnd")}

    def held(self):
        with self._lock:
            return {i: (i in self._held or (i == "dnd" and self._inhibit.held())) for i in ITEMS}

    # ── The state file ────────────────────────────────────────────────────────
    def _read_state(self):
        try:
            with open(self.state_path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write_state(self):
        state = {i: st for i, st in self._held.items() if st}
        if not state:
            try:
                os.remove(self.state_path)
            except OSError:
                pass
            return True
        tmp = self.state_path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.state_path) or ".", exist_ok=True)
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(state, f, indent=2)
            os.replace(tmp, self.state_path)
            return True
        except OSError as e:
            log.warning("game mode state file: %s", e)
            return False

    def recover(self):
        """Put back what a crashed run left. True when something was found."""
        state = self._read_state()
        if not state:
            return False
        for item, st in state.items():
            strat = self._by_kind.get(st.get("kind")) if isinstance(st, dict) else None
            if strat is None:
                continue
            try:
                strat.restore(st)
            except Exception:
                log.exception("restoring %s failed", item)
        try:
            os.remove(self.state_path)
        except OSError:
            pass
        return True

    # ── Changing ──────────────────────────────────────────────────────────────
    def set(self, super_lock=False, dnd=False):
        """Make the two items on or off; only what differs is touched. Returns
        {item: "on" | "off" | "unsupported" | "failed"}."""
        want = {"super_lock": bool(super_lock), "dnd": bool(dnd)}
        with self._lock:
            return {i: self._one(i, want[i]) for i in ITEMS}

    def release(self):
        return self.set(False, False)

    def _one(self, item, want):
        strat = self._strategy(item)
        if strat is None:
            return "unsupported" if want else "off"
        is_on = item in self._held or (strat is self._inhibit and strat.held())
        if want == is_on:
            return "on" if want else "off"
        try:
            return self._turn_on(item, strat) if want else self._turn_off(item, strat)
        except Exception:
            log.exception("game mode %s failed", item)
            return "failed"

    def _turn_on(self, item, strat):
        if not strat.supported():
            return "unsupported"
        if strat is self._inhibit:
            return "on" if strat.start() else "failed"
        st = strat.before()
        if st is None:
            return "failed"
        self._held[item] = st
        if not self._write_state():
            del self._held[item]
            return "failed"
        if not strat.apply(st):
            strat.restore(st)
            del self._held[item]
            self._write_state()
            return "failed"
        return "on"

    def _turn_off(self, item, strat):
        if strat is self._inhibit:
            strat.stop()
            return "off"
        st = self._held.pop(item)
        strat.restore(st)
        self._write_state()
        return "off"
