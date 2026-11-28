"""Companion's Satellite API: lines, their fields, the host check.

A line is a command and `KEY=VALUE` fields, separated by spaces. A value
with spaces is in double quotes; a quote or backslash inside one has a
backslash before it. A field without `=` is a flag (true). Anything else
in a line is left alone: what we do not know we ignore.

    parse_line('KEY-STATE DEVICEID=x KEY=3 TYPE=BUTTON')
        -> ("KEY-STATE", ["DEVICEID=x", ...], {"DEVICEID": "x", "KEY": "3", "TYPE": "BUTTON"})
    format_line("KEY-PRESS", DEVICEID="x", KEY=3, PRESSED=True)
        -> 'KEY-PRESS DEVICEID=x KEY=3 PRESSED=true'

LineReader cuts the byte stream into lines and drops a line longer than
MAX_LINE (it reads on to the end of that line and throws it away).
"""
import base64
import binascii
import ipaddress
import re

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 16622
#: The longest line we take. A 102 px key is about 42 KB of base64.
MAX_LINE = 2 * 1024 * 1024

_HOSTNAME = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)"
                       r"(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?$")


def clean_host(host):
    """The host as given, stripped, or None when it is not a hostname or an
    IP address (a URL, a path, spaces, a port glued on are all refused)."""
    if not isinstance(host, str):
        return None
    host = host.strip()
    if not host or len(host) > 253:
        return None
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    if _HOSTNAME.match(host) and not host.replace(".", "").isdigit():
        return host
    return None


def clean_port(port):
    """An int 1..65535, or None."""
    if isinstance(port, bool):
        return None
    try:
        p = int(str(port).strip())
    except (TypeError, ValueError):
        return None
    return p if 1 <= p <= 65535 else None


def _tokens(text):
    """Split on spaces, keeping double-quoted parts (with \\" and \\\\) whole."""
    out, cur, i, n = [], [], 0, len(text)
    quoted = False
    started = False
    while i < n:
        c = text[i]
        if quoted:
            if c == "\\" and i + 1 < n:
                cur.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                quoted = False
            else:
                cur.append(c)
        elif c == '"':
            quoted = True
            started = True
        elif c in " \t":
            if cur or started:
                out.append("".join(cur))
            cur, started = [], False
        else:
            cur.append(c)
            started = True
        i += 1
    if cur or started:
        out.append("".join(cur))
    return out


def parse_line(line):
    """(command, [raw fields], {KEY: value}) of a line, or None for an empty one.
    A flag without '=' has the value "true"."""
    if isinstance(line, bytes):
        line = line.decode("utf-8", "replace")
    line = line.strip()
    if not line:
        return None
    parts = _tokens(line)
    if not parts:
        return None
    cmd = parts[0].upper()
    fields = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            fields[k.upper()] = v
        else:
            fields[p.upper()] = "true"
    return cmd, parts[1:], fields


def quote(value):
    """A value as it goes into a line: as it is when it is safe, else quoted."""
    if isinstance(value, bool):
        return "true" if value else "false"
    s = str(value).replace("\r", " ").replace("\n", " ")
    if s and re.match(r'^[A-Za-z0-9_.:#/+=-]+$', s):
        return s
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def format_line(cmd, *args, **fields):
    """`cmd`, then plain arguments, then the fields in the order given."""
    out = [cmd] + [str(a) for a in args]
    out += ["%s=%s" % (k, quote(v)) for k, v in fields.items()]
    return " ".join(out)


def is_true(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def b64(value):
    """Bytes of a base64 field, or None when it is missing or broken."""
    if not value:
        return None
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None


def text_of(fields):
    """The TEXT of a KEY-STATE: base64 in the API, plain in very old servers."""
    raw = fields.get("TEXT")
    if not raw:
        return ""
    data = b64(raw)
    if data is None:
        return raw
    return data.decode("utf-8", "replace")


class LineReader:
    """Bytes in, whole lines out. A line longer than `limit` is dropped:
    `dropped` counts them."""

    def __init__(self, limit=MAX_LINE):
        self.limit = limit
        self.buf = bytearray()
        self.skipping = False
        self.dropped = 0

    def feed(self, data):
        out = []
        self.buf += data
        while True:
            nl = self.buf.find(b"\n")
            if nl < 0:
                if len(self.buf) > self.limit:
                    if not self.skipping:
                        self.dropped += 1
                    self.skipping = True
                    self.buf.clear()
                return out
            line = bytes(self.buf[:nl])
            del self.buf[:nl + 1]
            if self.skipping:
                self.skipping = False
                continue
            if len(line) > self.limit:
                self.dropped += 1
                continue
            out.append(line.rstrip(b"\r").decode("utf-8", "replace"))
