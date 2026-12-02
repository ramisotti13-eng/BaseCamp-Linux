"""The sounds folder: CONFIG_DIR/sounds/, the files sound keys play.

A key names a file by its plain name (`Airhorn-1a2b3c4d.mp3`), never a path,
so backups and .bcpad files stay portable and a phone cannot name a file.
Imported files are called `<clean stem>-<sha1[:8]><ext>`, the extension taken
from the content, so the same file imported twice is one file. Lengths are
read from the headers with the stdlib only.
"""
import copy
import hashlib
import json
import os
import re
import struct

from core.platform import sound_play
from core.remote import uploads

DIR_NAME = "sounds"
MAX_BYTES = 20 * 1024 * 1024
EXTS = (".wav", ".ogg", ".oga", ".opus", ".flac", ".mp3")
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,95}\.(?:wav|ogg|oga|opus|flac|mp3)")
SOUND_TYPES = ("sound", "sound_stop")
NESTED_JSON_TYPES = ("set_key", "popup")
MAX_DEPTH = 16
_HASH_RE = re.compile(r"-[0-9a-f]{8}$")


class SoundFileError(Exception):
    """.code: bad_name, not_found, too_large, bad_format, in_use, write_failed."""

    def __init__(self, code, text=""):
        super().__init__(text or code)
        self.code = code


def sounds_dir(config_dir=None):
    if config_dir is None:
        from shared.config import CONFIG_DIR
        config_dir = CONFIG_DIR
    return os.path.join(config_dir, DIR_NAME)


# ── what a file is ──────────────────────────────────────────────────────────
def sniff(head):
    """The extension a file's first bytes say it has, or None."""
    if not isinstance(head, (bytes, bytearray)) or len(head) < 4:
        return None
    head = bytes(head)
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return ".wav"
    if head[:4] == b"fLaC":
        return ".flac"
    if head[:4] == b"OggS":
        if b"OpusHead" in head[:80]:
            return ".opus"
        if b"\x01vorbis" in head[:80]:
            return ".ogg"
        return None
    if head[:3] == b"ID3":
        return ".mp3"
    if head[0] == 0xFF and head[1] & 0xE0 == 0xE0 and (head[1] >> 1) & 3 != 0 \
            and (head[1] >> 3) & 3 != 1:
        return ".mp3"
    return None


def same_kind(sniffed, ext):
    """True when a sniffed type fits a file extension (Ogg holds Vorbis or Opus)."""
    ogg = (".ogg", ".oga", ".opus")
    ext = (ext or "").lower()
    if sniffed in ogg:
        return ext in ogg
    return sniffed == ext


_MP3_BR1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
_MP3_BR2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
_MP3_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _wav_duration(f, size):
    f.seek(12)
    rate = None
    while True:
        hdr = f.read(8)
        if len(hdr) < 8:
            return None
        cid, clen = hdr[:4], struct.unpack("<I", hdr[4:])[0]
        if cid == b"fmt ":
            body = f.read(min(clen, 16))
            if len(body) < 12:
                return None
            rate = struct.unpack("<I", body[8:12])[0]
            f.seek(clen - len(body) + (clen & 1), 1)
        elif cid == b"data":
            avail = size - f.tell()
            n = clen if clen <= avail else avail
            return n / rate if rate else None
        else:
            f.seek(clen + (clen & 1), 1)


def _flac_duration(f):
    f.seek(4)
    hdr = f.read(4)
    if len(hdr) < 4 or hdr[0] & 0x7F != 0:
        return None
    body = f.read(34)
    if len(body) < 18:
        return None
    v = struct.unpack(">Q", body[10:18])[0]
    rate, total = v >> 44, v & ((1 << 36) - 1)
    return total / rate if rate and total else None


def _ogg_duration(f, size):
    f.seek(0)
    page = f.read(512)
    if page[:4] != b"OggS" or len(page) < 28:
        return None
    nseg = page[26]
    body = page[27 + nseg:]
    if body[:8] == b"OpusHead" and len(body) >= 12:
        pre = struct.unpack("<H", body[10:12])[0]
        rate = 48000
    elif body[:7] == b"\x01vorbis" and len(body) >= 16:
        pre = 0
        rate = struct.unpack("<I", body[12:16])[0]
    else:
        return None
    tail = min(size, 65536)
    f.seek(size - tail)
    data = f.read(tail)
    at = data.rfind(b"OggS")
    if at < 0 or len(data) - at < 14:
        return None
    granule = struct.unpack("<q", data[at + 6:at + 14])[0]
    if granule <= 0 or not rate:
        return None
    n = granule - pre
    return n / rate if n > 0 else None


def _mp3_duration(f, size):
    f.seek(0)
    head = f.read(10)
    pos = 0
    if head[:3] == b"ID3" and len(head) == 10:
        sz = ((head[6] & 0x7F) << 21) | ((head[7] & 0x7F) << 14) | ((head[8] & 0x7F) << 7) | (head[9] & 0x7F)
        pos = 10 + sz + (10 if head[5] & 0x10 else 0)
    f.seek(pos)
    buf = f.read(65536)
    for i in range(len(buf) - 4):
        if buf[i] != 0xFF or buf[i + 1] & 0xE0 != 0xE0:
            continue
        b1, b2, b3 = buf[i + 1], buf[i + 2], buf[i + 3]
        ver, layer = (b1 >> 3) & 3, (b1 >> 1) & 3
        bri, sri = b2 >> 4, (b2 >> 2) & 3
        if ver == 1 or layer != 1 or bri in (0, 15) or sri == 3:
            continue
        rate = _MP3_RATES[ver][sri]
        kbps = (_MP3_BR1 if ver == 3 else _MP3_BR2)[bri]
        spf = 1152 if ver == 3 else 576
        mono = (b3 >> 6) == 3
        side = (17 if mono else 32) if ver == 3 else (9 if mono else 17)
        xoff = i + 4 + (2 if not b1 & 1 else 0) + side
        tag = buf[xoff:xoff + 12]
        if tag[:4] in (b"Xing", b"Info") and len(tag) >= 12 and tag[7] & 1:
            frames = struct.unpack(">I", tag[8:12])[0]
            if frames:
                return frames * spf / rate
        return (size - (pos + i)) * 8 / (kbps * 1000.0)
    return None


def duration_s(path):
    """The length of a sound file in seconds, or None when it cannot be told."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(64)
            kind = sniff(head)
            if kind == ".wav":
                d = _wav_duration(f, size)
            elif kind == ".flac":
                d = _flac_duration(f)
            elif kind in (".ogg", ".opus"):
                d = _ogg_duration(f, size)
            elif kind == ".mp3":
                d = _mp3_duration(f, size)
            else:
                d = None
        return float(d) if d and d > 0 else None
    except Exception:
        return None


# ── names and the folder ─────────────────────────────────────────────────────
def label_of(name):
    stem = os.path.splitext(str(name))[0]
    return _HASH_RE.sub("", stem)


def path_of(name, folder=None):
    """The real path of a sound in the folder; the name is checked first."""
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise SoundFileError("bad_name", "not a sound file name: %r" % (name,))
    folder = folder or sounds_dir()
    path = os.path.join(folder, name)
    if os.path.islink(path) or os.path.dirname(os.path.realpath(path)) != os.path.realpath(folder):
        raise SoundFileError("bad_name", "not a sound file name: %r" % (name,))
    if not os.path.isfile(path):
        raise SoundFileError("not_found", "no sound %s" % name)
    return path


def _entry(name, path):
    try:
        size = os.path.getsize(path)
    except OSError:
        size = 0
    return {"file": name, "label": label_of(name), "size": size, "duration": duration_s(path)}


def import_bytes(data, name, folder=None):
    if len(data) > MAX_BYTES:
        raise SoundFileError("too_large", "the file is bigger than 20 MB")
    ext = sniff(data[:96])
    if ext is None or ext not in sound_play.formats():
        raise SoundFileError("bad_format", "not a sound file this system can play")
    stem = os.path.splitext(uploads.clean_file_name(name or "", ext="", default="sound"))[0]
    stem = re.sub(r"^[^A-Za-z0-9]+", "", _HASH_RE.sub("", stem))[:70].rstrip(" .") or "sound"
    final = "%s-%s%s" % (stem, hashlib.sha1(data).hexdigest()[:8], ext)
    folder = folder or sounds_dir()
    path = os.path.join(folder, final)
    try:
        if not (os.path.isfile(path) and os.path.getsize(path) == len(data)):
            os.makedirs(folder, exist_ok=True)
            part = path + ".part"
            with open(part, "wb") as f:
                f.write(data)
            os.replace(part, path)
    except OSError as exc:
        raise SoundFileError("write_failed", str(exc))
    return _entry(final, path)


def import_file(src, folder=None):
    try:
        with open(src, "rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as exc:
        raise SoundFileError("not_found", str(exc))
    return import_bytes(data, os.path.basename(str(src)), folder)


def list_sounds(folder=None):
    folder = folder or sounds_dir()
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    for name in names:
        path = os.path.join(folder, name)
        if NAME_RE.fullmatch(name) and os.path.isfile(path) and not os.path.islink(path):
            out.append(_entry(name, path))
    out.sort(key=lambda e: (e["label"].casefold(), e["file"]))
    return out


# ── sounds inside key actions ───────────────────────────────────────────────
def _value_dict(value):
    """The dict of a sound key's value (a JSON string or a dict), or None."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            d = json.loads(value)
        except ValueError:
            return None
        return d if isinstance(d, dict) else None
    return None


def sound_ref(action):
    """The file named by a sound or sound_stop action dict; None for "all",
    junk or another type."""
    if not isinstance(action, dict) or action.get("type") not in SOUND_TYPES:
        return None
    d = _value_dict(action.get("action"))
    f = d.get("file") if d else None
    return f if isinstance(f, str) and f else None


def _map_value(value, fn):
    d = _value_dict(value)
    if d is None:
        return value
    f = d.get("file")
    if not isinstance(f, str) or not f:
        return value
    new = fn(f)
    if new == f:
        return value
    d = dict(d)
    d["file"] = new
    return d if isinstance(value, dict) else json.dumps(d)


def _map(node, fn, depth):
    if depth > MAX_DEPTH:
        return node
    if isinstance(node, list):
        return [_map(x, fn, depth + 1) for x in node]
    if not isinstance(node, dict):
        return node
    out = {}
    t = node.get("type")
    for k, v in node.items():
        if k == "action" and t in SOUND_TYPES:
            out[k] = _map_value(v, fn)
        elif k == "action" and t in NESTED_JSON_TYPES and isinstance(v, str):
            out[k] = v
            if v.strip()[:1] in ("{", "["):
                try:
                    parsed = json.loads(v)
                except ValueError:
                    continue
                mapped = _map(parsed, fn, depth + 1)
                if mapped != parsed:
                    out[k] = json.dumps(mapped)
        elif isinstance(v, (dict, list)):
            out[k] = _map(v, fn, depth + 1)
        else:
            out[k] = v
    return out


def map_sound_files(action, fn, _depth=0):
    """A copy of `action` (a dict or list) in which every sound / sound_stop
    action anywhere inside names fn(its file) instead."""
    return _map(copy.deepcopy(action), fn, _depth)


def used_names(config_dir):
    """The sound files any key file of the configuration names."""
    from core import features
    found = set()

    def see(name):
        found.add(name)
        return name

    for path in features.config_files(config_dir):
        data = features._read_json(path)
        if data is not None:
            try:
                _map(data, see, 0)
            except RecursionError:
                pass
    return found


def delete(name, folder=None, config_dir=None, force=False):
    path = path_of(name, folder)
    if not force:
        if config_dir is None:
            from shared.config import CONFIG_DIR
            config_dir = CONFIG_DIR
        if name in used_names(config_dir):
            raise SoundFileError("in_use", "a key still plays %s" % name)
    try:
        # a playing sound keeps the file open on Windows (MCI): stop it first
        from core import sound_keys
        sound_keys.board().stop(json.dumps({"file": name}))
    except Exception:
        pass
    try:
        os.remove(path)
    except OSError as exc:
        raise SoundFileError("write_failed", str(exc))
    return True
