"""What a key looks like from Companion's KEY-STATE, and the calm look while
Companion is not there.

key_image(fields, size) -> a PIL RGB picture of `size` x `size`:
  - BITMAP (raw RGB, base64): taken as it is. Its side is read from its
    length (an older Companion sends 72 px whatever we asked for), then
    scaled to `size`.
  - else COLOR (#rrggbb or rgb(r,g,b)) as the background and TEXT on it.
  - nothing usable: black.
calm_image(size, text) -> a dark key with a short grey text (or none).
"""
import math
import re

from PIL import Image, ImageDraw

from core.companion.protocol import b64, text_of

_RGB = re.compile(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$", re.I)


def parse_color(value):
    """(r, g, b) of '#rrggbb', 'rrggbb' or 'rgb(r,g,b)', or None."""
    if not isinstance(value, str):
        return None
    v = value.strip()
    m = _RGB.match(v)
    if m:
        return tuple(min(255, int(x)) for x in m.groups())
    if v.startswith("#"):
        v = v[1:]
    if re.match(r"^[0-9a-fA-F]{6}$", v):
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    return None


def bitmap_image(data):
    """A raw RGB square of any side as a picture, or None when the length
    is not side * side * 3."""
    if not data or len(data) % 3:
        return None
    side = int(math.isqrt(len(data) // 3))
    if side < 1 or side * side * 3 != len(data):
        return None
    return Image.frombytes("RGB", (side, side), bytes(data))


def _font(size):
    from core.devices.displaypad.images import _font as dp_font
    return dp_font(size)


def _draw_text(img, text, fg):
    """`text` centred, in lines that fit, as large as fits (small keys)."""
    text = (text or "").replace("\\n", "\n").strip()
    if not text:
        return img
    d = ImageDraw.Draw(img)
    w, h = img.size
    for pt in (max(10, w // 5), max(9, w // 7), max(8, w // 9), max(8, w // 11)):
        font = _font(pt)
        lines = []
        for para in text.split("\n"):
            cur = ""
            for word in para.split():
                trial = (cur + " " + word).strip()
                if d.textlength(trial, font=font) <= w - 8 or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
            lines.append(cur)
        line_h = pt + 2
        if (len(lines) * line_h <= h - 6
                and all(d.textlength(ln, font=font) <= w - 4 for ln in lines)):
            break
    y = (h - len(lines) * line_h) // 2
    for ln in lines:
        x = (w - d.textlength(ln, font=font)) / 2
        d.text((x, y), ln, fill=fg, font=font)
        y += line_h
    return img


def key_image(fields, size):
    """The picture a KEY-STATE asks for, `size` x `size`."""
    img = bitmap_image(b64(fields.get("BITMAP")))
    if img is not None:
        if img.size != (size, size):
            img = img.resize((size, size), Image.LANCZOS)
        return img
    bg = parse_color(fields.get("COLOR")) or (0, 0, 0)
    img = Image.new("RGB", (size, size), bg)
    fg = parse_color(fields.get("TEXT_COLOR")) or (
        (0, 0, 0) if sum(bg) > 600 else (255, 255, 255))
    return _draw_text(img, text_of(fields), fg)


def calm_image(size, text=""):
    """A dark key, with `text` small and grey when given."""
    img = Image.new("RGB", (size, size), (12, 12, 14))
    return _draw_text(img, text, (140, 140, 150)) if text else img
