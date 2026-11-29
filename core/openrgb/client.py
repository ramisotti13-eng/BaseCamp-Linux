"""A small blocking client for OpenRGB's SDK server.

    c = OpenRgbClient("127.0.0.1", 6742)
    for ctl in c.controllers(): ...
    c.set_custom_mode(0); c.update_leds(0, [(255, 0, 0)] * n)

The connection is made on first use and kept. Any failure closes it; the next
use connects again. A kept connection that turns out dead (OpenRGB was
restarted) is replaced once, silently, before an error is reported.

Timeouts are 2 s (connect and every read). A packet over 4 MB is refused.
Nothing here runs on the scheduler or the UI thread: callers use a worker.

Every failure is an OpenRgbError with a short plain message; the one for a
server that is not there says what to do.
"""
import select
import socket
import struct
import threading

from core import brand
from core.openrgb import protocol as P

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 6742
TIMEOUT = 2.0
#: How long a server may take to answer the version request before it is
#: taken for one that does not know it (protocol version 0).
NEGOTIATE_TIMEOUT = 1.0
CLIENT_NAME = brand.NAME
#: Packets of other kinds skipped while waiting for an answer.
MAX_SKIPPED = 32


class OpenRgbError(Exception):
    def __init__(self, message, code="error"):
        super().__init__(message)
        self.code = code


def unreachable_message(host, port):
    return ("OpenRGB is not reachable on %s:%s: start OpenRGB and its SDK server" % (host, port))


def probe(host, port, timeout=1.0, connect=None):
    """True when something accepts a connection there."""
    try:
        s = (connect or socket.create_connection)((host, int(port)), timeout)
    except (OSError, ValueError, OverflowError):
        return False
    try:
        s.close()
    except OSError:
        pass
    return True


class OpenRgbClient:
    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, timeout=TIMEOUT,
                 name=CLIENT_NAME, max_version=P.MAX_VERSION, connect=None):
        self.host = host
        self.port = int(port)
        self.timeout = timeout
        self.name = name
        self.max_version = max_version
        self._connect = connect or socket.create_connection
        self._sock = None
        self.version = 0
        self.device_list_changed = False
        self._lock = threading.RLock()

    # ── connection ────────────────────────────────────────────────────────
    @property
    def connected(self):
        return self._sock is not None

    def where(self):
        return "%s:%s" % (self.host, self.port)

    def close(self):
        with self._lock:
            s, self._sock = self._sock, None
        if s is not None:
            try:
                s.close()
            except OSError:
                pass

    def _open(self):
        try:
            s = self._connect((self.host, self.port), self.timeout)
        except (OSError, OverflowError, ValueError):
            raise OpenRgbError(unreachable_message(self.host, self.port), "unreachable") from None
        self._sock = s
        try:
            s.settimeout(self.timeout)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        self._negotiate()
        self._send(0, P.SET_CLIENT_NAME, self.name.encode("utf-8") + b"\0")

    def _negotiate(self):
        self._send(0, P.REQUEST_PROTOCOL_VERSION, struct.pack("<I", self.max_version))
        try:
            payload = self._read_until(P.REQUEST_PROTOCOL_VERSION, NEGOTIATE_TIMEOUT)
        except socket.timeout:
            self.version = 0              # an old server ignores the request
            return
        if len(payload) < 4:
            raise P.ProtocolError("the version answer is too short")
        server = struct.unpack("<I", payload[:4])[0]
        self.version = min(server, self.max_version)

    # ── packets ───────────────────────────────────────────────────────────
    def _send(self, dev_idx, pkt_id, payload=b""):
        if len(payload) > P.MAX_PACKET:
            raise P.ProtocolError("a packet to send is too big")
        self._sock.sendall(P.packet(dev_idx, pkt_id, payload))

    def _recv_exact(self, n, timeout):
        buf = bytearray()
        self._sock.settimeout(timeout)
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("the connection was closed")
            buf.extend(chunk)
        return bytes(buf)

    def _read_packet(self, timeout=None):
        t = self.timeout if timeout is None else timeout
        dev, pkt_id, size = P.parse_header(self._recv_exact(P.HEADER.size, t))
        return dev, pkt_id, self._recv_exact(size, self.timeout) if size else b""

    def _read_until(self, pkt_id, timeout=None, dev_idx=None):
        """The payload of the next packet with this id (and device), skipping
        others; DEVICE_LIST_UPDATED is remembered."""
        for _ in range(MAX_SKIPPED):
            dev, got, payload = self._read_packet(timeout)
            if got == P.DEVICE_LIST_UPDATED:
                self.device_list_changed = True
            if got == pkt_id and (dev_idx is None or dev == dev_idx):
                return payload
        raise P.ProtocolError("the server did not answer the request")

    def _alive(self):
        """False when the server closed the kept connection (it is readable
        and a peek gives no bytes)."""
        try:
            ready, _w, _x = select.select([self._sock], [], [], 0)
            if not ready:
                return True
            return bool(self._sock.recv(1, socket.MSG_PEEK))
        except (OSError, ValueError):
            return False

    # ── running a call ────────────────────────────────────────────────────
    def _call(self, fn):
        """fn() on an open connection. A failure closes it. When it fails on
        a connection kept from before, one new connection is tried."""
        with self._lock:
            if self._sock is not None and not self._alive():
                self.close()
            reused = self._sock is not None
            for attempt in (0, 1):
                try:
                    if self._sock is None:
                        self._open()
                    return fn()
                except OpenRgbError:
                    self.close()
                    raise
                except socket.timeout:
                    self.close()
                    raise OpenRgbError("OpenRGB on %s did not answer in time" % self.where(), "timeout") from None
                except P.ProtocolError as e:
                    self.close()
                    raise OpenRgbError("OpenRGB on %s sent data this program does not understand (%s)"
                                       % (self.where(), e), "protocol") from None
                except OSError:
                    self.close()
                    if reused and attempt == 0:
                        reused = False
                        continue
                    raise OpenRgbError("the connection to OpenRGB on %s was lost" % self.where(),
                                       "lost") from None

    def _need(self, version, what):
        if self.version < version:
            raise OpenRgbError("this OpenRGB is too old for %s (SDK protocol %d)" % (what, self.version),
                               "too_old")

    # ── reading ───────────────────────────────────────────────────────────
    def ping(self):
        """Connect (if needed); the negotiated protocol version."""
        return self._call(lambda: self.version)

    def controller_count(self):
        def go():
            self._send(0, P.REQUEST_CONTROLLER_COUNT)
            payload = self._read_until(P.REQUEST_CONTROLLER_COUNT)
            if len(payload) < 4:
                raise P.ProtocolError("the controller count is too short")
            n = struct.unpack("<I", payload[:4])[0]
            if n > P.MAX_CONTROLLERS:
                raise P.ProtocolError("too many controllers (%d)" % n)
            return n
        return self._call(go)

    def controllers(self):
        """Every controller, parsed, index order."""
        def go():
            self.device_list_changed = False
            self._send(0, P.REQUEST_CONTROLLER_COUNT)
            payload = self._read_until(P.REQUEST_CONTROLLER_COUNT)
            if len(payload) < 4:
                raise P.ProtocolError("the controller count is too short")
            n = struct.unpack("<I", payload[:4])[0]
            if n > P.MAX_CONTROLLERS:
                raise P.ProtocolError("too many controllers (%d)" % n)
            out = []
            for i in range(n):
                self._send(i, P.REQUEST_CONTROLLER_DATA,
                           struct.pack("<I", self.version) if self.version >= 1 else b"")
                data = self._read_until(P.REQUEST_CONTROLLER_DATA, dev_idx=i)
                out.append(P.parse_controller(data, self.version, i))
            return out
        return self._call(go)

    def profiles(self):
        def go():
            self._need(P.PROFILES_VERSION, "profiles")
            self._send(0, P.REQUEST_PROFILE_LIST)
            return P.parse_profile_list(self._read_until(P.REQUEST_PROFILE_LIST))
        return self._call(go)

    # ── writing (the server sends no answer) ──────────────────────────────
    def load_profile(self, name):
        def go():
            self._need(P.PROFILES_VERSION, "profiles")
            self._send(0, P.REQUEST_LOAD_PROFILE, str(name).encode("utf-8") + b"\0")
        return self._call(go)

    def set_custom_mode(self, dev_idx):
        return self._call(lambda: self._send(dev_idx, P.RGBCONTROLLER_SETCUSTOMMODE))

    def update_leds(self, dev_idx, colors):
        return self._call(lambda: self._send(dev_idx, P.RGBCONTROLLER_UPDATELEDS,
                                             P.leds_payload(colors)))

    def update_zone_leds(self, dev_idx, zone_idx, colors):
        return self._call(lambda: self._send(dev_idx, P.RGBCONTROLLER_UPDATEZONELEDS,
                                             P.zone_leds_payload(zone_idx, colors)))

    def update_mode(self, dev_idx, mode_idx, mode):
        return self._call(lambda: self._send(dev_idx, P.RGBCONTROLLER_UPDATEMODE,
                                             P.mode_payload(mode_idx, mode, self.version)))
