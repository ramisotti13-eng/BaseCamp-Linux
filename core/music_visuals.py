"""Music-reactive key effects for the Everest Max, without any device.

Each effect turns the audio features (see the music source: level, bands,
bass, beats, beat_strength, silent) into one frame of 126 RGB tuples.
frame() is called about 25 times a second. Time comes only from the `now`
argument (seconds), so the effects are deterministic. LED indices that have
no key point in the geometry stay black. Stdlib only.
"""
import colorsys
import math
import random

N_BANDS = 16
N_LEDS = 126
EFFECTS = ("spectrum", "spectrum_center", "bass", "wave", "ripple", "sparks",
           "hue")

_BLACK = (0, 0, 0)
_FRONT_SPEED = 1.6      # widths per second
_FRONT_WIDTH = 0.12


def _mix(a, b, w):
    """a + (b - a) * w, with w limited to 0..1, as an int RGB tuple."""
    w = max(0.0, min(1.0, w))
    return tuple(max(0, min(255, int(round(a[i] + (b[i] - a[i]) * w))))
                 for i in range(3))


def _scaled(c, k):
    """The colour c with its brightness scaled by k (0 gives black)."""
    return tuple(max(0, min(255, int(round(v * k)))) for v in c)


def _decay(dt, half_life):
    return 0.5 ** (dt / half_life)


class Effect:
    """Shared bits: beat edge, clock, the 126-list with black gaps."""

    def __init__(self, geometry, rng=None):
        pts = geometry.get("points", {})
        rows = geometry.get("rows", {})
        self.n = int(geometry.get("leds", N_LEDS))
        self.pts = {int(i): (float(p[0]), float(p[1])) for i, p in pts.items()
                    if 0 <= int(i) < self.n}
        self.rows = {int(i): int(r) for i, r in rows.items()}
        self.rng = rng or random.Random()
        self._beats = None
        self._last = None
        # per-frame values, set by frame()
        self.level = 0.0
        self.bass = 0.0
        self.bands = [0.0] * N_BANDS
        self.beat = False
        self.dt = 0.0

    def frame(self, features, quiet, loud, now):
        f = features or {}
        silent = bool(f.get("silent", False))
        self.level = 0.0 if silent else _unit(f.get("level", 0.0))
        self.bass = 0.0 if silent else _unit(f.get("bass", 0.0))
        bands = [] if silent else list(f.get("bands") or ())
        self.bands = [_unit(b) for b in bands[:N_BANDS]]
        self.bands += [0.0] * (N_BANDS - len(self.bands))
        beats = int(f.get("beats") or 0)
        self.beat = self._beats is not None and beats > self._beats
        self._beats = beats
        self.dt = 0.0 if self._last is None else max(0.0, now - self._last)
        self._last = now
        self.step(quiet, loud)
        out = [_BLACK] * self.n
        for idx in self.pts:
            out[idx] = self.colour(idx, quiet, loud)
        return out

    def step(self, quiet, loud):
        """Once per frame, before the keys (advance state)."""

    def colour(self, idx, quiet, loud):
        raise NotImplementedError


def _unit(v):
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.0


class Spectrum(Effect):
    """Equalizer bars: the key at x shows its band as a column from the
    bottom row up."""

    def band_pos(self, x, y):
        return x

    def colour(self, idx, quiet, loud):
        x, y = self.pts[idx]
        band = min(N_BANDS - 1, int(self.band_pos(x, y) * N_BANDS))
        row = self.rows.get(idx, 0)
        if row < round(self.bands[band] * 6):
            return _mix(quiet, loud, row / 5.0)
        return _BLACK


class SpectrumCenter(Spectrum):
    """The same, mirrored: low bands in the middle, high ones at the edges."""

    def band_pos(self, x, y):
        return abs(x - 0.5) * 2


class Bass(Effect):
    """Whole keyboard follows the bass; a beat adds a short flash."""

    def __init__(self, geometry, rng=None):
        Effect.__init__(self, geometry, rng)
        self.flash = 0.0

    def step(self, quiet, loud):
        self.flash *= _decay(self.dt, 0.12)
        if self.beat:
            self.flash = 1.0

    def colour(self, idx, quiet, loud):
        return _mix(_mix(quiet, loud, self.bass), loud, self.flash)


class Wave(Effect):
    """A beat sends a Gaussian front across the keyboard, left to right."""

    def __init__(self, geometry, rng=None):
        Effect.__init__(self, geometry, rng)
        self.fronts = []
        self.base = _BLACK

    def distance(self, x, y):
        return x

    def step(self, quiet, loud):
        self.fronts = [p + _FRONT_SPEED * self.dt for p in self.fronts]
        self.fronts = [p for p in self.fronts if p < 1.0 + 4 * _FRONT_WIDTH]
        if self.beat:
            self.fronts.append(0.0)
        self.base = _scaled(quiet, 0.25 * self.level)

    def colour(self, idx, quiet, loud):
        x, y = self.pts[idx]
        d = self.distance(x, y)
        w = 0.0
        for p in self.fronts:
            w += math.exp(-0.5 * ((d - p) / _FRONT_WIDTH) ** 2)
        return _mix(self.base, loud, w)


class Ripple(Wave):
    """Like wave, but the front grows from the middle of the keyboard."""

    def distance(self, x, y):
        return math.hypot(x - 0.5, (y - 0.5) * 0.35)


class Sparks(Effect):
    """A beat makes random keys glow; the glows fade out."""

    def __init__(self, geometry, rng=None):
        Effect.__init__(self, geometry, rng)
        self.glow = {}
        self._keys = sorted(self.pts)
        self.base = _BLACK

    def step(self, quiet, loud):
        k = _decay(self.dt, 0.25)
        self.glow = {i: g * k for i, g in self.glow.items() if g * k > 0.002}
        if self.beat and self._keys:
            n = min(len(self._keys), int(round(4 + 20 * self.level)))
            for i in self.rng.sample(self._keys, n):
                self.glow[i] = 1.0
        self.base = _scaled(quiet, 0.15 * self.level)

    def colour(self, idx, quiet, loud):
        return _mix(self.base, loud, self.glow.get(idx, 0.0))


class Hue(Effect):
    """A colour wheel that turns faster and brighter with the music."""

    def __init__(self, geometry, rng=None):
        Effect.__init__(self, geometry, rng)
        self.phase = 0.0
        self.rgb = _BLACK

    def step(self, quiet, loud):
        self.phase = (self.phase + self.dt * (0.05 + 0.4 * self.level)) % 1.0
        if self.beat:
            self.phase = (self.phase + 0.08) % 1.0
        r, g, b = colorsys.hsv_to_rgb(self.phase, 1.0, 0.25 + 0.75 * self.level)
        self.rgb = (int(round(r * 255)), int(round(g * 255)),
                    int(round(b * 255)))

    def colour(self, idx, quiet, loud):
        return self.rgb


_CLASSES = {"spectrum": Spectrum, "spectrum_center": SpectrumCenter,
            "bass": Bass, "wave": Wave, "ripple": Ripple, "sparks": Sparks,
            "hue": Hue}


def make(name, geometry, rng=None):
    """Build the effect called `name` for a key_geometry() dict."""
    return _CLASSES[name](geometry, rng or random.Random())


def ring_vu(level, quiet, loud, n=45):
    """Level meter on the side ring: the first round(level * n) LEDs are lit
    in a quiet-to-loud gradient along the ring, the rest are black."""
    lit = max(0, min(n, int(round(_unit(level) * n))))
    span = max(1, n - 1)
    return [_mix(quiet, loud, i / float(span)) if i < lit else _BLACK
            for i in range(n)]
