"""Live values for the Everest Max's display, through Monitor Mode.

Monitor Mode sends the keyboard one byte per slot (`11 81 <slot> 00 <value>`)
and the dial shows the slot of the display mode that is picked, with the
keyboard's own label. This module is the hand-over of our own values for some
of those slots: the app writes a small file, the Monitor Mode controller
(emax_controller.py) reads it every cycle and sends those values instead of
the PC's.

Nothing here talks to the keyboard and nothing writes its flash. A file older
than MAX_AGE_S is ignored, so an app that died stops the override by itself.
"""
import json
import os
import time

#: slot name -> slot number of `11 81`, and the label the keyboard shows for it.
SLOTS = {"cpu": 0, "gpu": 1, "hd": 2, "network": 3, "ram": 4, "apm": 5}
LABELS = {"cpu": "CPU", "gpu": "GPU", "hd": "HD", "network": "NETWORK",
          "ram": "RAM", "apm": "APM"}
STREAM_NAME = "everest_live.json"
MAX_AGE_S = 4.0


def stream_path(config_dir):
    return os.path.join(config_dir, STREAM_NAME)


def write_stream(path, values, now=None):
    """Write {slot name: 0..255}; unknown slots are dropped. Atomic."""
    slots = {}
    for name, v in (values or {}).items():
        if name in SLOTS:
            slots[str(SLOTS[name])] = max(0, min(255, int(v)))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"ts": time.time() if now is None else now, "slots": slots}, f)
    os.replace(tmp, path)


def clear_stream(path):
    try:
        os.remove(path)
    except OSError:
        pass


def read_fresh(path, now=None):
    """{slot number: value} from the file, or {} when it is missing, broken or
    older than MAX_AGE_S."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        ts = float(data["ts"])
        raw = data["slots"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}
    now = time.time() if now is None else now
    # not (age <= MAX) also refuses a NaN time stamp, which every > test lets pass.
    if not isinstance(raw, dict) or not abs(now - ts) <= MAX_AGE_S:
        return {}
    out = {}
    for k, v in raw.items():
        try:
            n, val = int(k), int(v)
        except (TypeError, ValueError, OverflowError):   # 1e400 reads as inf
            continue
        if n in SLOTS.values():
            out[n] = max(0, min(255, val))
    return out
