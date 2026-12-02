"""A small D-Bus client of our own: no gi, no QtDBus, no gdbus.

The project's session bus code (the notification watcher, KWin, the desktop
portals) speaks the little of D-Bus it needs through this module:
marshalling and reading of values (a{sv}, variants, arrays, structs, file
descriptors), method calls with replies, signals, match rules, passing file
descriptors over the unix socket (SCM_RIGHTS) and the portal's Request /
Response dance.

    conn = session()                                   # connected, logged in, Hello done
    conn.call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "isScriptLoaded", "s", ["x"])
    code, results = portal_request(conn, PORTAL_PATH, "org.freedesktop.portal.Screenshot",
                                   "Screenshot", "sa{sv}", ["", {...}], {}, timeout=120)

One Connection is used by one thread at a time (the caller's); there is no
reader thread. Replies are matched by serial, signals that arrive while a
reply is awaited are queued for wait_signal(). Nothing here is Linux-only at
import time: sockets with ancillary data are looked up inside the methods.
"""
import collections
import itertools
import logging
import os
import select
import socket
import struct
import threading
import time
import urllib.parse

log = logging.getLogger("basecamp.core.dbus")

MAX_MESSAGE = 128 * 1024 * 1024          # the D-Bus limit
SETUP_TIMEOUT_S = 5.0
PORTAL_DEST = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
BUS_DEST = "org.freedesktop.DBus"
BUS_PATH = "/org/freedesktop/DBus"
MAX_FDS = 16

METHOD_CALL, METHOD_RETURN, ERROR, SIGNAL = 1, 2, 3, 4
F_PATH, F_INTERFACE, F_MEMBER, F_ERROR_NAME, F_REPLY_SERIAL, F_DESTINATION = 1, 2, 3, 4, 5, 6
F_SENDER, F_SIGNATURE, F_UNIX_FDS = 7, 8, 9


# ── Writing ──────────────────────────────────────────────────────────────────

class _Out:
    """Little-endian marshalling; offsets count from the start of the buffer."""

    def __init__(self, offset=0):
        self.b = bytearray()
        self.off = offset
        self.fds = []

    def pad(self, n):
        self.b += b"\0" * (-(len(self.b) + self.off) % n)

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

    def num(self, t, v):
        self.pad(_ALIGN[t])
        self.b += struct.pack("<" + _FMT[t], v)

    def value(self, t, v):
        """One value of complete type `t`."""
        c = t[0]
        if c in _FMT:
            if c == "b":
                v = 1 if v else 0
            self.num(c, v)
        elif c == "s" or c == "o":
            self.s(str(v))
        elif c == "g":
            self.g(str(v))
        elif c == "h":
            self.fds.append(int(v))
            self.u(len(self.fds) - 1)
        elif c == "v":
            if not isinstance(v, Variant):
                raise TypeError("a variant needs a Variant")
            self.g(v.sig)
            self.value(v.sig, v.value)
        elif c == "a":
            elem = t[1:]
            self.u(0)
            pos = len(self.b) - 4
            self.pad(_ALIGN[elem[0]])
            start = len(self.b)
            if elem[0] == "{":
                for k, val in (v.items() if hasattr(v, "items") else v):
                    self.pad(8)
                    kt, vt = split_types(elem[1:-1])
                    self.value(kt, k)
                    self.value(vt, val)
            else:
                for item in v:
                    self.value(elem, item)
            struct.pack_into("<I", self.b, pos, len(self.b) - start)
        elif c in "({":
            self.pad(8)
            subs = split_types(t[1:-1])
            if len(subs) != len(v):
                raise ValueError("wrong number of struct fields")
            for sub, item in zip(subs, v):
                self.value(sub, item)
        else:
            raise ValueError("bad type")


class Variant(collections.namedtuple("Variant", "sig value")):
    """A value to be written as a D-Bus variant: Variant("u", 3)."""
    __slots__ = ()


def marshal(sig, values, offset=0):
    """(bytes, fds): `values` written as the types of `sig`. Values of type h
    are file descriptors; they go into the list and are written as their index.
    `offset` is where the bytes will start (for alignment)."""
    out = _Out(offset)
    types = split_types(sig)
    if len(types) != len(values):
        raise ValueError("signature and values differ")
    for t, v in zip(types, values):
        out.value(t, v)
    return bytes(out.b), out.fds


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


def method_call(serial, path, interface, member, destination, signature="", body=b"", n_fds=0):
    """One method call message, little endian. `n_fds` file descriptors travel
    with it (header field UNIX_FDS)."""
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
    if n_fds:
        fields.pad(8)
        fields.y(F_UNIX_FDS)
        fields.g("u")
        fields.u(n_fds)
    head = b"l" + bytes([METHOD_CALL, 0, 1]) + struct.pack("<III", len(body), serial, len(fields.b))
    out = head + bytes(fields.b)        # the fields start at 16, a multiple of 8
    out += b"\0" * (-len(out) % 8)
    return out + bytes(body)


def method_return(serial, reply_serial, destination):
    """An empty method return (the answer to a call that came in)."""
    fields = _Out()
    for code, sig, value in ((F_REPLY_SERIAL, "u", reply_serial), (F_DESTINATION, "s", destination)):
        fields.pad(8)
        fields.y(code)
        fields.g(sig)
        (fields.u if sig == "u" else fields.s)(value)
    head = b"l" + bytes([METHOD_RETURN, 1, 1]) + struct.pack("<III", 0, serial, len(fields.b))
    out = head + bytes(fields.b)
    return out + b"\0" * (-len(out) % 8)


# ── Reading ──────────────────────────────────────────────────────────────────

_ALIGN = {"y": 1, "b": 4, "n": 2, "q": 2, "i": 4, "u": 4, "x": 8, "t": 8, "d": 8, "h": 4,
          "s": 4, "o": 4, "g": 1, "a": 4, "(": 8, "{": 8, "v": 1}
_FIXED = {"y": 1, "b": 4, "n": 2, "q": 2, "i": 4, "u": 4, "x": 8, "t": 8, "d": 8, "h": 4}
_FMT = {"y": "B", "b": "I", "n": "h", "q": "H", "i": "i", "u": "I", "x": "q", "t": "Q", "d": "d"}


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


#: How deep values may nest (the D-Bus specification: 32 arrays and 32 structs);
#: a message with more is refused instead of recursing until Python gives up.
MAX_DEPTH = 32


class _In:
    def __init__(self, data, endian, pos=0):
        self.d = data
        self.p = pos
        self.e = "<" if endian == b"l" else ">"
        self.depth = 0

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

    def s(self, limit=None):
        """A string; with `limit` only its first `limit` bytes are decoded
        (the position still moves by the whole length)."""
        n = self.u()
        self.need(n + 1)
        take = n if limit is None else min(n, limit)
        v = bytes(self.d[self.p:self.p + take]).decode("utf-8", "replace")
        self.p += n + 1
        return v

    def g(self):
        n = self.y()
        self.need(n + 1)
        v = bytes(self.d[self.p:self.p + n]).decode("ascii", "replace")
        self.p += n + 1
        return v

    def value(self, t, fds=()):
        """One value of complete type `t`: a dict for a{..}, a list for an
        array, a tuple for a struct, the value itself for a variant."""
        self.depth += 1
        try:
            if self.depth > MAX_DEPTH:
                raise ValueError("values nest too deep")
            return self._value(t, fds)
        finally:
            self.depth -= 1

    def _value(self, t, fds):
        c = t[0]
        if c in _FMT:
            self.align(_ALIGN[c])
            self.need(_FIXED[c])
            v = struct.unpack_from(self.e + _FMT[c], self.d, self.p)[0]
            self.p += _FIXED[c]
            return bool(v) if c == "b" else v
        if c == "h":
            idx = self.u()
            if idx >= len(fds):
                raise ValueError("no such file descriptor")
            return fds[idx]
        if c in "so":
            return self.s()
        if c == "g":
            return self.g()
        if c == "v":
            sig = self.g()
            subs = split_types(sig)
            if len(subs) != 1:
                raise ValueError("bad variant")
            return self.value(subs[0], fds)
        if c == "a":
            elem = t[1:]
            n = self.u()
            self.align(_ALIGN[elem[0]])
            self.need(n)
            end = self.p + n
            if elem[0] == "{":
                kt, vt = split_types(elem[1:-1])
                out = {}
                while self.p < end:
                    self.align(8)
                    k = self.value(kt, fds)
                    out[k] = self.value(vt, fds)
                return out
            items = []
            while self.p < end:
                items.append(self.value(elem, fds))
            return items
        if c in "({":
            self.align(8)
            return tuple(self.value(sub, fds) for sub in split_types(t[1:-1]))
        raise ValueError("bad type")

    def skip(self, t):
        """Step over one value of complete type `t` without looking at it."""
        self.depth += 1
        try:
            if self.depth > MAX_DEPTH:
                raise ValueError("values nest too deep")
            self._skip(t)
        finally:
            self.depth -= 1

    def _skip(self, t):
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


# ── A connection with fd passing ─────────────────────────────────────────────

class DbusError(Exception):
    """A call failed. `name` is the D-Bus error name, or org.basecamp.Timeout /
    org.basecamp.Disconnected."""

    def __init__(self, name, message=""):
        super().__init__("%s: %s" % (name, message) if message else name)
        self.name = name
        self.message = message


class SocketTransport:
    """A unix socket that can carry file descriptors. The ancillary-data
    calls are looked up inside the methods, so the module imports anywhere."""

    def __init__(self, sock):
        self.sock = sock

    def send(self, data, fds=()):
        if fds:
            anc = [(socket.SOL_SOCKET, socket.SCM_RIGHTS,
                    struct.pack("%di" % len(fds), *fds))]
            sent = self.sock.sendmsg([data], anc)
            if sent < len(data):
                self.sock.sendall(data[sent:])
        else:
            self.sock.sendall(data)

    def recv(self, timeout=None):
        """(bytes, fds); (b"", []) at the end; TimeoutError when nothing came."""
        if timeout is not None:
            ready, _w, _x = select.select([self.sock], [], [], max(0.0, timeout))
            if not ready:
                raise TimeoutError("no data")
        self.sock.settimeout(None)
        data, anc, _flags, _addr = self.sock.recvmsg(65536, socket.CMSG_SPACE(MAX_FDS * 4))
        fds = []
        for level, kind, payload in anc:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                payload = payload[:len(payload) - len(payload) % 4]
                fds += list(struct.unpack("%di" % (len(payload) // 4), payload))
        return data, fds

    def close(self):
        _close_sock(self.sock)


def _close_sock(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def _message_length(buf):
    """Total bytes of the first message in `buf`, None when its header is not
    complete yet. ValueError when this is not D-Bus or too large."""
    if len(buf) < 16:
        return None
    endian = bytes(buf[0:1])
    if endian not in (b"l", b"B") or buf[3] != 1:
        raise ValueError("not a D-Bus message")
    e = "<" if endian == b"l" else ">"
    body_len, _serial, flen = struct.unpack(e + "III", bytes(buf[4:16]))
    if body_len > MAX_MESSAGE or flen > MAX_MESSAGE:
        raise ValueError("message too large")
    hlen = 16 + flen
    hlen += -hlen % 8
    return hlen + body_len


class Connection:
    """One logged-in connection to a bus. `transport` (tests: a stand-in)
    has send(data, fds), recv(timeout) -> (bytes, fds) and close()."""

    def __init__(self, transport=None, uid=None):
        self._transport = transport
        self._uid = os.getuid() if uid is None and hasattr(os, "getuid") else (uid or 0)
        self._buf = bytearray()
        self._fds = []
        self._signals = collections.deque()
        self._serial = 0
        self.unique_name = ""
        self.fd_passing = False
        self._closed = False

    # -- setup

    def open(self):
        if self._transport is None:
            self._transport = SocketTransport(connect_session())
        try:
            self._transport.send(b"\0AUTH EXTERNAL " + str(self._uid).encode().hex().encode() + b"\r\n")
            if not self._line().startswith(b"OK "):
                raise DbusError("org.basecamp.Refused", "login")
            self._transport.send(b"NEGOTIATE_UNIX_FD\r\n")
            self.fd_passing = self._line().startswith(b"AGREE_UNIX_FD")
            self._transport.send(b"BEGIN\r\n")
            rep = self.call(BUS_DEST, BUS_PATH, BUS_DEST, "Hello", timeout=SETUP_TIMEOUT_S)
            self.unique_name = rep[0] if rep else ""
        except (OSError, EOFError, ValueError) as e:
            self.close()
            raise DbusError("org.basecamp.Disconnected", type(e).__name__)
        except DbusError:
            self.close()
            raise
        return self

    def close(self):
        self._closed = True
        t, self._transport = self._transport, None
        if t is not None:
            try:
                t.close()
            except OSError:
                pass
        for fd in self._fds:
            _close_fd(fd)
        self._fds = []

    # -- reading

    def _fill(self, timeout):
        """One more chunk into the buffer. TimeoutError when none came."""
        if self._transport is None:
            raise DbusError("org.basecamp.Disconnected", "closed")
        try:
            data, fds = self._transport.recv(timeout)
        except TimeoutError:
            raise
        except OSError as e:
            self.close()
            raise DbusError("org.basecamp.Disconnected", type(e).__name__)
        if fds:
            self._fds += fds
        if not data:
            self.close()
            raise DbusError("org.basecamp.Disconnected", "the bus closed the connection")
        self._buf += data

    def _line(self, limit=512):
        while b"\r\n" not in self._buf:
            if len(self._buf) > limit:
                raise ValueError("no line")
            try:
                self._fill(SETUP_TIMEOUT_S)
            except TimeoutError:
                raise DbusError("org.basecamp.Timeout", "login")
        i = self._buf.index(b"\r\n")
        out = bytes(self._buf[:i])
        del self._buf[:i + 2]
        return out

    def _next(self, deadline=None):
        """The next message as a dict, or None at `deadline` (a monotonic time;
        None waits for ever)."""
        while True:
            try:
                n = _message_length(self._buf)
            except ValueError:
                self.close()
                raise DbusError("org.basecamp.Disconnected", "bad message")
            if n is not None and len(self._buf) >= n:
                raw = bytes(self._buf[:n])
                del self._buf[:n]
                pos = [0]

                def take(k, raw=raw, pos=pos):
                    out = raw[pos[0]:pos[0] + k]
                    pos[0] += k
                    return out
                try:
                    msg = read_message(take)
                except (ValueError, RecursionError, EOFError):
                    self.close()                # a bus that sends nonsense is not talked to any more
                    raise DbusError("org.basecamp.Disconnected", "bad message")
                want = msg["fields"].get(F_UNIX_FDS, 0)
                msg["fds"], self._fds = self._fds[:want], self._fds[want:]
                if not want and not self._buf:
                    for fd in self._fds:        # descriptors nobody announced
                        _close_fd(fd)
                    self._fds = []
                sig = msg["fields"].get(F_SIGNATURE, "")
                try:
                    msg["args"] = unmarshal(sig, msg["body"], msg["endian"], msg["fds"]) if sig else []
                except (ValueError, RecursionError):
                    msg["args"] = []
                f = msg["fields"]
                msg["path"], msg["interface"] = f.get(F_PATH), f.get(F_INTERFACE)
                msg["member"], msg["sender"] = f.get(F_MEMBER), f.get(F_SENDER)
                return msg
            left = None if deadline is None else max(0.0, deadline - time.monotonic())
            try:
                self._fill(left)
            except TimeoutError:
                return None

    # -- calls

    def _send_call(self, dest, path, iface, member, sig, args):
        body, fds = marshal(sig, list(args)) if sig else (b"", [])
        if fds and not self.fd_passing:
            raise DbusError("org.basecamp.NoFdPassing", "the bus does not pass file descriptors")
        self._serial += 1
        msg = method_call(self._serial, path, iface, member, dest, sig, body, n_fds=len(fds))
        try:
            self._transport.send(msg, fds)
        except (OSError, AttributeError) as e:
            self.close()
            raise DbusError("org.basecamp.Disconnected", type(e).__name__)
        return self._serial

    def call_fds(self, dest, path, iface, member, sig="", args=(), timeout=5.0):
        """(values, fds) of the reply; DbusError for an error reply, a timeout
        or a lost connection."""
        serial = self._send_call(dest, path, iface, member, sig, args)
        deadline = time.monotonic() + timeout
        while True:
            msg = self._next(deadline)
            if msg is None:
                raise DbusError("org.basecamp.Timeout", member)
            if msg["type"] in (SIGNAL, METHOD_CALL):
                self._queue_signal(msg)
                continue
            if msg["fields"].get(F_REPLY_SERIAL) != serial:
                for fd in msg["fds"]:
                    _close_fd(fd)
                continue
            if msg["type"] == ERROR:
                for fd in msg["fds"]:
                    _close_fd(fd)
                text = msg["args"][0] if msg["args"] and isinstance(msg["args"][0], str) else ""
                raise DbusError(msg["fields"].get(F_ERROR_NAME) or "org.basecamp.Error", text)
            if msg["type"] == METHOD_RETURN:
                return msg["args"], msg["fds"]

    def call(self, dest, path, iface, member, sig="", args=(), timeout=5.0):
        values, fds = self.call_fds(dest, path, iface, member, sig, args, timeout)
        for fd in fds:
            _close_fd(fd)
        return values

    def get_property(self, dest, path, iface, name, timeout=5.0):
        r = self.call(dest, path, "org.freedesktop.DBus.Properties", "Get", "ss", [iface, name], timeout)
        return r[0] if r else None

    def name_has_owner(self, name):
        r = self.call(BUS_DEST, BUS_PATH, BUS_DEST, "NameHasOwner", "s", [name])
        return bool(r and r[0])

    def add_match(self, rule):
        self.call(BUS_DEST, BUS_PATH, BUS_DEST, "AddMatch", "s", [rule])

    def _queue_signal(self, msg):
        if len(self._signals) < 256:
            self._signals.append(msg)
        else:
            for fd in msg.get("fds", ()):
                _close_fd(fd)

    def wait_signal(self, predicate, timeout):
        """The first signal (queued or new) for which predicate(msg) is true,
        else None after `timeout` seconds (0 looks at what is there)."""
        return self._wait(SIGNAL, predicate, timeout)

    def wait_method_call(self, predicate, timeout):
        """The first method call made to this connection (a service on the
        bus can call our unique name, as a KWin script does) for which
        predicate(msg) is true, else None after `timeout` seconds. Answer it
        with send_return()."""
        return self._wait(METHOD_CALL, predicate, timeout)

    def send_return(self, msg):
        """An empty answer to the method call `msg`."""
        if self._transport is None:
            return
        self._serial += 1
        try:
            self._transport.send(method_return(self._serial, msg["serial"], msg.get("sender") or ""))
        except (OSError, AttributeError) as e:
            self.close()
            raise DbusError("org.basecamp.Disconnected", type(e).__name__)

    def _wait(self, kind, predicate, timeout):
        for msg in list(self._signals):
            if msg["type"] == kind and predicate(msg):
                self._signals.remove(msg)
                return msg
        deadline = time.monotonic() + timeout
        while True:
            msg = self._next(deadline)
            if msg is None:
                return None
            if msg["type"] not in (SIGNAL, METHOD_CALL):
                for fd in msg.get("fds", ()):
                    _close_fd(fd)
                continue
            if msg["type"] == kind and predicate(msg):
                return msg
            self._queue_signal(msg)


def _close_fd(fd):
    try:
        os.close(fd)
    except OSError:
        pass


def unmarshal(sig, data, endian, fds=()):
    """The values of the types in `sig` read from `data` (a body starting at an
    8-aligned offset) as a list."""
    r = _In(data, endian)
    return [r.value(t, fds) for t in split_types(sig)]


def session(timeout=SETUP_TIMEOUT_S):
    """A Connection to the session bus, logged in. DbusError / OSError when
    there is none."""
    sock = connect_session(timeout=timeout)
    sock.settimeout(None)
    return Connection(SocketTransport(sock)).open()


_tokens = itertools.count(1)
_token_lock = threading.Lock()


def portal_request(conn, path, iface, member, sig, args, options, timeout):
    """A portal call that answers through a Request object: the Response signal
    is subscribed to before the call (it may come at once). `args` is the whole
    argument list; its last element is the a{sv} of options, to which
    `options` and a handle_token are added. Returns (response, results);
    DbusError org.basecamp.Timeout when no Response came."""
    with _token_lock:
        token = "basecamp%d" % next(_tokens)
    args = list(args)
    last = dict(args[-1]) if args and isinstance(args[-1], dict) else {}
    last.update(options or {})
    last["handle_token"] = Variant("s", token)
    if args and isinstance(args[-1], dict):
        args[-1] = last
    else:
        args.append(last)
    sender = conn.unique_name.lstrip(":").replace(".", "_")
    expected = "%s/request/%s/%s" % (PORTAL_PATH, sender, token)
    rule = ("type='signal',interface='org.freedesktop.portal.Request',member='Response',path='%s'"
            % expected)
    conn.add_match(rule)
    reply = conn.call(PORTAL_DEST, path, iface, member, sig, args, timeout=min(timeout, 30.0))
    paths = {expected}
    if reply and isinstance(reply[0], str) and reply[0] != expected:
        paths.add(reply[0])
        conn.add_match(rule.replace(expected, reply[0]))
    msg = conn.wait_signal(lambda m: m["member"] == "Response" and m["path"] in paths
                           and m["interface"] == "org.freedesktop.portal.Request", timeout)
    if msg is None:
        raise DbusError("org.basecamp.Timeout", member)
    code, results = (msg["args"] + [0, {}])[:2] if msg["args"] else (2, {})
    return int(code), results
