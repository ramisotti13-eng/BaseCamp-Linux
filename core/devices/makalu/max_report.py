"""The Makalu Max read-outs the app keeps (#115).

The probe (max_probe.py) writes one JSON report per run. The app saves it,
scrubbed, as CONFIG_DIR/reports/makalu-max-<YYYYmmdd-HHMMSS>.txt; the bug
report adds the newest one as makalu-max-probe.txt.

What scrub() takes out: the home directory (as `~`), the user and host name,
e-mail addresses (through the bug report's Scrubber) and anything that names
a serial number: a key like "serial" or "uniq", and `serial=...`,
`HID_UNIQ=...` in text. What it leaves as it is, since it is the point: the
memory lines, the report descriptors and the raw replies.
"""
import datetime
import json
import os
import re

REPORTS_DIR = "reports"
PREFIX = "makalu-max-"
SUFFIX = ".txt"
HIDDEN = "<hidden>"

#: Keys whose values are the mouse's data, kept byte for byte.
KEEP_KEYS = frozenset(["hex", "descriptor_hex", "reply"])
_SERIAL_KEY = re.compile(r"(?i)serial|uniq")
_SERIAL_TEXT = re.compile(r"(?i)\b(serial(?:[ _-]?(?:number|no))?|hid_uniq|uniq)(\s*[:=]\s*)[^\s,;\"']+")


def reports_dir(config_dir):
    return os.path.join(config_dir, REPORTS_DIR)


def file_name(now=None):
    now = now or datetime.datetime.now()
    return PREFIX + now.strftime("%Y%m%d-%H%M%S") + SUFFIX


def files(config_dir):
    """The saved read-outs, oldest first."""
    folder = reports_dir(config_dir)
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return [os.path.join(folder, n) for n in sorted(names)
            if n.startswith(PREFIX) and n.endswith(SUFFIX)
            and os.path.isfile(os.path.join(folder, n))]


def newest(config_dir):
    """The path of the newest read-out, or None."""
    found = files(config_dir)
    return found[-1] if found else None


def info(path):
    """{name, path, size, created} of a saved read-out, or None."""
    if not path:
        return None
    try:
        size = os.path.getsize(path)
    except OSError:
        return None
    stamp = os.path.basename(path)[len(PREFIX):-len(SUFFIX)]
    try:
        created = datetime.datetime.strptime(stamp, "%Y%m%d-%H%M%S").isoformat(sep=" ")
    except ValueError:
        created = ""
    return {"name": os.path.basename(path), "path": path, "size": size, "created": created}


def _text(s, scrubber):
    for h in scrubber.homes:
        s = s.replace(h, "~")
    s = scrubber._GENERIC_HOME.sub("~", s)
    s = scrubber._EMAIL.sub("<email>", s)
    s = _SERIAL_TEXT.sub(lambda m: m.group(1) + m.group(2) + HIDDEN, s)
    for rx, tag in scrubber.names:
        s = rx.sub(tag, s)
    return s


def scrub_obj(obj, scrubber, key=""):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _SERIAL_KEY.search(str(k)) and v not in ("", None):
                out[k] = HIDDEN
            else:
                out[k] = scrub_obj(v, scrubber, str(k))
        return out
    if isinstance(obj, list):
        return [scrub_obj(v, scrubber, key) for v in obj]
    if isinstance(obj, str) and key not in KEEP_KEYS:
        return _text(obj, scrubber)
    return obj


def scrub(text, scrubber):
    """The report text with private things taken out. JSON stays JSON (with
    the probe's indent); anything else is scrubbed as text."""
    try:
        data = json.loads(text)
    except ValueError:
        return _text(text, scrubber)
    return json.dumps(scrub_obj(data, scrubber), indent=1)


def save(config_dir, text, now=None):
    """Write a read-out; returns its path."""
    folder = reports_dir(config_dir)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, file_name(now))
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)
    return path


def read(path, limit=2 * 1024 * 1024):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read(limit)
