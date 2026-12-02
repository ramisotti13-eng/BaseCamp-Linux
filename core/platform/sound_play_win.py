"""Windows half of core/platform/sound_play.py: winmm MCI.

One daemon thread owns MCI (it is not safe to call from many threads);
send(cmd) posts a command string to it and waits for the answer. WAV and
MP3 play; into the VB-Audio cable only WAV goes (MCI "waveaudio" is the one
type that can pick an output device). ctypes is imported inside the
functions so this module imports on Linux too.
"""
import itertools
import os
import queue
import threading
import time

from core.platform.sound_play import Handle, SoundPlayError

#: None = the real MCI worker; tests set a function send(cmd) -> str.
send = None

CABLE_PREFIX = "CABLE Input"
SEND_TIMEOUT_S = 2.0
POLL_S = 0.1

_counter = itertools.count(1)
_jobs = queue.Queue()
_worker = None
_worker_lock = threading.Lock()


def _mci(cmd):
    import ctypes
    winmm = ctypes.windll.winmm
    buf = ctypes.create_unicode_buffer(256)
    rc = winmm.mciSendStringW(cmd, buf, 255, 0)
    if rc:
        err = ctypes.create_unicode_buffer(256)
        winmm.mciGetErrorStringW(rc, err, 255)
        raise SoundPlayError("failed", err.value or ("MCI error %d" % rc))
    return buf.value


def _loop():
    while True:
        cmd, box, done = _jobs.get()
        try:
            box.append(_mci(cmd))
        except BaseException as exc:                 # handed back to the caller
            box.append(exc)
        done.set()


def _real_send(cmd):
    global _worker
    with _worker_lock:
        if _worker is None:
            _worker = threading.Thread(target=_loop, name="sound-mci", daemon=True)
            _worker.start()
    box, done = [], threading.Event()
    _jobs.put((cmd, box, done))
    if not done.wait(SEND_TIMEOUT_S):
        raise SoundPlayError("failed", "MCI did not answer")
    if isinstance(box[0], BaseException):
        raise box[0]
    return box[0]


def _send(cmd):
    return (send or _real_send)(cmd)


def mci_available():
    try:
        import ctypes
        return hasattr(ctypes, "windll")
    except Exception:
        return False


def open_commands(path, alias, volume, device=None):
    """The MCI commands that open and start `path` as `alias`."""
    ext = os.path.splitext(path)[1].lower()
    if device is not None:
        if ext != ".wav":
            raise SoundPlayError("bad_format", "only WAV files go into the cable")
        return ['open "%s" type waveaudio alias %s' % (path, alias),
                "set %s output %d" % (alias, int(device)), "play %s" % alias]
    # WAV goes through mpegvideo too: MCI's waveaudio device knows no "setaudio"
    # (MCI error 261, "unknown command"), so every WAV key failed there.
    vol = max(0, min(1000, int(round(max(0, min(100, int(volume))) * 10))))
    return ['open "%s" type mpegvideo alias %s' % (path, alias),
            "set %s time format milliseconds" % alias,
            "setaudio %s volume to %d" % (alias, vol), "play %s" % alias]


def _close(handle):
    if handle.closed:
        return
    handle.closed = True
    for cmd in ("stop %s" % handle.alias, "close %s" % handle.alias):
        try:
            _send(cmd)
        except Exception:
            pass


def play(path, volume=100, target=None):
    alias = "bcsnd%d" % next(_counter)
    cmds = open_commands(path, alias, volume, target)
    handle = Handle(pid=None, target=target, alias=alias)
    try:
        for cmd in cmds:
            _send(cmd)
    except SoundPlayError:
        _close(handle)
        raise
    except Exception as exc:
        _close(handle)
        raise SoundPlayError("failed", str(exc)[:200])
    return handle


def stop(handle, timeout=1.0):
    _close(handle)


def is_playing(handle):
    if handle.closed:
        return False
    try:
        return _send("status %s mode" % handle.alias).strip() == "playing"
    except Exception:
        return False


def wait(handle):
    """Poll until the sound ends, then close it. (0, "") on a normal end."""
    while not handle.closed and is_playing(handle):
        time.sleep(POLL_S)
    _close(handle)
    return 0, ""


def output_names():
    """The names of the waveOut devices (32 characters at most each)."""
    import ctypes
    from ctypes import wintypes

    class Caps(ctypes.Structure):
        _fields_ = [("mid", wintypes.WORD), ("pid", wintypes.WORD),
                    ("ver", wintypes.UINT), ("name", ctypes.c_wchar * 32),
                    ("formats", wintypes.DWORD), ("channels", wintypes.WORD),
                    ("reserved", wintypes.WORD), ("support", wintypes.DWORD)]
    winmm = ctypes.windll.winmm
    names = []
    for i in range(winmm.waveOutGetNumDevs()):
        caps = Caps()
        if winmm.waveOutGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            names.append(caps.name)
        else:
            names.append("")
    return names


def cable_device(names=None):
    """Index of the VB-Audio cable's input, or None."""
    if names is None:
        try:
            names = output_names()
        except Exception:
            return None
    for i, name in enumerate(names):
        if name.startswith(CABLE_PREFIX):
            return i
    return None
