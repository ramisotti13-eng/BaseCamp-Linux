"""The bug report: one zip a tester attaches to a GitHub issue.

Service `bugreport`. It holds:

    report.txt            version, build, distribution, kernel, desktop,
                          session, Python and Qt, the devices seen, the
                          plugins
    logs/basecamp.log*    the application's log, the last LOG_BYTES (5 MB)
    config/<path>         the settings files, with private things taken out
    makalu-max-probe.txt  the newest Makalu Max read-out, when there is one
                          (core/devices/makalu/max_report.py, #115)

Commands: `preview` (what the zip will hold: name, size, kind, note) and
`save {path}` (writes it). Both build the same entries, so the preview is
what is saved. `make_zip(dest)` is the Python call a remote download wraps.

Handing it over (PC only, a click each, never in the background):
`send_options` (mail only when core/report_contact.REPORT_EMAIL is set),
`send_mail` (the zip into CONFIG_DIR/reports/, then the user's mail program
through xdg-email; a mailto: link and the folder when that fails) and
`send_github` (the zip, then issue #115 and the folder are opened).

Nothing is asked of a device: the devices are those the registry has seen,
the firmware only what the Everest Max service has read already.

What is taken out (the point of the feature):

- remote pairing: `remote_devices.json` is not in the zip, nor is `discord.json` (secret and tokens); a key named like
  token, secret, password, authorization, cookie, api key, headers, url is
  "<hidden>" wherever it is, whatever the file or the action type, and so is
  a key named exactly "username" (the MQTT login of homeassistant.json);
- an action (a dict with a "type") whose type is not a plain one keeps its
  type but has action, value, text, command hidden: shell, app, text, url,
  http, mqtt and every plugin type. Macro steps of the key types
  (key_down, key_up, key_tap) are hidden too: a recorded password is typed
  keys. A set_key action's JSON text is cleaned inside;
- the home directory is written `~`, the user name is "<user>", the host
  name "<host>", e-mail addresses "<email>" (names shorter than three
  letters are left, they would eat ordinary words);
- in text (logs, and any string): password=, token: and the like, an
  Authorization header, a URL's query and its user:password@, a long
  token-like string.

Left out: files over MAX_FILE_BYTES, pictures and libraries, other users'
uploads, plugin code, hidden files.
"""
import json
import logging
import os
import platform
import re
import socket
import sys
import time
import zipfile

from core import brand
from core.commands import CommandError
from core.service import Service

log = logging.getLogger("basecamp.core.bugreport")

HIDDEN = "<hidden>"
#: The newest Makalu Max read-out's name in the zip.
MAKALU_MAX_NAME = "makalu-max-probe.txt"
#: How long xdg-email may take to say it failed; still running after that
#: means the mail program is open.
MAIL_WAIT_S = 10
LOG_BYTES = 5 * 1024 * 1024
MAX_FILE_BYTES = 512 * 1024
MAX_FILES = 400

_SKIP_DIRS = {"logs", "icon_library", "main_library", "displaypad_library",
              "displaypad_fs_library", "remote_uploads", "reports", "__pycache__"}
_SKIP_FILES = {"remote_devices.json", "discord.json"}
_SKIP_PREFIXES = ("remote_pairing",)
_SKIP_SUFFIXES = (".pem", ".key", ".crt", ".p12")

_SECRET_KEY = re.compile(
    r"pass(word|wd|phrase)|secret|token|authorization|cookie|api[_-]?key|"
    r"credential|header|(^|[_-])(url|uri)($|[_-])|webhook|^username$", re.I)
#: Action types whose values stay: they hold no command line, no text, no
#: address. Everything else (also a type nobody here knows) is hidden.
SAFE_TYPES = frozenset([
    "none", "page", "back", "obs", "macro", "keypress", "folder", "clock",
    "pc_info", "delay", "mouse_click", "mouse_move", "mouse_scroll",
    "mouse_path", "profile", "scene"])
_VALUE_KEYS = ("action", "value", "text", "command", "cmd", "script", "args")


class Scrubber:
    """Text scrubbing for one machine and user."""

    def __init__(self, home="", user="", host=""):
        homes = []
        for h in (home, os.path.realpath(home) if home else ""):
            h = h.rstrip("/\\")
            if len(h) > 1 and h not in homes:
                homes.append(h)
        self.homes = sorted(homes, key=len, reverse=True)
        self.names = [(re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(n)), tag)
                      for n, tag in ((user, "<user>"), (host, "<host>"))
                      if n and len(n) >= 3]

    _GENERIC_HOME = re.compile(r"(/home/|/Users/)[^/\s\"'\\]+")
    _EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
    _AUTH = re.compile(r"(?i)(authorization[\"']?\s*[:=]\s*[\"']?)(bearer\s+|basic\s+)?[^\s,;\"'}]+")
    _KEYVAL = re.compile(
        r"(?i)\b(pass(?:word|wd|phrase)?|secret|token|api[_-]?key|access[_-]?key)"
        r"([\"']?\s*[:=]\s*[\"']?)(?:bearer\s+)?[^\s,;\"'}&]+")
    _URL_CRED = re.compile(r"(://)[^/\s@\"']+:[^/\s@\"']+@")
    _URL_QUERY = re.compile(r"(https?://[^\s?\"']+)\?[^\s\"']*")
    _LONG = re.compile(r"(?<![A-Za-z0-9_-])(?:[A-Za-z0-9_-]{40,}|[0-9a-fA-F]{32,})(?![A-Za-z0-9_-])")

    def text(self, s):
        if not isinstance(s, str) or not s:
            return s
        for h in self.homes:
            s = s.replace(h, "~")
        s = self._GENERIC_HOME.sub("~", s)
        s = self._EMAIL.sub("<email>", s)
        s = self._AUTH.sub(r"\1" + HIDDEN, s)
        s = self._KEYVAL.sub(lambda m: m.group(1) + m.group(2) + HIDDEN, s)
        s = self._URL_CRED.sub(r"\1" + HIDDEN + "@", s)
        s = self._URL_QUERY.sub(r"\1?" + HIDDEN, s)
        s = self._LONG.sub(HIDDEN, s)
        for rx, tag in self.names:
            s = rx.sub(tag, s)
        return s

    def json(self, obj):
        """A copy of parsed JSON with the private things taken out."""
        if isinstance(obj, dict):
            t = obj.get("type")
            plain = not isinstance(t, str) or t in SAFE_TYPES
            typed = isinstance(t, str)
            out = {}
            for k, v in obj.items():
                key = str(k)
                if _SECRET_KEY.search(key) and v not in ("", None, False, 0, [], {}):
                    out[k] = HIDDEN
                elif typed and not plain and key in _VALUE_KEYS and v not in ("", None):
                    out[k] = HIDDEN
                elif typed and t == "set_key" and key in ("action", "value"):
                    out[k] = self._set_key(v)
                elif typed and t in ("key_down", "key_up", "key_tap") and key == "value" and v not in ("", None):
                    out[k] = HIDDEN
                else:
                    out[k] = self.json(v)
            return out
        if isinstance(obj, list):
            return [self.json(v) for v in obj]
        if isinstance(obj, str):
            return self.text(obj)
        return obj

    def _set_key(self, v):
        try:
            inner = json.loads(v) if isinstance(v, str) else v
        except ValueError:
            return HIDDEN if v else v
        if not isinstance(inner, (dict, list)):
            return self.text(v) if isinstance(v, str) else v
        clean = self.json(inner)
        return json.dumps(clean) if isinstance(v, str) else clean


class Entry:
    def __init__(self, name, data, kind, note=""):
        self.name, self.data, self.kind, self.note = name, data, kind, note


_DEVICE_NAMES = {"everest_max": "Everest Max", "everest60": "Everest 60",
                 "makalu67": "Makalu 67 / Max", "displaypad": "DisplayPad",
                 "macropad": "MacroPad"}


def _os_release():
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME", "")
    except (AttributeError, OSError):
        return ""


def _pkg_version(name):
    try:
        from importlib import metadata
        return metadata.version(name)
    except Exception:
        return ""


def local_scrubber(home=None, user=None, host=None):
    """A Scrubber for this machine and user (what is not given is looked up)."""
    home = os.path.expanduser("~") if home is None else home
    if user is None:
        user = os.path.basename(home.rstrip("/\\"))
    if host is None:
        try:
            host = socket.gethostname()
        except OSError:
            host = ""
    return Scrubber(home, user, host)


class BugReportService(Service):
    name = "bugreport"

    def __init__(self, app, config_dir, version="", home=None, user=None, host=None):
        super().__init__(app)
        self.config_dir = config_dir
        self.version = version
        self.scrub = local_scrubber(home, user, host)

    # ── the entries ────────────────────────────────────────────────────────
    def build(self):
        out = [Entry("report.txt", self._report().encode("utf-8"), "info", "system, devices, plugins")]
        out += self._logs()
        out += self._settings()
        out += self._makalu_max()
        return out

    def _makalu_max(self):
        """The newest Makalu Max read-out (#115), when there is one."""
        from core.devices.makalu import max_report
        path = max_report.newest(self.config_dir)
        if path is None:
            return []
        try:
            text = max_report.scrub(max_report.read(path), self.scrub)
        except OSError:
            return []
        made = (max_report.info(path) or {}).get("created") or "?"
        return [Entry(MAKALU_MAX_NAME, text.encode("utf-8"), "probe",
                      "Makalu Max read-out of %s (read only), for issue #115" % made)]

    def _logs(self):
        from core import applog
        out, left = [], LOG_BYTES
        for path in reversed(applog.files(self.config_dir)):
            if left <= 0:
                break
            try:
                with open(path, "rb") as f:
                    f.seek(0, os.SEEK_END)
                    size = f.tell()
                    take = min(size, left)
                    f.seek(size - take)
                    data = f.read(take)
            except OSError:
                continue
            if take < size:                       # start at a whole line
                nl = data.find(b"\n")
                data = data[nl + 1:] if nl >= 0 else b""
            left -= len(data)
            text = self.scrub.text(data.decode("utf-8", "replace"))
            out.append(Entry("logs/" + os.path.basename(path), text.encode("utf-8"), "log",
                             "cut to the last part" if take < size else ""))
        out.reverse()
        return out

    def _settings(self):
        out, root = [], self.config_dir
        for d, dirs, files in os.walk(root):
            rel_dir = os.path.relpath(d, root)
            top = rel_dir.split(os.sep)[0]
            dirs[:] = sorted(x for x in dirs if x not in _SKIP_DIRS and not x.startswith("."))
            for fn in sorted(files):
                path = os.path.join(d, fn)
                rel = fn if rel_dir == "." else os.path.join(rel_dir, fn)
                if len(out) >= MAX_FILES or not self._wanted(path, fn, top):
                    continue
                entry = self._one(path, rel.replace(os.sep, "/"))
                if entry is not None:
                    out.append(entry)
        return out

    @staticmethod
    def _wanted(path, fn, top):
        low = fn.lower()
        if fn.startswith(".") or fn in _SKIP_FILES or low.startswith(_SKIP_PREFIXES) \
                or low.endswith(_SKIP_SUFFIXES) or os.path.islink(path):
            return False
        if top == "plugins" and not low.endswith(".json"):
            return False                           # plugin code is not ours to ship
        ext = os.path.splitext(low)[1]
        return ext == ".json" or ext == ""

    def _one(self, path, rel):
        try:
            if os.path.getsize(path) > MAX_FILE_BYTES:
                return None
            with open(path, "rb") as f:
                raw = f.read()
            if b"\0" in raw:
                return None
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        note = ""
        try:
            data = self.scrub.json(json.loads(text))
            text = json.dumps(data, indent=2, ensure_ascii=False)
            note = "private values hidden"
        except ValueError:
            text = self.scrub.text(text)
            note = "not JSON, scrubbed as text"
        return Entry("config/" + rel, text.encode("utf-8"), "settings", note)

    # ── report.txt ─────────────────────────────────────────────────────────
    def _service(self, name):
        try:
            return self.app.service(name)
        except Exception:
            return None

    def _report(self):
        sc = self.scrub.text
        env = os.environ
        upd = self._service("update")
        lines = ["%s bug report" % brand.NAME, "made " + time.strftime("%Y-%m-%d %H:%M:%S"), ""]

        def row(k, v):
            lines.append("%-14s %s" % (k + ":", sc(str(v)) if v not in (None, "") else "unknown"))

        lines.append("[application]")
        row("version", self.version)
        try:
            install = upd.install_type() if upd is not None else ""
        except Exception:
            install = ""
        row("install", install)
        row("build", "AppImage" if env.get("APPIMAGE") else ("frozen" if getattr(sys, "frozen", False) else "from source"))
        lines += ["", "[system]"]
        row("distribution", _os_release() or platform.platform())
        row("kernel", platform.release())
        row("architecture", platform.machine())
        row("desktop", env.get("XDG_CURRENT_DESKTOP") or env.get("DESKTOP_SESSION"))
        row("session", env.get("XDG_SESSION_TYPE") or ("wayland" if env.get("WAYLAND_DISPLAY") else ""))
        row("python", sys.version.split()[0])
        for label, pkg in (("pyside6", "PySide6"), ("pyqt6", "PyQt6"), ("pyqt5", "PyQt5"),
                           ("pywebview", "pywebview"), ("pillow", "Pillow")):
            v = _pkg_version(pkg)
            if v:
                row(label, v)
        i18n = self._service("i18n")
        row("language", getattr(i18n, "code", ""))

        lines += ["", "[devices seen]"]
        reg = self._service("devices")
        if reg is not None:
            try:
                state = reg.state()
                for dev_id, vid, pids in reg.table:
                    here = [p for p in pids if self._seen(reg, vid, p)] if state["present"].get(dev_id) else []
                    line = "%-12s %s" % (_DEVICE_NAMES.get(dev_id, dev_id),
                                         ("present, usb %04x:%s" % (vid, ",".join("%04x" % p for p in here))
                                          if state["present"].get(dev_id) else "not present"))
                    if state["denied"].get(dev_id):
                        line += ", no access to: " + ", ".join(sc(str(x)) for x in state["denied"][dev_id])
                    fw = self._firmware(dev_id)
                    if fw:
                        line += ", firmware " + fw
                    lines.append(line)
            except Exception as e:
                lines.append("not available: %s" % sc(str(e)))
        else:
            lines.append("not available")

        lines += ["", "[plugins]"]
        pl = self._service("plugins")
        try:
            items = pl.plugin_list() if pl is not None else []
        except Exception:
            items = []
        for p in items:
            lines.append("%s %s (%s)%s" % (p.get("id"), p.get("version") or "?", p.get("status") or "?",
                                           (": " + sc(str(p["error"]))) if p.get("error") else ""))
        if not items:
            lines.append("none")
        return "\n".join(lines) + "\n"

    @staticmethod
    def _seen(reg, vid, pid):
        try:
            return bool(reg._presence(vid, pid))
        except Exception:
            return True

    def _firmware(self, dev_id):
        """Only what has been read already; no device is asked."""
        if dev_id != "everest_max":
            return ""
        svc = self._service("everest_max")
        v = getattr(svc, "_versions", None) if svc is not None else None
        if not isinstance(v, dict):
            return ""
        parts = ["%s %s" % (k, v[k]) for k in sorted(v) if v.get(k) not in (None, "") and isinstance(v[k], (str, int))]
        return ", ".join(parts)

    # ── the commands ───────────────────────────────────────────────────────
    def preview(self):
        files = [{"name": e.name, "size": len(e.data), "kind": e.kind, "note": e.note}
                 for e in self.build()]
        return {"files": files, "total": sum(f["size"] for f in files)}

    def make_zip(self, dest):
        """Write the report to `dest`. Returns {files, bytes, path}."""
        entries = self.build()
        d = os.path.dirname(os.path.abspath(dest))
        os.makedirs(d, exist_ok=True)
        tmp = dest + ".part"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for e in entries:
                z.writestr(e.name, e.data)
        os.replace(tmp, dest)
        return {"files": len(entries), "bytes": os.path.getsize(dest), "path": dest}

    def _cmd_save(self, path):
        if not isinstance(path, str) or not path.strip():
            raise CommandError("no path to save to")
        try:
            return self.make_zip(path)
        except OSError as e:
            raise CommandError("could not write the report: %s" % e)

    # ── handing the report over (PC only) ───────────────────────────────────
    #: run_mail(argv) -> exit code (None: the program is still open);
    #: raises OSError when it cannot be started. opener(target) opens a URL
    #: or a folder. None: the real ones (xdg-email, xdg-open), looked up when
    #: used. Tests and the demo pass their own.
    run_mail = None
    opener = None

    def _open(self, target):
        if self.opener is not None:
            return self.opener(target)
        from core.platform import launcher
        return launcher.open_target(target)

    def _mail(self, argv):
        if self.run_mail is not None:
            return self.run_mail(argv)
        import subprocess
        from core.platform import launcher
        env, sudo_user = launcher.user_env()
        p = subprocess.Popen(launcher.sudo_prefix(sudo_user) + list(argv), env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        try:
            return p.wait(timeout=MAIL_WAIT_S)
        except subprocess.TimeoutExpired:
            return None

    def _reports_dir(self):
        from core.devices.makalu import max_report
        return max_report.reports_dir(self.config_dir)

    def _save_for_sending(self):
        """The zip, saved in CONFIG_DIR/reports/. Returns (path, has a
        Makalu Max read-out)."""
        name = "basecamp-bugreport-%s.zip" % time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(self._reports_dir(), name)
        try:
            self.make_zip(path)
        except OSError as e:
            raise CommandError("could not write the report: %s" % e)
        with zipfile.ZipFile(path) as z:
            probe = MAKALU_MAX_NAME in z.namelist()
        return path, probe

    def send_options(self):
        """How the report can be handed over: mail only when an address is
        set (core/report_contact.py)."""
        from core import report_contact
        to = report_contact.address()
        return {"mail": bool(to), "address": to, "issue_url": report_contact.ISSUE_URL,
                "folder": self._reports_dir()}

    def send_mail(self):
        """Save the zip and open the user's mail program with it attached
        (xdg-email). If xdg-email is missing or fails: a mailto: link and the
        folder with the zip, to attach it by hand. Nothing is sent here."""
        from core import report_contact as rc
        to = rc.address()
        if not to:
            raise CommandError("no_address: no address to send to", code="no_address")
        path, probe = self._save_for_sending()
        subject = rc.SUBJECT_MAKALU_MAX if probe else rc.SUBJECT
        body = rc.BODY_MAKALU_MAX if probe else rc.BODY
        folder = os.path.dirname(path)
        try:
            code = self._mail(rc.mail_argv(path, to, subject, body))
        except OSError as e:
            log.info("xdg-email could not be started: %s", e)
            code = "missing"
        if code in (0, None):
            return {"via": "xdg-email", "path": path, "folder": folder, "address": to}
        self._open(rc.mailto_url(to, subject, body))
        self._open(folder)
        return {"via": "mailto", "path": path, "folder": folder, "address": to,
                "attach_by_hand": True}

    def send_github(self):
        """Save the zip, open issue #115 in the browser and the folder with
        the zip, to drag it into a comment."""
        from core import report_contact as rc
        path, _probe = self._save_for_sending()
        folder = os.path.dirname(path)
        self._open(rc.ISSUE_URL)
        self._open(folder)
        return {"url": rc.ISSUE_URL, "path": path, "folder": folder}

    def commands(self):
        return {"preview": self.preview, "save": self._cmd_save,
                "send_options": self.send_options, "send_mail": self.send_mail,
                "send_github": self.send_github}
