"""Timer, stopwatch and counter keys: the state of each, without any drawing.

Three live key types (B6) next to the clock and PC info:

  timer      counts down from a length (1 s to 24 h). Press: start, pause,
             resume. At zero it is "done": it flashes for FLASH_SECONDS and
             plays a short sound if the value says so; a press then clears it.
             The value is "<seconds>[,sound]".
  stopwatch  counts up. Press: start, pause, resume. No value.
  counter    adds a step on each press. The value is "<step>,<start>"
             (defaults 1 and 0).

A reset (the double press) takes a key back to idle: the timer's full length,
0:00, the counter's start value. The interfaces decide what a double press is
(core/devices/displaypad/actions.py); this module has press() and reset().

KeyStates holds one state per key id (any hashable: the DisplayPad uses
("dp", page, key), the virtual pads ("vp", pad, page, key)). The states are in
memory: a page switch keeps them, a restart drops them. A key whose type or
value changed starts over. Nothing here runs while nothing is running: a timer
that counts down has one scheduler call, at its end, so it finishes (and plays
its sound) on a page nobody looks at. What is on screen is the drawer's: it
asks next_change() for when the shown text changes next (aligned to whole
seconds) and calls view() for what to draw.

The clock is the wall clock (a suspended PC keeps counting); a clock set back
never shows a negative time.
"""
import math
import os
import shutil
import struct
import subprocess
import threading
import time
import wave

KINDS = ("timer", "stopwatch", "counter")
MAX_SECONDS = 24 * 3600
FLASH_SECONDS = 10
_EPS = 1e-6
_SLACK = 0.02       # the finish call lands this much after the end


# ── Values ─────────────────────────────────────────────────────────

def _tokens(value):
    return [t.strip() for t in str(value or "").replace(";", ",").split(",")]


def _int(text, default):
    try:
        return int(float(text))
    except (TypeError, ValueError, OverflowError):
        return default


def parse_timer(value):
    """{"seconds": 1..86400, "sound": bool} from a timer key's value."""
    toks = _tokens(value)
    secs = _int(toks[0], 60) if toks and toks[0] else 60
    return {"seconds": max(1, min(MAX_SECONDS, secs)),
            "sound": any(t.lower() == "sound" for t in toks[1:])}


def timer_value(seconds, sound=False):
    secs = max(1, min(MAX_SECONDS, int(seconds)))
    return "%d,sound" % secs if sound else str(secs)


def parse_counter(value):
    """{"step": int, "start": int} from a counter key's value."""
    toks = _tokens(value)
    step = _int(toks[0], 1) if toks and toks[0] else 1
    start = _int(toks[1], 0) if len(toks) > 1 and toks[1] else 0
    lim = 10 ** 9
    return {"step": max(-lim, min(lim, step)), "start": max(-lim, min(lim, start))}


def counter_value(step=1, start=0):
    return "%d,%d" % (int(step), int(start))


def fmt_time(seconds):
    """M:SS, or H:MM:SS from one hour on."""
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return "%d:%02d:%02d" % (h, m, sec) if h else "%d:%02d" % (m, sec)


# ── The sound ──────────────────────────────────────────────────────

def sound_file(folder):
    """A short two-beep WAV in `folder` (made on first use, 880 Hz, mono)."""
    path = os.path.join(folder, "timer-done.wav")
    if os.path.exists(path):
        return path
    os.makedirs(folder, exist_ok=True)
    rate = 22050
    frames = bytearray()
    for _ in range(2):
        n = int(rate * 0.18)
        for i in range(n):
            env = min(1.0, i / 200.0, (n - i) / 400.0)
            frames += struct.pack("<h", int(9000 * env * math.sin(2 * math.pi * 880 * i / rate)))
        frames += b"\x00\x00" * int(rate * 0.1)
    tmp = path + ".tmp"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    os.replace(tmp, path)
    return path


def player_command(path, which=shutil.which):
    """The command that plays `path`: pw-play, else paplay, else None."""
    for prog in ("pw-play", "paplay"):
        if which(prog):
            return [prog, path]
    return None


def play_sound():
    """Play the bundled sound, if a player exists. Never raises, never waits."""
    def run():
        try:
            base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
            cmd = player_command(sound_file(os.path.join(base, "basecamp-linux")))
            if cmd:
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=15, check=False)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True, name="timer-sound").start()


# ── One key ────────────────────────────────────────────────────────

class _Key:
    def __init__(self, kind, value):
        self.kind = kind
        self.value = value
        self.params = (parse_timer(value) if kind == "timer"
                       else parse_counter(value) if kind == "counter" else {})
        self.state = "idle"          # idle | running | paused | done
        self.acc = 0.0               # seconds counted before the last start
        self.t0 = 0.0                # when it last started running
        self.count = self.params.get("start", 0)
        self.done_at = 0.0
        self.handle = None

    def elapsed(self, now):
        run = max(0.0, now - self.t0) if self.state == "running" else 0.0
        return max(0.0, self.acc + run)

    def remaining(self, now):
        return self.params["seconds"] - self.elapsed(now)


class KeyStates:
    """The states of the timer, stopwatch and counter keys.

    `scheduler` has call_later(ms, fn, *args) and cancel(handle), `now` is
    the wall clock, `on_finish(kid)` is called (on the scheduler) when a
    timer reaches zero, `play()` plays the sound of a timer with the sound
    option.
    """

    def __init__(self, scheduler, now=time.time, on_finish=None, play=play_sound):
        self.scheduler = scheduler
        self.now = now
        self.on_finish = on_finish
        self.play = play
        self.keys = {}

    # ── Looking up ────────────────────────────────────────────

    def _get(self, kid, kind, value):
        k = self.keys.get(kid)
        if k is not None and (k.kind != kind or k.value != str(value or "")):
            self._cancel(k)
            k = None
        if k is None:
            k = self.keys[kid] = _Key(kind, str(value or ""))
        if k.kind == "timer" and k.state == "running" and k.remaining(self.now()) <= _EPS:
            self._finish(kid)
        return k

    def drop(self, kid):
        k = self.keys.pop(kid, None)
        if k is not None:
            self._cancel(k)

    def clear(self):
        for kid in list(self.keys):
            self.drop(kid)

    # ── Acting ─────────────────────────────────────────────────

    def press(self, kid, kind, value):
        k = self._get(kid, kind, value)
        now = self.now()
        if kind == "counter":
            k.count += k.params["step"]
            k.state = "idle" if k.count == k.params["start"] else "running"
        elif k.state == "running":
            k.acc = k.elapsed(now)
            k.state = "paused"
            self._cancel(k)
        elif k.state == "done":
            self._reset(k)
        else:
            k.t0 = now
            k.state = "running"
            if kind == "timer":
                self._arm(kid, k)
        return k

    def reset(self, kid, kind, value):
        k = self._get(kid, kind, value)
        self._reset(k)
        return k

    def _reset(self, k):
        self._cancel(k)
        k.state = "idle"
        k.acc = 0.0
        k.count = k.params.get("start", 0)

    def _cancel(self, k):
        if k.handle is not None:
            self.scheduler.cancel(k.handle)
            k.handle = None

    def _arm(self, kid, k):
        self._cancel(k)
        delay = max(0.0, k.remaining(self.now())) + _SLACK
        k.handle = self.scheduler.call_later(int(round(delay * 1000)), self._finish, kid)

    def _finish(self, kid):
        k = self.keys.get(kid)
        if k is None or k.kind != "timer" or k.state != "running":
            return
        now = self.now()
        if k.remaining(now) > _EPS:
            self._arm(kid, k)       # the clock was set back: wait again
            return
        k.handle = None
        k.state = "done"
        k.acc = float(k.params["seconds"])
        k.done_at = now
        if k.params["sound"] and self.play is not None:
            try:
                self.play()
            except Exception:
                pass
        if self.on_finish is not None:
            self.on_finish(kid)

    # ── Showing ───────────────────────────────────────────────

    def view(self, kid, kind, value):
        """What to draw: {text, state, flash, flash_on, frac}. `frac` is the
        part of a timer that has run (0..1)."""
        k = self._get(kid, kind, value)
        now = self.now()
        flash = False
        frac = 0.0
        if kind == "timer":
            total = k.params["seconds"]
            if k.state == "done":
                rem = 0.0
                flash = now - k.done_at < FLASH_SECONDS
            else:
                rem = min(float(total), max(0.0, k.remaining(now)))
            text = fmt_time(math.ceil(rem - _EPS))
            frac = 1.0 - rem / total
        elif kind == "stopwatch":
            text = fmt_time(math.floor(k.elapsed(now) + _EPS))
        else:
            text = str(k.count)
        return {"text": text, "state": k.state, "flash": flash,
                "flash_on": flash and int(max(0.0, now - k.done_at)) % 2 == 0,
                "frac": max(0.0, min(1.0, frac))}

    def next_change(self, kid, kind, value):
        """Seconds until the shown text (or the flash) changes next, or None
        when nothing about this key changes by itself."""
        k = self._get(kid, kind, value)
        now = self.now()
        if kind == "timer" and k.state == "done":
            left = FLASH_SECONDS - (now - k.done_at)
            if left <= 0:
                return None
            into = (now - k.done_at) % 1.0
            return min(left, 1.0 - into) or 1.0
        if k.state != "running" or kind == "counter":
            return None
        if kind == "timer":
            rem = k.remaining(now)
            d = rem - (math.ceil(rem - _EPS) - 1)
        else:
            e = k.elapsed(now)
            d = math.floor(e + _EPS) + 1 - e
        return d if d > _EPS else 1.0

    def running_timer(self):
        """(seconds left, seconds in all) of the running timer that ends first,
        or None. Reads the state only: it never finishes or changes a key."""
        now = self.now()
        best = None
        for k in list(self.keys.values()):
            if k.kind != "timer" or k.state != "running":
                continue
            left = max(0.0, k.remaining(now))
            if best is None or left < best[0]:
                best = (left, float(k.params["seconds"]))
        return best

    def active(self, kid, kind, value):
        """True while the key's picture changes by itself."""
        return self.next_change(kid, kind, value) is not None
