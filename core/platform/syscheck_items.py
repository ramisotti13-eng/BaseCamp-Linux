"""What the system check (core/system_check.py) looks at on this system.

The check itself has no platform switch: it asks here for the list of check
ids, the functions that are not there yet on this system, and the feature
switches (core/features.py) that are off for good until they come.

Linux: the outside programs with their packages and the install button
("tools"), the udev rule ("udev") and the ydotoold service ("daemon").

Windows (W1): the device library ("hid": a `hid` module, or no device
works), the WebView2 runtime ("webview2", shown only) and Mountain Base
Camp's own service ("mountain": it opens the same devices) and the Python
packages of the sound and media functions ("winpkgs", shown only when some
are missing). Since W2 these
work there: key sending (input_win.py), following the session's lock and
sleep (session_win.py) and its idle time (idle_win.py), the volume and the
mute of the default devices with the mic and speaker status keys
(audio_win.py), now playing and the Spotify keys through the media session
(media_win.py) and the music level of the lighting effects
(audio_level_win.py; the effects switch is there, its desktop notifications
part reports itself unavailable). Nothing is installed from the app there.
"""
from core.platform import IS_WINDOWS

LINUX = "linux"
WINDOWS = "windows"

#: The checks per system, in the order of the report.
CHECKS = {
    LINUX: ("tools", "udev", "daemon"),
    WINDOWS: ("hid", "webview2", "winpkgs", "mountain"),
}

#: The functions (core/system_check.FEATURES) that come later on a system.
LATER_FEATURES = {
    LINUX: (),
    WINDOWS: (),
}

#: Whole feature switches (core/features.FEATURES) that come later on a system.
LATER_SWITCHES = {
    LINUX: (),
    WINDOWS: ("notify_keys",),
}

#: The name shown for a system without os-release.
NAMES = {LINUX: "Linux", WINDOWS: "Windows"}


def system():
    """"windows" or "linux" (every other system is treated as Linux)."""
    return WINDOWS if IS_WINDOWS else LINUX


def checks(name=None):
    """The check ids of the system `name` (default: this one)."""
    return CHECKS[name or system()]


def later_features(name=None):
    """The system check's features that are not available yet on `name`."""
    return LATER_FEATURES[name or system()]


def later_switches(name=None):
    """The feature switches that are not available yet on `name`."""
    return LATER_SWITCHES[name or system()]


def system_name(name=None):
    return NAMES[name or system()]
