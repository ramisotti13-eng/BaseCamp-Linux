"""The pictures of a pop-up menu on the DisplayPad (part D).

A menu key shows an X, an item a picture and a text, a key without an item
nothing. Items that draw themselves (a clock, a counter, PC info) are not
here: LiveKeys draws them in its overlay mode (live.py). Tiles are 102 x 102
RGB images; `save_tiles` files them as PNGs for the upload.
"""
import os

from PIL import Image, ImageDraw

from core import key_menu
from core.devices.displaypad import images as dpi
from core.devices.displaypad import live
from core.devices.displaypad.protocol import ICON_SIZE


def item_tile(item, fallback_text=""):
    """A menu item's tile: its picture scaled like a key picture (the first
    frame of a GIF), else black, with its text (or `fallback_text`) at the
    bottom."""
    img = None
    path = item.get("image") if isinstance(item, dict) else None
    if isinstance(path, str) and path and os.path.exists(path):
        try:
            img = Image.open(path).convert("RGB").resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
        except Exception:
            img = None
    if img is None:
        img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), (0, 0, 0))
    text = (item.get("text") if isinstance(item, dict) else None) or fallback_text
    if text:
        dpi.draw_text_overlay(img, dpi.clean_text_overlay({"text": text}))
    return img


def close_tile():
    """The menu key: a white X in a blue ring on the dark background. No text,
    so it needs no language."""
    img = Image.new("RGB", (ICON_SIZE, ICON_SIZE), live._BG)
    d = ImageDraw.Draw(img)
    d.ellipse([8, 8, ICON_SIZE - 9, ICON_SIZE - 9], outline=live._ACCENT, width=5)
    d.line([(30, 30), (72, 72)], fill=live._FG, width=6)
    d.line([(30, 72), (72, 30)], fill=live._FG, width=6)
    return img


def save_tiles(menu, frame_dir, label_for):
    """File the tiles of the open menu `menu` (an OpenMenu): the close tile
    for the menu key, an item tile for every slot whose item does not draw
    itself. Returns {key index: path}. `label_for(item)` is the text of an
    item without one."""
    os.makedirs(frame_dir, exist_ok=True)
    out = {}
    path = os.path.join(frame_dir, "dp_menu_close.png")
    live.save_png(close_tile(), path)
    out[menu.key] = path
    for idx, n in menu.slots.items():
        item = menu.menu["items"][n]
        if key_menu.keeps_open(item):
            continue
        path = os.path.join(frame_dir, "dp_menu_k%d.png" % idx)
        # a picture says it all; an item without one gets its type's name
        words = "" if (item.get("image") or not label_for) else label_for(item)
        live.save_png(item_tile(item, words), path)
        out[idx] = path
    return out
