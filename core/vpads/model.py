"""A virtual pad: its grid, pages and keys, stored one folder per pad.

A pad is a grid of up to MAX_ROWS x MAX_COLS keys with named pages (page 0 is
"Main"). A key's index is `row * MAX_COLS + col`, whatever size the grid has,
so shrinking and growing the grid never moves a key: keys outside the grid
stay in the file and come back when the grid grows again.

`PadPageModel` shows a pad to the DisplayPad's `ActionRunner` with the
semantics of `PageModel` (page targets by name, an int id also accepted), so
a pad key runs through the same code as a hardware key.

Files: `<root>/<id>/pad.json`, written to a temp file and renamed so a crash
never leaves half a file. A deleted pad moves to `<root>/.trash`.
"""
import json
import logging
import os
import re
import secrets
import shutil
import time

from core import key_steps
from core.devices.displaypad.actions import LIVE_TYPES

log = logging.getLogger("basecamp.core.vpads")

#: The user's order of the pads, next to the pad folders (not an id, so never read as a pad).
ORDER_FILE = "order.json"

#: Types a state may not have (live keys, the menu key).
STATE_FORBIDDEN = tuple(LIVE_TYPES) + ("popup",)

MAX_ROWS = 6
MAX_COLS = 8
MAX_NAME = 40
PAD_FILE = "pad.json"
NO_ACTION = {"type": "none", "action": ""}
ID_RE = re.compile(r"p[0-9a-f]{8}")


def _clamp(v, lo, hi):
    try:
        v = int(v)
    except (TypeError, ValueError):
        v = lo
    return max(lo, min(hi, v))


class Pad:
    def __init__(self, pad_id, name, rows, cols, pages=None):
        self.id = pad_id
        self.name = str(name or "")[:MAX_NAME]
        self.rows = _clamp(rows, 1, MAX_ROWS)
        self.cols = _clamp(cols, 1, MAX_COLS)
        self.pages = pages if pages else {0: {"name": "Main", "keys": {}}}
        self.current_page = 0       # not stored
        self.home = False           # pinned to the home page (core/home_pins.py)

    def in_grid(self, idx):
        row, col = divmod(idx, MAX_COLS)
        return 0 <= idx and row < self.rows and col < self.cols

    def key(self, idx, page=None):
        """The key with every field present (defaults when unset)."""
        page = self.current_page if page is None else page
        raw = (self.pages.get(page) or {}).get("keys", {}).get(idx)
        if not isinstance(raw, dict):
            raw = {}
        act = raw.get("action")
        return {
            "image": raw.get("image") or "",
            "text": raw.get("text") or "",
            "text_style": raw.get("text_style") or {},
            "action": dict(act) if isinstance(act, dict) else dict(NO_ACTION),
        }

    def as_dict(self, page=None):
        page = self.current_page if page is None else page
        keys = (self.pages.get(page) or {}).get("keys", {})
        return {
            "id": self.id, "name": self.name, "rows": self.rows, "cols": self.cols,
            "home": self.home,
            "pages": [{"id": i, "name": pg.get("name", "")} for i, pg in sorted(self.pages.items())],
            "current_page": self.current_page,
            "keys": {str(i): self.key(i, page) for i in sorted(keys) if self.in_grid(i)},
        }

    def to_json(self):
        out = {
            "id": self.id, "name": self.name, "rows": self.rows, "cols": self.cols,
            "pages": {str(i): {"name": pg.get("name", ""),
                               "keys": {str(k): v for k, v in pg.get("keys", {}).items()}}
                      for i, pg in self.pages.items()},
        }
        if self.home:
            out["home"] = True
        return out

    @classmethod
    def from_json(cls, data):
        pages = {}
        for i, pg in (data.get("pages") or {}).items():
            pages[int(i)] = {"name": str(pg.get("name", "")),
                             "keys": {int(k): v for k, v in (pg.get("keys") or {}).items()}}
        if 0 not in pages:
            pages[0] = {"name": "Main", "keys": {}}
        pad = cls(str(data["id"]), data.get("name"), data.get("rows"), data.get("cols"), pages)
        pad.home = data.get("home") is True
        return pad


class PadStore:
    def __init__(self, root):
        self.root = root

    def pad_dir(self, pad_id):
        """The pad's folder; every path goes through here, so only ids
        create() makes are accepted (an id may arrive from a phone)."""
        if not isinstance(pad_id, str) or not ID_RE.fullmatch(pad_id):
            raise ValueError("bad pad id: %r" % (pad_id,))
        return os.path.join(self.root, pad_id)

    def _file(self, pad_id):
        return os.path.join(self.pad_dir(pad_id), PAD_FILE)

    def load(self, pad_id):
        with open(self._file(pad_id), "r", encoding="utf-8") as f:
            pad = Pad.from_json(json.load(f))
        if pad.id != pad_id:
            raise ValueError("stored id %s differs from folder %s" % (pad.id, pad_id))
        return pad

    def save(self, pad):
        os.makedirs(self.pad_dir(pad.id), exist_ok=True)
        path = self._file(pad.id)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(pad.to_json(), f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)

    def create(self, name, rows, cols):
        pad = Pad("p" + secrets.token_hex(4), name, rows, cols)
        self.save(pad)
        return pad

    def list(self):
        """Every readable pad; a folder with a broken pad.json is skipped."""
        pads = []
        try:
            names = sorted(os.listdir(self.root))
        except OSError:
            return pads
        for n in names:
            if not ID_RE.fullmatch(n) or not os.path.isfile(self._file(n)):
                continue
            try:
                pads.append(self.load(n))
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                log.warning("virtual pad %s skipped: %s", n, e)
        return pads

    def read_order(self):
        """The saved order of the pads (ids, as the file has them); [] when
        there is no readable file."""
        try:
            with open(os.path.join(self.root, ORDER_FILE), "r", encoding="utf-8") as f:
                order = json.load(f).get("order")
        except (OSError, ValueError, AttributeError):
            return []
        return [x for x in order if isinstance(x, str)] if isinstance(order, list) else []

    def write_order(self, ids):
        os.makedirs(self.root, exist_ok=True)
        path = os.path.join(self.root, ORDER_FILE)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "order": list(ids)}, f, indent=2)
        os.replace(tmp, path)

    def delete(self, pad_id):
        src = self.pad_dir(pad_id)
        if not os.path.isdir(src):
            return
        trash = os.path.join(self.root, ".trash")
        os.makedirs(trash, exist_ok=True)
        shutil.move(src, os.path.join(trash, "%s-%d-%s" % (pad_id, int(time.time()), secrets.token_hex(2))))


class PadPageModel:
    """What ActionRunner asks of a PageModel, for one pad."""

    prev_page = 0
    page_timeout = {}       # step 1: no page timeouts on a pad

    def __init__(self, pad, save=None):
        self.pad = pad
        self.save = save        # persists the pad (a state change is stored)

    @property
    def current_page(self):
        return self.pad.current_page

    def get_action_dict(self, idx, page=None):
        return self.pad.key(idx, page)["action"]

    def get_extra_actions(self, idx):
        extra = self.get_action_dict(idx).get("actions")
        return extra if isinstance(extra, list) else []

    # Steps, run options and states: the semantics of PageModel (Task 3).
    def get_steps(self, idx):
        return key_steps.steps_of(self.get_action_dict(idx))

    def get_run_options(self, idx):
        return key_steps.run_options(self.get_action_dict(idx))

    def get_states(self, idx, page=None):
        return key_steps.states_of(self.get_action_dict(idx, page), STATE_FORBIDDEN)

    def get_menu(self, idx, page=None):
        """The cleaned menu of a popup key, None for any other key."""
        act = self.get_action_dict(idx, page)
        if not isinstance(act, dict) or act.get("type") != "popup":
            return None
        from core import key_menu
        return key_menu.clean_menu(act.get("menu"), strict=False)

    def current_state(self, idx, page=None):
        sts = self.get_states(idx, page)
        if not sts:
            return 0
        return key_steps.state_index(self.get_action_dict(idx, page), len(sts))

    def state_steps(self, idx):
        if not self.get_states(idx):
            return self.get_steps(idx)
        return key_steps.state_steps(self.get_action_dict(idx), self.current_state(idx))

    def _write_state(self, idx, page, n):
        keys = self.pad.pages[page]["keys"]
        cur = dict(keys.get(idx) or {})
        entry = dict(cur.get("action") or {})
        entry["states"] = key_steps.states_of(entry, STATE_FORBIDDEN)
        entry.pop("toggle", None)
        if n:
            entry["state"] = n
        else:
            entry.pop("state", None)
        cur["action"] = entry
        keys[idx] = cur
        if self.save is not None:
            self.save()
        return n

    def advance_state(self, idx):
        """Move key idx to its next state (wrapping), stored. None without states."""
        sts = self.get_states(idx)
        if not sts:
            return None
        return self._write_state(idx, self.current_page, (self.current_state(idx) + 1) % len(sts))

    def set_state(self, idx, want, page=None):
        """Put key idx of `page` in state `want` (an int or "next"); None for a
        key without states, StepError("bad_state") out of range."""
        page = self.current_page if page is None else page
        sts = self.get_states(idx, page)
        if not sts:
            return None
        if want == "next":
            want = (self.current_state(idx, page) + 1) % len(sts)
        if isinstance(want, bool) or not isinstance(want, int) or not 0 <= want < len(sts):
            raise key_steps.StepError("bad_state", "this key has %d states" % len(sts))
        return self._write_state(idx, page, want)

    # Hold, release and repeat are the DisplayPad's for now: a virtual pad's
    # press comes from a tile or a phone, without a release.
    def get_hold_action(self, idx):
        return None

    def get_release_action(self, idx):
        return None

    def get_repeat_ms(self, idx):
        return None

    def get_double_action(self, idx):
        d = self.get_action_dict(idx).get("double")
        if isinstance(d, dict) and d.get("type", "none") not in ("none", ""):
            return d
        return None

    def page_target(self, step, idx):
        """Page id a 'page' step goes to: by name, or an id; else Main."""
        t = (step or {}).get("target")
        if isinstance(t, str):
            for pid, pg in self.pad.pages.items():
                if pg.get("name") == t:
                    return pid
        try:
            pid = int(t)
        except (TypeError, ValueError):
            return 0
        return pid if pid in self.pad.pages else 0

    def timeout_target(self, page):
        return 0


# ── Checking a pad.json that came from outside (a .bcpad) ────────────────────
MAX_PAGES = 64
MAX_KEYS = MAX_ROWS * MAX_COLS
MAX_KEY_TEXT = 500
MAX_ACTION_JSON = 16000
_MAX_PLAIN_DEPTH = 8


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _plain(v, depth=0):
    """True when `v` is plain JSON data of limited depth."""
    if depth > _MAX_PLAIN_DEPTH:
        return False
    if v is None or isinstance(v, (str, bool, int, float)):
        return True
    if isinstance(v, list):
        return all(_plain(x, depth + 1) for x in v)
    if isinstance(v, dict):
        return all(isinstance(k, str) and _plain(x, depth + 1) for k, x in v.items())
    return False


def _index(text, what, lo, hi):
    """`text` (a JSON object key) as an int in lo..hi; ValueError otherwise."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,6}", text):
        raise ValueError("%s must be a number" % what)
    n = int(text)
    if not lo <= n <= hi:
        raise ValueError("%s is out of range" % what)
    return n


def validate_pad_json(data):
    """A clean copy of the pad.json of a shared pad, or ValueError. Nothing is
    clamped: a grid over the limits, too many pages or keys, a key outside
    0..47, a field of the wrong type all refuse the whole pad. Only the
    fields of a pad are kept: name, rows, cols, pages with their keys (image,
    text, text_style, action). The id is left out (an import gets a new one)."""
    if not isinstance(data, dict):
        raise ValueError("pad.json must be an object")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("the pad has no name")
    if len(name.strip()) > MAX_NAME:
        raise ValueError("the pad's name is too long")
    rows, cols = data.get("rows"), data.get("cols")
    if not (_is_int(rows) and 1 <= rows <= MAX_ROWS and _is_int(cols) and 1 <= cols <= MAX_COLS):
        raise ValueError("the grid is 1 to %d rows and 1 to %d columns" % (MAX_ROWS, MAX_COLS))
    pages_in = data.get("pages")
    if not isinstance(pages_in, dict) or not pages_in:
        raise ValueError("the pad has no pages")
    if len(pages_in) > MAX_PAGES:
        raise ValueError("too many pages (more than %d)" % MAX_PAGES)
    pages = {}
    for pid_text, pg in pages_in.items():
        pid = _index(pid_text, "a page number", 0, 10 ** 6)
        if not isinstance(pg, dict):
            raise ValueError("a page must be an object")
        pname = pg.get("name", "")
        if not isinstance(pname, str) or len(pname) > MAX_NAME:
            raise ValueError("a page's name is bad")
        keys_in = pg.get("keys", {})
        if not isinstance(keys_in, dict):
            raise ValueError("a page's keys must be an object")
        if len(keys_in) > MAX_KEYS:
            raise ValueError("too many keys on a page")
        keys = {}
        for k_text, key in keys_in.items():
            k = _index(k_text, "a key number", 0, MAX_KEYS - 1)
            keys[str(k)] = _validate_key(key)
        pages[str(pid)] = {"name": pname, "keys": keys}
    if "0" not in pages:
        raise ValueError("the pad has no first page")
    return {"name": name.strip(), "rows": rows, "cols": cols, "pages": pages}


def _validate_key(key):
    if not isinstance(key, dict):
        raise ValueError("a key must be an object")
    image = key.get("image", "")
    text = key.get("text", "")
    if not isinstance(image, str) or len(image) > 300:
        raise ValueError("a key's picture is bad")
    if not isinstance(text, str) or len(text) > MAX_KEY_TEXT:
        raise ValueError("a key's text is bad")
    style = key.get("text_style", {})
    if not isinstance(style, dict) or not _plain(style):
        raise ValueError("a key's text style is bad")
    action = key.get("action", dict(NO_ACTION))
    if (not isinstance(action, dict) or not isinstance(action.get("type", "none"), str)
            or not _plain(action) or len(json.dumps(action)) > MAX_ACTION_JSON):
        raise ValueError("a key's action is bad")
    return {"image": image, "text": text, "text_style": style, "action": action}
