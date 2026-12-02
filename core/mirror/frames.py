"""Frames for the DisplayPad's panel: fitted to 800 x 240 and masked.

Only the twelve key windows (a little grown) are written, so a frame is
composed onto black with a mask of them: changes behind the frame cost
nothing, and panel_anim.plan() picks the rectangles. Pillow only; the
application must not import numpy.
"""
import base64
import io
import threading

from PIL import Image, ImageOps

from core.devices.displaypad import protocol

PANEL = (protocol.PANEL_W, protocol.PANEL_H)
#: The key windows are grown by this many pixels on every side in the mask
#: (the keys are lenses and show a little more than their window).
MASK_BLEED = 4
PREVIEW_W = 960
ASPECT = (10, 3)
MIN_REGION = 32

_mask = None
_mask_lock = threading.Lock()


def key_mask():
    """An "L" image of the panel: 255 inside the grown key windows."""
    global _mask
    with _mask_lock:
        if _mask is None:
            m = Image.new("L", PANEL, 0)
            for (x, y, w, h) in protocol.KEY_PANEL_RECTS:
                box = (max(0, x - MASK_BLEED), max(0, y - MASK_BLEED),
                       min(PANEL[0], x + w + MASK_BLEED), min(PANEL[1], y + h + MASK_BLEED))
                m.paste(255, box)
            _mask = m
        return _mask


def fit(img):
    """`img` as an RGB 800 x 240 picture, aspect kept, black bars, centred."""
    return ImageOps.pad(img.convert("RGB"), PANEL, method=Image.BILINEAR, color=(0, 0, 0))


def compose(img, rotation=0):
    """What is written: the fitted picture, black outside the key windows,
    turned half way round when the pad is (rotation 180)."""
    out = Image.composite(fit(img), Image.new("RGB", PANEL, (0, 0, 0)), key_mask())
    if rotation == 180:
        out = out.rotate(180)
    return out


def clamp_region(rect, src_size, lock=False):
    """(x, y, w, h) inside the source, at least MIN_REGION square; with `lock`
    cut to the pad's shape (10:3) around its centre."""
    sw, sh = src_size
    x, y, w, h = [int(round(v)) for v in rect]
    left, top = max(0, x), max(0, y)
    right, bottom = min(sw, x + w), min(sh, y + h)
    w, h = right - left, bottom - top
    if lock:
        cx, cy = left + w / 2.0, top + h / 2.0
        if w * ASPECT[1] > h * ASPECT[0]:
            w = int(round(h * ASPECT[0] / float(ASPECT[1])))
        else:
            h = int(round(w * ASPECT[1] / float(ASPECT[0])))
        left, top = int(round(cx - w / 2.0)), int(round(cy - h / 2.0))
    w = min(sw, max(MIN_REGION, w))
    h = min(sh, max(MIN_REGION, h))
    left = max(0, min(left, sw - w))
    top = max(0, min(top, sh - h))
    return (left, top, w, h)


class LatestFrame:
    """Only the newest frame is kept: a writer slower than the capture never
    queues anything."""

    def __init__(self):
        self._cond = threading.Condition()
        self._seq = 0
        self._img = None
        self._closed = False

    def put(self, img):
        with self._cond:
            self._seq += 1
            self._img = img
            self._cond.notify_all()
            return self._seq

    def get(self):
        with self._cond:
            return self._seq, self._img

    def wait_newer(self, seq, timeout):
        with self._cond:
            if self._seq > seq:
                return True
            if self._closed:
                return False
            self._cond.wait(timeout=max(0.0, timeout))
            return self._seq > seq

    def close(self):
        with self._cond:
            self._closed = True
            self._cond.notify_all()


def preview_url(img, width=PREVIEW_W):
    """A JPEG data URL of `img` at most `width` wide (for picking a region)."""
    img = img.convert("RGB")
    if img.width > width:
        img = img.resize((width, max(1, int(round(img.height * width / float(img.width))))), Image.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
