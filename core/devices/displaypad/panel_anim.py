"""Fullscreen GIFs on the DisplayPad: only what changed, at the GIF's speed.

Measured on the pad (2026-11-29, tools/displaypad_gif_bench.py): a write to
the 800 x 240 panel costs about FIXED_MS plus MS_PER_KB per kilobyte of
pixels. The display endpoint is an interrupt one and takes about 3 MB/s
whatever the chunk size, so a whole panel is ~190 ms: at most ~5 whole frames
a second. Most of the time goes into the pixels, and any rectangle of the
panel can be written, so a frame is written as the parts that differ from
what the panel shows (plan()). A GIF whose frames change only in places
(a sprite, water, a clock) reaches its own speed that way; one that changes
everywhere cannot, and then frames are left out so it keeps its speed instead
of playing in slow motion (frame_at()).

Frames are cut to the panel and kept (FrameCache) instead of being decoded,
scaled and converted on every pass.

Pillow only: the application must not import numpy (in the AppImage its
BLAS aborts the start, see docs on the AppImage runtime).
"""
import threading

from PIL import Image, ImageChops

W, H = 800, 240
FIXED_MS = 6.5
MS_PER_KB = 0.33
#: The grid plan() looks at: changed tiles in a row of tiles become one rectangle.
TILE_W, TILE_H = 80, 40
#: Gaps of up to this many unchanged rows are bridged when rows become bands.
BAND_GAP = 8
#: A plan with fewer rectangles is taken while it costs at most this much more
#: (share, plus ms) than the cheapest: fewer seams for a moving thing to tear on.
TEAR_SLACK = 0.35
TEAR_SLACK_MS = 8.0
FULL = (0, 0, W - 1, H - 1)


def cost_ms(rects):
    """The time writing `rects` takes, by the measured model."""
    return sum(FIXED_MS + MS_PER_KB * ((r - l + 1) * (b - t + 1) * 3 / 1024.0)
               for (l, t, r, b) in rects)


def _changed(shown, target):
    """An L image, non-zero where the two pictures differ."""
    r, g, b = ImageChops.difference(shown, target).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b)


def _bbox(mask, ox=0, oy=0):
    bb = mask.getbbox()
    if not bb:
        return None
    return (ox + bb[0], oy + bb[1], ox + bb[2] - 1, oy + bb[3] - 1)


def _bands(mask):
    _cols, rows = mask.getprojection()
    ys = [y for y in range(H) if rows[y]]
    out = []
    if not ys:
        return out
    start = prev = ys[0]
    for y in ys[1:] + [None]:
        if y is not None and y - prev <= BAND_GAP:
            prev = y
            continue
        bb = _bbox(mask.crop((0, start, W, prev + 1)), 0, start)
        if bb:
            out.append(bb)
        if y is not None:
            start = prev = y
    return out


def _tiles(mask):
    out = []
    n = (W + TILE_W - 1) // TILE_W
    for ty in range(0, H, TILE_H):
        on = [mask.crop((tx, ty, min(W, tx + TILE_W), min(H, ty + TILE_H))).getbbox() is not None
              for tx in range(0, W, TILE_W)]
        i = 0
        while i < n:
            if not on[i]:
                i += 1
                continue
            j = i
            while j + 1 < n and on[j + 1]:
                j += 1
            bb = _bbox(mask.crop((i * TILE_W, ty, min(W, (j + 1) * TILE_W), min(H, ty + TILE_H))),
                       i * TILE_W, ty)
            if bb:
                out.append(bb)
            i = j + 1
    return out


def plan(shown, target):
    """The rectangles (left, top, right, bottom; inclusive) to write so the
    panel, showing `shown`, shows `target`: the cheapest of the whole panel,
    one box around every change, bands of changed rows and runs of changed
    tiles. Exact: after the writes the panel is `target` pixel for pixel.
    [] when nothing changed; the whole panel when nothing is shown yet."""
    if shown is None:
        return [FULL]
    mask = _changed(shown, target)
    bb = _bbox(mask)
    if bb is None:
        return []
    cands = ([FULL], [bb], _bands(mask), _tiles(mask))
    best = min(cost_ms(c) for c in cands)
    # Fewer rectangles where they cost hardly more: the rectangles of one
    # frame reach the pad one after another (~15 ms each), and something
    # moving across two of them tears for that moment (ren saw it on a ship).
    fair = [c for c in cands if cost_ms(c) <= best * (1 + TEAR_SLACK) + TEAR_SLACK_MS]
    return min(fair, key=lambda c: (len(c), cost_ms(c)))


def rect_bgr(frame, rect):
    """The BGR bytes of a rectangle of an RGB frame, row by row."""
    l, t, r, b = rect
    return frame.crop((l, t, r + 1, b + 1)).tobytes("raw", "BGR")


def apply(shown, frame, rects):
    """`shown` as the panel is after writing `rects` of `frame`."""
    for (l, t, r, b) in rects:
        shown.paste(frame.crop((l, t, r + 1, b + 1)), (l, t))


def frame_at(durations, elapsed_ms):
    """The frame a GIF with these frame times shows `elapsed_ms` after it
    started, looping; and how many ms until the next one is due."""
    total = sum(durations)
    if total <= 0:
        return 0, 0.0
    pos = elapsed_ms % total
    acc = 0
    for i, d in enumerate(durations):
        if pos < acc + d:
            return i, acc + d - pos
        acc += d
    return len(durations) - 1, 0.0


#: Fading between frames (off by default, DisplayPadService.gif_blend): this
#: many steps per frame at most, looked at every BLEND_TICK_MS.
BLEND_STEPS = 4
BLEND_TICK_MS = 15


def blend_step(duration_ms, until_next_ms):
    """How far into the fade to the next frame the clock is, in whole steps
    (0 < step < 1), or None at the very start and end of a frame."""
    if duration_ms <= 0:
        return None
    done = 1.0 - until_next_ms / float(duration_ms)
    step = int(done * BLEND_STEPS) / float(BLEND_STEPS)
    return step if 0.0 < step < 1.0 else None


def blend(a, b, alpha):
    """Frame a faded `alpha` of the way to frame b. A fade, not motion:
    something that moves shows twice, faintly, for a moment."""
    return Image.blend(a, b, alpha)


class FrameCache:
    """Frames of a PanelSource as RGB pictures, cut to the panel and turned,
    made once each and kept while they fit in `max_bytes` (a frame is about
    0.75 MB in Pillow); the rest is made again when needed."""

    FRAME_BYTES = W * H * 4

    def __init__(self, source, rotation=0, max_bytes=96 * 1024 * 1024):
        self.source = source
        self.rotation = rotation
        self.keep = max(1, max_bytes // self.FRAME_BYTES)
        self._frames = {}
        self._lock = threading.Lock()
        self.made = 0           # frames decoded (for the tests)

    def get(self, i):
        i %= self.source.count
        with self._lock:
            f = self._frames.get(i)
        if f is not None:
            return f
        f = self.source.image(i, self.rotation)
        self.made += 1
        with self._lock:
            if len(self._frames) < self.keep:
                self._frames[i] = f
        return f
