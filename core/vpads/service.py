"""The `vpads` service: user-built virtual pads a phone can press.

A pad is a grid of keys with pages (core/vpads/model.py). A press does not
get a mechanism of its own: it goes through the DisplayPad's `ActionRunner`,
so a virtual key runs the same action types, "also on press" chains, double
clicks, page switches and `set_key` as a hardware key, through the one key
action dispatcher (the macro service's). One runner per pad, made when the
pad is first pressed.

Threading: every command runs on the core scheduler, like the DisplayPad's
(`_on_scheduler`): at once when the caller already is on it, else posted and
waited for, so list/keys/create can return their data and the model is only
ever touched from one thread. `pictures()` is a plain method with the same
rule (the bridge asks from its own thread).

Events (`vpads.*`) say that something changed and where, never what an
action does: an action's value may be a shell command or a typed text, and
the events go to every connected phone.

Timer, stopwatch and counter keys (core/timer_keys.py) are the first live
content on virtual pads. Their state is kept here (one KeyStates for all
pads) and the event `key_live {pad, key, text, state}` carries what their
tile shows: sent for the keys of a pad's current page only, on a press, on a
page switch or an edit, and once a second while a timer or stopwatch runs
(never more than once a second per key). A key on another page is not
drawn, so nothing is sent for it and no tick runs for it; a timer that ends
there still plays its sound.

A pad given to Bitfocus Companion (core/companion) is Companion's: its keys
show Companion's pictures (`key_live` kind "frame", `keys` carries them and
`companion: true`), a press is a tap sent to Companion, and the pad's own
actions, live keys and plugin frames stay off while it is given.
"""
import copy
import filecmp
import os
import re
import secrets
import shutil
import threading
import time

from core.commands import CommandError
from core.devices.displaypad.actions import (
    ActionRunner, DispatcherActionEnv, parse_set_key,
)
from core.net_actions import keep_secrets
from core.service import Service
from core.spotify_keys import is_song_info
from core.status_keys import LABELS as STATUS_LABELS, parse_value as parse_status, status_value
from core.timer_keys import KINDS as COUNT_KINDS, KeyStates, play_sound

from core.vpads import frames, live_keys, share, templates
from core.vpads.live_keys import clock_view, pc_view

#: Key types with a live look (timer, stopwatch, counter, status, clock, PC info);
#: a Spotify key has one only for its song_info op (kind "spotify").
LIVE_KINDS = COUNT_KINDS + ("status",) + live_keys.KINDS
from core.vpads.model import MAX_COLS, MAX_NAME, MAX_ROWS, Pad, PadPageModel, PadStore


PICTURE_FORMATS = ("PNG", "JPEG", "GIF", "WEBP", "BMP")
_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean_text_style(style):
    """A key's text style as stored, the way the DisplayPad cleans a key's
    text (images.clean_text_overlay): only its known keys, each kept only
    with a good value. `font` one of the families the system has
    (images.list_fonts), `pos` top|bottom|center, `color` white|black or
    #rrggbb, `size_pt` an integer clamped to 6..18, bold, italic and
    underline as booleans. It reaches the desktop's page as a style, so
    nothing else gets through."""
    from core.devices.displaypad import images as dpi
    out = {}
    font = style.get("font")
    if isinstance(font, str) and font.strip() in dpi.list_fonts():
        out["font"] = font.strip()
    if style.get("pos") in dpi.TEXT_POSITIONS:
        out["pos"] = style["pos"]
    color = style.get("color")
    if isinstance(color, str) and (color in dpi.TEXT_COLORS or _HEX_COLOR.match(color)):
        out["color"] = color
    if "size_pt" in style and not isinstance(style["size_pt"], bool):
        try:
            size = int(style["size_pt"])
        except (TypeError, ValueError, OverflowError):
            size = None
        if size is not None:
            out["size_pt"] = max(dpi.TEXT_SIZE_MIN, min(dpi.TEXT_SIZE_MAX, size))
    for flag in ("bold", "italic", "underline"):
        if flag in style:
            out[flag] = bool(style[flag])
    return out


class VpadsEnv(DispatcherActionEnv):
    OWNER = "vpads"


def _int(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise CommandError("%s must be a number" % what)
    try:
        return int(value)
    except ValueError:
        raise CommandError("%s must be a number" % what) from None


class VpadsService(Service):
    name = "vpads"

    #: A key's text is sent at most once in this many seconds (a press excepted).
    LIVE_GAP = 1.0
    #: A tick lands this long after its second, as the DisplayPad's live keys do.
    LIVE_SLACK_MS = 15
    #: PC info is read this often (seconds), by the one shared sampler.
    PC_GAP = 1.0
    #: A plugin's frame for a key is sent at most once in this many milliseconds.
    FRAME_GAP_MS = 200

    def __init__(self, app, root, env=None, version="", clock=None, play=None, sampler=None):
        super().__init__(app)
        self._sampler = sampler     # a core.metrics.SystemSampler; the shared one when None
        self._pc = {}               # name -> last value read, for the names a shown key has
        self._pc_at = None          # when
        self.root = root
        self.version = version or ""
        self.store = PadStore(root)
        self.env = env or VpadsEnv(self._dispatcher)
        self._pads = None           # id -> Pad, read on first use
        self._runners = {}          # id -> ActionRunner
        self._now = clock or time.time
        self.live = KeyStates(app.scheduler, now=self._now, play=play or play_sound,
                              on_finish=self._live_finished)
        self._live_sent = {}        # (pad, page, key) -> (time, text, state) last sent
        self._live_handle = None
        self.plugin_sync = None     # callable(): the plugins' services follow the shown keys
        self._frames = {}           # (pad, page, key) -> data URL of a plugin's last frame
        self._frame_sent = {}       # same -> when it was sent
        self._frame_wait = {}       # same -> scheduler handle of a send that waits for its turn
        self._given_url = {}        # (pad, key) -> Companion's last picture, a data URL
        self._given_sent = {}       # same -> when it was sent
        self._given_wait = {}       # same -> scheduler handle of a send that waits

    # ── Plumbing ──────────────────────────────────────────────────────────────

    def _dispatcher(self):
        actions = getattr(self.app.service("macros"), "actions", None)
        if actions is not None:
            return actions
        if getattr(self, "_own_actions", None) is None:
            from core.actions import ActionDispatcher
            self._own_actions = ActionDispatcher()
        return self._own_actions

    def _on_scheduler(self, fn, *args, timeout=5.0):
        if self.app.scheduler.in_scheduler_thread():
            return fn(*args)
        done = threading.Event()
        box = {}

        def run():
            try:
                box["result"] = fn(*args)
            except Exception as e:       # handed back to the caller
                box["error"] = e
            finally:
                done.set()
        self.app.scheduler.call_soon(run)
        if not done.wait(timeout):
            raise CommandError("the virtual pads did not answer in time")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def _all(self):
        if self._pads is None:
            self._pads = {p.id: p for p in self.store.list()}
        return self._pads

    def _pad(self, pad_id):
        pad = self._all().get(pad_id) if isinstance(pad_id, str) else None
        if pad is None:
            raise CommandError("no such pad")
        return pad

    def _page(self, pad, page):
        page = _int(page, "page")
        if page not in pad.pages:
            raise CommandError("no such page")
        return page

    def _key(self, pad, key):
        key = _int(key, "key")
        if not pad.in_grid(key):
            raise CommandError("that key is outside the pad's grid")
        return key

    def _save(self, pad):
        try:
            self.store.save(pad)
        except OSError as e:
            raise CommandError("the pad could not be saved: %s" % e) from None

    def _changed(self, pad, what):
        self.publish("changed", pad=pad.id, what=what)
        if what in ("keys", "grid", "pages"):
            self._live_show(pad)
        else:
            self._plugins_changed()

    @staticmethod
    def _name(name):
        name = str(name or "").strip()[:MAX_NAME]
        if not name:
            raise CommandError("a name is needed")
        return name

    def start(self):
        self._status_unsub = self.app.bus.subscribe("statuskeys.changed", self._status_event)
        self._spotify_unsub = self.app.bus.subscribe("spotifykeys.changed", self._spotify_event)
        self.app.scheduler.call_soon(self._status_report)
        # The saved clock and PC info keys run from the start: until now the
        # tick began with the first edit or press, and a pad window restored
        # at start showed the start time for good.
        self.app.scheduler.call_soon(self._live_tick)

    def stop(self):
        unsub = getattr(self, "_status_unsub", None)
        if unsub is not None:
            unsub()
            self._status_unsub = None
        unsub = getattr(self, "_spotify_unsub", None)
        if unsub is not None:
            unsub()
            self._spotify_unsub = None
        hub = self.app.service("statuskeys")
        if hub is not None:
            hub.set_shown("vp", set())
        sp = self.app.service("spotifykeys")
        if sp is not None:
            sp.set_shown("vp", False)
        for r in self._runners.values():
            r.cancel_double_clicks()
        self._runners.clear()
        for h in list(self._frame_wait.values()) + list(self._given_wait.values()):
            self.app.scheduler.cancel(h)
        self._frame_wait.clear()
        self._given_wait.clear()
        self._frames.clear()
        self._frame_sent.clear()
        if self._live_handle is not None:
            self.app.scheduler.cancel(self._live_handle)
            self._live_handle = None
        self.live.clear()

    # ── Live keys: timer, stopwatch, counter ────────────────────────────

    def _live_keys(self, pad, page=None):
        """[(idx, kind, value)] of the timer, stopwatch and counter keys of a
        page (the current one by default)."""
        page = pad.current_page if page is None else page
        out = []
        if self._given(pad.id):
            return out          # Companion draws this pad
        for idx in sorted((pad.pages.get(page) or {}).get("keys", {})):
            if not pad.in_grid(idx):
                continue
            act = pad.key(idx, page)["action"]
            if act.get("type") in LIVE_KINDS:
                out.append((idx, act["type"], str(act.get("action") or "")))
            elif act.get("type") == "spotify" and is_song_info(act.get("action")):
                out.append((idx, "spotify", str(act.get("action") or "")))
        return out

    def _live_view(self, pad, idx, kind, value, page=None):
        page = pad.current_page if page is None else page
        if kind == "status":
            return self._status_view(value)
        if kind == "spotify":
            return self._spotify_view()
        if kind == "clock":
            return clock_view(self._now(), live_keys.clock_options(value))
        if kind == "pc_info":
            name = live_keys.pc_name(value)
            return pc_view(name, self._pc.get(name))
        return self.live.view(("vp", pad.id, page, idx), kind, value)

    @staticmethod
    def _extra(kind, view):
        """The fields a kind's event carries beside text and state."""
        if kind == "status":
            return {"kind": view["kind"], "image": view["image"]}
        if kind == "spotify":
            return {"kind": "spotify", "sub": view["sub"], "cover": view["cover"]}
        if kind == "clock":
            return {"kind": "clock", "sub": view["sub"], "style": view["style"]}
        if kind == "pc_info":
            return {"kind": "pc_info", "sub": view["sub"], "pct": view["pct"]}
        return {}

    # ── Live keys: PC info (one sampler, read once a second) ─────────────

    def _pc_names(self):
        """The PC info numbers the keys of every shown page ask for."""
        return {live_keys.pc_name(value) for pad in self._all().values()
                for _idx, kind, value in self._live_keys(pad) if kind == "pc_info"}

    def _pc_refresh(self):
        """Read the numbers the shown keys need, at most once a second."""
        names = self._pc_names()
        if not names:
            self._pc.clear()
            self._pc_at = None
            return
        now = self._now()
        if (self._pc_at is not None and 0 <= now - self._pc_at < self.PC_GAP - 0.05
                and names <= set(self._pc)):
            return
        try:
            sampler = self._sampler
            if sampler is None:
                from core.metrics import shared_sampler
                sampler = self._sampler = shared_sampler()
            values = sampler.sample(sorted(names))
        except Exception:
            values = {}
        self._pc = {n: values.get(n) for n in names}
        self._pc_at = now

    # ── Live keys: status keys (core/status_keys.py) ─────────────────────

    def _status_view(self, value):
        """What a status key's tile shows: the label, the state, the kind and
        the user's picture for the state (a path, or "" for the drawn look)."""
        opts = parse_status(value)
        hub = self.app.service("statuskeys")
        state = hub.state(opts["kind"]) if hub is not None and opts["kind"] else "unavailable"
        image = opts["on"] if state == "on" else opts["off"] if state == "off" else ""
        return {"text": STATUS_LABELS.get(opts["kind"], "?"), "state": state,
                "kind": opts["kind"] or "", "image": image}

    def _status_report(self):
        """Tell the state sources which kinds the shown pages have (status
        keys), and whether one shows a song info key."""
        kinds, song = set(), False
        for pad in self._all().values():
            for _idx, kind, value in self._live_keys(pad):
                if kind == "status":
                    kinds.add(parse_status(value)["kind"])
                elif kind == "spotify":
                    song = True
        hub = self.app.service("statuskeys")
        if hub is not None:
            hub.set_shown("vp", {k for k in kinds if k})
        sp = self.app.service("spotifykeys")
        if sp is not None:
            sp.set_shown("vp", song)

    # ── Live keys: song info (core/spotify_keys.py) ──────────────────────

    def _spotify_view(self):
        """What a song info tile shows: the title (the word Spotify when
        nothing plays), the artist, the cover as a data URL; state on while
        Spotify runs, else off."""
        sp = self.app.service("spotifykeys")
        st = sp.state() if sp is not None else {}
        up = bool(st.get("running")) and bool(st.get("title") or st.get("artist"))
        return {"text": (st.get("title") if up else "") or "Spotify", "state": "on" if up else "off",
                "sub": st.get("artist", "") if up else "", "cover": st.get("cover", "") if up else ""}

    def _spotify_event(self, _topic, _payload):
        if not self.app.scheduler.in_scheduler_thread():
            self.app.scheduler.call_soon(self._spotify_event, _topic, _payload)
            return
        for pad in self._all().values():
            for idx, kind, value in self._live_keys(pad):
                if kind == "spotify":
                    self._send_live(pad, idx, kind, value)

    def _status_event(self, _topic, _payload):
        if not self.app.scheduler.in_scheduler_thread():
            self.app.scheduler.call_soon(self._status_event, _topic, _payload)
            return
        for pad in self._all().values():
            for idx, kind, value in self._live_keys(pad):
                if kind == "status":
                    self._send_live(pad, idx, kind, value)

    def _status_toggle(self, value):
        kind = parse_status(value)["kind"]
        hub = self.app.service("statuskeys")
        if kind and hub is not None:
            hub.toggle(kind)

    def _status_adopt(self, pad, action):
        """A status key's two pictures go into the pad's folder, like a key's."""
        opts = parse_status(action.get("action"))
        if opts["kind"] is None or not (opts["on"] or opts["off"]):
            return action
        out = dict(action)
        out["action"] = status_value(opts["kind"], self._adopt_image(pad, opts["on"]),
                                     self._adopt_image(pad, opts["off"]))
        return out

    def _status_adopt_kept(self, pad, action):
        """_status_adopt for what a set_key action writes when pressed: a
        picture already in the pad's folder with the same bytes is used
        again (no new copy per press), one that cannot be copied is dropped."""
        opts = parse_status(action.get("action"))
        if opts["kind"] is None or not (opts["on"] or opts["off"]):
            return action

        def adopt(path):
            if not path or not isinstance(path, str):
                return ""
            try:
                same = self._same_picture_in(pad, path)
                return same or self._adopt_image(pad, path)
            except (CommandError, OSError, ValueError):
                return ""
        out = dict(action)
        out["action"] = status_value(opts["kind"], adopt(opts["on"]), adopt(opts["off"]))
        return out

    def _same_picture_in(self, pad, path):
        """A file in the pad's folder named like `path` (or name-N) with the
        same bytes, or None."""
        src = os.path.abspath(path)
        dest_dir = os.path.abspath(self.store.pad_dir(pad.id))
        if os.path.dirname(src) == dest_dir or not os.path.isfile(src):
            return None
        stem, ext = os.path.splitext(os.path.basename(src))
        cand = os.path.join(dest_dir, stem + ext)
        n = 1
        while os.path.isfile(cand):
            if filecmp.cmp(src, cand, shallow=False):
                return cand
            cand = os.path.join(dest_dir, "%s-%d%s" % (stem, n, ext))
            n += 1
        return None

    def _live_state(self, view):
        return view["state"]

    def _send_live(self, pad, idx, kind, value):
        """Send the text of one key of the shown page (once per change)."""
        view = self._live_view(pad, idx, kind, value)
        extra = self._extra(kind, view)
        sig = (view["text"], self._live_state(view)) + tuple(extra.values())
        mark = (pad.id, pad.current_page, idx)
        last = self._live_sent.get(mark)
        if last is not None and last[1:] == sig:
            return
        self._live_sent[mark] = (self._now(),) + sig
        self.publish("key_live", pad=pad.id, key=idx, text=sig[0], state=sig[1], **extra)

    def _live_show(self, pad):
        """A page came up or its keys changed: send its live keys, tick for them."""
        if pad.id not in self._all():
            return
        for key in [k for k in self._live_sent if k[0] == pad.id]:
            del self._live_sent[key]            # the viewers start from this
        self._pc_refresh()
        for idx, kind, value in self._live_keys(pad):
            self._send_live(pad, idx, kind, value)
        self._status_report()
        self._live_arm()
        self._plugins_changed()
        for mark in [m for m in self._frames if m[0] == pad.id and m[1] == pad.current_page]:
            self._send_frame(mark)

    def _live_key(self, pad, idx, op, kind, value):
        """A live key of `pad` was pressed or double pressed."""
        kid = ("vp", pad.id, pad.current_page, idx)
        (self.live.press if op == "press" else self.live.reset)(kid, kind, value)
        self._send_live(pad, idx, kind, value)
        self._live_arm()

    def _live_finished(self, kid):
        pad = self._all().get(kid[1])
        if pad is None or kid[2] != pad.current_page:
            return              # a page nobody looks at: the sound is enough
        for idx, kind, value in self._live_keys(pad):
            if idx == kid[3]:
                self._send_live(pad, idx, kind, value)
        self._live_arm()

    def _live_arm(self):
        """One scheduler call for the next second any shown, running key changes."""
        if self._live_handle is not None:
            self.app.scheduler.cancel(self._live_handle)
            self._live_handle = None
        now = self._now()
        delay = None
        if self._pc and not self._pc_names():
            self._pc.clear()                    # no PC info key on show: no reading, no value kept
            self._pc_at = None
        for pad in self._all().values():
            for idx, kind, value in self._live_keys(pad):
                kid = ("vp", pad.id, pad.current_page, idx)
                if kind in ("status", "spotify"):
                    continue
                if kind == "clock":
                    d = live_keys.next_clock_change(now, live_keys.clock_options(value))
                    delay = d if delay is None else min(delay, d)
                    continue
                if kind == "pc_info":
                    d = self.PC_GAP if self._pc_at is None else min(
                        self.PC_GAP, max(0.0, self._pc_at + self.PC_GAP - now))
                    delay = d if delay is None else min(delay, d)
                    continue
                view = self.live.view(kid, kind, value)
                if view["state"] != "running" or kind == "counter":
                    continue
                d = self.live.next_change(kid, kind, value)
                if d is None:
                    continue
                last = self._live_sent.get((pad.id, pad.current_page, idx))
                if last is not None:
                    d = max(d, last[0] + self.LIVE_GAP - self.LIVE_SLACK_MS / 1000.0 - now)
                delay = d if delay is None else min(delay, d)
        if delay is not None:
            self._live_handle = self.app.scheduler.call_later(
                max(0, int(round(delay * 1000))) + self.LIVE_SLACK_MS, self._live_tick)

    def _live_tick(self):
        self._live_handle = None
        self._pc_refresh()
        for pad in self._all().values():
            for idx, kind, value in self._live_keys(pad):
                self._send_live(pad, idx, kind, value)
        self._live_arm()

    # ── Plugins: services follow the shown keys, frames reach the tiles ─────

    def _plugin_keys(self, type_id=None):
        """[(pad, page, idx, type)] of the keys of every pad's shown page that
        carry a plugin's action type (of `type_id` only, when given)."""
        out = []
        for pad in self._all().values():
            page = pad.current_page
            for idx in sorted((pad.pages.get(page) or {}).get("keys", {})):
                if not pad.in_grid(idx):
                    continue
                t = pad.key(idx, page)["action"].get("type")
                if frames.is_plugin_type(t) and (type_id is None or t == type_id):
                    out.append((pad, page, idx, t))
        return out

    def shown_types(self):
        """The plugin action types on the pages the pads show now (the plugin
        manager runs a service while its type is shown)."""
        return {t for _pad, _page, _idx, t in self._plugin_keys()}

    def vpad_keys(self, type_id):
        """[{pad, page, key, action}] of the shown keys with this plugin type;
        `action` is the key's value (a unit, a path: what the DisplayPad's
        action dict carries under "action")."""
        return self._on_scheduler(lambda: [
            {"pad": pad.id, "page": page, "key": idx,
             "action": str(pad.key(idx, page)["action"].get("action") or "")}
            for pad, page, idx, _t in self._plugin_keys(type_id)])

    def _plugins_changed(self):
        """What the pads show changed: forget frames of keys that are gone,
        let the plugin manager start and stop services."""
        pads = self._all()
        for mark in list(self._frames):
            pad = pads.get(mark[0])
            t = pad.key(mark[2], mark[1])["action"].get("type") if pad and mark[1] in pad.pages else None
            if not frames.is_plugin_type(t) or not pad.in_grid(mark[2]):
                self._frames.pop(mark, None)
                self._frame_sent.pop(mark, None)
                self.app.scheduler.cancel(self._frame_wait.pop(mark, None))
        hook = self.plugin_sync
        if hook is not None:
            try:
                hook()
            except Exception:
                import logging
                logging.getLogger("basecamp.core.vpads").exception("plugin sync failed")

    def push_frame(self, pad, key, image):
        """A plugin's picture for a key of a pad. Thread-safe. True when the
        key is on the pad's shown page and has a plugin's type (the picture is
        then sent, at most 5 a second per key, the latest last), else False."""
        url = frames.frame_url(image)
        if url is None or isinstance(key, bool) or not isinstance(key, int):
            return False

        def run():
            p = self._all().get(pad) if isinstance(pad, str) else None
            if p is None or not p.in_grid(key):
                return False
            if not frames.is_plugin_type(p.key(key)["action"].get("type")) or self._given(p.id):
                return False
            mark = (p.id, p.current_page, key)
            self._frames[mark] = url
            if mark in self._frame_wait:
                return True             # the send that waits takes the newest
            last = self._frame_sent.get(mark)
            wait = 0.0 if last is None else last + self.FRAME_GAP_MS / 1000.0 - self._now()
            if wait <= 0.0005:
                self._send_frame(mark)
            else:
                self._frame_wait[mark] = self.app.scheduler.call_later(
                    int(wait * 1000) + 1, self._frame_flush, mark)
            return True
        try:
            return bool(self._on_scheduler(run))
        except CommandError:
            return False

    def _frame_flush(self, mark):
        self._frame_wait.pop(mark, None)
        pad = self._all().get(mark[0])
        if pad is not None and pad.current_page == mark[1]:
            self._send_frame(mark)

    def _send_frame(self, mark):
        url = self._frames.get(mark)
        if url is None or self._given(mark[0]):
            return
        self._frame_sent[mark] = self._now()
        self.publish("key_live", pad=mark[0], key=mark[2], text="", state="",
                     kind="frame", frame=url)

    # ── Pads ──────────────────────────────────────────────────────────────────

    def list(self):
        def run():
            out = []
            for p in self._all().values():
                d = p.as_dict()
                d.pop("keys", None)
                out.append(d)
            return {"pads": out}
        return self._on_scheduler(run)

    def create(self, name="", rows=3, cols=4, template=""):
        """A new pad: empty, or made from a template (`templates` lists them);
        then a normal pad. A template sets the grid, and names the pad when
        `name` is empty."""
        def run():
            if template:
                spec = self._template_spec(template)
                title = self._name(name or spec["name"])
                rows_, cols_ = spec["rows"], spec["cols"]
            else:
                title, rows_, cols_ = self._name(name), rows, cols
            try:
                pad = self.store.create(title, rows_, cols_)
                if template:
                    self._fill_from(pad, spec)
                    self._save(pad)
            except OSError as e:
                raise CommandError("the pad could not be created: %s" % e) from None
            self._all()[pad.id] = pad
            self._changed(pad, "list")
            if template:
                self._changed(pad, "keys")
            return {"pad": pad.as_dict()}
        return self._on_scheduler(run)

    # ── Templates (core/vpads/templates.py) ───────────────────────────────────

    def _tr(self, label, default):
        """`default` in the PC's language when the language files know `label`."""
        i18n = self.app.service("i18n")
        if label and i18n is not None and label in getattr(i18n, "strings", {}):
            return i18n.T(label)
        return default

    def _obs_scenes(self):
        obs = self.app.service("obs")
        try:
            return obs.get_scenes() if obs is not None and obs.is_connected() else []
        except Exception:
            return []

    def _template_spec(self, template):
        """The template's pad with texts translated: {name, rows, cols, pages:
        [(name, keys)]}, each key with `icon` still a name."""
        from core import features
        if template not in templates.TEMPLATES:
            raise CommandError("no such template")
        if not self._template_on(template):
            raise CommandError("that template's feature is switched off", code="feature_off")
        name, name_label, _desc, _dl = templates.info(template)
        built = templates.build(template, self._obs_scenes())
        pages = []
        renamed = {}

        def wanted(key):
            fid = features.feature_of_type(key["action"].get("type"))
            return features.is_on(fid, self.app)
        for plain, label, keys in built["pages"]:
            shown = self._tr(label, plain)
            renamed[plain] = shown
            pages.append((shown, {i: dict(k, action=dict(k["action"])) for i, k in keys.items()
                                  if wanted(k)}))
        for _, keys in pages:
            for key in keys.values():
                key["text"] = self._tr(key["label"], key["text"])
                act = key["action"]
                if act.get("type") == "page" and act.get("target") in renamed:
                    act["target"] = renamed[act["target"]]
        return {"name": self._tr(name_label, name), "rows": built["rows"],
                "cols": built["cols"], "pages": pages}

    def _fill_from(self, pad, spec):
        """The template's pages and keys into `pad`; icons become picture files of the pad."""
        pad.pages = {}
        for n, (pname, keys) in enumerate(spec["pages"]):
            out = {}
            for idx, key in keys.items():
                image = ""
                if key.get("icon"):
                    image = self._adopt_image(pad, templates.icon_path(key["icon"]))
                out[idx] = {"image": image, "text": key["text"], "text_style": {},
                            "action": key["action"]}
            pad.pages[n] = {"name": pname or "Main", "keys": out}

    def _template_on(self, template):
        from core import features
        return features.is_on(templates.TEMPLATE_FEATURES.get(template), self.app)

    def templates(self):
        """The ready-made pads, for the picker: id, name, description, grid,
        page names and the first page's keys as the pad grid shows them
        (pictures as data URLs, live keys with a plain look). Not the
        templates of a switched-off feature (core/features.py)."""
        def run():
            out = []
            for tid in templates.ids():
                if not self._template_on(tid):
                    continue
                spec = self._template_spec(tid)
                _n, _nl, desc, desc_label = templates.info(tid)
                keys = {}
                for idx, key in spec["pages"][0][1].items():
                    keys[str(idx)] = self._preview_key(key)
                out.append({"id": tid, "name": spec["name"], "description": self._tr(desc_label, desc),
                            "rows": spec["rows"], "cols": spec["cols"],
                            "pages": [p for p, _k in spec["pages"]], "keys": keys})
            return {"templates": out}
        return self._on_scheduler(run)

    def _preview_key(self, key):
        act = key["action"]
        out = {"text": key["text"], "text_style": {}, "image": "", "action": {"type": act["type"]}}
        if key.get("icon"):
            out["image"] = self._icon_url(key["icon"])
        kind = act["type"]
        if kind == "status":
            out["live"] = self._status_view_off(act["action"])
        elif kind == "spotify" and is_song_info(act["action"]):
            out["live"] = {"text": "Spotify", "state": "off", "kind": "spotify", "sub": "", "cover": ""}
        elif kind in COUNT_KINDS:
            out["live"] = {"text": self._plain_live(kind, act["action"]), "state": "idle"}
        return out

    @staticmethod
    def _plain_live(kind, value):
        from core.timer_keys import fmt_time, parse_counter, parse_timer
        if kind == "timer":
            return fmt_time(parse_timer(value)["seconds"])
        return "0:00" if kind == "stopwatch" else str(parse_counter(value)["start"])

    @staticmethod
    def _status_view_off(value):
        opts = parse_status(value)
        return {"text": STATUS_LABELS.get(opts["kind"], "?"), "state": "off",
                "kind": opts["kind"] or "", "image": ""}

    _icon_urls = {}

    @classmethod
    def _icon_url(cls, name):
        url = cls._icon_urls.get(name)
        if url is None:
            import base64
            try:
                with open(templates.icon_path(name), "rb") as f:
                    url = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
            except OSError:
                url = ""
            cls._icon_urls[name] = url
        return url

    def rename(self, pad, name):
        def run():
            p = self._pad(pad)
            p.name = self._name(name)
            self._save(p)
            self._changed(p, "list")
        self._on_scheduler(run)

    def delete(self, pad):
        def run():
            p = self._pad(pad)
            try:
                self.store.delete(p.id)
            except OSError as e:
                raise CommandError("the pad could not be deleted: %s" % e) from None
            r = self._runners.pop(p.id, None)
            if r is not None:
                r.cancel_double_clicks()
            del self._all()[p.id]
            for kid in [k for k in self.live.keys if k[1] == p.id]:
                self.live.drop(kid)
            self._live_arm()
            self._status_report()
            self._changed(p, "list")
        self._on_scheduler(run)

    def set_grid(self, pad, rows, cols):
        def run():
            p = self._pad(pad)
            r, c = _int(rows, "rows"), _int(cols, "cols")
            if not (1 <= r <= MAX_ROWS and 1 <= c <= MAX_COLS):
                raise CommandError("the grid is 1 to %d rows and 1 to %d columns"
                                   % (MAX_ROWS, MAX_COLS))
            p.rows, p.cols = r, c
            self._save(p)
            self._changed(p, "grid")
        self._on_scheduler(run)

    def keys(self, pad, page=None):
        def run():
            p = self._pad(pad)
            pg = None if page is None else self._page(p, page)
            d = p.as_dict(pg)
            for idx, kind, value in self._live_keys(p, d["current_page"] if pg is None else pg):
                view = self._live_view(p, idx, kind, value,
                                       d["current_page"] if pg is None else pg)
                d["keys"].setdefault(str(idx), p.key(idx, pg))
                d["keys"][str(idx)]["live"] = dict({"text": view["text"], "state": view["state"]},
                                                   **self._extra(kind, view))
            cur = d["current_page"] if pg is None else pg
            if self._given(p.id):
                d["companion"] = True
                comp = self.app.service("companion")
                for idx, url in comp.vp_frames(p.id).items():
                    if p.in_grid(idx):
                        d["keys"].setdefault(str(idx), p.key(idx, cur))
                        d["keys"][str(idx)]["live"] = {"text": "", "state": "", "kind": "frame",
                                                       "frame": url}
            elif cur == p.current_page:
                for (fpad, fpage, idx), url in self._frames.items():
                    if fpad == p.id and fpage == cur:
                        d["keys"].setdefault(str(idx), p.key(idx, cur))
                        d["keys"][str(idx)]["live"] = {"text": "", "state": "", "kind": "frame",
                                                       "frame": url}
            return d
        return self._on_scheduler(run)

    def pictures(self):
        """Every image path the pads use that lies inside that pad's own
        folder (after resolving `..` and symlinks): a phone may see these
        (the remote server and the window ask), so a path that got into a
        pad some other way never names another file on the PC."""
        def run():
            out = set()
            for p in self._all().values():
                try:
                    folder = os.path.realpath(self.store.pad_dir(p.id)) + os.sep
                except ValueError:
                    continue
                found = []
                for pg in p.pages.values():
                    for k in pg.get("keys", {}).values():
                        if isinstance(k, dict) and k.get("image"):
                            found.append(k["image"])
                        act = k.get("action") if isinstance(k, dict) else None
                        if isinstance(act, dict) and act.get("type") == "status":
                            opts = parse_status(act.get("action"))
                            found.extend(x for x in (opts["on"], opts["off"]) if x)
                out.update(x for x in found if isinstance(x, str) and "\0" not in x
                           and os.path.realpath(x).startswith(folder))
            return out
        return self._on_scheduler(run)

    # ── Keys ──────────────────────────────────────────────────────────────────

    @staticmethod
    def _is_picture(path):
        """True for a real PNG/JPEG/GIF/WEBP/BMP file. A path may come from
        a phone, so nothing else is copied into a pad (and served back)."""
        try:
            from PIL import Image
            if not os.path.isfile(path):
                return False
            with Image.open(path) as im:
                if im.format not in PICTURE_FORMATS:
                    return False
                im.verify()
            return True
        except Exception:
            return False

    def _adopt_image(self, pad, path):
        """The path of `path` inside the pad's folder, copying it there."""
        if not path:
            return ""
        if not isinstance(path, str):
            raise CommandError("image must be a path")
        src = os.path.abspath(path)
        dest_dir = os.path.abspath(self.store.pad_dir(pad.id))
        if not self._is_picture(src):
            raise CommandError("that file is not a picture")
        if os.path.dirname(src) == dest_dir:
            return src
        base = os.path.basename(src)
        dest = os.path.join(dest_dir, base)
        n = 1
        while os.path.exists(dest):
            stem, ext = os.path.splitext(base)
            dest = os.path.join(dest_dir, "%s-%d%s" % (stem, n, ext))
            n += 1
        try:
            os.makedirs(dest_dir, exist_ok=True)
            shutil.copyfile(src, dest)
        except OSError as e:
            raise CommandError("the picture could not be copied: %s" % e) from None
        return dest

    def set_key(self, pad, key, page=None, image=None, text=None,
                text_style=None, action=None):
        def run():
            p = self._pad(pad)
            idx = self._key(p, key)
            pg = p.current_page if page is None else self._page(p, page)
            if text is not None and not isinstance(text, str):
                raise CommandError("text must be a string")
            if text_style is not None and not isinstance(text_style, dict):
                raise CommandError("text_style must be an object")
            if action is not None and not (
                    isinstance(action, dict) and isinstance(action.get("type", "none"), str)):
                raise CommandError("action must be an object with a type")
            cur = dict(p.pages[pg]["keys"].get(idx) or {})
            if image is not None:
                cur["image"] = self._adopt_image(p, image)
            if text is not None:
                cur["text"] = text
            if text_style is not None:
                cur["text_style"] = clean_text_style(text_style)
            if action is not None:
                # "<hidden>" (a phone's edit) keeps the stored secret
                cur["action"] = keep_secrets(dict(action), cur.get("action"))
                if cur["action"].get("type") == "status":
                    cur["action"] = self._status_adopt(p, cur["action"])
            p.pages[pg]["keys"][idx] = cur
            self._save(p)
            self._changed(p, "keys")
        self._on_scheduler(run)

    def clear_key(self, pad, key, page=None):
        def run():
            p = self._pad(pad)
            idx = self._key(p, key)
            pg = p.current_page if page is None else self._page(p, page)
            p.pages[pg]["keys"].pop(idx, None)
            self._save(p)
            self._changed(p, "keys")
        self._on_scheduler(run)

    # ── Pressing ──────────────────────────────────────────────────────────────

    def _runner(self, pad):
        r = self._runners.get(pad.id)
        if r is None:
            r = ActionRunner(
                PadPageModel(pad), self.app.scheduler, self.env,
                switch_page=lambda page, _hints, p=pad: self._go(p, page),
                set_key=lambda action_json, idx, p=pad: self._runner_set_key(p, action_json, idx))
            r.flash_error = lambda idx, p=pad: self.publish("key_error", pad=p.id, key=idx)
            r.live_key = lambda idx, op, kind, value, p=pad: self._live_key(p, idx, op, kind, value)
            r.status_toggle = self._status_toggle
            self._runners[pad.id] = r
        return r

    def _go(self, pad, page):
        if page not in pad.pages or pad.id not in self._all():
            return
        runner = self._runners.get(pad.id)
        if runner is not None:
            runner.cancel_double_clicks()
        pad.current_page = page
        self.publish("page", pad=pad.id, page=page)
        self._live_show(pad)

    def _runner_set_key(self, pad, action_json, host_idx):
        """A 'set_key' action: redefine the action of a key of this pad."""
        parsed = parse_set_key(action_json, pad.current_page, host_idx)
        if parsed is None:
            return
        page, key, btype, action = parsed
        if page not in pad.pages or not pad.in_grid(key):
            return
        cur = dict(pad.pages[page]["keys"].get(key) or {})
        cur["action"] = {"type": btype, "action": action}
        if btype == "status":
            cur["action"] = self._status_adopt_kept(pad, cur["action"])
        pad.pages[page]["keys"][key] = cur
        try:
            self.store.save(pad)
        except OSError:
            pass
        self._changed(pad, "keys")

    def press(self, pad, key):
        def run():
            p = self._pad(pad)
            idx = self._key(p, key)
            self.publish("pressed", pad=p.id, key=idx)
            if self._given(p.id):
                self.app.service("companion").vp_tap(p.id, idx)
                return
            self._runner(p).key_pressed(idx)
        self._on_scheduler(run)

    # ── Pads given to Companion (core/companion) ──────────────────────────────

    def _given(self, pad_id):
        comp = self.app.service("companion")
        return comp is not None and comp.owns_vp(pad_id)

    def grid_info(self, pad_id):
        """(rows, cols, name) of a pad, or None (on the scheduler)."""
        p = self._all().get(pad_id) if isinstance(pad_id, str) else None
        return None if p is None else (p.rows, p.cols, p.name)

    def show_given(self, pad_id, key, url):
        """Companion's picture for a key of a given pad (on the scheduler):
        sent as a frame, at most 5 a second per key, the latest last."""
        p = self._all().get(pad_id)
        if p is None or not p.in_grid(key) or not self._given(pad_id):
            return False
        mark = (pad_id, key)
        self._given_url[mark] = url
        if mark in self._given_wait:
            return True
        last = self._given_sent.get(mark)
        wait = 0.0 if last is None else last + self.FRAME_GAP_MS / 1000.0 - self._now()
        if wait <= 0.0005:
            self._send_given(mark)
        else:
            self._given_wait[mark] = self.app.scheduler.call_later(
                int(wait * 1000) + 1, self._given_flush, mark)
        return True

    def _given_flush(self, mark):
        self._given_wait.pop(mark, None)
        if self._given(mark[0]):
            self._send_given(mark)

    def _send_given(self, mark):
        url = self._given_url.get(mark)
        if url is None:
            return
        self._given_sent[mark] = self._now()
        self.publish("key_live", pad=mark[0], key=mark[1], text="", state="",
                     kind="frame", frame=url)

    def given_changed(self, pad_id):
        """The pad was given to Companion or taken back, or Companion came
        or went: the viewers load its keys again."""
        for mark in [m for m in self._given_url if m[0] == pad_id]:
            self._given_url.pop(mark, None)
            self._given_sent.pop(mark, None)
            h = self._given_wait.pop(mark, None)
            if h is not None:
                self.app.scheduler.cancel(h)
        p = self._all().get(pad_id)
        if p is not None:
            self._changed(p, "keys")

    # ── Pages ─────────────────────────────────────────────────────────────────

    def switch_page(self, pad, page):
        def run():
            p = self._pad(pad)
            self._go(p, self._page(p, page))
        self._on_scheduler(run)

    def create_page(self, pad, name):
        def run():
            p = self._pad(pad)
            pid = max(p.pages) + 1
            p.pages[pid] = {"name": self._name(name), "keys": {}}
            self._save(p)
            self._changed(p, "pages")
            return {"page": pid}
        return self._on_scheduler(run)

    def rename_page(self, pad, page, name):
        def run():
            p = self._pad(pad)
            p.pages[self._page(p, page)]["name"] = self._name(name)
            self._save(p)
            self._changed(p, "pages")
        self._on_scheduler(run)

    def delete_page(self, pad, page):
        def run():
            p = self._pad(pad)
            pg = self._page(p, page)
            if pg == 0:
                raise CommandError("the first page cannot be deleted")
            del p.pages[pg]
            if p.current_page == pg:
                self._go(p, 0)
            self._save(p)
            self._changed(p, "pages")
        self._on_scheduler(run)

    # ── Sharing (.bcpad, core/vpads/share.py) ─────────────────────────────────

    def export_pad(self, pad, path, with_commands=True):
        """Write the pad as a .bcpad at `path`. Without `with_commands` keys
        with a command become none (what a phone without the shell box
        gets, core/remote/policy.export_params); `stripped` says how many.
        Secrets of HTTP and MQTT keys are never written."""
        if not isinstance(path, str) or not path:
            raise CommandError("no file given", code="no_file")
        if not isinstance(with_commands, bool):
            raise CommandError("with_commands must be true or false")
        snapshot = self._on_scheduler(lambda: copy.deepcopy(self._pad(pad).to_json()))
        stripped = 0 if with_commands else share.strip_commands(snapshot)
        return dict(share.write_bcpad(snapshot, path, self.version), stripped=stripped)

    def import_inspect(self, path):
        """Check a .bcpad and say what it holds. Writes nothing."""
        s = share.read_bcpad(path)
        pages = s.pad["pages"]
        return {"name": s.pad["name"], "rows": s.pad["rows"], "cols": s.pad["cols"],
                "pages": len(pages),
                "keys": sum(len(pg["keys"]) for pg in pages.values()),
                "pictures": len(s.pictures), "commands": s.commands,
                "app_version": str(s.manifest.get("app_version", ""))}

    def import_pad(self, path, with_commands=False):
        """Import a .bcpad as a new pad (a new id, a name made unique). Keys
        with a command lose it unless `with_commands` is true. A phone may
        only say true with the shell box on (core/remote/policy.py)."""
        if not isinstance(with_commands, bool):
            raise CommandError("with_commands must be true or false")
        s = share.read_bcpad(path)                  # slow, off the scheduler
        stripped = 0 if with_commands else share.strip_commands(s.pad)
        for pg in s.pad["pages"].values():
            for key in pg["keys"].values():
                key["text_style"] = clean_text_style(key["text_style"])

        def run():
            pads = self._all()
            name = share.unique_name(s.pad["name"], [p.name for p in pads.values()])
            pad_id = "p" + secrets.token_hex(4)
            while pad_id in pads or os.path.exists(self.store.pad_dir(pad_id)):
                pad_id = "p" + secrets.token_hex(4)
            folder = self.store.pad_dir(pad_id)
            try:
                os.makedirs(folder)
                paths = {}
                for fname, raw in s.pictures.items():
                    paths[fname] = os.path.join(folder, fname)
                    with open(paths[fname], "wb") as f:
                        f.write(raw)
                for pg in s.pad["pages"].values():
                    for key in pg["keys"].values():
                        key["image"] = paths[key["image"]] if key["image"] else ""
                        # status pictures: names in the file (read_bcpad) -> the pad's folder
                        key["action"] = share.map_status_pictures(
                            key["action"], lambda n: paths.get(n, ""))
                data = dict(s.pad, id=pad_id, name=name)
                pad = Pad.from_json(data)
                self.store.save(pad)
            except (OSError, ValueError, KeyError) as e:
                shutil.rmtree(folder, ignore_errors=True)
                raise CommandError("the pad could not be imported: %s" % e) from None
            pads[pad_id] = pad
            self._changed(pad, "list")
            return {"pad": pad_id, "name": name, "commands": s.commands,
                    "stripped": stripped}
        return self._on_scheduler(run)

    def commands(self):
        return {n: getattr(self, n) for n in (
            "list", "templates", "create", "rename", "delete", "set_grid", "keys", "set_key",
            "clear_key", "press", "switch_page", "create_page", "rename_page",
            "delete_page", "export_pad", "import_inspect", "import_pad")}
