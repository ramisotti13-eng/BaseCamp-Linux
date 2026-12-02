"""Notification keys: rules on the app and the text of a desktop notification
that make a key flash, show the app's icon or open a page.

Settings, CONFIG_DIR/notify_keys.json:

    {"dnd": true,                                  # respect "do not disturb"
     "rules": [{"id": "a1b2c3", "name": "Mail", "enabled": true,
                "app": "Thunderbird",              # "" or "*": any app
                "text": "",                        # "" = none; else a substring, case ignored
                "effect": "flash",                 # flash | icon | page
                "target": {"device": "displaypad", "page": "", "key": 3},
                                                   # or {"device": "vpad", "pad": "p1234abcd", "page": 0, "key": 2}
                "color": "#ff8800", "picture": "", # picture: a file, "" = the app's icon
                "seconds": 5, "back_s": 0}]}

The feature is behind a switch (core/features.py `notify_keys`), off by
default. While it is on and a rule is enabled, a notification watcher
(core/platform/notifications.py) runs; it decodes summary and body only
while a rule has a text condition; for a rule that shows the app's icon the
watcher reads only the icon name and desktop entry (summary and body stay
skipped by length). The text is matched in memory and dropped when `_notified`
returns: never logged, stored, published or sent to a phone. Logs name rule
ids and app names only.

Every matching rule fires, each at most once per RULE_COOLDOWN_MS; at most
MAX_FIRES_PER_S effects in a second in all. Notifications of our own app
never match. Events: `notify_keys.changed {settings}`,
`notify_keys.state {status}`.
"""
import copy
import json
import logging
import os
import re
import secrets
import threading
import time

from core import brand
from core.commands import CommandError
from core.service import Service

log = logging.getLogger("basecamp.core.notify_keys")

MAX_RULES = 20
MAX_FIELD = 100
MAX_NAME = 40
EFFECTS = ("flash", "icon", "page")
RULE_COOLDOWN_MS = 2000
MAX_FIRES_PER_S = 5
SECONDS = (1, 60)
BACK_S = (0, 600)
MAX_SEEN = 40
MAX_FIRED = 10
OWN_APPS = frozenset(n.casefold() for n in (brand.NAME, brand.LINUX_NAME, brand.WINDOWS_NAME, "basecamp"))
DEFAULT_COLOR = "#ff8800"
DEVICES = ("displaypad", "vpad")
WATCHER_STATES = ("off", "connecting", "watching", "refused", "unavailable", "unsupported")

_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")
_ID = re.compile(r"^[0-9a-f]{6}$")
_PAD = re.compile(r"^p[0-9a-f]{8}$")
MAX_PICTURE = 500
MAX_KEY = 255


class RuleError(Exception):
    """A rule is not valid; `code` is a short machine name."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


# ── Rules ────────────────────────────────────────────────────────────────────

def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _text(v, limit, strict, code="bad_rule"):
    if v is None:
        return ""
    if not isinstance(v, str):
        raise RuleError(code)
    v = v.strip()
    if len(v) > limit:
        if strict:
            raise RuleError(code)
        v = v[:limit]
    return v


def _clamp(v, lo_hi, default, strict):
    if v is None:
        return default
    if not _is_int(v):
        raise RuleError("bad_rule")
    lo, hi = lo_hi
    if not lo <= v <= hi:
        if strict:
            raise RuleError("bad_rule")
        return max(lo, min(hi, v))
    return v


def _target(t, effect):
    if not isinstance(t, dict):
        raise RuleError("bad_target")
    dev = t.get("device")
    if dev == "displaypad":
        page = t.get("page", "")
        if page is None:
            page = ""
        if not isinstance(page, str) or len(page) > MAX_FIELD:
            raise RuleError("bad_target")
        page = page.strip()
        key = t.get("key", 0)
        if not _is_int(key) or not 0 <= key <= 11:
            raise RuleError("bad_target")
        if effect == "page" and not page:
            raise RuleError("bad_target")
        return {"device": "displaypad", "page": page, "key": key}
    if dev == "vpad":
        pad = t.get("pad")
        if not isinstance(pad, str) or not _PAD.match(pad):
            raise RuleError("bad_target")
        page = t.get("page")
        if page is not None and (not _is_int(page) or page < 0):
            raise RuleError("bad_target")
        key = t.get("key", 0)
        if not _is_int(key) or not 0 <= key <= MAX_KEY:
            raise RuleError("bad_target")
        if effect == "page" and page is None:
            raise RuleError("bad_target")
        return {"device": "vpad", "pad": pad, "page": page, "key": key}
    raise RuleError("bad_target")


def clean_rule(rule, *, strict):
    """One rule, checked and complete. RuleError (bad_rule, bad_target,
    bad_color, bad_effect) when it cannot be one. `strict` (a command) also
    refuses what the file reading would cut or clamp."""
    if not isinstance(rule, dict):
        raise RuleError("bad_rule")
    effect = rule.get("effect", "flash")
    if effect not in EFFECTS:
        raise RuleError("bad_effect")
    color = rule.get("color", DEFAULT_COLOR)
    m = _HEX.match(color.strip()) if isinstance(color, str) else None
    if not m:
        raise RuleError("bad_color")
    enabled = rule.get("enabled", True)
    if not isinstance(enabled, bool):
        raise RuleError("bad_rule")
    rid = rule.get("id")
    if not isinstance(rid, str) or not _ID.match(rid):
        rid = secrets.token_hex(3)
    app = _text(rule.get("app", ""), MAX_FIELD, strict)
    picture = _text(rule.get("picture", ""), MAX_PICTURE, strict)
    if "\0" in picture:
        raise RuleError("bad_rule")
    return {"id": rid,
            "name": _text(rule.get("name", ""), MAX_NAME, strict),
            "enabled": enabled,
            "app": "" if app == "*" else app,
            "text": _text(rule.get("text", ""), MAX_FIELD, strict),
            "effect": effect,
            "target": _target(rule.get("target"), effect),
            "color": "#" + m.group(1).lower(),
            "picture": picture,
            "seconds": _clamp(rule.get("seconds"), SECONDS, 5, strict),
            "back_s": _clamp(rule.get("back_s"), BACK_S, 0, strict)}


def clean_rules(rules, *, strict):
    """The list, every rule checked. Strict: the first bad rule raises
    RuleError, more than MAX_RULES is `too_many_rules`. Not strict (the
    file): bad rules are dropped, the rest kept up to MAX_RULES. Ids are
    unique."""
    if not isinstance(rules, list):
        if strict:
            raise RuleError("bad_rule")
        return []
    if strict and len(rules) > MAX_RULES:
        raise RuleError("too_many_rules")
    out, ids = [], set()
    for r in rules:
        try:
            c = clean_rule(r, strict=strict)
        except RuleError:
            if strict:
                raise
            continue
        while c["id"] in ids:
            c["id"] = secrets.token_hex(3)
        ids.add(c["id"])
        out.append(c)
        if len(out) >= MAX_RULES:
            break
    return out


def matches(rule, app, text):
    """Does `rule` want a notification of `app` with `text` (summary and body
    joined)? The rule must be enabled; app ignoring case; text a substring
    ignoring case."""
    if not rule.get("enabled", True):
        return False
    want = (rule.get("app") or "").strip()
    if want not in ("", "*") and want.casefold() != (app or "").strip().casefold():
        return False
    sub = rule.get("text") or ""
    return not sub or sub.casefold() in (text or "").casefold()


def is_own_app(app):
    return (app or "").strip().casefold() in OWN_APPS


# ── Settings file ────────────────────────────────────────────────────────────

def normalize(data):
    data = data if isinstance(data, dict) else {}
    dnd = data.get("dnd", True)
    return {"dnd": dnd if isinstance(dnd, bool) else True,
            "rules": clean_rules(data.get("rules"), strict=False)}


def settings_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "notify_keys.json")


def load_settings(path=None):
    try:
        with open(path or settings_file(), encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return normalize(None)


def save_settings(data, path=None):
    path = path or settings_file()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(normalize(data), f, indent=2)
    os.replace(tmp, path)


# ── Pictures ─────────────────────────────────────────────────────────────────

def letter_tile(app, color):
    """A 102x102 tile: the first letter of the app's name on `color`."""
    from PIL import Image, ImageDraw
    from core.devices.displaypad import images as dpi
    size = 102
    m = _HEX.match(color or "")
    rgb = tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else (255, 136, 0)
    img = Image.new("RGB", (size, size), rgb)
    letter = ((app or "?").strip()[:1] or "?").upper()
    light = (rgb[0] * 299 + rgb[1] * 587 + rgb[2] * 114) / 1000 > 150
    draw = ImageDraw.Draw(img)
    font = dpi._font(64)
    box = draw.textbbox((0, 0), letter, font=font)
    w, h = box[2] - box[0], box[3] - box[1]
    draw.text(((size - w) / 2 - box[0], (size - h) / 2 - box[1]), letter, font=font,
              fill=(0, 0, 0) if light else (255, 255, 255))
    return img


def tile_image(img, size=102):
    """`img` (a PIL image, any size, maybe with alpha) as a size x size RGB
    tile: scaled to fit, centred on black."""
    from PIL import Image, ImageOps
    src = img.convert("RGBA")
    fit = ImageOps.contain(src, (size, size), Image.LANCZOS)
    tile = Image.new("RGB", (size, size), (0, 0, 0))
    tile.paste(fit, ((size - fit.width) // 2, (size - fit.height) // 2), fit)
    return tile


def data_url(img):
    """A PNG data URL of `img`, for the interfaces' key_flash event."""
    import base64
    import io
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def rgb_of(color):
    m = _HEX.match(color or "") if isinstance(color, str) else None
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else None


def _open_png(path):
    from PIL import Image
    try:
        with Image.open(path) as im:
            im.load()
            return im.convert("RGBA")
    except Exception:
        return None


# ── The service ──────────────────────────────────────────────────────────────

class NotifyKeysService(Service):
    """`store` is (load, save); `watcher(on_notify, details)` makes the
    notification reader (default: core.platform.notifications); `dnd()` says
    whether do-not-disturb is on; `now()` milliseconds; `icons` is
    find_icon(name, desktop_entry); `spawn(fn)` runs fn off the scheduler."""

    name = "notify_keys"

    def __init__(self, app, store=None, watcher=None, dnd=None, now=None, icons=None, spawn=None):
        super().__init__(app)
        self._load, self._save = store or (load_settings, save_settings)
        self._watcher_factory = watcher
        self._dnd = dnd
        self._now = now or (lambda: int(time.monotonic() * 1000))
        self._icons = icons
        self._spawn = spawn or self._spawn_thread
        self.settings = self._load()
        self.started = False
        self.watcher = None
        self._watcher_details = None
        self.seen = []                  # app names seen in this run (the picker)
        self.fired = []                 # [{"rule", "at"}], the last MAX_FIRED
        self._last_fire = {}            # rule id -> when (ms)
        self._recent = []               # when the last effects fired (ms)
        self._unsub = None
        self._dnd_waiting = None        # [(rules, app, icon info)] while do-not-disturb is being asked

    @staticmethod
    def _spawn_thread(fn):
        threading.Thread(target=fn, daemon=True, name="notify-keys").start()

    # ── Switch and watcher ────────────────────────────────────────────────

    def _feature_on(self):
        from core import features
        return features.is_on("notify_keys", self.app)

    def _wanted(self):
        """(watch?, details?) for the settings and the switch as they are."""
        rules = [r for r in self.settings["rules"] if r["enabled"]]
        if not (self.started and rules and self._feature_on()):
            return False, False
        if any(r["text"] for r in rules):
            return True, "text"
        if any(r["effect"] == "icon" and not r["picture"] for r in rules):
            return True, "icon"
        return True, False

    def _follow(self):
        """On the scheduler: the watcher runs as the switch and the rules say."""
        watch, details = self._wanted()
        if watch and self.watcher is not None and self._watcher_details == details:
            return
        if self.watcher is not None:
            self._stop_watcher()
        if watch:
            self._start_watcher(details)
        self._publish_state()

    def _start_watcher(self, details):
        factory = self._watcher_factory
        if factory is None:
            from core.platform.notifications import NotificationWatcher
            factory = lambda cb, details: NotificationWatcher(cb, details=details)    # noqa: E731
        try:
            w = factory(self._heard, details)
            w.start()
            self.watcher, self._watcher_details = w, details
        except Exception as e:
            log.warning("cannot read notifications: %s", e)

    def _stop_watcher(self):
        w, self.watcher, self._watcher_details = self.watcher, None, None
        if w is not None:
            try:
                w.stop()
            except Exception:
                pass

    def _changed_features(self, _topic=None, _payload=None):
        self.app.scheduler.call_soon(self._follow)

    def start(self):
        self.started = True
        self._unsub = self.bus.subscribe("features.changed", self._changed_features)
        self.app.scheduler.call_soon(self._follow)

    def stop(self):
        self.started = False
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        self._stop_watcher()

    # ── A notification arrives ────────────────────────────────────────────

    def _heard(self, app, urgency, info=None):
        """The reader's thread. `info` (with details) is handed on in memory."""
        self.app.scheduler.call_soon(self._notified, str(app or "")[:MAX_FIELD], int(urgency), info)

    def _locked(self):
        for name, attr in (("lighting_effects", "locked"),):
            svc = self.app.service(name)
            if svc is not None and getattr(svc, attr, False):
                return True
        sl = self.app.service("session_lighting")
        return sl is not None and getattr(sl, "level", None) is not None

    def _notified(self, app, urgency, info=None):
        """On the scheduler. `info` is dropped when this returns."""
        app = (app or "")[:MAX_FIELD]
        if app and not is_own_app(app) and app not in self.seen:
            self.seen.append(app)
            del self.seen[:-MAX_SEEN]
            self._publish_state()
        if not self.started or not self._feature_on() or is_own_app(app) or self._locked():
            return
        info = info or {}
        text = (info.get("summary") or "") + "\n" + (info.get("body") or "")
        now = self._now()
        due = [r for r in self.settings["rules"]
               if matches(r, app, text) and self._service_of(r) is not None
               and now - self._last_fire.get(r["id"], -10 ** 12) >= RULE_COOLDOWN_MS]
        if not due:
            return
        keep = {"icon": str(info.get("icon") or ""), "desktop_entry": str(info.get("desktop_entry") or "")}
        if not self.settings["dnd"]:
            self._fire_all(due, app, keep)
            return
        # One do-not-disturb question at a time; what arrives meanwhile waits (a few) for its answer.
        if self._dnd_waiting is not None:
            if len(self._dnd_waiting) < MAX_FIRES_PER_S * 4:
                self._dnd_waiting.append((due, app, keep))
            return
        self._dnd_waiting = [(due, app, keep)]
        ask = self._dnd
        if ask is None:
            from core.platform.notifications import dnd_active
            ask = dnd_active

        def run():
            try:
                on = ask()
            except Exception:
                on = None
            self.app.scheduler.call_soon(self._dnd_answer, on)
        self._spawn(run)

    def _dnd_answer(self, on):
        waiting, self._dnd_waiting = self._dnd_waiting or [], None
        if on:
            return
        for due, app, keep in waiting:
            self._fire_all(due, app, keep)

    def _service_of(self, rule):
        return self.app.service("displaypad" if rule["target"]["device"] == "displaypad" else "vpads")

    def _fire_all(self, rules, app, info, limit=True):
        """Show each rule's effect. With `limit` (a notification) the rule's
        cooldown and the per-second cap are taken now, once the target is
        there and do-not-disturb has said yes; a test skips them."""
        for r in rules:
            if limit:
                now = self._now()
                self._recent = [t for t in self._recent if now - t < 1000]
                if now - self._last_fire.get(r["id"], -10 ** 12) < RULE_COOLDOWN_MS:
                    continue
                if len(self._recent) >= MAX_FIRES_PER_S:
                    break
                if self._service_of(r) is None:
                    continue
                self._last_fire[r["id"]] = now
                self._recent.append(now)
            try:
                self._fire(r, app, info)
            except Exception:
                log.exception("notification rule %s failed", r.get("id"))

    # ── Showing ───────────────────────────────────────────────────────────

    def _picture(self, rule, app, info):
        """The image of an `icon` rule: its own picture, the app's theme
        icon, else a letter tile."""
        if rule["picture"]:
            img = _open_png(rule["picture"])
            if img is not None:
                return img
        find = self._icons
        if find is None:
            from core.platform.app_icons import find_icon as find
        try:
            path = find(info.get("icon", ""), info.get("desktop_entry", ""))
        except Exception:
            path = None
        img = _open_png(path) if path else None
        return img if img is not None else letter_tile(app, rule["color"])

    def _fire(self, rule, app, info):
        t = rule["target"]
        ms = rule["seconds"] * 1000
        dev = t["device"]
        svc = self.app.service("displaypad" if dev == "displaypad" else "vpads")
        if svc is None:
            return False
        if rule["effect"] == "page":
            if dev == "displaypad":
                ok = svc.notify_page(t["page"], rule["back_s"])
            else:
                ok = svc.notify_page(t["pad"], t["page"], rule["back_s"])
        else:
            look = ({"color": rule["color"]} if rule["effect"] == "flash"
                    else {"image": self._picture(rule, app, info)})
            if dev == "displaypad":
                ok = svc.notify_key(t["key"], t["page"], look, ms)
            else:
                ok = svc.notify_key(t["pad"], t["key"], look, ms)
        self.fired.append({"rule": rule["id"], "at": int(time.time())})
        del self.fired[:-MAX_FIRED]
        log.info("notification rule %s fired for %s", rule["id"], app[:40])
        self._publish_state()
        return bool(ok)

    # ── Commands ──────────────────────────────────────────────────────────

    def _problem(self, rule):
        t = rule["target"]
        if t["device"] == "displaypad":
            svc = self.app.service("displaypad")
            if svc is None:
                return "pad_missing"
            if t["page"] and svc.model.page_id_by_name(t["page"]) is None:
                return "page_missing"
            return None
        svc = self.app.service("vpads")
        ask = getattr(svc, "notify_problem", None)
        if ask is None:
            return "pad_missing"
        try:
            return ask(t["pad"], t["page"])
        except CommandError:
            return None

    def get(self):
        s = copy.deepcopy(self.settings)
        for r in s["rules"]:
            why = self._problem(r)
            if why:
                r["problem"] = why
        return {"settings": s, "status": self.status()}

    def set(self, rules=None, dnd=None):
        s = copy.deepcopy(self.settings)
        try:
            if rules is not None:
                s["rules"] = clean_rules(rules, strict=True)
        except RuleError as e:
            raise CommandError("the rules are not valid: %s" % e.code, code=e.code) from None
        if dnd is not None:
            if not isinstance(dnd, bool):
                raise CommandError("dnd must be true or false")
            s["dnd"] = dnd
        new = normalize(s)
        try:
            self._save(new)
        except OSError as e:
            log.warning("saving notify_keys.json failed: %s", e)
            raise CommandError("the settings could not be saved: %s" % e) from None
        self.settings = new
        self.app.scheduler.call_soon(self._follow)
        self.publish("changed", settings=copy.deepcopy(new))
        return self.get()

    def status(self):
        w = self.watcher
        state = getattr(w, "state", "off") if w is not None else "off"
        if state not in WATCHER_STATES:
            state = "off"
        return {"watcher": state, "seen": list(self.seen), "fired": list(self.fired)}

    def test(self, rule):
        """Fire rule number `rule` now: no cooldown, no do-not-disturb."""
        if self._locked():
            raise CommandError("the PC is locked or its lighting is dimmed", code="locked")
        try:
            r = self.settings["rules"][int(rule)]
        except (TypeError, ValueError, IndexError):
            raise CommandError("no such rule: %s" % rule) from None
        self.app.scheduler.call_soon(self._fire_all, [r], r["app"] or r["name"] or "?",
                                     {"icon": "", "desktop_entry": ""}, False)
        return {"ok": True}

    def _publish_state(self):
        self.publish("state", status=self.status())

    def commands(self):
        return {"get": self.get, "set": self.set,
                "status": self.status, "test": self.test}
