"""A minimal MQTT 3.1.1 client that publishes one message.

    publish("broker.local", 1883, "home/light", "on", user="me", password="x")

CONNECT (clean session, optional user name and password), wait for the
CONNACK and check its return code, PUBLISH at QoS 0 (optionally retained),
DISCONNECT. No TLS, no subscriptions, no QoS 1 or 2: it is what the "MQTT
publish" key action needs and nothing more. Pure Python, blocking; run it on
a thread of its own. The whole call, connect included, ends within `timeout`
seconds (5 by default) and any failure is an MqttError with a plain message.
"""
import os
import socket
import time

DEFAULT_PORT = 1883
DEFAULT_TIMEOUT = 5.0
KEEPALIVE = 60

_CONNACK = {
    1: "the broker does not support MQTT 3.1.1",
    2: "the broker refused the client id",
    3: "the broker is unavailable",
    4: "wrong user name or password",
    5: "not authorized",
}


class MqttError(Exception):
    pass


def encode_length(n):
    """MQTT's remaining length: 7 bits per byte, low group first, the high
    bit says another byte follows. At most four bytes (268 435 455)."""
    if n < 0 or n > 268435455:
        raise MqttError("the message is too long")
    out = bytearray()
    while True:
        digit = n % 128
        n //= 128
        if n:
            digit |= 0x80
        out.append(digit)
        if not n:
            return bytes(out)


def encode_str(s):
    """A UTF-8 string with its 16 bit length in front."""
    raw = s.encode("utf-8")
    if len(raw) > 65535:
        raise MqttError("a text is too long")
    return len(raw).to_bytes(2, "big") + raw


def _packet(first, body):
    return bytes([first]) + encode_length(len(body)) + body


def connect_packet(client_id, user=None, password=None, keepalive=KEEPALIVE):
    flags = 0x02                                  # clean session
    payload = encode_str(client_id)
    if user:
        flags |= 0x80
        payload += encode_str(user)
        if password:
            flags |= 0x40
            payload += encode_str(password)
    head = encode_str("MQTT") + bytes([4, flags]) + keepalive.to_bytes(2, "big")
    return _packet(0x10, head + payload)


def publish_packet(topic, payload, retain=False):
    body = encode_str(topic) + payload.encode("utf-8")
    return _packet(0x30 | (1 if retain else 0), body)


def _check_topic(topic):
    if not isinstance(topic, str) or not topic:
        raise MqttError("no topic")
    if any(c in topic for c in "#+\0"):
        raise MqttError("a topic to publish to cannot have # or +")


def _read(sock, n, deadline):
    buf = b""
    while len(buf) < n:
        left = deadline - time.monotonic()
        if left <= 0:
            raise MqttError("the broker did not answer in time")
        sock.settimeout(left)
        try:
            chunk = sock.recv(n - len(buf))
        except socket.timeout:
            raise MqttError("the broker did not answer in time") from None
        except OSError as e:
            raise MqttError("the connection broke: %s" % e) from None
        if not chunk:
            raise MqttError("the broker closed the connection")
        buf += chunk
    return buf


def publish(host, port, topic, payload="", *, user=None, password=None,
            retain=False, timeout=DEFAULT_TIMEOUT, client_id=None):
    """Publish `payload` (text) to `topic` on the broker, once."""
    host = (host or "").strip()
    if not host:
        raise MqttError("no broker address")
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise MqttError("the port must be a number") from None
    if not 1 <= port <= 65535:
        raise MqttError("the port must be 1 to 65535")
    _check_topic(topic)
    payload = "" if payload is None else str(payload)
    if client_id is None:
        client_id = "basecamp-" + os.urandom(4).hex()
    connect = connect_packet(client_id, user or None, password or None)
    message = publish_packet(topic, payload, bool(retain))
    deadline = time.monotonic() + timeout
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
    except socket.timeout:
        raise MqttError("no connection to %s:%d in time" % (host, port)) from None
    except OSError as e:
        raise MqttError("no connection to %s:%d (%s)" % (host, port, e)) from None
    try:
        sock.settimeout(max(0.1, deadline - time.monotonic()))
        sock.sendall(connect)
        ack = _read(sock, 4, deadline)
        if ack[0] != 0x20 or ack[1] != 2:
            raise MqttError("the broker did not answer like an MQTT broker")
        if ack[3] != 0:
            raise MqttError(_CONNACK.get(ack[3], "the broker refused (code %d)" % ack[3]))
        sock.sendall(message)
        sock.sendall(b"\xe0\x00")                 # DISCONNECT
    except OSError as e:
        raise MqttError("the connection broke: %s" % e) from None
    finally:
        try:
            sock.close()
        except OSError:
            pass
