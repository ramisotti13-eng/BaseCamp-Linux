"""An app's icon by its theme icon NAME, as a PNG file. Nothing else.

    find_icon("thunderbird", desktop_entry="org.mozilla.Thunderbird") -> path or None

Only a plain theme name is accepted (letters, digits, . _ + -). A path, a
file:// URI or anything with a "/" or ":" is refused: chat apps put the
sender's avatar there and a notification must never make us open a file of
the user's. The `image-data` hint is never read. PNG only. On Windows there
is no icon theme: the answer is always None.
"""
import os
import re

from core.platform import IS_WINDOWS

NAME_RE = r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,127}$"
SIZES = ("256x256", "128x128", "96x96", "64x64", "48x48", "32x32")
_NAME = re.compile(NAME_RE)
MAX_DESKTOP_BYTES = 64 * 1024


def _env(environ):
    return os.environ if environ is None else environ


def _home(env):
    return env.get("HOME") or os.path.expanduser("~")


def _data_dirs(env):
    home = _home(env)
    out = [env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")]
    dirs = env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    out += [d for d in dirs.split(":") if d]
    out += [os.path.join(home, ".local/share/flatpak/exports/share"),
            "/var/lib/flatpak/exports/share"]
    return out


def icon_dirs(environ=None):
    env = _env(environ)
    return [os.path.join(d, "icons") for d in _data_dirs(env)]


def _look(name, env):
    for base in icon_dirs(env):
        for size in SIZES:
            path = os.path.join(base, "hicolor", size, "apps", name + ".png")
            if os.path.isfile(path):
                return path
    path = os.path.join("/usr/share/pixmaps", name + ".png")
    return path if os.path.isfile(path) else None


def _desktop_icon(entry, env):
    for d in _data_dirs(env):
        path = os.path.join(d, "applications", entry + ".desktop")
        try:
            with open(path, "rb") as f:
                text = f.read(MAX_DESKTOP_BYTES).decode("utf-8", "replace")
        except OSError:
            continue
        in_group = False
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("["):
                if in_group:
                    break
                in_group = line == "[Desktop Entry]"
            elif in_group and line.startswith("Icon="):
                value = line[5:].strip()
                return value if _NAME.match(value) else None
    return None


def find_icon(name, desktop_entry="", environ=None):
    """Path of the app's PNG icon, or None."""
    if IS_WINDOWS:
        return None
    env = _env(environ)
    if isinstance(name, str) and name and _NAME.match(name):
        found = _look(name, env)
        if found:
            return found
    elif name:
        return None
    if isinstance(desktop_entry, str) and _NAME.match(desktop_entry or ""):
        icon = _desktop_icon(desktop_entry, env)
        if icon:
            return _look(icon, env)
    return None
