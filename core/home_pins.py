"""Pads on the home page: which DisplayPad pages and virtual pads are pinned,
and in what order.

The pin is a flag on the thing itself: `"home": true` in the DisplayPad page's
record and in the virtual pad's pad.json (set by `displaypad.set_home` and
`vpads.set_home`). Deleting the page or the pad deletes the pin; a page that
later gets the same id starts unpinned; an imported .bcpad is never pinned.
Only the order is a file of its own, CONFIG_DIR/home_pins.json:

    {"version": 1, "order": ["dp:3", "vp:p1a2b3c4d"]}

Commands: `home.pins` -> {pins: [...]} (a page: {id: "dp:3", kind: "dp",
page, name, rows: 2, cols: 6, on_pad, present, given}; a pad: {id: "vp:<pad>",
kind: "vp", pad, name, rows, cols, given}); `home.set_order {order}` -> the
same. Event `home.changed {}` whenever a pin or the order changed. At most
MAX_PINS cards; pinning one more is refused with code `too_many_pins`.
"""
import json
import logging
import os
import re
import threading

from core.commands import CommandError
from core.service import Service

log = logging.getLogger("basecamp.core.home_pins")

MAX_PINS = 12
ORDER_FILE = "home_pins.json"
MAX_ORDER = 64
DP_ROWS, DP_COLS = 2, 6
_ID = re.compile(r"^(dp:\d{1,6}|vp:p[0-9a-f]{8})$")


def clean_order(order):
    """The valid, distinct pin ids of `order`, in its order (at most MAX_ORDER)."""
    out = []
    for x in order if isinstance(order, (list, tuple)) else []:
        if isinstance(x, str) and _ID.match(x) and x not in out:
            out.append(x)
    return out[:MAX_ORDER]


class HomePinsService(Service):
    name = "home"
    MAX_PINS = MAX_PINS

    def __init__(self, app, config_dir):
        super().__init__(app)
        self.path = os.path.join(config_dir, ORDER_FILE)
        self._lock = threading.Lock()

    def commands(self):
        return {"pins": self.pins, "set_order": self.set_order}

    # ── The order file ────────────────────────────────────────────────────
    def _read_order(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return []
        return clean_order(data.get("order") if isinstance(data, dict) else None)

    def _write_order(self, order):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump({"version": 1, "order": order}, f, indent=2)
            os.replace(tmp, self.path)
        except OSError as e:
            raise CommandError("the order could not be saved: %s" % e) from None

    # ── The pins ──────────────────────────────────────────────────────────
    def _all(self):
        """Every pin there is, ordered, not yet cut to MAX_PINS."""
        from shared import config as cfg
        pins = []
        dp = self.app.service("displaypad")
        comp = self.app.service("companion")
        if dp is not None:
            existing = set(dp.model.available_pages())
            for pid in cfg._displaypad_home_pages():
                if pid not in existing:
                    continue
                pins.append({"id": "dp:%d" % pid, "kind": "dp", "page": pid,
                             "name": dp.model.page_name(pid), "rows": DP_ROWS, "cols": DP_COLS,
                             "on_pad": pid == dp.model.current_page,
                             "present": bool(dp.device_present),
                             "given": bool(comp is not None and comp.owns_dp(pid))})
        vp = self.app.service("vpads")
        if vp is not None:
            rows = [p for p in vp.list()["pads"] if p.get("home")]
            for p in sorted(rows, key=lambda p: (p["name"].casefold(), p["id"])):
                pins.append({"id": "vp:" + p["id"], "kind": "vp", "pad": p["id"], "name": p["name"],
                             "rows": p["rows"], "cols": p["cols"],
                             "given": bool(comp is not None and comp.owns_vp(p["id"]))})
        order = self._read_order()
        rank = {k: i for i, k in enumerate(order)}
        # a stable sort: the ones in the order file first, the rest keep pages then pads
        pins.sort(key=lambda p: rank.get(p["id"], len(rank)))
        return pins

    def pins(self):
        return {"pins": self._all()[:MAX_PINS]}

    def count(self):
        return len(self._all())

    def set_order(self, order):
        if not isinstance(order, (list, tuple)):
            raise CommandError("order must be a list")
        with self._lock:
            self._write_order(clean_order(order))
        self.publish("changed")
        return self.pins()
