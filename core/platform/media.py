"""Which player Now Playing and the Spotify keys talk to on this system.

Linux: MPRIS. The Now Playing tile asks playerctl (core/dashboard/media.
MprisPlayer), the Spotify keys gdbus or playerctl (core/spotify_keys.py),
the Now Playing plugin playerctl; sessions() is None there.

Windows: the system's media session (core/platform/media_win.py), handed
out by sessions(): info(spotify=False, cover=True) -> {title, artist,
album, status, player, art_url, position, length} or None, has(spotify)
-> bool, control(action, spotify=False) -> True / False / None.
"""
import os
import shutil
import subprocess

from core.platform import IS_WINDOWS

#: What a "Media" key can do (core/media_keys.py).
OPS = ("play_pause", "next", "previous", "volume_up", "volume_down", "volume_mute")
PLAYER_OPS = ("play_pause", "next", "previous")
#: Percent per press of a volume key (Linux; Windows steps by its own 2).
STEP = 5
TIMEOUT_S = 3


class MediaError(Exception):
    pass


def sessions():
    """The system's media sessions (Windows), or None where the callers ask
    MPRIS themselves (Linux)."""
    if IS_WINDOWS:
        from core.platform import media_win
        return media_win.SESSIONS
    return None


def player():
    """The Now Playing tile's player, with MprisPlayer's interface
    (core/dashboard/media.py): read(), cover(url), control(action)."""
    from core.dashboard import media
    source = sessions()
    return media.MprisPlayer() if source is None else media.SessionPlayer(source)


def pactl_args(op, step=STEP):
    """pactl's arguments for a volume op on the default output."""
    if op == "volume_up":
        return ["set-sink-volume", "@DEFAULT_SINK@", "+%d%%" % step]
    if op == "volume_down":
        return ["set-sink-volume", "@DEFAULT_SINK@", "-%d%%" % step]
    if op == "volume_mute":
        return ["set-sink-mute", "@DEFAULT_SINK@", "toggle"]
    raise MediaError("not a volume action: %s" % op)


def _run(cmd):
    env = dict(os.environ, LC_ALL="C")
    return subprocess.run(cmd, capture_output=True, timeout=TIMEOUT_S, env=env,
                          encoding="utf-8", errors="replace")


def press(op, player=None, runner=None, which=shutil.which, windows=None, injector=None):
    """A "Media" key's op. Play / pause, next and previous ask the player
    directly (player()): on Wayland a simulated media key often reaches
    nobody. The volume is pactl's default sink on Linux; on Windows the volume
    keys themselves (SendInput), which show the system's volume display. A
    problem raises MediaError. The arguments after `op` are for the tests."""
    if op not in OPS:
        raise MediaError("unknown media action: %r" % op)
    windows = IS_WINDOWS if windows is None else windows
    if op in PLAYER_OPS:
        if not windows and which("playerctl") is None:
            raise MediaError("playerctl is needed for the media keys (install playerctl)")
        (player or globals()["player"]()).control(op)
        return
    if windows:
        if injector is None:
            from core.platform import input as platform_input
            injector = platform_input.injector()
        if injector is None:
            raise MediaError("no way to press the volume keys")
        injector.key_combo(op)
        return
    if which("pactl") is None:
        raise MediaError("pactl is needed for the volume keys")
    r = (runner or _run)(["pactl"] + pactl_args(op))
    if getattr(r, "returncode", 0) != 0:
        raise MediaError((getattr(r, "stderr", "") or "pactl failed").strip()[:200])
