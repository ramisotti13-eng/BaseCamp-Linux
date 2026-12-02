"""Desktop notifications as they are sent: which app, how urgent. Nothing else.

    w = NotificationWatcher(on_notify)      # on_notify(app_name, urgency), any thread
    w.start()                               # a thread of its own; False when it cannot run
    w.state                                 # off, connecting, watching, refused, unavailable, unsupported
    w.stop()

Programs show a notification with the `Notify` method of
org.freedesktop.Notifications on the session bus. The project has no D-Bus
binding and `gdbus monitor` only follows signals, so this module speaks the
little of D-Bus it needs itself: it connects to the session bus socket
(DBUS_SESSION_BUS_ADDRESS, else $XDG_RUNTIME_DIR/bus), logs in with
EXTERNAL (our uid), says Hello and calls BecomeMonitor with one match rule,
the Notify calls. From then on the bus sends a copy of each such call and
the thread reads them, blocking on the socket.

Privacy: of a Notify call only the app name (the first argument) and the
"urgency" hint (0 low, 1 normal, 2 critical) are read. The summary, the body
and the actions are skipped by their length without being decoded; no hint
value but the urgency is read. Nothing of a message is logged or kept.

With details="icon" (the notification keys, core/notify_keys.py, only while
their switch is on and an enabled rule shows the app's icon) the icon name and
the desktop-entry hint are read; summary and body are still skipped by length.
With details=True or "text" (only while an enabled rule has a text condition)
the summary and body are decoded too, at most MAX_TEXT characters each, handed to the caller and not
kept here; the image hints are never read.

On Windows other programs' notifications can only be read by an app with a
package identity, which this one does not have: the watcher does not start
there and its state is "unsupported" (no socket, no thread).

dnd_active() asks whether the desktop's "do not disturb" is on: the
`Inhibited` property of the notification server (KDE and others), else
GNOME's `show-banners` setting; None when neither answers. It runs gdbus or
gsettings (up to two seconds): call it off the scheduler.
"""
import logging
import os
import shutil
import socket
import subprocess
import threading

from core.platform import IS_WINDOWS
from core.platform.dbus_client import (  # noqa: F401  (the D-Bus code lives there now)
    ERROR, F_DESTINATION, F_ERROR_NAME, F_INTERFACE, F_MEMBER, F_PATH, F_REPLY_SERIAL,
    F_SIGNATURE, MAX_MESSAGE, METHOD_CALL, METHOD_RETURN, SETUP_TIMEOUT_S, SIGNAL, _ALIGN,
    _FIXED, _In, _Out, _Receiver, _exact, _type_end, become_monitor_body, bus_addresses,
    connect_session, method_call, read_message, split_types)

log = logging.getLogger("basecamp.core.notifications")

NOTIFY_RULE = ("type='method_call',interface='org.freedesktop.Notifications',"
               "member='Notify'")
NOTIFY_SIGNATURE = "susssasa{sv}i"
STATES = ("off", "connecting", "watching", "refused", "unavailable", "unsupported")
RETRY_S = 10.0
RETRY_MAX_S = 300.0
MAX_TEXT = 1000


class DbusRefused(Exception):
    """The bus said no (login or BecomeMonitor)."""


def notify_info(msg):
    """(app_name, urgency) of a Notify call, else None. The summary, body and
    actions are stepped over by length; no other hint value is read."""
    f = msg["fields"]
    if (msg["type"] != METHOD_CALL or f.get(F_INTERFACE) != "org.freedesktop.Notifications"
            or f.get(F_MEMBER) != "Notify" or f.get(F_SIGNATURE) != NOTIFY_SIGNATURE):
        return None
    r = _In(msg["body"], msg["endian"])
    app = r.s()
    r.skip("u")         # replaces_id
    r.skip("s")         # app_icon
    r.skip("s")         # summary: never decoded
    r.skip("s")         # body: never decoded
    r.skip("as")        # actions
    n = r.u()
    r.align(8)
    end = r.p + n
    r.need(n)
    urgency = 1
    while r.p < end:
        r.align(8)
        key = r.s()
        sig = r.g()
        if key == "urgency" and sig == "y":
            urgency = r.y()
        else:
            for sub in split_types(sig):
                r.skip(sub)
    return app, max(0, min(2, urgency))


def notify_details(msg, text=True):
    """Like notify_info, but also the app icon name and the "desktop-entry"
    hint; with `text` the summary and body too (each cut to MAX_TEXT, the
    bytes cut before they are decoded). Without `text` (icon mode) they are
    stepped over by length and come back empty. None for any other message.
    No other hint value is read (never image-data or image-path)."""
    f = msg["fields"]
    if (msg["type"] != METHOD_CALL or f.get(F_INTERFACE) != "org.freedesktop.Notifications"
            or f.get(F_MEMBER) != "Notify" or f.get(F_SIGNATURE) != NOTIFY_SIGNATURE):
        return None
    r = _In(msg["body"], msg["endian"])
    app = r.s()
    r.skip("u")
    icon = r.s()
    if text:
        summary = r.s(MAX_TEXT * 4)[:MAX_TEXT]
        body = r.s(MAX_TEXT * 4)[:MAX_TEXT]
    else:
        r.skip("s")
        r.skip("s")
        summary = body = ""
    r.skip("as")
    n = r.u()
    r.align(8)
    end = r.p + n
    r.need(n)
    urgency = 1
    entry = ""
    while r.p < end:
        r.align(8)
        key = r.s()
        sig = r.g()
        if key == "urgency" and sig == "y":
            urgency = r.y()
        elif key == "desktop-entry" and sig == "s":
            entry = r.s()[:200]
        else:
            for sub in split_types(sig):
                r.skip(sub)
    return {"app": app, "urgency": max(0, min(2, urgency)), "icon": icon[:300],
            "summary": summary, "body": body, "desktop_entry": entry}


class NotificationWatcher:
    """`on_notify(app, urgency)` (with details: `(app, urgency, info)`) for each
    notification, on the watcher's thread. `connect()` gives a connected socket (tests: a stand-in). `supported`
    is False where the system cannot be watched (Windows, unless `connect` is
    given): start() then says False and the state is "unsupported"."""

    def __init__(self, on_notify, connect=None, uid=None, retry_s=RETRY_S,
                 supported=None, details=False):
        # False, "icon" (icon name and desktop entry only) or "text" (True means text too)
        self._details = "text" if details is True else (details or False)
        self._on_notify = on_notify
        self._connect = connect or connect_session
        self._uid = os.getuid() if uid is None and hasattr(os, "getuid") else (uid or 0)
        self._retry_s = retry_s
        self._stop = threading.Event()
        self._thread = None
        self._sock = None
        self._lock = threading.Lock()
        # an injected connection (tests) is a bus of its own, whatever the system
        self._supported = (connect is not None or not IS_WINDOWS) if supported is None else supported
        self.state = "off"

    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.alive():
            return True
        if not self._supported:
            self.state = "unsupported"
            return False
        self._stop.clear()
        self.state = "connecting"
        self._thread = threading.Thread(target=self._run, daemon=True, name="notifications")
        self._thread.start()
        return True

    def stop(self):
        self._stop.set()
        with self._lock:
            sock, self._sock = self._sock, None
        if sock is not None:
            _close(sock)
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(2.0)
        if self._supported:
            self.state = "off"

    def _run(self):
        delay = self._retry_s
        while not self._stop.is_set():
            sock = None
            try:
                sock = self._connect()
                with self._lock:
                    if self._stop.is_set():
                        break
                    self._sock = sock
                rx = _Receiver(sock)
                self._login(sock, rx)
                sock.settimeout(None)
                self.state = "watching"
                delay = self._retry_s
                while not self._stop.is_set():
                    msg = read_message(rx.exact)
                    if self._details:
                        d = notify_details(msg, text=self._details != "icon")
                        info = None if d is None else (d.pop("app"), d.pop("urgency"), d)
                    else:
                        info = notify_info(msg)
                    if info is not None:
                        try:
                            self._on_notify(*info)
                        except Exception:
                            log.exception("notification handler failed")
            except DbusRefused as e:
                if not self._stop.is_set():
                    self.state = "refused"
                    log.info("notifications: the session bus refused: %s", e)
            except (OSError, EOFError, ValueError) as e:
                if not self._stop.is_set():
                    self.state = "unavailable"
                    log.info("notifications: no session bus to watch (%s)", type(e).__name__)
            finally:
                with self._lock:
                    if self._sock is sock:
                        self._sock = None
                if sock is not None:
                    _close(sock)
            if self._stop.wait(delay):
                break
            delay = min(delay * 2, RETRY_MAX_S)

    def _login(self, sock, rx):
        sock.sendall(b"\0AUTH EXTERNAL " + str(self._uid).encode().hex().encode() + b"\r\n")
        if not rx.line().startswith(b"OK "):
            raise DbusRefused("login")
        sock.sendall(b"BEGIN\r\n")
        sock.sendall(method_call(1, "/org/freedesktop/DBus", "org.freedesktop.DBus", "Hello",
                                 "org.freedesktop.DBus"))
        self._answer(rx, 1)
        sock.sendall(method_call(2, "/org/freedesktop/DBus", "org.freedesktop.DBus.Monitoring",
                                 "BecomeMonitor", "org.freedesktop.DBus", "asu",
                                 become_monitor_body([NOTIFY_RULE])))
        self._answer(rx, 2)

    @staticmethod
    def _answer(rx, serial):
        """Wait for the reply to call `serial`; DbusRefused on an error."""
        for _ in range(64):
            msg = read_message(rx.exact)
            if msg["fields"].get(F_REPLY_SERIAL) != serial:
                continue
            if msg["type"] == ERROR:
                raise DbusRefused(msg["fields"].get(F_ERROR_NAME) or "error")
            return msg
        raise ValueError("no answer")


def _close(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


# ── Do not disturb ───────────────────────────────────────────────────────────

def dnd_active(run=subprocess.run, which=shutil.which, environ=None, timeout=2.0):
    """True when the desktop's "do not disturb" is on, False when it is off,
    None when this cannot be told. Blocks up to a few seconds."""
    from core.platform.launcher import clean_child_env
    env = clean_child_env(os.environ if environ is None else environ)
    env["LC_ALL"] = "C"

    def out(argv):
        try:
            r = run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL, env=env, timeout=timeout)
        except Exception:
            return None
        if getattr(r, "returncode", 1) != 0:
            return None
        o = r.stdout
        return (o.decode("utf-8", "replace") if isinstance(o, bytes) else str(o or "")).strip()
    gdbus = which("gdbus")
    if gdbus:
        o = out([gdbus, "call", "--session", "--dest", "org.freedesktop.Notifications",
                 "--object-path", "/org/freedesktop/Notifications", "--timeout", "2",
                 "--method", "org.freedesktop.DBus.Properties.Get",
                 "org.freedesktop.Notifications", "Inhibited"])
        if o in ("(<true>,)", "(<false>,)"):
            return o == "(<true>,)"
    gsettings = which("gsettings")
    if gsettings:
        o = out([gsettings, "get", "org.gnome.desktop.notifications", "show-banners"])
        if o in ("true", "false"):
            return o == "false"
    return None
