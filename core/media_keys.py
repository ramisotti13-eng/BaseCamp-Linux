"""The "Media" key action: play / pause, next, previous, louder, quieter, mute.

A key's value is one of OPS. Picked from a list in the key's form, so nobody
has to know that a keyboard's play key is called "media_play" (ren: "das muss
viel viel leichter sein").

    play_pause, next, previous   the player that is playing (Linux: MPRIS
                                 through playerctl, Windows: the system's
                                 media session; core/platform/media.player())
    volume_up, volume_down       the default output by STEP percent
    volume_mute                  the default output's mute, toggled

The player is asked directly rather than sent a media key: on Wayland a
simulated key often reaches nobody. The volume on Linux is pactl's default
sink; on Windows the volume keys themselves (SendInput), which show the
system's own volume display.

run() starts a program, so a caller runs it on a thread of its own. A problem
raises MediaKeyError with a short message; the key then flashes red.
"""
from core.platform import media as platform_media

TYPE = "media"
OPS = platform_media.OPS
STEP = platform_media.STEP
MediaKeyError = platform_media.MediaError


def label_key(op):
    """Translation key of an op's name in the key's list."""
    return "media_op_" + op


def options(translate):
    """[{value, label}] for the key's form, in OPS order."""
    return [{"value": op, "label": translate(label_key(op))} for op in OPS]


def run(op, **kw):
    """Do `op` (one of OPS); see core/platform/media.press. `kw` is for the tests."""
    platform_media.press(str(op or "").strip(), **kw)
