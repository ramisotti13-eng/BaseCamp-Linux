"""The live LED stream of the Everest Max: the parts on both ends of the pipe.

The application writes one line per frame into the stdin of the controller
process that holds the keyboard (Monitor Mode, or `emax_controller.py stream`
when Monitor Mode is off). The line format, the packets and the allowlist are
in protocol.py.

- StreamWriter (application side): hands lines to the process's stdin from a
  thread of its own. Only the newest frame waits; a new process gets the
  parameter line and the newest frame again.
- FrameInbox (controller side): a reader thread on stdin that keeps only the
  newest frame. A thread, not select(): select() does not work on pipes on
  Windows, and the Windows port runs the same controller.
- StreamSender (controller side): turns a frame into packets. Every packet
  passes protocol.check_stream_packet() before it is written, so nothing in a
  stream can be saved to the keyboard.

No pyusb here: the controller hands in its write and read functions.
"""
import json
import os
import threading
import time

from core.devices.everest_max import protocol as P

STREAM_MARKER = "everest_max_stream_active"     # the keyboard may show a stream frame
RESTORE_WAIT_S = 3.0        # a restore that finds no process to go to is given up
ECHO_READS = 4              # packets read while waiting for one echo
ECHO_TIMEOUT_MS = 200
ENTER_SETTLE_S = 0.150      # the keyboard needs this after a mode or profile packet


def settings_path(config_dir):
    return os.path.join(config_dir, P.STREAM_SETTINGS_FILE)


def clear_marker(path):
    """Remove the stream marker once the lighting is back. Only that file:
    the path comes over the pipe."""
    if not isinstance(path, str) or os.path.basename(path) != STREAM_MARKER:
        return
    try:
        os.remove(path)
    except OSError:
        pass


def step(inbox, sender):
    """Handle what waits in the inbox, in order: an end, a restore, the
    newest frame. Used by the controller's loops (and the tests' fake
    controller). A refused packet raises P.StreamRefused."""
    if inbox.take_end():
        sender.reset()
    spec = inbox.take_restore()
    if spec is not None:
        sender.configure(inbox.cfg)
        sender.restore(spec)
        clear_marker(spec.get("marker"))
    frame = inbox.take()
    if frame is not None:
        sender.configure(inbox.cfg)
        sender.send(frame)


def load_settings(config_dir):
    """The stream parameters from CONFIG_DIR/everest_max_stream.json, with
    the defaults for anything missing or broken."""
    try:
        with open(settings_path(config_dir), encoding="utf-8") as f:
            return P.stream_settings(json.load(f))
    except (OSError, ValueError):
        return P.stream_settings(None)


# ── Controller side ──────────────────────────────────────────────────────────

class FdLines:
    """readline() over a file descriptor through os.read, for FrameInbox.

    Not sys.stdin.buffer: its reader thread sits in a read until the pipe
    closes, holding the buffer's lock, and Python's shutdown then aborts the
    controller ("could not acquire lock for <_io.BufferedReader
    name='<stdin>'> at interpreter shutdown"); every end of Monitor Mode left
    a core dump (a Nobara test PC, 2026-11-26). Without an io object there is no
    lock."""

    CHUNK = 65536

    def __init__(self, fd, read=os.read):
        self._fd = fd
        self._read = read
        self._buf = b""
        self._eof = False

    def readline(self):
        while True:
            i = self._buf.find(b"\n")
            if i >= 0:
                line, self._buf = self._buf[:i + 1], self._buf[i + 1:]
                return line
            if self._eof:
                line, self._buf = self._buf, b""
                return line
            chunk = self._read(self._fd, self.CHUNK)
            if chunk:
                self._buf += chunk
            else:
                self._eof = True


class FrameInbox:
    """Reads lines from `stream` (bytes or text) on a daemon thread.

    take() gives the newest frame not taken yet (older ones are dropped),
    take_end() whether an `end` line came, `cfg` the last parameters, and
    `closed` is True once the stream ended (EOF or an error)."""

    def __init__(self, stream, start=True):
        self._stream = stream
        self._cond = threading.Condition()
        self._frame = None
        self._end = False
        self._restore = None
        self.cfg = P.stream_settings(None)
        self.closed = False
        self.frames_in = 0          # frame lines read
        self.dropped = 0            # frames replaced before they were taken
        self.bad = 0                # lines that were not understood
        self._thread = None
        if start:
            self.start()

    def start(self):
        self._thread = threading.Thread(target=self._read, name="led-stream-inbox", daemon=True)
        self._thread.start()

    def feed(self, line):
        """One line, as the reader thread hands it on (also for tests)."""
        if isinstance(line, bytes):
            line = line.decode("utf-8", errors="replace")
        msg = P.decode_line(line) if line.strip() else None
        with self._cond:
            if msg is None:
                if line.strip():
                    self.bad += 1
                return
            kind, value = msg
            if kind == "frame":
                if self._frame is not None:
                    self.dropped += 1
                self._frame = value
                self.frames_in += 1
            elif kind == "cfg":
                self.cfg = value
            elif kind == "restore":
                self._frame = None          # the saved lighting wins over older frames
                self._restore = value
            else:
                self._frame = None
                self._end = True
            self._cond.notify_all()

    def _read(self):
        try:
            readline = self._stream.readline
            while True:
                line = readline()
                if not line:
                    break
                self.feed(line)
        except (OSError, ValueError):
            pass
        finally:
            with self._cond:
                self.closed = True
                self._cond.notify_all()

    def _waiting(self):
        return self._frame is not None or self._end or self._restore is not None

    def pending(self):
        with self._cond:
            return self._waiting()

    def wait(self, timeout):
        """Wait up to `timeout` seconds for a frame, a restore or an end;
        True if one is there."""
        with self._cond:
            if not self._waiting() and not self.closed:
                self._cond.wait(max(0.0, timeout))
            return self._waiting()

    def take_restore(self):
        with self._cond:
            spec, self._restore = self._restore, None
            return spec

    def take(self):
        with self._cond:
            frame, self._frame = self._frame, None
            return frame

    def take_end(self):
        with self._cond:
            end, self._end = self._end, False
            return end


class StreamSender:
    """Sends frames: custom mode once, then only the frame packets.

    `write(pkt)` writes one 64-byte packet, `read(timeout_ms)` returns the
    next packet from the keyboard (empty or all zeros on a time-out),
    `on_other(pkt)` gets every packet read that is not the awaited echo (key
    reports in Monitor Mode)."""

    def __init__(self, write, read, sleep=time.sleep, on_other=None, settings=None):
        self._write = write
        self._read = read
        self._sleep = sleep
        self.on_other = on_other
        self.cfg = P.stream_settings(settings)
        self.entered = False
        self.frames = 0
        self.packets = 0
        self.missed_echoes = 0

    def configure(self, settings):
        new = P.stream_settings(settings)
        if (new["enter"], new["profile"]) != (self.cfg["enter"], self.cfg["profile"]):
            self.entered = False
        self.cfg = new

    def reset(self):
        """Custom mode has to be entered again (a reclaim, a resume, an end)."""
        self.entered = False

    def _send(self, pkt, check=P.check_stream_packet):
        check(pkt)                          # raises: nothing else goes out
        self._write(pkt)
        self.packets += 1
        if self.cfg["echo"]:
            self._await_echo(pkt)
        gap = self.cfg["gap_ms"]
        if gap:
            self._sleep(gap / 1000.0)

    def _await_echo(self, pkt):
        for _ in range(ECHO_READS):
            r = self._read(ECHO_TIMEOUT_MS)
            if not r or not any(r):
                break
            if bytes(r[:2]) == bytes(pkt[:2]):
                return
            if self.on_other is not None:
                self.on_other(r)
        self.missed_echoes += 1

    def enter(self, brightness):
        for pkt in P.stream_enter_packets(self.cfg, brightness):
            self._send(pkt)
            if pkt[1] != 0xa0:
                self._sleep(ENTER_SETTLE_S)
        self.entered = True

    def restore(self, spec):
        """Put the saved lighting back (P.encode_restore): the per-key
        colours as one more frame with the ring, or the plain effect packet
        twice (as set_rgb). Every packet passes P.check_restore_packet. The
        next frame enters custom mode again."""
        pkts = P.restore_packets(spec)
        if spec["kind"] == "keys":
            if not self.entered:
                self.enter(spec["brightness"])
            for pkt in pkts:
                self._send(pkt, P.check_restore_packet)
        else:
            for n, pkt in enumerate(pkts):
                self._send(pkt, P.check_restore_packet)
                if n == 0:
                    self._sleep(ENTER_SETTLE_S)     # as set_rgb: the second one switches
        self.entered = False

    def send(self, frame):
        """Send one frame (leds, side or None, brightness)."""
        leds, side, bri = frame
        if not self.entered:
            self.enter(bri)
        for pkt in P.stream_frame_packets(leds, side if self.cfg["ring"] else None, bri):
            self._send(pkt)
        self.frames += 1


# ── Application side ─────────────────────────────────────────────────────────

class StreamWriter:
    """Hands lines to the controller process that holds the keyboard.

    `target()` returns that process (with a `stdin` to write bytes to) or
    None while there is none (a job holds the keyboard, nothing started yet).
    put() replaces the waiting frame and never blocks: a slow or stuck
    process holds up only this thread. A process seen for the first time gets
    the parameter line first, and the newest frame again."""

    POLL_S = 0.25

    def __init__(self, target):
        self._target = target
        self._cond = threading.Condition()
        self._cfg_line = P.encode_cfg(None)
        self._frame = None          # the newest frame line
        self._fresh = False         # not written to the current process yet
        self._end = False
        self._restore = None        # (line, on_done, give-up time)
        self._proc = None           # the process that has the parameters
        self._closed = False
        self._thread = None
        self.lines = 0              # lines written (for tests)

    def _ensure(self):
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, name="everest-led-stream", daemon=True)
            self._thread.start()

    def configure(self, settings):
        with self._cond:
            self._cfg_line = P.encode_cfg(settings)
            self._proc = None
            self._ensure()
            self._cond.notify_all()

    def put(self, line):
        with self._cond:
            self._frame = line
            self._fresh = True
            self._end = False
            self._ensure()
            self._cond.notify_all()

    def end(self):
        """The stream is over: drop the waiting frame, tell the process."""
        with self._cond:
            self._frame = None
            self._fresh = False
            self._end = True
            self._ensure()
            self._cond.notify_all()

    def restore(self, line, on_done):
        """Hand the restore line to the process instead of further frames;
        on_done(True) once written, on_done(False) when no process took it
        within RESTORE_WAIT_S. Called on this writer's thread."""
        with self._cond:
            self._frame = None
            self._fresh = False
            self._end = False
            self._restore = (line, on_done, time.monotonic() + RESTORE_WAIT_S)
            self._ensure()
            self._cond.notify_all()

    def poke(self):
        """The process may have changed: look again now."""
        with self._cond:
            self._cond.notify_all()

    def close(self):
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def _next(self, proc):
        """(stdin, lines, on_done) to write to `proc` now, or None to wait."""
        stdin = getattr(proc, "stdin", None) if proc is not None else None
        if stdin is None:
            return None
        new = proc is not self._proc
        if self._restore is not None:
            line, on_done, _ = self._restore
            self._restore = None
            lines = [self._cfg_line] if new else []
            self._proc = proc
            return stdin, lines + [line], on_done
        lines = []
        if self._end:
            self._end = False
            if not new:
                lines.append(P.END_LINE)
        if self._frame is not None and (self._fresh or new):
            if new:
                lines.append(self._cfg_line)
                self._proc = proc
            lines.append(self._frame)
            self._fresh = False
        return (stdin, lines, None) if lines else None

    def _run(self):
        while True:
            # Asked outside our lock: target() takes the service's lock, and
            # the service calls put() with its lock held.
            proc = self._target()
            given_up = None
            with self._cond:
                if self._closed:
                    return
                job = self._next(proc)
                if job is None:
                    r = self._restore
                    if r is not None and time.monotonic() >= r[2]:
                        self._restore = None
                        given_up = r[1]
                    else:
                        self._cond.wait(self.POLL_S)
                        continue
            if given_up is not None:
                given_up(False)
                continue
            stdin, lines, on_done = job
            ok = True
            try:
                stdin.write("".join(lines).encode("utf-8"))
                stdin.flush()
                self.lines += len(lines)
            except (OSError, ValueError, AttributeError):
                ok = False  # the process is gone; the service notices that itself
            if on_done is not None:
                on_done(ok)
