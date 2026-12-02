"""Playing a sound file, one player process (or MCI alias) per sound.

Linux: pw-play, else paplay, each a child process kept by its Popen handle
and stopped by that handle's PID only. Windows: winmm MCI through
core/platform/sound_play_win.py (WAV and MP3). The rest of the app imports
only this module.
"""
import os
import shutil
import subprocess
import time

from core.platform import IS_WINDOWS

FORMATS_LINUX = (".wav", ".ogg", ".oga", ".opus", ".flac", ".mp3")
FORMATS_WINDOWS = (".wav", ".mp3")

#: Tests set these.
WINDOWS = IS_WINDOWS
popen = subprocess.Popen


class SoundPlayError(Exception):
    """A sound could not be played. .code: no_player, bad_format, failed."""

    def __init__(self, code, text=""):
        super().__init__(text or code)
        self.code = code


class Handle:
    """One running sound: pid (None where there is no process), the target
    it plays to, when it started and the platform object (proc or alias)."""

    def __init__(self, pid=None, target=None, proc=None, alias=None):
        self.pid = pid
        self.target = target
        self.started = time.monotonic()
        self.proc = proc
        self.alias = alias
        self.closed = False


def _win():
    from core.platform import sound_play_win
    return sound_play_win


def _child_env():
    from core.platform import audio
    return audio._child_env()


def formats():
    return FORMATS_WINDOWS if WINDOWS else FORMATS_LINUX


def available(which=shutil.which):
    """None when playing works, else why not: no_player (Linux), no_mci."""
    if WINDOWS:
        return None if _win().mci_available() else "no_mci"
    if which("pw-play") or which("paplay"):
        return None
    return "no_player"


def command(path, volume, target=None, which=shutil.which):
    """The player's command line (Linux): pw-play, else paplay."""
    try:
        vol = max(0, min(100, int(volume)))
    except (TypeError, ValueError):
        vol = 100
    if which("pw-play"):
        cmd = ["pw-play", "--volume", "%.2f" % (vol / 100.0)]
        if target:
            cmd += ["--target", str(target)]
        return cmd + [path]
    if which("paplay"):
        cmd = ["paplay", "--volume", str(int(round(65536 * vol / 100.0)))]
        if target:
            cmd += ["--device", str(target)]
        return cmd + [path]
    raise SoundPlayError("no_player", "neither pw-play nor paplay is installed")


def _check_format(path):
    if os.path.splitext(str(path))[1].lower() not in formats():
        raise SoundPlayError("bad_format", "not a playable sound file: %s" % os.path.basename(str(path)))


def play(path, volume=100, target=None):
    _check_format(path)
    if WINDOWS:
        return _win().play(path, volume, target)
    cmd = command(path, volume, target)
    try:
        proc = popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.PIPE, env=_child_env())
    except OSError as exc:
        raise SoundPlayError("failed", str(exc)[:200])
    return Handle(pid=getattr(proc, "pid", None), target=target, proc=proc)


def stop(handle, timeout=1.0):
    """End one sound: terminate, wait `timeout`, kill if it is still there."""
    if WINDOWS:
        return _win().stop(handle, timeout)
    proc = handle.proc
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        return
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            return
        time.sleep(0.01)
    try:
        proc.kill()
    except OSError:
        pass
    end = time.monotonic() + 1.0
    while proc.poll() is None and time.monotonic() < end:
        time.sleep(0.01)


def is_playing(handle):
    if WINDOWS:
        return _win().is_playing(handle)
    return handle.proc is not None and handle.proc.poll() is None


def wait(handle):
    """Block until the player ends: (return code, error text, 200 chars)."""
    if WINDOWS:
        return _win().wait(handle)
    try:
        _out, err = handle.proc.communicate()
    except Exception as exc:                   # a closed pipe after a stop
        return (handle.proc.poll() or 0), str(exc)[:200]
    if isinstance(err, bytes):
        err = err.decode("utf-8", "replace")
    return handle.proc.poll() or 0, (err or "").strip()[:200]
