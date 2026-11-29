"""How loud the sound is that the PC plays now (for lighting that follows the music).

    meter = LevelMeter(sensitivity=50)
    reader = LevelReader(meter, on_change)    # on_change(silent), on the reader's thread
    reader.start()                            # "parec", "pw-record" or None (no tool)
    meter.level                               # 0.0 .. 1.0, smoothed; read from any thread
    reader.stop()

The sound comes from the default sink's monitor through a recorder process
writing raw PCM into a pipe: `parec` (PulseAudio's, also on PipeWire through
pipewire-pulse) or `pw-record` (PipeWire's own), 16000 Hz, mono, signed 16
bit. That is 32 kB a second. One thread reads it in blocks of 50 ms and
blocks on the pipe between them; there is no loop that spins. No numpy (not
in the bundle): the RMS of each block, in dBFS, and, only while
`features_on`, a pure-Python FFT of the last FFT_N samples per block for
N_BANDS log-spaced frequency bands, the bass and beats. Each band and the
bass use the scheme below with a reference and a mean of their own.
`source` picks another source than the default sink's monitor (a monitor of
another output, or an input such as a microphone); list_sources() lists them.

LevelMeter turns the dB values into a level that shows what stands out:
a block is measured against the mean of the last MEAN_S seconds (a
threshold `offset_db` above or below it) and the loudest sound of late (the
reference jumps up with a louder block and falls by RELEASE_DB_S). Below
the threshold the level is 0, at the reference 1. So the same music pulses
alike at any volume, and dense music with little swing still goes dark
between its beats. Two earlier versions did not: a fixed 30 dB window sat
at the top with music played loud, and a window hanging from the reference
alone kept dense music between 0.6 and 1.0 (the test PC, 2026-11-27; tuned on
a recording of his music: 13 dB between its quiet and loud blocks, 2 dB
from block to block). `sensitivity` (1..100, "Ausschlag" in the interface)
moves the threshold from OFFSET_CALM_DB to OFFSET_STRONG_DB: more, a
stronger swing. A new sound after silence starts from the silence line, so
it flashes up. Then a fast attack and a decay about half as fast smooth
it. It is silent before the first sound, has sound after SOUND_S above
SILENCE_DB, and is
silent again after SILENCE_S below it; feed() returns True when that flips.

The recorder runs with the bundle's library paths stripped (launcher's
clean_child_env, the house rule for anything started). When it ends by
itself (no sound server) it is started again after `retry_s`, longer each
time.

On Windows LevelReader and list_sources come from audio_level_win.py: WASAPI
loopback capture of the default output, converted to the same blocks
(16000 Hz, mono, s16le, BLOCK_S each), and only the default output as source.
PipeLevelReader and pulse_sources are the Linux ones on every system (tests).
"""
import cmath
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import threading
import time
from array import array

from core.platform import IS_WINDOWS

log = logging.getLogger("basecamp.core.audio_level")

RATE = 16000
BLOCK_S = 0.05
BLOCK_SAMPLES = int(RATE * BLOCK_S)
BLOCK_BYTES = BLOCK_SAMPLES * 2
SILENCE_DB = -60.0
SILENCE_S = 8.0
SOUND_S = 0.15
RELEASE_DB_S = 3.0          # how fast the reference falls after the loudest block
MEAN_S = 1.5                # the mean the threshold hangs from
OFFSET_CALM_DB = -6.0       # the threshold below that mean at sensitivity 1
OFFSET_STRONG_DB = 1.0      # and above it at 100
MIN_RANGE_DB = 3.0          # the threshold and the reference are never closer
ATTACK = 0.7
DECAY = 0.35
RETRY_S = 5.0
RETRY_MAX_S = 120.0
SOURCE_CHECK_S = 10.0       # how often a named source is looked for again while it records
FLOOR_DB = -120.0
_MEAN_K = 1.0 - math.exp(-BLOCK_S / MEAN_S)
N_BANDS = 16
BAND_LOW_HZ = 50
BAND_HIGH_HZ = 7000
BASS_HIGH_HZ = 150
FFT_N = 1024
BEAT_DB = 3.0               # the bass over its own mean of the last BEAT_MEAN_S by this much
BEAT_MEAN_S = 0.4
BEAT_GAP_S = 0.18           # at least this long after the previous beat
BEAT_FULL_DB = 9.0          # the excess that counts as the strongest beat
PACTL_TIMEOUT_S = 3
BAND_SILENCE_DB = -105.0    # a band's energy is spread over its bins, so its own, lower line
BAND_REL_DB = 70.0          # a band this far under the loudest one is leakage, not sound


def rms_db(block):
    """RMS of a block of s16le samples, in dB below full scale."""
    a = array("h")
    a.frombytes(block[:len(block) - len(block) % 2])
    if sys.byteorder == "big":
        a.byteswap()
    if not a:
        return FLOOR_DB
    total = 0
    for x in a:
        total += x * x
    rms = math.sqrt(total / len(a))
    if rms <= 0:
        return FLOOR_DB
    return max(FLOOR_DB, 20.0 * math.log10(rms / 32768.0))


def band_edges():
    """N_BANDS + 1 log-spaced edges in Hz, BAND_LOW_HZ to BAND_HIGH_HZ."""
    ratio = (BAND_HIGH_HZ / BAND_LOW_HZ) ** (1.0 / N_BANDS)
    edges = [BAND_LOW_HZ * ratio ** i for i in range(N_BANDS)]
    edges.append(float(BAND_HIGH_HZ))
    return edges


_FFT_CACHE = {}


def _fft_plan(n):
    """Bit-reversal order and twiddles of an n-point (power of two) FFT."""
    plan = _FFT_CACHE.get(n)
    if plan is None:
        bits = n.bit_length() - 1
        rev = [int(format(i, "0%db" % bits)[::-1], 2) if bits else 0 for i in range(n)]
        tw = [cmath.exp(-2j * math.pi * k / n) for k in range(n // 2)]
        # the unpacking of the real input: -i/2 times the twiddle of each bin of the full length
        un = [cmath.exp(-2j * math.pi * k / (2 * n)) * -0.5j for k in range(n + 1)]
        plan = _FFT_CACHE[n] = (rev, tw, un)
    return plan


def _fft(z):
    """Complex FFT of a list whose length is a power of two (radix-2, in place
    on a permuted copy; the inner loops are slices and comprehensions)."""
    n = len(z)
    rev, tw, _ = _fft_plan(n)
    a = [z[i] for i in rev]
    m = 2
    while m <= n:
        h = m // 2
        step = n // m
        for j in range(h):
            w = tw[j * step]
            u = a[j::m]
            v = [x * w for x in a[j + h::m]]
            a[j::m] = [p + q for p, q in zip(u, v)]
            a[j + h::m] = [p - q for p, q in zip(u, v)]
        m *= 2
    return a


def fft_mag(samples):
    """Magnitudes of bins 0..n/2 of the FFT of `samples` (n a power of two,
    real input). One n/2-point complex FFT does it: the even samples are the
    real parts, the odd ones the imaginary parts."""
    n = len(samples)
    if n < 2 or n & (n - 1):
        raise ValueError("the length must be a power of two")
    half = n // 2
    z = _fft([complex(samples[2 * k], samples[2 * k + 1]) for k in range(half)])
    un = _fft_plan(half)[2]
    z.append(z[0])
    out = []
    for k in range(half + 1):
        a = z[k]
        b = z[half - k].conjugate()
        out.append(abs((a + b) * 0.5 + un[k] * (a - b)))
    return out


_HANN = {}


def _hann(n):
    w = _HANN.get(n)
    if w is None:
        w = _HANN[n] = [0.5 - 0.5 * math.cos(2 * math.pi * i / n) for i in range(n)]
    return w


def _bin_ranges():
    """(first, end) FFT bins of each band, then of the bass; never empty."""
    per_bin = RATE / FFT_N
    top = FFT_N // 2
    spans = []
    edges = band_edges()
    pairs = list(zip(edges[:-1], edges[1:])) + [(float(BAND_LOW_HZ), float(BASS_HIGH_HZ))]
    for lo, hi in pairs:
        a = max(1, int(math.ceil(lo / per_bin - 1e-9)))
        b = min(top + 1, int(math.ceil(hi / per_bin - 1e-9)))
        if b <= a:
            a = min(top, max(1, int(round((lo + hi) / 2 / per_bin))))
            b = a + 1
        spans.append((a, b))
    return spans


class _Track:
    """One level scheme: a falling reference, a mean, and the smoothing, as
    the meter's `level` has it."""

    def __init__(self, silence_db=SILENCE_DB):
        self.silence_db = silence_db
        self.level = 0.0
        self.peak = None
        self.mean = silence_db

    def reset(self):
        self.level = 0.0
        self.peak = None
        self.mean = self.silence_db

    def step(self, db, offset_db):
        if db < self.silence_db:
            self.mean += (self.silence_db - self.mean) * _MEAN_K
            target = 0.0
        else:
            peak = self.peak
            if peak is None or db > peak:
                peak = db
            else:
                peak = max(db, peak - RELEASE_DB_S * BLOCK_S)
            self.peak = peak
            self.mean += (db - self.mean) * _MEAN_K
            low = self.mean + offset_db
            high = max(peak, low + MIN_RANGE_DB)
            target = max(0.0, min(1.0, (db - low) / (high - low)))
        self.level += (target - self.level) * (ATTACK if target > self.level else DECAY)
        return self.level


_SPANS = _bin_ranges()


class LevelMeter:
    def __init__(self, sensitivity=50):
        self.level = 0.0
        self.silent = True
        self._quiet = 0
        self._loud = 0
        self.peak_db = None         # the reference: the loudest of late, falling
        self.mean_db = SILENCE_DB   # the mean of the last MEAN_S
        self._features_on = False
        self._reset_features()
        self.set_sensitivity(sensitivity)

    @property
    def features_on(self):
        return self._features_on

    @features_on.setter
    def features_on(self, on):
        on = bool(on)
        if on and not self._features_on:
            self._buf = []          # no old samples from before it was switched off
            self._bass_hist = []
        self._features_on = on

    def _reset_features(self):
        self.bands = [0.0] * N_BANDS
        self.bass = 0.0
        self.beats = 0
        self.beat_strength = 0.0
        self._tracks = [_Track(BAND_SILENCE_DB) for _ in range(N_BANDS + 1)]   # the bands, then the bass
        self._buf = []
        self._bass_hist = []
        self._since_beat = 1e9

    def set_sensitivity(self, sensitivity):
        s = max(1, min(100, int(sensitivity)))
        self.offset_db = OFFSET_CALM_DB + (OFFSET_STRONG_DB - OFFSET_CALM_DB) * (s - 1) / 99.0

    def reset(self):
        self.level = 0.0
        self.silent = True
        self._quiet = 0
        self._loud = 0
        self.peak_db = None
        self.mean_db = SILENCE_DB
        self._reset_features()

    def _target(self, db):
        if db < SILENCE_DB:
            # The mean sinks with the silence, so the next sound flashes up.
            self.mean_db += (SILENCE_DB - self.mean_db) * _MEAN_K
            return 0.0
        peak = self.peak_db
        if peak is None or db > peak:
            peak = db
        else:
            peak = max(db, peak - RELEASE_DB_S * BLOCK_S)
        self.peak_db = peak
        self.mean_db += (db - self.mean_db) * _MEAN_K
        low = self.mean_db + self.offset_db
        high = max(peak, low + MIN_RANGE_DB)
        return max(0.0, min(1.0, (db - low) / (high - low)))

    def feed(self, block):
        """One block; True when it turned silent or turned to sound."""
        db = rms_db(block)
        # In silence the bands are 0 anyway, and the FFT buffer refills in
        # about 64 ms when sound comes: no FFT then.
        if self.features_on:
            if db >= SILENCE_DB or not self.silent:
                self._features(block, db)
            else:
                self._quiet_features()
        target = self._target(db)
        k = ATTACK if target > self.level else DECAY
        self.level += (target - self.level) * k
        if db < SILENCE_DB:
            self._quiet += 1
            self._loud = 0
        else:
            self._loud += 1
            self._quiet = 0
        if self.silent and self._loud * BLOCK_S >= SOUND_S - 1e-9:
            self.silent = False
            return True
        if not self.silent and self._quiet * BLOCK_S >= SILENCE_S - 1e-9:
            self.silent = True
            self.level = 0.0
            self.peak_db = None
            self.mean_db = SILENCE_DB
            if self.features_on:
                self._silence_features()
            return True
        return False

    def _quiet_features(self):
        """A silent block, no FFT: the next sound starts from an empty buffer
        and a history of silence (so its first kick counts as a beat)."""
        self._buf = []
        self._bass_hist = [10.0 ** (FLOOR_DB / 10.0)]
        self._since_beat += BLOCK_S

    def _silence_features(self):
        for t in self._tracks:
            t.reset()
        self.bands = [0.0] * N_BANDS
        self.bass = 0.0
        self._bass_hist = []

    def _features(self, block, db):
        """Bands, bass and beats from the last FFT_N samples (the reader's
        thread, once per block)."""
        a = array("h")
        a.frombytes(block[:len(block) - len(block) % 2])
        if sys.byteorder == "big":
            a.byteswap()
        buf = self._buf
        buf.extend(a)
        if len(buf) > FFT_N:
            del buf[:len(buf) - FFT_N]
        self._since_beat += BLOCK_S
        if len(buf) < FFT_N:
            return
        win = _hann(FFT_N)
        mags = fft_mag([x * w for x, w in zip(buf, win)])
        # a full-scale sine reads 1.0 in its bin
        scale = (2.0 / sum(win) / 32768.0) ** 2
        pw = [m * m for m in mags]
        dbs = []
        for lo, hi in _SPANS:
            e = sum(pw[lo:hi]) / (hi - lo) * scale
            dbs.append(10.0 * math.log10(e) if e > 0 else FLOOR_DB)
        loudest = max(dbs[:N_BANDS]) - BAND_REL_DB
        for i in range(N_BANDS):
            if dbs[i] < loudest:
                dbs[i] = FLOOR_DB
        tracks = self._tracks
        self.bands = [tracks[i].step(dbs[i], self.offset_db) for i in range(N_BANDS)]
        self.bass = tracks[N_BANDS].step(dbs[N_BANDS], self.offset_db)
        hist = self._bass_hist      # linear bass energies of the last BEAT_MEAN_S
        bass_db = dbs[N_BANDS]
        if hist and db > SILENCE_DB and self._since_beat >= BEAT_GAP_S - 1e-9:
            mean = sum(hist) / len(hist)
            excess = bass_db - 10.0 * math.log10(mean) if mean > 0 else BEAT_FULL_DB
            if excess >= BEAT_DB:
                self.beat_strength = max(0.0, min(1.0, excess / BEAT_FULL_DB))
                self.beats += 1
                self._since_beat = 0.0
        hist.append(10.0 ** (bass_db / 10.0))
        if len(hist) > int(round(BEAT_MEAN_S / BLOCK_S)):
            del hist[0]

    def snapshot(self):
        """A copy of everything the effects read; safe from another thread."""
        return {"level": self.level, "bands": list(self.bands), "bass": self.bass,
                "beats": self.beats, "beat_strength": self.beat_strength, "silent": self.silent}


def recorder_argv(which=shutil.which, source=""):
    """(name, argv) of the first recorder found, else (None, None). `source`
    is a PulseAudio source name; without one the default sink's monitor."""
    parec = which("parec")
    if parec:
        return "parec", [parec, "--device=%s" % (source or "@DEFAULT_MONITOR@"), "--format=s16le",
                         "--rate=%d" % RATE, "--channels=1", "--latency-msec=50"]
    pw = which("pw-record")
    if pw:
        if not source:
            target = ["-P", "{ stream.capture.sink=true }"]
        elif source.endswith(".monitor"):
            # pw-record does not know PulseAudio's "<sink>.monitor": the sink, captured
            target = ["-P", "{ stream.capture.sink=true }", "--target", source[:-len(".monitor")]]
        else:
            target = ["--target", source]
        return "pw-record", [pw] + target + ["--rate", str(RATE), "--channels", "1",
                                              "--format", "s16", "-"]
    return None, None


def _child_env(environ=None):
    from core.platform.launcher import clean_child_env
    env = clean_child_env(os.environ if environ is None else environ)
    env["LC_ALL"] = "C"
    return env


def _pactl(run, pactl, args, env):
    """Stdout of a pactl call, or None when it fails."""
    try:
        r = run([pactl] + args, capture_output=True, text=True, timeout=PACTL_TIMEOUT_S, env=env)
    except (OSError, subprocess.SubprocessError) as e:
        log.info("pactl %s failed: %s", " ".join(args), e)
        return None
    if r.returncode != 0:
        return None
    return r.stdout if isinstance(r.stdout, str) else None


def _parse_sources_text(text):
    out = []
    cur = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Source #"):
            cur = {"name": "", "description": "", "monitor": False}
            out.append(cur)
        elif cur is not None:
            if line.startswith("Name:"):
                cur["name"] = line[5:].strip()
            elif line.startswith("Description:"):
                cur["description"] = line[12:].strip()
            elif line.startswith("Monitor of Sink:"):
                cur["monitor"] = line[16:].strip() not in ("", "n/a")
    return [c for c in out if c["name"]]


def pulse_sources(run=subprocess.run, which=shutil.which, environ=None):
    """The sounds that can be followed: {"ok", "sources": [{"name",
    "description", "kind": "monitor" | "input", "default"}]} (list_sources
    on Linux)."""
    pactl = which("pactl")
    if not pactl:
        return {"ok": False, "sources": []}
    env = _child_env(environ)
    found = None
    text = _pactl(run, pactl, ["-f", "json", "list", "sources"], env)
    if text is not None:
        try:
            data = json.loads(text)
            found = [{"name": str(d.get("name") or ""), "description": str(d.get("description") or ""),
                      "monitor": bool(d.get("monitor_source") or d.get("monitor_of_sink"))} for d in data if isinstance(d, dict)]
        except (ValueError, AttributeError):
            found = None
    if found is None:
        text = _pactl(run, pactl, ["list", "sources"], env)
        if text is None:
            return {"ok": False, "sources": []}
        found = _parse_sources_text(text)
    sink = (_pactl(run, pactl, ["get-default-sink"], env) or "").strip()
    default_source = (_pactl(run, pactl, ["get-default-source"], env) or "").strip()
    defaults = {default_source, sink + ".monitor" if sink else ""} - {""}
    sources = []
    for f in found:
        if not f["name"]:
            continue
        monitor = f["monitor"] or f["name"].endswith(".monitor")
        sources.append({"name": f["name"], "description": f["description"],
                        "kind": "monitor" if monitor else "input", "default": f["name"] in defaults})
    return {"ok": True, "sources": sources}


class PipeLevelReader:
    """Runs the recorder and feeds `meter`; `on_change(silent)` when the
    meter flips. `popen` and `which` are seams for the tests. LevelReader
    on Linux."""

    def __init__(self, meter, on_change, popen=subprocess.Popen, which=shutil.which,
                 environ=None, retry_s=RETRY_S, source="", sources=pulse_sources,
                 on_source=None, source_check_s=SOURCE_CHECK_S):
        self.meter = meter
        self._on_change = on_change
        self._popen = popen
        self._which = which
        self._environ = environ
        self._retry_s = retry_s
        self.source = source or ""
        self._sources = sources
        self.on_source = on_source  # called (reader's thread) when source_missing changes
        self.source_check_s = source_check_s
        self.source_used = ""       # the source recorded, "" for the default monitor
        self.source_missing = False  # the named source is not there: the default is used
        self._stop = threading.Event()
        self._thread = None
        self._proc = None
        self._lock = threading.Lock()
        self.tool = None
        self.failed = False

    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        """Start reading; the recorder's name, or None when none is installed.
        Each start is a run of its own (its own stop flag and process), so a
        run that is still winding down after stop() never ends a new one."""
        if self.alive() and not self._stop.is_set():
            return self.tool
        name, argv = recorder_argv(self._which)
        self.tool = name
        if argv is None:
            return None
        stop = threading.Event()
        self._stop = stop
        self._thread = threading.Thread(target=self._run, args=(stop,), daemon=True,
                                        name="audio-level")
        self._thread.start()
        return name

    def _resolve_source(self, stop):
        """The source to record now (on the run's own thread; pactl can be
        slow): the named one if the list has it or cannot be had, else ""
        (the default monitor) with source_missing set. The two fields are
        written together, and only by a run that has not been stopped."""
        want = self.source
        use, missing = want, False
        if want:
            try:
                listed = self._sources()
            except Exception:
                log.exception("the sound sources could not be listed")
                listed = {"ok": False}
            if listed.get("ok") and want not in {x["name"] for x in listed.get("sources", [])}:
                log.info("the sound source %s is not there, the default is used", want)
                use, missing = "", True
        changed = False
        with self._lock:
            if not stop.is_set():
                changed = missing != self.source_missing
                self.source_used = use
                self.source_missing = missing
        if changed:
            self._tell_source()
        return use

    def _source_flipped(self):
        """On the reader's thread: whether the named source came or went since
        the run chose it (PipeWire's parec records the default monitor for a
        missing device instead of failing, so the recorder cannot tell)."""
        try:
            listed = self._sources()
        except Exception:
            return False
        if not listed.get("ok"):
            return False
        gone = self.source not in {x["name"] for x in listed.get("sources", [])}
        return gone != self.source_missing

    def _tell_source(self):
        cb = self.on_source
        if cb is None:
            return
        try:
            cb()
        except Exception:
            log.exception("sound source handler failed")

    def set_source(self, name):
        """Record another source: a running recorder is restarted once (the
        new run finds out on its own thread whether the source exists)."""
        name = name or ""
        if name == self.source:
            return
        self.source = name
        if self.alive() and not self._stop.is_set():
            self.stop()
            self.start()
        else:
            self.source_used = ""       # not resolved until the next start
            self.source_missing = False

    def stop(self):
        """Stop the run: its recorder is ended, which wakes the reading
        thread. Returns at once; the thread ends on its own."""
        self._stop.set()
        with self._lock:
            p, self._proc = self._proc, None
        _end(p)

    def _env(self):
        return _child_env(self._environ)

    def _run(self, stop):
        delay = self._retry_s
        while not stop.is_set():
            _, argv = recorder_argv(self._which, self._resolve_source(stop))
            if argv is None:
                self.tool = None
                self.failed = True
                break
            if stop.is_set():
                break
            try:
                p = self._popen(argv, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env=self._env())
            except OSError as e:
                log.info("the sound level cannot be read: %s", e)
                self.failed = True
                p = None
            if p is not None:
                with self._lock:
                    current = not stop.is_set()
                    if current:
                        self._proc = p
                if not current:
                    _end(p)
                    break
                self.failed = False
                again = self._read(p, stop)
                with self._lock:
                    if self._proc is p:
                        self._proc = None
                _end(p)
            else:
                again = False
            if stop.is_set():
                break
            if self.meter.silent is False:
                self.meter.reset()
                self._tell(True)
            if again:
                continue        # the source came or went: record again at once
            if stop.wait(delay):
                break
            self.failed = True
            delay = min(delay * 2, RETRY_MAX_S)

    def _read(self, p, stop):
        """Read until the recorder ends or the run is stopped. True when the
        named source's presence flipped and the recorder should be started
        again (checked every source_check_s, here, on the reader's thread)."""
        out = p.stdout
        next_check = time.monotonic() + self.source_check_s
        while not stop.is_set():
            block = b""
            while len(block) < BLOCK_BYTES:
                chunk = out.read(BLOCK_BYTES - len(block))
                if not chunk:
                    return False
                block += chunk
            if stop.is_set():
                return False
            if self.meter.feed(block):
                self._tell(self.meter.silent)
            if self.source and time.monotonic() >= next_check:
                next_check = time.monotonic() + self.source_check_s
                if self._source_flipped():
                    return True
        return False

    def _tell(self, silent):
        try:
            self._on_change(silent)
        except Exception:
            log.exception("sound level handler failed")


def _end(p):
    """End a recorder process; never raises."""
    if p is None:
        return
    try:
        p.terminate()
        p.wait(timeout=1.0)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


# The reader and the source list of this system.
if IS_WINDOWS:
    from core.platform.audio_level_win import LoopbackReader as LevelReader  # noqa: E402,F401
    from core.platform.audio_level_win import list_sources  # noqa: E402,F401
else:
    LevelReader = PipeLevelReader
    list_sources = pulse_sources
