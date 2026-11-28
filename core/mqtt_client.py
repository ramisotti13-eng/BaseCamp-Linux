"""A persistent MQTT 3.1.1 client: one worker thread with the socket.

    c = MqttClient("broker.local", 1883, client_id="basecamp-pc",
                   username="ha", password="x",
                   will=("basecamp/pc/status", "offline", True),
                   subscriptions=["basecamp/pc/+/light/set"],
                   on_event=handler)
    c.start()
    c.publish("basecamp/pc/status", "online", retain=True)
    c.stop()

The worker connects (TCP, then TLS when a context is given), sends CONNECT
(clean session, user name and password, keepalive, the Last Will), waits for
the CONNACK, subscribes at QoS 0 and then reads. It sends a PINGREQ when it
sent nothing for half the keepalive and gives the connection up when nothing
came for one and a half keepalives. After a break it connects again, waiting
BACKOFF seconds (2, 4, 8, 16, 32, then 60). publish() only queues a message
and wakes the worker through a socket pair, so a caller never waits on the
network. stop() sends what is queued, then DISCONNECT, and ends the thread.

on_event(kind, *args) is called on the worker thread and must return quickly:
  ("state", status, message)  status: connecting, connected, refused (the
                              broker said no: login, not authorized),
                              unreachable, error, disconnected
  ("message", topic, payload, retain)   payload is bytes

Strict reading: a packet longer than `max_packet` (256 KB) or with a
remaining length of more than four bytes, a topic longer than MAX_TOPIC bytes,
not UTF-8 or with a wildcard or NUL, a PUBLISH at QoS 2, and any packet type a
client never gets end the connection (and the reconnect begins). QoS 1 from a
broker is acknowledged. Pure Python, no third-party package.
"""
import logging
import os
import select
import socket
import ssl
import threading
import time

from core.mqtt_publish import (
    MqttError, _CONNACK, encode_length, encode_str)

log = logging.getLogger("basecamp.core.mqtt")

MAX_PACKET = 256 * 1024
MAX_TOPIC = 512
DEFAULT_KEEPALIVE = 30


class ProtocolError(Exception):
    """The broker sent something an MQTT 3.1.1 broker does not send."""


# ── Packets ─────────────────────────────────────────────────────────────────

def _packet(first, body):
    return bytes([first]) + encode_length(len(body)) + body


def check_topic(topic, wildcards=False):
    """A topic (or a filter with `wildcards`) as UTF-8 bytes, or MqttError."""
    if not isinstance(topic, str) or not topic:
        raise MqttError("no topic")
    raw = topic.encode("utf-8")
    if len(raw) > MAX_TOPIC:
        raise MqttError("the topic is too long")
    if "\0" in topic or (not wildcards and ("#" in topic or "+" in topic)):
        raise MqttError("the topic has a character it may not have")
    return raw


def connect_packet(client_id, username=None, password=None, keepalive=DEFAULT_KEEPALIVE,
                   will=None):
    flags = 0x02                                  # clean session
    payload = encode_str(client_id)
    if will is not None:
        topic, message, retain = will
        check_topic(topic)
        flags |= 0x04 | (0x20 if retain else 0)
        msg = message.encode("utf-8") if isinstance(message, str) else bytes(message)
        payload += encode_str(topic) + len(msg).to_bytes(2, "big") + msg
    if username:
        flags |= 0x80
        payload += encode_str(username)
        if password:
            flags |= 0x40
            payload += encode_str(password)
    head = encode_str("MQTT") + bytes([4, flags]) + int(keepalive).to_bytes(2, "big")
    return _packet(0x10, head + payload)


def publish_packet(topic, payload, retain=False):
    raw = check_topic(topic)
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    body = len(raw).to_bytes(2, "big") + raw + bytes(payload)
    if len(body) > MAX_PACKET:
        raise MqttError("the message is too long")
    return _packet(0x30 | (1 if retain else 0), body)


def subscribe_packet(packet_id, filters):
    body = int(packet_id).to_bytes(2, "big")
    for f in filters:
        raw = check_topic(f, wildcards=True)
        body += len(raw).to_bytes(2, "big") + raw + b"\x00"
    return _packet(0x82, body)


PINGREQ = b"\xc0\x00"
DISCONNECT = b"\xe0\x00"


class PacketReader:
    """Bytes in, (first byte, body) out. ProtocolError on a length that is
    too long or wrongly encoded."""

    def __init__(self, max_packet=MAX_PACKET):
        self.max_packet = max_packet
        self.buf = bytearray()

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            if len(self.buf) < 2:
                return out
            n, mult, i = 0, 1, 1
            while True:
                if i >= len(self.buf):
                    return out              # the length is not all here yet
                d = self.buf[i]
                n += (d & 0x7F) * mult
                i += 1
                if not d & 0x80:
                    break
                if i > 4:
                    raise ProtocolError("the remaining length has more than four bytes")
                mult *= 128
            if n > self.max_packet:
                raise ProtocolError("a packet of %d bytes is over the limit" % n)
            if len(self.buf) < i + n:
                return out
            out.append((self.buf[0], bytes(self.buf[i:i + n])))
            del self.buf[:i + n]


def parse_publish(first, body):
    """(topic, payload, retain, qos, packet id or None), or ProtocolError."""
    qos = (first >> 1) & 3
    if qos == 3:
        raise ProtocolError("a PUBLISH with QoS 3")
    if len(body) < 2:
        raise ProtocolError("a PUBLISH without a topic")
    n = int.from_bytes(body[:2], "big")
    if n == 0 or n > MAX_TOPIC or len(body) < 2 + n:
        raise ProtocolError("a PUBLISH with a bad topic length")
    try:
        topic = body[2:2 + n].decode("utf-8")
    except UnicodeDecodeError:
        raise ProtocolError("a topic that is not UTF-8") from None
    if any(c in topic for c in "#+\0"):
        raise ProtocolError("a topic with a wildcard or NUL")
    i = 2 + n
    pid = None
    if qos:
        if len(body) < i + 2:
            raise ProtocolError("a PUBLISH without its packet id")
        pid = body[i:i + 2]
        i += 2
    return topic, body[i:], bool(first & 1), qos, pid


def tls_context(insecure=False):
    """The TLS settings: the system's certificates, TLS 1.2 or newer, the
    name and the chain checked. `insecure` (a self-signed broker) checks
    neither."""
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _connack_error(code):
    return _CONNACK.get(code, "the broker refused (code %d)" % code)


# ── The client ──────────────────────────────────────────────────────────────

class MqttClient:
    BACKOFF = (2.0, 4.0, 8.0, 16.0, 32.0, 60.0)
    CONNECT_TIMEOUT_S = 5.0

    def __init__(self, host, port, *, client_id=None, username=None, password=None,
                 keepalive=DEFAULT_KEEPALIVE, will=None, tls=None, subscriptions=(),
                 on_event=None, backoff=None, connect=None, clock=time.monotonic,
                 max_packet=MAX_PACKET):
        self.host = host
        self.port = int(port)
        self.client_id = client_id or "basecamp-" + os.urandom(4).hex()
        self.username = username or None
        self.password = password or None
        self.keepalive = max(1, int(keepalive))
        self.will = will
        self.tls = tls
        self.subscriptions = list(subscriptions)
        self.on_event = on_event or (lambda *a: None)
        self.backoff = tuple(backoff or self.BACKOFF)
        self._connect = connect or socket.create_connection
        self._clock = clock
        self.max_packet = max_packet
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._out = []
        self._wake_r, self._wake_w = socket.socketpair()
        self._wake_r.setblocking(False)
        self._wake_w.setblocking(False)
        self._thread = None
        self._pid = 0
        self.connected = False
        self.attempts = 0           # failed tries since the last good connection
        self.connections = 0        # good connections so far
        self.last_error = ""

    # ── From any thread ──────────────────────────────────────────────────
    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="mqtt-client", daemon=True)
        self._thread.start()

    def stop(self, timeout=3.0):
        """Send what is queued, DISCONNECT, end the thread."""
        self._stop.set()
        self._poke()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout)
        for s in (self._wake_r, self._wake_w):
            try:
                s.close()
            except OSError:
                pass

    @property
    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def publish(self, topic, payload, retain=False):
        """Queue a message. False (and nothing queued) while not connected."""
        pkt = publish_packet(topic, payload, retain)
        if not self.connected:
            return False
        with self._lock:
            self._out.append(pkt)
        self._poke()
        return True

    def _poke(self):
        try:
            self._wake_w.send(b"x")
        except OSError:
            pass

    # ── The worker ───────────────────────────────────────────────────────
    def _emit(self, kind, *args):
        try:
            self.on_event(kind, *args)
        except Exception:
            log.exception("mqtt event %s failed", kind)

    def _run(self):
        while not self._stop.is_set():
            self._emit("state", "connecting", "")
            sock = None
            try:
                sock = self._connect((self.host, self.port), self.CONNECT_TIMEOUT_S)
                if self.tls is not None:
                    sock.settimeout(self.CONNECT_TIMEOUT_S)
                    sock = self.tls.wrap_socket(sock, server_hostname=self.host)
            except (ssl.SSLError, ssl.CertificateError) as e:
                self._failed(sock, "error", "TLS: %s" % (getattr(e, "reason", None) or e))
                continue
            except OSError as e:
                status = "unreachable" if isinstance(
                    e, (ConnectionRefusedError, socket.timeout, TimeoutError)) else "error"
                self._failed(sock, status, str(e) or type(e).__name__)
                continue
            status, reason = self._session(sock)
            self._close(sock)
            was = self.connected
            self.connected = False
            with self._lock:
                self._out.clear()
            if self._stop.is_set():
                break
            self.last_error = reason
            if was:
                self._emit("state", "disconnected", reason)
            else:
                self._emit("state", status, reason)
            self._wait()
        self.connected = False

    def _failed(self, sock, status, message):
        self._close(sock)
        self.last_error = message
        self._emit("state", status, message)
        self._wait()

    @staticmethod
    def _close(sock):
        if sock is None:
            return
        try:
            sock.close()
        except OSError:
            pass

    def _wait(self):
        delay = self.backoff[min(self.attempts, len(self.backoff) - 1)]
        self.attempts += 1
        self._stop.wait(delay)

    def _next_pid(self):
        self._pid = self._pid % 65535 + 1
        return self._pid

    def _recv(self, sock):
        try:
            return sock.recv(65536)
        except (BlockingIOError, ssl.SSLWantReadError):
            return None
        except socket.timeout:
            return None

    def _session(self, sock):
        """Talk on one socket until it breaks: (status, why it ended)."""
        reader = PacketReader(self.max_packet)
        try:
            sock.settimeout(self.CONNECT_TIMEOUT_S)
            sock.sendall(connect_packet(self.client_id, self.username, self.password,
                                        self.keepalive, self.will))
            end = self._clock() + self.CONNECT_TIMEOUT_S
            ack = None
            pending = []
            while ack is None:
                if self._stop.is_set():
                    return "error", "stopped"
                left = end - self._clock()
                if left <= 0:
                    return "error", "no CONNACK from the broker"
                sock.settimeout(min(left, 0.5))
                try:
                    data = sock.recv(65536)
                except socket.timeout:
                    continue
                if not data:
                    return "error", "the broker closed the connection"
                for first, body in reader.feed(data):
                    if ack is None:
                        if first != 0x20 or len(body) != 2:
                            return "error", "the broker did not answer like an MQTT broker"
                        ack = body[1]
                    else:
                        pending.append((first, body))
            if ack != 0:
                return "refused", _connack_error(ack)
            if self.subscriptions:
                sock.sendall(subscribe_packet(self._next_pid(), self.subscriptions))
        except ProtocolError as e:
            return "error", str(e)
        except (OSError, MqttError) as e:
            return "error", str(e) or type(e).__name__
        self.connected = True
        self.attempts = 0
        self.connections += 1
        self.last_error = ""
        self._emit("state", "connected", "")
        sock.settimeout(self.CONNECT_TIMEOUT_S)     # for sendall; reads follow select
        now = self._clock()
        last_rx = last_tx = now
        try:
            for first, body in pending:
                self._handle(sock, first, body)
            while True:
                stopping = self._stop.is_set()
                with self._lock:
                    out, self._out = self._out, []
                for pkt in out:
                    sock.sendall(pkt)
                    last_tx = self._clock()
                if stopping:
                    sock.sendall(DISCONNECT)
                    return "stopped", "stopped"
                ready = []
                if not (hasattr(sock, "pending") and sock.pending()):
                    ready, _, _ = select.select([sock, self._wake_r], [], [], 0.25)
                else:
                    ready = [sock]
                if self._wake_r in ready:
                    try:
                        while self._wake_r.recv(256):
                            pass
                    except (BlockingIOError, OSError):
                        pass
                now = self._clock()
                if sock in ready:
                    data = self._recv(sock)
                    if data == b"":
                        return "error", "the broker closed the connection"
                    if data:
                        last_rx = now
                        for first, body in reader.feed(data):
                            self._handle(sock, first, body)
                if now - last_rx > self.keepalive * 1.5:
                    return "error", "no answer from the broker"
                if now - last_tx >= self.keepalive / 2.0:
                    sock.sendall(PINGREQ)
                    last_tx = now
        except ProtocolError as e:
            log.warning("MQTT: %s; the connection is dropped", e)
            return "error", str(e)
        except (OSError, ValueError) as e:
            return "error", str(e) or type(e).__name__

    def _handle(self, sock, first, body):
        kind = first >> 4
        if kind == 3:
            topic, payload, retain, qos, pid = parse_publish(first, body)
            if qos == 2:
                raise ProtocolError("a PUBLISH with QoS 2 (only QoS 0 was asked for)")
            if qos == 1:
                sock.sendall(b"\x40\x02" + pid)
            self._emit("message", topic, payload, retain)
        elif first == 0x90:
            if len(body) < 3:
                raise ProtocolError("a short SUBACK")
            if 0x80 in body[2:]:
                log.warning("MQTT: the broker refused a subscription")
        elif first == 0xD0:
            if body:
                raise ProtocolError("a PINGRESP with a body")
        elif first == 0xB0:
            if len(body) != 2:
                raise ProtocolError("a bad UNSUBACK")
        else:
            raise ProtocolError("a packet a client never gets (0x%02x)" % first)


# ── One test connection ─────────────────────────────────────────────────────

def probe(host, port, username=None, password=None, tls=None, timeout=5.0,
          connect=None):
    """Connect once, read the CONNACK, DISCONNECT: {"ok": True} or {"ok":
    False, "error": code, "message"}. Codes: refused (nothing listens),
    timeout, unreachable, tls, login (wrong user name or password, not
    authorized), protocol (not an MQTT broker). Blocks up to `timeout`."""
    connect = connect or socket.create_connection
    end = time.monotonic() + timeout
    try:
        sock = connect((host, int(port)), timeout)
    except ConnectionRefusedError as e:
        return {"ok": False, "error": "refused", "message": str(e)}
    except (socket.timeout, TimeoutError) as e:
        return {"ok": False, "error": "timeout", "message": str(e) or "timeout"}
    except OSError as e:
        return {"ok": False, "error": "unreachable", "message": str(e)}
    try:
        if tls is not None:
            try:
                sock.settimeout(max(0.1, end - time.monotonic()))
                sock = tls.wrap_socket(sock, server_hostname=host)
            except (ssl.SSLError, ssl.CertificateError) as e:
                return {"ok": False, "error": "tls",
                        "message": str(getattr(e, "reason", None) or e)}
        sock.settimeout(max(0.1, end - time.monotonic()))
        sock.sendall(connect_packet("basecamp-test-" + os.urandom(3).hex(),
                                    username or None, password or None, 10))
        reader = PacketReader()
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return {"ok": False, "error": "timeout", "message": "no CONNACK"}
            sock.settimeout(left)
            try:
                data = sock.recv(65536)
            except (socket.timeout, TimeoutError):
                return {"ok": False, "error": "timeout", "message": "no CONNACK"}
            if not data:
                return {"ok": False, "error": "protocol", "message": "closed"}
            try:
                got = reader.feed(data)
            except ProtocolError as e:
                return {"ok": False, "error": "protocol", "message": str(e)}
            if got:
                first, body = got[0]
                if first != 0x20 or len(body) != 2:
                    return {"ok": False, "error": "protocol",
                            "message": "not an MQTT broker"}
                if body[1] != 0:
                    return {"ok": False, "error": "login" if body[1] in (4, 5) else "protocol",
                            "message": _connack_error(body[1])}
                try:
                    sock.sendall(DISCONNECT)
                except OSError:
                    pass
                return {"ok": True}
    except (ssl.SSLError, ssl.CertificateError) as e:
        return {"ok": False, "error": "tls", "message": str(e)}
    except OSError as e:
        return {"ok": False, "error": "unreachable", "message": str(e)}
    finally:
        try:
            sock.close()
        except OSError:
            pass
