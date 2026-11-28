"""Which D-key entries Monitor Mode writes into the keyboard when it starts.

Monitor Mode used to write all four D-key actions (`12 08` + `17 aa`, a flash
write) and select their icons (`11 00` + `11 02 ...`) on every start, and a
job pause restarts it, so every lighting change from the app wrote the flash
four times. Now it writes them only when needed:

- on the first Monitor Mode start of an app run, or after the keyboard was
  plugged in again: the app passes a token (run id and plug count) in the
  environment (TOKEN_ENV), and a token other than the one recorded writes all;
- when an entry changed: only the buttons whose (icon, command, type) differ
  from what is recorded as written.

Without a token (the controller started by hand, an older app) everything is
written, as before. The record is CONFIG_DIR/everest_max_dkeys.json; the
controller verbs that write D-keys themselves (write-action, reset-buttons,
icon) update it too. No I/O to the keyboard here.
"""
import json
import os

from core.devices.everest_max import protocol as P

STATE_FILE = "everest_max_dkeys.json"
TOKEN_ENV = "BASECAMP_DKEYS_TOKEN"
BUTTONS = 4
#: The log line Monitor Mode writes (stderr, controller_error.log) for every
#: D-key press it sees; the hardware test kit watches for it.
PRESS_LOG = "D-key: D%d pressed"


def state_path(config_dir):
    return os.path.join(config_dir, STATE_FILE)


def _icon(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return value


def wanted(buttons):
    """The entries Monitor Mode writes at its start: [{icon, cmd, type}] x 4.
    The byte-42 rule stays: "none" or an empty action is written as ":"."""
    out = []
    for i in range(BUTTONS):
        btn = buttons[i] if i < len(buttons) else dict(P.DEFAULT_BUTTON)
        cmd, type_byte = P.startup_flash_entry(btn.get("type", "shell"),
                                                (btn.get("action", "") or "").strip())
        out.append({"icon": _icon(btn.get("icon", P.DEFAULT_BUTTON["icon"])), "cmd": cmd,
                    "type": type_byte})
    return out


def empty():
    return {"token": None, "keys": [None] * BUTTONS}


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return empty()
    if not isinstance(d, dict):
        return empty()
    keys = d.get("keys")
    keys = list(keys)[:BUTTONS] if isinstance(keys, list) else []
    keys = [k if isinstance(k, dict) else None for k in keys] + [None] * (BUTTONS - len(keys))
    token = d.get("token")
    return {"token": token if isinstance(token, str) else None, "keys": keys}


def save(path, state):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(state, f)
        os.replace(tmp, path)
    except OSError:
        pass            # not recorded: the next start writes again


def to_write(state, token, want):
    """The buttons (0-3) to write now."""
    if not token or state.get("token") != token:
        return list(range(BUTTONS))
    return [i for i in range(BUTTONS) if state["keys"][i] != want[i]]


def record(path, index, icon=None, cmd=None, type_byte=None):
    """A verb wrote button `index` itself: note what is there now. A part
    that was not written keeps its recorded value."""
    if not 0 <= index < BUTTONS:
        return
    state = load(path)
    entry = dict(state["keys"][index] or {"icon": None, "cmd": None, "type": None})
    if icon is not None:
        entry["icon"] = _icon(icon)
    if cmd is not None:
        entry["cmd"] = cmd
        entry["type"] = type_byte
    state["keys"][index] = entry
    save(path, state)
