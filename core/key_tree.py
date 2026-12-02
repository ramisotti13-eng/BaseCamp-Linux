"""One walker for the nested actions of a key.

A key's action dict may carry other action dicts: its double press, hold,
release and toggle entries, its step lists ("actions", the older "extra"),
its states and the items of its menu. Everything that has to look into all
of them (the phone's command check, secrets, pictures, page references)
goes through this module, so a new nesting only has to be added here.
"""
import copy

SUB_FIELDS = ("double", "hold", "release", "toggle")
LIST_FIELDS = ("actions", "extra", "states")
MAX_DEPTH = 16


def _items(action):
    menu = action.get("menu") if isinstance(action, dict) else None
    items = menu.get("items") if isinstance(menu, dict) else None
    return items if isinstance(items, list) else []


def children(action):
    """The direct nested action dicts of `action`: SUB_FIELDS, then the
    members of LIST_FIELDS, then the menu items. Not a dict: []."""
    if not isinstance(action, dict):
        return []
    out = []
    for f in SUB_FIELDS:
        v = action.get(f)
        if isinstance(v, dict):
            out.append(v)
    for f in LIST_FIELDS:
        v = action.get(f)
        if isinstance(v, list):
            out += [m for m in v if isinstance(m, dict)]
    out += [m for m in _items(action) if isinstance(m, dict)]
    return out


def map_children(action, fn, old=None):
    """A shallow copy of `action` with every child replaced by
    fn(child, old_child), old_child being the same field and index in `old`
    (for "extra" the old "actions"), or None."""
    out = dict(action)
    old = old if isinstance(old, dict) else {}
    for f in SUB_FIELDS:
        if isinstance(out.get(f), dict):
            out[f] = fn(out[f], old.get(f) if isinstance(old.get(f), dict) else None)
    for f in LIST_FIELDS:
        if isinstance(out.get(f), list):
            src = old.get("actions" if f == "extra" else f)
            src = src if isinstance(src, list) else []
            out[f] = [fn(m, src[i] if i < len(src) and isinstance(src[i], dict) else None)
                      if isinstance(m, dict) else m for i, m in enumerate(out[f])]
    menu = out.get("menu")
    if isinstance(menu, dict) and isinstance(menu.get("items"), list):
        om = old.get("menu") if isinstance(old.get("menu"), dict) else {}
        src = om.get("items") if isinstance(om.get("items"), list) else []
        out["menu"] = dict(menu, items=[
            fn(m, src[i] if i < len(src) and isinstance(src[i], dict) else None)
            if isinstance(m, dict) else m for i, m in enumerate(menu["items"])])
    return out


def walk(action, max_depth=MAX_DEPTH):
    """`action` and every nested dict below it, pre-order."""
    out = []

    def rec(a, depth):
        if not isinstance(a, dict):
            return
        out.append(a)
        if depth >= max_depth:
            return
        for c in children(a):
            rec(c, depth + 1)

    rec(action, 0)
    return out


def _own_images(action):
    """The (container, key) places of the picture strings of `action`'s
    toggle, states n >= 1 and menu items, one level only."""
    out = []
    t = action.get("toggle")
    if isinstance(t, dict):
        out.append(t)
    st = action.get("states")
    if isinstance(st, list):
        out += [s for s in st[1:] if isinstance(s, dict)]
    out += [m for m in _items(action) if isinstance(m, dict)]
    return out


def pictures(action):
    """Every non-empty string `image` of a toggle, a state n >= 1 or a menu
    item, at any depth."""
    out = []
    for a in walk(action):
        for c in _own_images(a):
            v = c.get("image")
            if isinstance(v, str) and v:
                out.append(v)
    return out


def map_pictures(action, fn):
    """A deep copy where each of those images becomes fn(path); an empty
    result removes the `image` key."""
    out = copy.deepcopy(action)
    for a in walk(out):
        for c in _own_images(a):
            v = c.get("image")
            if isinstance(v, str) and v:
                new = fn(v)
                if new:
                    c["image"] = new
                else:
                    del c["image"]
    return out


def page_steps(action):
    """Every nested dict of type "page" below `action`."""
    return [a for a in walk(action)[1:] if a.get("type") == "page"]
