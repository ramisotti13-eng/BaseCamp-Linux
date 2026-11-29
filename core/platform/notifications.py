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
import struct
import subprocess
import threading
import urllib.parse

from core.platform import IS_WINDOWS

log = logging.getLogger("basecamp.core.notifications")

NOTIFY_RULE = ("type='method_call',interface='org.freedesktop.Notifications',"
               "member='Notify'")
NOTIFY_SIGNATURE = "susssasa{sv}i"
STATES = ("off", "connecting", "watching", "refused", "unavailable", "unsupported")
MAX_MESSAGE = 128 * 1024 * 1024          # the D-Bus limit
SETUP_TIMEOUT_S = 5.0
RETRY_S = 10.0
RETRY_MAX_S = 300.0

METHOD_CALL, METHOD_RETURN, ERROR, SIGNAL = 1, 2, 3, 4
F_PATH, F_INTERFACE, F_MEMBER, F_ERROR_NAME, F_REPLY_SERIAL, F_DESTINATION = 1, 2, 3, 4, 5, 6
F_SIGNATURE = 8


class DbusRefused(Exception):
    """The bus said no (login or BecomeMonitor)."""


# ── Writing ──────────────────────────────────────────────────────────────────

class _Out:
    """Little-endian marshalling; offsets count from the start of the buffer."""

    def __init__(self):
        self.b = bytearray()

    def pad(self, n):
        self.b += b"\0" * (-len(self.b) % n)

    def y(self, v):
        self.b.append(v & 0xFF)

    def u(self, v):
        self.pad(4)
        self.b += struct.pack("<I", v)

    def s(self, text):
        raw = text.encode("utf-8")
        self.u(len(raw))
        self.b += raw + b"\0"

    def g(self, text):
        raw = text.encode("ascii")
        self.y(len(raw))
        self.b += raw + b"\0"


def become_monitor_body(rules):
    """The body of BecomeMonitor (as rules, u flags)."""
    out = _Out()
    out.u(0)
    pos = len(out.b) - 4
    start = len(out.b)
    for r in rules:
        out.s(r)
    struct.pack_into("<I", out.b, pos, len(out.b) - start)
    out.u(0)
    return bytes(out.b)


def method_call(serial, path, interface, member, destination, signature="", body=b""):
    """One method call message, little endian."""
    fields = _Out()

    def field(code, sig, value):
        fields.pad(8)
        fields.y(code)
        fields.g(sig)
        (fields.g if sig == "g" else fields.s)(value)
    field(F_PATH, "o", path)
    field(F_INTERFACE, "s", interface)
    field(F_MEMBER, "s", member)
    field(F_DESTINATION, "s", destination)
    if signature:
        field(F_SIGNATURE, "g", signature)
    head = b"l" + bytes([METHOD_CALL, 0, 1]) + struct.pack("<III", len(body), serial, len(fields.b))
    out = head + bytes(fields.b)        # the fields start at 16, a multiple of 8
    out += b"\0" * (-len(out) % 8)
    return out + bytes(body)


# ── Reading ──────────────────────────────────────────────────────────────────

_ALIGN = {"y": 1, "b": 4, "n": 2, "q": 2, "i": 4, "u": 4, "x": 8, "t": 8, "d": 8, "h": 4,
          "s": 4, "o": 4, "g": 1, "a": 4, "(": 8, "{": 8, "v": 1}
_FIXED = {"y": 1, "b": 4, "n": 2, "q": 2, "i": 4, "u": 4, "x": 8, "t": 8, "d": 8, "h": 4}


def split_types(sig):
    """'sa{sv}(ii)' -> ['s', 'a{sv}', '(ii)']; ValueError on a bad signature."""
    out = []
    i = 0
    while i < len(sig):
        j = _type_end(sig, i)
        out.append(sig[i:j])
        i = j
    return out


def _type_end(sig, i):
    if i >= len(sig):
        raise ValueError("bad signature")
    c = sig[i]
    if c == "a":
        return _type_end(sig, i + 1)
    if c in "({":
        close = ")" if c == "(" else "}"
        j = i + 1
        while j < len(sig) and sig[j] != close:
            j = _type_end(sig, j)
        if j >= len(sig):
            raise ValueError("bad signature")
        return j + 1
    if c in _ALIGN:
        return i + 1
    raise ValueError("bad signature")


class _In:
    def __init__(self, data, endian, pos=0):
        self.d = data
        self.p = pos
        self.e = "<" if endian == b"l" else ">"

    def need(self, n):
        if self.p + n > len(self.d):
            raise ValueError("message too short")

    def align(self, n):
        self.p += -self.p % n

    def y(self):
        self.need(1)
        v = self.d[self.p]
        self.p += 1
        return v

    def u(self):
        self.align(4)
        self.need(4)
        v = struct.unpack_from(self.e + "I", self.d, self.p)[0]
        self.p += 4
        return v

    def s(self):
        n = self.u()
        self.need(n + 1)
        v = bytes(self.d[self.p:self.p + n]).decode("utf-8", "replace")
        self.p += n + 1
        return v

    def g(self):
        n = self.y()
        self.need(n + 1)
        v = bytes(self.d[self.p:self.p + n]).decode("ascii", "replace")
        self.p += n + 1
        return v

    def skip(self, t):
        """Step over one value of complete type `t` without looking at it."""
        c = t[0]
        if c in _FIXED:
            self.align(_ALIGN[c])
            self.need(_FIXED[c])
            self.p += _FIXED[c]
        elif c in "so":
            n = self.u()
            self.need(n + 1)
            self.p += n + 1
        elif c == "g":
            n = self.y()
            self.need(n + 1)
            self.p += n + 1
        elif c == "v":
            for sub in split_types(self.g()):
                self.skip(sub)
        elif c == "a":
            n = self.u()
            self.align(_ALIGN[t[1]])
            self.need(n)
            self.p += n
        elif c in "({":
            self.align(8)
            for sub in split_types(t[1:-1]):
                self.skip(sub)
        else:
            raise ValueError("bad type")


def read_message(recv_exact):
    """One message from `recv_exact(n)` (n bytes or fewer at the end):
    {type, serial, fields {code: value}, endian, body}. ValueError when the
    stream is not D-Bus, EOFError when it ended."""
    head = _exact(recv_exact, 16)
    endian = head[0:1]
    if endian not in (b"l", b"B") or head[3] != 1:
        raise ValueError("not a D-Bus message")
    e = "<" if endian == b"l" else ">"
    body_len, serial, flen = struct.unpack(e + "III", head[4:16])
    if body_len > MAX_MESSAGE or flen > MAX_MESSAGE:
        raise ValueError("message too large")
    hlen = 16 + flen
    hlen += -hlen % 8
    data = head + _exact(recv_exact, hlen - 16 + body_len)
    fields = {}
    r = _In(data, endian, 16)
    end = 16 + flen
    while r.p < end:
        r.align(8)
        if r.p >= end:
            break
        code = r.y()
        sig = r.g()
        if sig in ("s", "o"):
            fields[code] = r.s()
        elif sig == "g":
            fields[code] = r.g()
        elif sig == "u":
            fields[code] = r.u()
        else:
            for sub in split_types(sig):
                r.skip(sub)
    return {"type": head[1], "serial": serial, "fields": fields, "endian": endian,
            "body": data[hlen:]}


def _exact(recv_exact, n):
    if n == 0:
        return b""
    data = recv_exact(n)
    if not data:
        raise EOFError("the bus closed the connection")
    if len(data) < n:
        raise ValueError("message too short")
    return data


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


# ── Connecting ───────────────────────────────────────────────────────────────

def bus_addresses(environ=None):
    """Socket paths of the session bus ("\\0name" for an abstract one)."""
    env = os.environ if environ is None else environ
    addr = env.get("DBUS_SESSION_BUS_ADDRESS")
    out = []
    if addr:
        for part in addr.split(";"):
            kind, _, rest = part.partition(":")
            if kind != "unix":
                continue
            kv = dict(x.split("=", 1) for x in rest.split(",") if "=" in x)
            if "path" in kv:
                out.append(urllib.parse.unquote(kv["path"]))
            elif "abstract" in kv:
                out.append("\0" + urllib.parse.unquote(kv["abstract"]))
    elif env.get("XDG_RUNTIME_DIR"):
        out.append(env["XDG_RUNTIME_DIR"].rstrip("/") + "/bus")
    return out


def connect_session(environ=None, timeout=SETUP_TIMEOUT_S):
    """A connected socket to the session bus. OSError when there is none."""
    family = getattr(socket, "AF_UNIX", None)
    if family is None:
        raise OSError("no unix sockets here")
    last = OSError("no session bus address")
    for path in bus_addresses(environ):
        s = socket.socket(family, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(path)
            return s
        except OSError as e:
            s.close()
            last = e
    raise last


class _Receiver:
    def __init__(self, sock):
        self.sock = sock
        self.buf = bytearray()

    def exact(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self.buf)))
            if not chunk:
                break
            self.buf += chunk
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def line(self, limit=512):
        while b"\r\n" not in self.buf:
            if len(self.buf) > limit:
                raise ValueError("no line")
            chunk = self.sock.recv(1)
            if not chunk:
                raise EOFError("the bus closed the connection")
            self.buf += chunk
        i = self.buf.index(b"\r\n")
        out = bytes(self.buf[:i])
        del self.buf[:i + 2]
        return out


class NotificationWatcher:
    """`on_notify(app, urgency)` for each notification, on the watcher's
    thread. `connect()` gives a connected socket (tests: a stand-in). `supported`
    is False where the system cannot be watched (Windows, unless `connect` is
    given): start() then says False and the state is "unsupported"."""

    def __init__(self, on_notify, connect=None, uid=None, retry_s=RETRY_S,
                 supported=None):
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
                    info = notify_info(read_message(rx.exact))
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
