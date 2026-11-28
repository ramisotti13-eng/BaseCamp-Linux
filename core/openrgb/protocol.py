"""The OpenRGB SDK network protocol: packets, the controller data, modes.

Written from OpenRGB's Documentation/OpenRGBSDK.md. Every number is little
endian. A packet is a 16 byte header (the bytes "ORGB", device index, packet
id, payload size, each of the last three a uint32) and the payload.

Protocol versions: this client speaks up to MAX_VERSION (4). A server that
knows more answers with our number; one that does not answer the version
request at all is version 0. What each version adds to the controller data:

    1  vendor string
    3  brightness fields in the modes
    4  segments in the zones

Everything read goes through Reader, which checks every length: a short or
inconsistent packet raises ProtocolError and nothing else.
"""
import struct

MAGIC = b"ORGB"
HEADER = struct.Struct("<4sIII")
MAX_PACKET = 4 * 1024 * 1024
MAX_VERSION = 4
MAX_CONTROLLERS = 1024

REQUEST_CONTROLLER_COUNT = 0
REQUEST_CONTROLLER_DATA = 1
REQUEST_PROTOCOL_VERSION = 40
SET_CLIENT_NAME = 50
DEVICE_LIST_UPDATED = 100
REQUEST_PROFILE_LIST = 150
REQUEST_LOAD_PROFILE = 152
RGBCONTROLLER_UPDATELEDS = 1050
RGBCONTROLLER_UPDATEZONELEDS = 1051
RGBCONTROLLER_SETCUSTOMMODE = 1100
RGBCONTROLLER_UPDATEMODE = 1101

#: Profiles exist from protocol version 2.
PROFILES_VERSION = 2

MODE_FLAG_HAS_PER_LED_COLOR = 1 << 5
MODE_FLAG_HAS_MODE_SPECIFIC_COLOR = 1 << 6
COLOR_MODE_NONE, COLOR_MODE_PER_LED, COLOR_MODE_MODE_SPECIFIC, COLOR_MODE_RANDOM = 0, 1, 2, 3


class ProtocolError(Exception):
    """Data that is not what the protocol says."""


def header(dev_idx, pkt_id, size):
    return HEADER.pack(MAGIC, dev_idx, pkt_id, size)


def parse_header(raw):
    """(dev_idx, pkt_id, size) of 16 header bytes; checks magic and size cap."""
    if len(raw) != HEADER.size:
        raise ProtocolError("a short packet header")
    magic, dev_idx, pkt_id, size = HEADER.unpack(raw)
    if magic != MAGIC:
        raise ProtocolError("this is not an OpenRGB server (bad magic)")
    if size > MAX_PACKET:
        raise ProtocolError("a packet of %d bytes is over the limit" % size)
    return dev_idx, pkt_id, size


def packet(dev_idx, pkt_id, payload=b""):
    return header(dev_idx, pkt_id, len(payload)) + payload


class Reader:
    """Reads numbers and strings from bytes; every read is length checked."""

    def __init__(self, data):
        self.data = bytes(data)
        self.pos = 0

    @property
    def left(self):
        return len(self.data) - self.pos

    def take(self, n):
        if n < 0 or n > self.left:
            raise ProtocolError("the data ends too early")
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def u16(self):
        return struct.unpack("<H", self.take(2))[0]

    def u32(self):
        return struct.unpack("<I", self.take(4))[0]

    def i32(self):
        return struct.unpack("<i", self.take(4))[0]

    def string(self):
        """uint16 length (with the closing NUL), then the bytes."""
        n = self.u16()
        raw = self.take(n)
        return raw.split(b"\0", 1)[0].decode("utf-8", "replace")

    def color(self):
        raw = self.take(4)
        return (raw[0], raw[1], raw[2])


def pack_string(text):
    raw = str(text).encode("utf-8") + b"\0"
    if len(raw) > 0xFFFF:
        raise ProtocolError("a string is too long")
    return struct.pack("<H", len(raw)) + raw


def pack_color(rgb):
    r, g, b = rgb
    return bytes((r & 255, g & 255, b & 255, 0))


class Mode:
    def __init__(self):
        self.name = ""
        self.value = 0
        self.flags = 0
        self.speed_min = self.speed_max = self.speed = 0
        self.brightness_min = self.brightness_max = self.brightness = 0
        self.colors_min = self.colors_max = 0
        self.direction = 0
        self.color_mode = 0
        self.colors = []

    @property
    def per_led(self):
        return bool(self.flags & MODE_FLAG_HAS_PER_LED_COLOR) or self.color_mode == COLOR_MODE_PER_LED

    @property
    def mode_color(self):
        return bool(self.flags & MODE_FLAG_HAS_MODE_SPECIFIC_COLOR) or self.colors_max > 0


class Zone:
    def __init__(self):
        self.name = ""
        self.type = 0
        self.leds_min = self.leds_max = self.leds_count = 0
        self.matrix = None            # (height, width) when the zone has a matrix
        self.segments = []            # [(name, type, start_idx, leds_count)]


class Controller:
    def __init__(self):
        self.index = 0
        self.type = 0
        self.name = self.vendor = self.description = ""
        self.version = self.serial = self.location = ""
        self.active_mode = 0
        self.modes = []
        self.zones = []
        self.leds = []                # [(name, value)]
        self.colors = []              # [(r, g, b)] one per LED

    def mode_named(self, name):
        want = str(name).strip().casefold()
        for i, m in enumerate(self.modes):
            if m.name.casefold() == want:
                return i, m
        return None, None


def read_mode(r, version):
    m = Mode()
    m.name = r.string()
    m.value = r.i32()
    m.flags = r.u32()
    m.speed_min = r.u32()
    m.speed_max = r.u32()
    if version >= 3:
        m.brightness_min = r.u32()
        m.brightness_max = r.u32()
    m.colors_min = r.u32()
    m.colors_max = r.u32()
    m.speed = r.u32()
    if version >= 3:
        m.brightness = r.u32()
    m.direction = r.u32()
    m.color_mode = r.u32()
    n = r.u16()
    if n * 4 > r.left:
        raise ProtocolError("the data ends too early")
    m.colors = [r.color() for _ in range(n)]
    return m


def write_mode(m, version):
    out = [pack_string(m.name), struct.pack("<iII", m.value, m.flags, m.speed_min),
           struct.pack("<I", m.speed_max)]
    if version >= 3:
        out.append(struct.pack("<II", m.brightness_min, m.brightness_max))
    out.append(struct.pack("<III", m.colors_min, m.colors_max, m.speed))
    if version >= 3:
        out.append(struct.pack("<I", m.brightness))
    out.append(struct.pack("<IIH", m.direction, m.color_mode, len(m.colors)))
    out.extend(pack_color(c) for c in m.colors)
    return b"".join(out)


def parse_controller(data, version, index=0):
    """A Controller from the payload of a REQUEST_CONTROLLER_DATA answer."""
    r = Reader(data)
    size = r.u32()
    if size < 4 or size > len(data):
        raise ProtocolError("the controller data is cut short or its size is wrong")
    r = Reader(data[:size])
    r.pos = 4
    c = Controller()
    c.index = index
    c.type = r.i32()
    c.name = r.string()
    if version >= 1:
        c.vendor = r.string()
    c.description = r.string()
    c.version = r.string()
    c.serial = r.string()
    c.location = r.string()
    n_modes = r.u16()
    c.active_mode = r.i32()
    for _ in range(n_modes):
        c.modes.append(read_mode(r, version))
    for _ in range(r.u16()):
        z = Zone()
        z.name = r.string()
        z.type = r.i32()
        z.leds_min, z.leds_max, z.leds_count = r.u32(), r.u32(), r.u32()
        mlen = r.u16()
        if mlen:
            mat = Reader(r.take(mlen))
            h, w = mat.u32(), mat.u32()
            if h * w * 4 > mat.left:
                raise ProtocolError("a zone matrix does not fit")
            z.matrix = (h, w)
        if version >= 4:
            for _s in range(r.u16()):
                z.segments.append((r.string(), r.i32(), r.u32(), r.u32()))
        c.zones.append(z)
    n_leds = r.u16()
    for _ in range(n_leds):
        c.leds.append((r.string(), r.u32()))
    n_colors = r.u16()
    if n_colors * 4 > r.left:
        raise ProtocolError("the data ends too early")
    c.colors = [r.color() for _ in range(n_colors)]
    if c.modes and not 0 <= c.active_mode < len(c.modes):
        c.active_mode = 0
    return c


def leds_payload(colors):
    """UPDATELEDS: size, count, colors."""
    n = len(colors)
    return struct.pack("<IH", 4 + 2 + 4 * n, n) + b"".join(pack_color(c) for c in colors)


def zone_leds_payload(zone_idx, colors):
    """UPDATEZONELEDS: size, zone index, count, colors."""
    n = len(colors)
    return struct.pack("<IIH", 4 + 4 + 2 + 4 * n, zone_idx, n) + b"".join(pack_color(c) for c in colors)


def mode_payload(mode_idx, mode, version):
    """UPDATEMODE: size, mode index, the mode."""
    body = write_mode(mode, version)
    return struct.pack("<Ii", 4 + 4 + len(body), mode_idx) + body


def parse_profile_list(data):
    r = Reader(data)
    size = r.u32()
    if size < 6 or size > len(data):
        raise ProtocolError("the profile list is cut short or its size is wrong")
    r = Reader(data[:size])
    r.pos = 4
    n = r.u16()
    return [r.string() for _ in range(n)]
