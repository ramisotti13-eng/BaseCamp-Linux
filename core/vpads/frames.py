"""A plugin's frame for a virtual pad key, as a picture the tile can show.

A DisplayPad frame is a 102 x 102 picture a plugin writes into the pad's
image map. A virtual pad takes the same picture (any size) and sends it as a
PNG data URL in `vpads.key_live` (kind "frame"). The browser scales it into
the tile.
"""
import base64
import io

SIZE = 102


def is_plugin_type(type_id):
    """Is `type_id` an action type a plugin provides (not a built-in one)?"""
    from core.devices.displaypad.actions import ACTION_TYPES
    return (isinstance(type_id, str) and bool(type_id)
            and type_id not in ACTION_TYPES and type_id != "back")


def frame_url(image, size=SIZE):
    """A PIL image as a `data:image/png;base64,...` URL of size x size, or
    None when it is not a picture that can be encoded."""
    if not (hasattr(image, "convert") and hasattr(image, "size")):
        return None
    try:
        im = image.convert("RGB")
        if im.size != (size, size):
            im = im.resize((size, size))
        buf = io.BytesIO()
        im.save(buf, "PNG")
    except Exception:
        return None
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
