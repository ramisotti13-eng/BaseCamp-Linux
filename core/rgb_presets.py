"""Colour presets of the Everest keyboards: the shipped set plus the user's own.

A pure module: it reads and writes the JSON files it is given and knows
nothing of devices. A name that the shipped file has is built-in; it cannot
be saved over or deleted, but its colours come from the user file when that
has the name (3.x wrote the merged set there), else from the shipped file.
"""
import json
import os
import tempfile

DARK = [20, 20, 20]
WHITE = [255, 255, 255]


def read_dict(path):
    """The JSON object in `path`; {} when missing, empty, broken or no object."""
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _number(v):
    """An int 0..255 for a finite number, else None (strings, bools, inf, nan)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        return max(0, min(255, int(v)))
    except (OverflowError, ValueError):
        return None


def _colour(c):
    """[r, g, b] for a list or tuple of exactly three numbers, else None."""
    if not isinstance(c, (list, tuple)) or len(c) != 3:
        return None
    out = [_number(v) for v in c]
    return None if None in out else out


def _fit(colours, n, pad):
    out = []
    for c in (colours if isinstance(colours, list) else [])[:n]:
        out.append(_colour(c) or list(pad))
    while len(out) < n:
        out.append(list(pad))
    return out


def _brightness(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 100
    try:
        return max(0, min(100, int(value)))
    except (OverflowError, ValueError):
        return 100


def _side(colours, n_side):
    """The ring colours when there are exactly n_side of them, else None (the page keeps its ring)."""
    if not n_side or not isinstance(colours, list) or len(colours) != n_side:
        return None
    return _fit(colours, n_side, WHITE)


def listing(defaults, user, n_leds, n_side):
    """Built-ins first in the shipped order, then own ones sorted by name."""
    entries = []

    def add(name, preset, builtin):
        if not isinstance(preset, dict):
            return
        entries.append({
            "name": name,
            "builtin": builtin,
            "leds": _fit(preset.get("leds"), n_leds, DARK),
            "side": _side(preset.get("side"), n_side),
            "brightness": _brightness(preset.get("brightness", 100)),
        })

    for name, shipped in defaults.items():
        add(name, user[name] if isinstance(user.get(name), dict) else shipped, True)
    for name in sorted((n for n in user if n not in defaults), key=str.lower):
        add(name, user[name], False)
    return entries


def _write(path, data):
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".presets-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(data, indent=2))
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def save(user_path, defaults, name, leds, side, brightness, n_leds, n_side):
    name = (name or "").strip()
    if not name:
        raise ValueError("empty")
    if name in defaults:
        raise ValueError("builtin")
    user = read_dict(user_path)
    entry = {"leds": _fit(leds, n_leds, DARK), "brightness": _brightness(brightness)}
    if side is not None and n_side:
        entry["side"] = _fit(side, n_side, WHITE)
    user[name] = entry
    _write(user_path, user)


def delete(user_path, defaults, name):
    name = (name or "").strip()
    if name in defaults:
        raise ValueError("builtin")
    user = read_dict(user_path)
    if name not in user:
        raise ValueError("missing")
    del user[name]
    _write(user_path, user)


_MESSAGES = {
    "empty": "a preset needs a name",
    "builtin": "a built-in preset cannot be changed",
    "missing": "there is no such preset",
}


class PresetCommands:
    """The three preset commands of an Everest service.

    The service sets PRESET_SHIPPED (file name), PRESET_LEDS, PRESET_SIDE,
    PRESET_USES_SIDE and _preset_user_file(); the results are always the
    fresh list: {presets: [{name, builtin, leds, side or None, brightness}]}.
    """

    PRESET_USES_SIDE = True

    def _preset_defaults(self):
        from shared import config as cfg
        return read_dict(cfg.shipped_path(self.PRESET_SHIPPED))

    def _preset_listing(self):
        return {"presets": listing(self._preset_defaults(),
                                   read_dict(self._preset_user_file()),
                                   self.PRESET_LEDS, self.PRESET_SIDE)}

    def presets(self):
        """The shipped and own colour presets."""
        return self._preset_listing()

    def _preset_change(self, fn):
        from core.commands import CommandError
        try:
            fn(self._preset_user_file(), self._preset_defaults())
        except ValueError as e:
            code = str(e)
            raise CommandError(_MESSAGES.get(code, "the preset could not be changed"),
                               code=code)
        return self._preset_listing()

    def save_preset(self, name, leds, side=None, brightness=100):
        """Save the colours as an own preset; a built-in name is refused."""
        if not self.PRESET_USES_SIDE:
            side = None
        return self._preset_change(
            lambda path, defaults: save(path, defaults, name, leds, side, brightness,
                                        self.PRESET_LEDS, self.PRESET_SIDE))

    def delete_preset(self, name):
        """Delete an own preset; built-in ones stay."""
        return self._preset_change(lambda path, defaults: delete(path, defaults, name))
