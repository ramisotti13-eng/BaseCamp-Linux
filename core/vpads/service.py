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
import logging
import os
import re
import secrets
import shutil
import threading
import time

from core import key_menu, key_steps, key_tree, sound_files
from core.key_ring import RingBoard, event_payload as ring_payload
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
#: Weather, next calendar event and countdown: drawn in the core (core/livekeys/draw.py).
INFO_KINDS = ("weather", "calendar", "countdown")
from core.vpads.model import (
    MAX_COLS, MAX_NAME, MAX_ROWS, STATE_FORBIDDEN, Pad, PadPageModel, PadStore)


log = logging.getLogger("basecamp.core.vpads")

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
        self._rings = RingBoard()   # (pad id, key) -> the ring that shows (steps, sound)
        self._now = clock or time.time
        self.live = KeyStates(app.scheduler, now=self._now, play=play or play_sound,
                              on_finish=self._live_finished)
        self._gif_cache = {}        # weather key's GIF view by what it shows
        self._anim_on = None        # the setting "Animations on keys", read once
        self._live_sent = {}        # (pad, page, key) -> (time, text, state) last sent
        self._live_handle = None
        self.plugin_sync = None     # callable(): the plugins' services follow the shown keys
        self._frames = {}           # (pad, page, key) -> data URL of a plugin's last frame
        self._frame_sent = {}       # same -> when it was sent
        self._frame_wait = {}       # same -> scheduler handle of a send that waits for its turn
        self._given_url = {}        # (pad, key) -> Companion's last picture, a data URL
        self._given_sent = {}       # same -> when it was sent
        self._given_wait = {}       # same -> scheduler handle of a send that waits
        self._menus = {}            # pad id -> MenuHost (pop-up menu keys, core/key_menu.py)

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
            found = {p.id: p for p in self.store.list()}
            self._pads = {i: found[i] for i in self._repair(self.store.read_order(), found)}
        return self._pads

    @staticmethod
    def _repair(ids, known):
        """`ids` made a full order of `known` (ids): doubled, odd and unknown ids
        dropped, pads the list does not name appended in their old order."""
        out = []
        for i in ids if isinstance(ids, (list, tuple)) else []:
            if isinstance(i, str) and i in known and i not in out:
                out.append(i)
        return out + [i for i in known if i not in out]

    def _save_order(self, strict=False):
        try:
            self.store.write_order(list(self._all()))
        except OSError as e:
            if strict:
                raise CommandError("the order of the pads could not be saved: %s" % e) from None
            log.warning("the order of the pads was not saved: %s", e)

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
        self._feed_unsub = self.app.bus.subscribe("livekeys.changed", self._feed_event)
        self._steam_unsub = self.app.bus.subscribe("steamkeys.changed", self._steam_event)
        self._sound_unsub = self.app.bus.subscribe("sounds.playing", self._sounds_event)
        self._anim_unsub = self.app.bus.subscribe("settings.animations_changed", self._animations_event)
        self.app.scheduler.call_soon(self._status_report)
        # The saved clock and PC info keys run from the start: until now the
        # tick began with the first edit or press, and a pad window restored
        # at start showed the start time for good.
        self.app.scheduler.call_soon(self._live_tick)

    def stop(self):
        unsub = getattr(self, "_anim_unsub", None)
        if unsub is not None:
            unsub()
            self._anim_unsub = None
        unsub = getattr(self, "_status_unsub", None)
        if unsub is not None:
            unsub()
            self._status_unsub = None
        unsub = getattr(self, "_spotify_unsub", None)
        if unsub is not None:
            unsub()
            self._spotify_unsub = None
        unsub = getattr(self, "_steam_unsub", None)
        if unsub is not None:
            unsub()
            self._steam_unsub = None
        unsub = getattr(self, "_sound_unsub", None)
        if unsub is not None:
            unsub()
            self._sound_unsub = None
        unsub = getattr(self, "_feed_unsub", None)
        if unsub is not None:
            unsub()
            self._feed_unsub = None
        lf = self.app.service("livekeys")
        if lf is not None:
            lf.set_shown("vp", {})
            lf.set_countdowns("vp", {}, None)
        hub = self.app.service("statuskeys")
        if hub is not None:
            hub.set_shown("vp", set())
        sp = self.app.service("spotifykeys")
        if sp is not None:
            sp.set_shown("vp", False)
        st = self.app.service("steamkeys")
        if st is not None:
            st.set_shown("vp", False)
        for host in list(self._menus.values()):
            host.close("stop")
        self._menus.clear()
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

    # ── The progress ring of a playing sound (core/sound_keys.py) ──────────
    # A pad view draws the ring itself from vpads.key_progress; nothing goes
    # to a device from here.

    def _sounds_event(self, _topic, payload):
        files = dict((payload or {}).get("files") or {})
        self.app.scheduler.call_soon(self._sound_progress, files)

    def _sound_progress(self, files):
        """`sounds.playing` {file: fraction | None}: the sound's ring on the
        sound keys of every pad's current page, off again when a key's sound
        has ended (vpads.key_progress, see core/key_ring.py). Scheduler thread."""
        from core import sound_keys
        want = {}
        for pad in self._all().values():
            page = pad.current_page
            keys = (pad.pages.get(page) or {}).get("keys", {})
            for idx in keys:
                if not pad.in_grid(idx):
                    continue
                f = sound_keys.key_file(pad.key(idx, page)["action"])
                if f is not None and f in files:
                    want[(pad.id, idx)] = f
        for (pid, idx), f in want.items():
            self._ring_update(pid, idx, "sound", True, files[f])
        for pid, idx in [k for k in self._rings.keys_of("sound") if k not in want]:
            self._ring_update(pid, idx, "sound", False, None)

    def _ring_update(self, pid, idx, source, active, fraction):
        """One ring per key: tell the pad views what shows now."""
        before, after = self._rings.update((pid, idx), source, active, fraction)
        if before == after:
            return
        pad = self._all().get(pid)
        self.publish("key_progress", pad=pid, page=pad.current_page if pad else None, key=idx,
                     **ring_payload(after, before[0] if before else source))

    # ── Live keys: timer, stopwatch, counter ────────────────────────────

    def _open_menu(self, pad, page=None):
        """The OpenMenu of `pad` when it is open on `page` (the current one by
        default), else None."""
        host = self._menus.get(pad.id)
        m = host.current if host is not None else None
        if m is None or m.page != (pad.current_page if page is None else page):
            return None
        return m

    def _live_keys(self, pad, page=None, menu=True):
        """[(idx, kind, value)] of the live keys of a page (the current one
        by default): timer, stopwatch, counter, clock, PC info, status and
        song info keys. While a menu is open on that page (and `menu`), the
        live items of the menu at their keys instead: the page is not seen."""
        page = pad.current_page if page is None else page
        out = []
        if self._given(pad.id):
            return out          # Companion draws this pad
        m = self._open_menu(pad, page) if menu else None
        if m is not None:
            for idx, n in sorted(m.slots.items()):
                item = m.menu["items"][n]
                if item.get("type") in LIVE_KINDS:
                    out.append((idx, item["type"], str(item.get("action") or "")))
                elif item.get("type") == "spotify" and is_song_info(item.get("action")):
                    out.append((idx, "spotify", str(item.get("action") or "")))
                elif self._discord_kind(item):
                    out.append((idx, "status", status_value(self._discord_kind(item))))
                elif self._steam_now(item):
                    out.append((idx, "steam", ""))
            return out
        for idx in sorted((pad.pages.get(page) or {}).get("keys", {})):
            if not pad.in_grid(idx):
                continue
            act = pad.key(idx, page)["action"]
            if act.get("type") in LIVE_KINDS:
                out.append((idx, act["type"], str(act.get("action") or "")))
            elif act.get("type") == "spotify" and is_song_info(act.get("action")):
                out.append((idx, "spotify", str(act.get("action") or "")))
            elif self._discord_kind(act):
                out.append((idx, "status", status_value(self._discord_kind(act))))
            elif self._steam_now(act):
                out.append((idx, "steam", ""))
        return out

    @staticmethod
    def _steam_now(action):
        """A "Steam now playing" key: drawn here as a picture, like the
        weather keys."""
        if not isinstance(action, dict) or action.get("type") != "steam":
            return False
        from core import steam_keys
        return steam_keys.is_now(action.get("action"))

    @staticmethod
    def _discord_kind(action):
        """The status kind a Discord key (mute, deafen, push to talk) is
        drawn as, else None: it is a status key to every viewer."""
        if not isinstance(action, dict) or action.get("type") != "discord":
            return None
        from core import discord_keys
        return discord_keys.state_kind(action.get("action"))

    def _kid(self, pad, idx, page=None, menu=True):
        """The id a timer, stopwatch or counter key keeps its state under: a
        slot of the open menu on that page has its item's own id, so an item
        counter counts apart from the page's counter on the same key."""
        page = pad.current_page if page is None else page
        m = self._open_menu(pad, page) if menu else None
        if m is not None and idx in m.slots:
            return ("vpm", pad.id, page, m.key, m.slots[idx])
        return ("vp", pad.id, page, idx)

    def _live_view(self, pad, idx, kind, value, page=None, menu=True):
        page = pad.current_page if page is None else page
        if kind == "status":
            return self._status_view(value)
        if kind == "spotify":
            return self._spotify_view()
        if kind == "steam":
            return self._steam_view()
        if kind == "clock":
            return clock_view(self._now(), live_keys.clock_options(value))
        if kind == "pc_info":
            name = live_keys.pc_name(value)
            return pc_view(name, self._pc.get(name))
        if kind in INFO_KINDS:
            opts = live_keys.info_options(kind, value)
            data, now, animate = self._feed_data(opts.get("feed")), self._now(), self._animations()
            tr = lambda k: self._tr(k, k)                                    # noqa: E731
            if kind != "weather" or not animate:
                return live_keys.info_view(kind, opts, data, now, tr, animate=animate)
            # The GIF costs 8 pictures and an encode: built once per change of
            # the data, not at every one second tick of a clock key.
            from core.livekeys import draw
            sig = (value, repr(data), draw._weather_state(data, now)[0], tr("lk_loading"))
            hit = self._gif_cache.get(sig)
            if hit is None:
                if len(self._gif_cache) > 32:
                    self._gif_cache.clear()
                hit = self._gif_cache[sig] = live_keys.info_view(kind, opts, data, now, tr, animate=True)
            return hit
        return self.live.view(self._kid(pad, idx, page, menu), kind, value)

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
        if kind in INFO_KINDS or kind == "steam":
            return {"kind": "frame", "frame": view["frame"]}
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
        kinds, song, game = set(), False, False
        for pad in self._all().values():
            for _idx, kind, value in self._live_keys(pad):
                if kind == "status":
                    kinds.add(parse_status(value)["kind"])
                elif kind == "spotify":
                    song = True
                elif kind == "steam":
                    game = True
        hub = self.app.service("statuskeys")
        if hub is not None:
            hub.set_shown("vp", {k for k in kinds if k})
        sp = self.app.service("spotifykeys")
        if sp is not None:
            sp.set_shown("vp", song)
        st = self.app.service("steamkeys")
        if st is not None:
            st.set_shown("vp", game)
        self._info_report()

    # ── Live keys: weather, calendar, countdown (core/livekeys) ─────────────

    def _feed_data(self, feed_id):
        lf = self.app.service("livekeys")
        return lf.data(feed_id) if lf is not None and feed_id else None

    def _info_report(self):
        """Tell the livekeys service which feeds the shown pages need (a
        calendar's source goes to the service only) and every countdown key of
        every page ("<pad>:<page>:<key>"), shown or not."""
        lf = self.app.service("livekeys")
        if lf is None:
            return
        need, items = {}, {}
        for pad in self._all().values():
            for idx, kind, value in self._live_keys(pad):
                if kind in ("weather", "calendar"):
                    o = live_keys.info_options(kind, value)
                    if o["feed"]:
                        need[o["feed"]] = ({"kind": "weather", "lat": o["lat"], "lon": o["lon"]} if kind == "weather"
                                           else {"kind": "calendar", "source": o["source"]})
            if self._given(pad.id):
                continue
            for page, pd in pad.pages.items():
                for idx, key in (pd.get("keys") or {}).items():
                    act = key.get("action") if isinstance(key, dict) else None
                    if isinstance(act, dict) and act.get("type") == "countdown" and pad.in_grid(int(idx)):
                        o = live_keys.info_options("countdown", act.get("action"))
                        if o["epoch"] is not None:
                            items["%s:%s:%s" % (pad.id, page, idx)] = {"at": o["epoch"], "sound": o["sound"]}
        lf.set_shown("vp", need)
        lf.set_countdowns("vp", items, self._countdown_zero)

    def _animations(self):
        """The setting "Animations on keys" (on when the settings service is not there)."""
        if self._anim_on is None:
            st = self.app.service("settings")
            try:
                self._anim_on = bool(st.animations()) if st is not None else True
            except Exception:
                return True
        return self._anim_on

    def _animations_event(self, _topic, _payload):
        """Switched: the weather keys go out again, as a GIF or as the still PNG."""
        if not self.app.scheduler.in_scheduler_thread():
            self.app.scheduler.call_soon(self._animations_event, _topic, _payload)
            return
        self._anim_on = None
        for pad in self._all().values():
            for idx, kind, value in self._live_keys(pad):
                if kind == "weather":
                    self._send_live(pad, idx, kind, value)

    def _feed_event(self, _topic, payload):
        if not self.app.scheduler.in_scheduler_thread():
            self.app.scheduler.call_soon(self._feed_event, _topic, payload)
            return
        feed = (payload or {}).get("feed")
        for pad in self._all().values():
            for idx, kind, value in self._live_keys(pad):
                if kind in ("weather", "calendar") and live_keys.info_options(kind, value).get("feed") == feed:
                    self._send_live(pad, idx, kind, value)
        self._live_arm()

    def _countdown_zero(self, key_id):
        """A countdown key reached zero (on the scheduler): run the steps of its
        "also on press" chain once; the key flashes when its page is shown."""
        try:
            pad_id, page, idx = key_id.rsplit(":", 2)
            pad = self._all()[pad_id]
            page, idx = int(page), int(idx)
            act = pad.key(idx, page)["action"]
        except (ValueError, KeyError, CommandError):
            return
        from core.devices.displaypad.actions import ZERO_SKIP
        from core.livekeys import zero
        zero.run_steps(self.app.scheduler, zero.steps_of(act, ZERO_SKIP), lambda t, v: self._dispatcher().run(
            t, v, owner="vpads", on_error=lambda _m, p=pad.id, i=idx: self.app.scheduler.call_soon(
                self.publish, "key_error", pad=p, key=i)))
        if page == pad.current_page and self._open_menu(pad, page) is None:   # under an open menu the key is a menu tile
            self._send_live(pad, idx, "countdown", str(act.get("action") or ""))
            self._live_arm()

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

    # ── Live keys: Steam now playing (core/steam_keys.py) ────────────────

    def _steam_state(self):
        hub = self.app.service("steamkeys")
        return hub.state() if hub is not None else {}

    def _steam_view(self):
        """The key as a picture, as the DisplayPad draws it."""
        from core.devices.displaypad.live import render_steam_key
        from core.livekeys import draw
        st = self._steam_state()
        since = st.get("since") if st.get("appid") else None
        none = self._tr("steam_none", "No game")
        secs = None if since is None else max(0.0, self._now() - since)
        img = render_steam_key(st.get("cover") if since is not None else None, st.get("name") or "", secs, none)
        return {"kind": "frame", "text": st.get("name") or none, "state": "", "frame": draw.png_data_url(img)}

    def _steam_event(self, _topic, _payload):
        if not self.app.scheduler.in_scheduler_thread():
            self.app.scheduler.call_soon(self._steam_event, _topic, _payload)
            return
        for pad in self._all().values():
            for idx, kind, value in self._live_keys(pad):
                if kind == "steam":
                    self._send_live(pad, idx, kind, value)
        self._live_arm()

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
        kid = self._kid(pad, idx)
        (self.live.press if op == "press" else self.live.reset)(kid, kind, value)
        self._send_live(pad, idx, kind, value)
        self._live_arm()

    def _live_finished(self, kid):
        pad = self._all().get(kid[1])
        if pad is None or kid[2] != pad.current_page:
            return              # a page nobody looks at: the sound is enough
        for idx, kind, value in self._live_keys(pad):
            if self._kid(pad, idx) == kid:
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
                kid = self._kid(pad, idx)
                if kind in ("status", "spotify"):
                    continue
                if kind == "steam":
                    st = self._steam_state()
                    if st.get("appid") and st.get("since") is not None:
                        d = 60.0 - max(0.0, now - st["since"]) % 60.0     # the play time shows minutes
                        delay = d if delay is None else min(delay, d)
                    continue
                if kind == "clock":
                    d = live_keys.next_clock_change(now, live_keys.clock_options(value))
                    delay = d if delay is None else min(delay, d)
                    continue
                if kind in INFO_KINDS:
                    opts = live_keys.info_options(kind, value)
                    d = live_keys.info_next_change(kind, opts, self._feed_data(opts.get("feed")), now)
                    if d is not None:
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
            self._save_order()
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

    def _template_left_out(self, template):
        """The switched-off features whose keys a template leaves out: the
        Media template promised mute keys for the microphone and the speaker
        and quietly made none while the status keys were off."""
        from core import features
        built = templates.build(template, self._obs_scenes())
        off = set()
        for _plain, _label, keys in built["pages"]:
            for key in keys.values():
                fid = features.feature_of_type(key["action"].get("type"))
                if fid and not features.is_on(fid, self.app):
                    off.add(fid)
        return sorted(off)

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
                            "pages": [p for p, _k in spec["pages"]], "keys": keys,
                            "left_out": self._template_left_out(tid)})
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
        elif self._discord_kind(act):
            out["live"] = self._status_view_off(status_value(self._discord_kind(act)))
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

    def reorder(self, ids):
        """Put the pads in the order of `ids`. A list with unknown or doubled
        ids, or one that leaves pads out, is repaired (the pads it does not
        name follow in their old order), not refused; only a non list is.
        Returns {ids}, the order now."""
        if not isinstance(ids, (list, tuple)):
            raise CommandError("ids must be a list of pad ids")

        def run():
            pads = self._all()
            order = self._repair(ids, pads)
            if order != list(pads):
                before = list(pads.items())
                for i in order:
                    pads[i] = pads.pop(i)
                try:
                    self._save_order(strict=True)
                except CommandError:
                    pads.clear()
                    pads.update(before)         # not saved: the order stays as it was
                    raise
                self.publish("changed", pad="", what="list")
            return {"ids": order}
        return self._on_scheduler(run)

    def set_home(self, pad, on):
        """Pin a pad to the home page, or take it off (core/home_pins.py)."""
        if not isinstance(on, bool):
            raise CommandError("on must be true or false")

        def run():
            p = self._pad(pad)
            if on and not p.home:
                hub = self.app.service("home")
                if hub is not None and hub.count() >= hub.MAX_PINS:
                    raise CommandError("at most %d cards on the home page" % hub.MAX_PINS,
                                       code="too_many_pins")
            p.home = on
            self._save(p)
            self._changed(p, "home")
            self.bus.publish("home.changed")
            return {"pad": p.id, "home": on}
        return self._on_scheduler(run)

    def delete(self, pad):
        def run():
            p = self._pad(pad)
            try:
                self.store.delete(p.id)
            except OSError as e:
                raise CommandError("the pad could not be deleted: %s" % e) from None
            host = self._menus.pop(p.id, None)
            if host is not None:
                host.close("stop")
            r = self._runners.pop(p.id, None)
            if r is not None:
                r.cancel_double_clicks()
            del self._all()[p.id]
            self._save_order()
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
            host = self._menus.get(p.id)
            if host is not None:
                host.close("edited")
                host.set_geometry(p.rows, p.cols, MAX_COLS)
            self._save(p)
            self._changed(p, "grid")
        self._on_scheduler(run)

    def keys(self, pad, page=None):
        def run():
            p = self._pad(pad)
            pg = None if page is None else self._page(p, page)
            d = p.as_dict(pg)
            for idx, kind, value in self._live_keys(p, d["current_page"] if pg is None else pg, menu=False):
                view = self._live_view(p, idx, kind, value,
                                       d["current_page"] if pg is None else pg, menu=False)
                d["keys"].setdefault(str(idx), p.key(idx, pg))
                d["keys"][str(idx)]["live"] = dict({"text": view["text"], "state": view["state"]},
                                                   **self._extra(kind, view))
            cur = d["current_page"] if pg is None else pg
            for k, kd in d["keys"].items():
                sts = key_steps.states_of(kd.get("action") or {}, STATE_FORBIDDEN)
                if sts:
                    n = key_steps.state_index(kd["action"], len(sts))
                    kd["state"], kd["states"] = n, len(sts)
                    kd["shown"] = (sts[n].get("image") if n else "") or kd.get("image", "")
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
            m = self._open_menu(p, cur)
            if m is not None and not self._given(p.id):
                d["menu"] = self._menu_view(p, m)
            return d
        return self._on_scheduler(run)

    def _menu_view(self, pad, m):
        """The open menu as `keys` tells it: the menu key and, per key, its item."""
        live = {idx: (kind, value) for idx, kind, value in self._live_keys(pad)}
        slots = {}
        for idx, n in sorted(m.slots.items()):
            item = m.menu["items"][n]
            e = {"item": n, "type": item.get("type"), "image": item.get("image", ""),
                 "text": item.get("text", "")}
            if idx in live:
                kind, value = live[idx]
                view = self._live_view(pad, idx, kind, value)
                e["live"] = dict({"text": view["text"], "state": view["state"]},
                                 **self._extra(kind, view))
            slots[str(idx)] = e
        return {"key": m.key, "slots": slots}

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
                        if isinstance(act, dict):
                            found.extend(key_tree.pictures(act))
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
                try:
                    act = key_steps.check_key_action(dict(action),
                                                        forbidden_state_types=STATE_FORBIDDEN)
                except key_steps.StepError as e:
                    raise CommandError("set_key: %s" % e, code=e.code) from None
                act = key_tree.map_pictures(act, lambda v: self._adopt_image(p, v))
                if act.get("states"):
                    old = (cur.get("action") or {}) if isinstance(cur.get("action"), dict) else {}
                    try:
                        n = int(act.get("state", old.get("state")) or 0)
                    except (TypeError, ValueError):
                        n = 0
                    act["state"] = min(max(n, 0), len(act["states"]) - 1)
                    if not act["state"]:
                        act.pop("state")
                else:
                    act.pop("state", None)
                # "<hidden>" (a phone's edit) keeps the stored secret
                cur["action"] = keep_secrets(dict(act), cur.get("action"))
                if cur["action"].get("type") == "status":
                    cur["action"] = self._status_adopt(p, cur["action"])
            if pg == p.current_page:
                self._close_menu(p, "edited")
            p.pages[pg]["keys"][idx] = cur
            self._save(p)
            if action is not None and pg == p.current_page:
                r = self._runners.get(p.id)
                if r is not None:
                    r.cancel_run(idx)
            self._changed(p, "keys")
        self._on_scheduler(run)

    def clear_key(self, pad, key, page=None):
        def run():
            p = self._pad(pad)
            idx = self._key(p, key)
            pg = p.current_page if page is None else self._page(p, page)
            if pg == p.current_page:
                self._close_menu(p, "edited")
            p.pages[pg]["keys"].pop(idx, None)
            self._save(p)
            if pg == p.current_page:
                r = self._runners.get(p.id)
                if r is not None:
                    r.cancel_run(idx)
            self._changed(p, "keys")
        self._on_scheduler(run)

    # ── Pressing ──────────────────────────────────────────────────────────────

    def _runner(self, pad):
        r = self._runners.get(pad.id)
        if r is None:
            r = ActionRunner(
                PadPageModel(pad, save=lambda p=pad: self._save(p)), self.app.scheduler, self.env,
                switch_page=lambda page, _hints, p=pad: self._go(p, page),
                set_key=lambda action_json, idx, p=pad: self._runner_set_key(p, action_json, idx))
            r.flash_error = lambda idx, p=pad: self.publish("key_error", pad=p.id, key=idx)
            r.live_key = lambda idx, op, kind, value, p=pad: self._live_key(p, idx, op, kind, value)
            r.status_toggle = self._status_toggle
            r.toggled = lambda idx, p=pad: self._state_changed(p, idx)
            r.progress = lambda run_key, idx, fraction, p=pad: self._progress(p, run_key, idx, fraction)
            r.set_state = lambda value_json, idx, p=pad: self._runner_set_state(p, value_json, idx)
            r.popup = lambda idx, p=pad: self._popup(p, idx)
            self._runners[pad.id] = r
        return r

    # ── Pop-up menus ──────────────────────────────────────────────────────────

    def _host(self, pad):
        host = self._menus.get(pad.id)
        if host is None:
            host = self._menus[pad.id] = key_menu.MenuHost(
                self.app.scheduler,
                on_open=lambda m, p=pad: self._menu_opened(p, m),
                on_close=lambda m, reason, p=pad: self._menu_closed(p, m, reason),
                run_item=lambda m, idx, n, item, p=pad: self._menu_item(p, m, idx, item),
                rows=pad.rows, cols=pad.cols, stride=MAX_COLS)
        return host

    def _close_menu(self, pad, reason):
        host = self._menus.get(pad.id)
        return host.close(reason) if host is not None else False

    def _popup(self, pad, idx):
        """A key of type popup ran (ActionRunner.popup): open its menu, or
        close it when it is the one already open. Not on a given pad."""
        if self._given(pad.id) or pad.id not in self._all():
            return
        host = self._host(pad)
        host.set_geometry(pad.rows, pad.cols, MAX_COLS)
        m = host.current
        if m is not None and m.page == pad.current_page and m.key == idx:
            host.close("key")
            return
        model = PadPageModel(pad)
        cfg = model.get_menu(idx)
        if cfg is None:
            return
        host.open(pad.current_page, idx, cfg, model.get_run_options(idx))

    def _menu_opened(self, pad, m):
        self.publish("menu", pad=pad.id, page=m.page, key=m.key, open=True,
                     slots={str(k): v for k, v in sorted(m.slots.items())})
        self._live_show(pad)

    def _menu_closed(self, pad, m, reason):
        self.publish("menu", pad=pad.id, page=m.page, key=m.key, open=False, reason=reason)
        if reason != "stop" and pad.id in self._all():
            self._live_show(pad)

    def _menu_item(self, pad, m, idx, item):
        """An item of the open menu was pressed: run its steps."""
        runner = self._runner(pad)
        runner.run_steps(("menu", idx), idx, key_steps.steps_of(item), m.opts)

    def _state_changed(self, pad, idx):
        """A key of the pad's current page moved to another state."""
        sts = key_steps.states_of(pad.key(idx)["action"], STATE_FORBIDDEN) or []
        self.publish("key_state", pad=pad.id, page=pad.current_page, key=idx,
                     state=PadPageModel(pad).current_state(idx), count=len(sts))
        self._changed(pad, "keys")

    def _progress(self, pad, run_key, idx, fraction):
        if isinstance(run_key, int) and not isinstance(run_key, bool):
            self._ring_update(pad.id, idx, "steps", fraction is not None, fraction)

    def _set_state_now(self, pad, key, state, page):
        model = PadPageModel(pad, save=lambda: self._save(pad))
        if not key_steps.states_of(pad.key(key, page)["action"], STATE_FORBIDDEN):
            raise CommandError("set_state: this key has no states", code="no_states")
        try:
            n = model.set_state(key, state, page)
        except key_steps.StepError as e:
            raise CommandError("set_state: %s" % e, code=e.code) from None
        count = len(model.get_states(key, page))
        self.publish("key_state", pad=pad.id, page=page, key=key, state=n, count=count)
        self._changed(pad, "keys")
        return {"pad": pad.id, "key": key, "state": n, "count": count}

    def _runner_set_state(self, pad, value_json, host_idx):
        """A 'set_state' action: put a key of this pad in a state."""
        parsed = key_steps.parse_set_state(value_json, pad.current_page, host_idx)
        if parsed is None:
            return
        page, key, want = parsed
        if page not in pad.pages or not pad.in_grid(key):
            return
        try:
            self._set_state_now(pad, key, want, page)
        except (CommandError, ValueError):
            pass

    def set_state(self, pad, key, state, page=None):
        """Put a key with states in state `state` (a number or "next");
        {pad, key, state, count}. no_states / bad_state when it cannot."""
        def run():
            p = self._pad(pad)
            idx = self._key(p, key)
            pg = p.current_page if page is None else self._page(p, page)
            return self._set_state_now(p, idx, state, pg)
        return self._on_scheduler(run)

    def _go(self, pad, page):
        if page not in pad.pages or pad.id not in self._all():
            return
        self._close_menu(pad, "page")
        runner = self._runners.get(pad.id)
        if runner is not None:
            runner.cancel_double_clicks()
            runner.cancel_runs()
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
        if page == pad.current_page:
            self._close_menu(pad, "edited")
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
            host = self._menus.get(p.id)
            if host is not None and host.is_open:
                self._runner(p).note_keypress()
                host.press(idx)         # the menu has the pad, never the page key under it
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
        host = self._menus.get(pad_id)
        if host is not None:
            host.close("given")
        for mark in [m for m in self._given_url if m[0] == pad_id]:
            self._given_url.pop(mark, None)
            self._given_sent.pop(mark, None)
            h = self._given_wait.pop(mark, None)
            if h is not None:
                self.app.scheduler.cancel(h)
        p = self._all().get(pad_id)
        if p is not None:
            self._changed(p, "keys")

    # ── Notification keys (core/notify_keys.py) ───────────────────────────────

    def notify_key(self, pad, key, look, ms):
        """A notification rule flashes key `key` of pad `pad`: the interfaces
        draw it (`vpads.key_flash {pad, key, color?, image?, ms}`, the image a
        PNG data URL). False for a missing pad, a key outside its grid or a pad
        given to Companion. Any thread."""
        return bool(self._on_scheduler(self._notify_key, pad, key, look, ms))

    def _notify_key(self, pad, key, look, ms):
        from core import notify_keys
        p = self._all().get(pad) if isinstance(pad, str) else None
        if p is None or isinstance(key, bool) or not isinstance(key, int) or not p.in_grid(key):
            return False
        if self._given(p.id):
            return False
        try:
            ms = max(500, min(int(ms), 60000))
        except (TypeError, ValueError):
            return False
        look = look if isinstance(look, dict) else {}
        payload = {"pad": p.id, "key": key, "ms": ms}
        if look.get("image") is not None:
            payload["image"] = notify_keys.data_url(notify_keys.tile_image(look["image"]))
        elif notify_keys.rgb_of(look.get("color")) is not None:
            payload["color"] = look["color"]
        else:
            return False
        self.publish("key_flash", **payload)
        return True

    def notify_page(self, pad, page, back_s):
        """A notification rule opens page `page` of pad `pad`, and with
        back_s > 0 goes back after that many seconds if the pad still shows
        it. False when the pad or page is not there. Any thread."""
        return bool(self._on_scheduler(self._notify_page, pad, page, back_s))

    def _notify_page(self, pad, page, back_s):
        p = self._all().get(pad) if isinstance(pad, str) else None
        if p is None or isinstance(page, bool) or not isinstance(page, int) or page not in p.pages:
            return False
        origin = p.current_page
        if origin == page:
            return True
        self._go(p, page)
        try:
            back_s = int(back_s)
        except (TypeError, ValueError):
            back_s = 0
        if back_s > 0:
            self.app.scheduler.call_later(back_s * 1000, self._notify_back, p.id, page, origin)
        return True

    def _notify_back(self, pad, page, origin):
        p = self._all().get(pad)
        if p is not None and p.current_page == page and origin in p.pages:
            self._go(p, origin)

    def notify_problem(self, pad, page):
        """Why a rule's target is gone: "pad_missing", "page_missing" or None."""
        def run():
            p = self._all().get(pad) if isinstance(pad, str) else None
            if p is None:
                return "pad_missing"
            if page is not None and page not in p.pages:
                return "page_missing"
            return None
        return self._on_scheduler(run)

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
        return dict(share.write_bcpad(snapshot, path, self.version,
                                          sounds_folder=sound_files.sounds_dir()), stripped=stripped)

    def import_inspect(self, path):
        """Check a .bcpad and say what it holds. Writes nothing."""
        s = share.read_bcpad(path)
        pages = s.pad["pages"]
        return {"name": s.pad["name"], "rows": s.pad["rows"], "cols": s.pad["cols"],
                "pages": len(pages),
                "keys": sum(len(pg["keys"]) for pg in pages.values()),
                "pictures": len(s.pictures), "sounds": len(s.sounds), "commands": s.commands,
                "app_version": str(s.manifest.get("app_version", ""))}

    def import_pad(self, path, with_commands=False):
        """Import a .bcpad as a new pad (a new id, a name made unique). Keys
        with a command lose it unless `with_commands` is true. A phone may
        only say true with the shell box on (core/remote/policy.py)."""
        if not isinstance(with_commands, bool):
            raise CommandError("with_commands must be true or false")
        s = share.read_bcpad(path)                  # slow, off the scheduler
        share.blank_calendars(s.pad)                # a calendar address never comes in with a pad
        stripped = 0 if with_commands else share.strip_commands(s.pad)
        stored = {}                                 # zip name -> name in the sounds folder
        for zname, raw in s.sounds.items():
            try:
                stored[zname] = sound_files.import_bytes(raw, os.path.basename(zname))["file"]
            except sound_files.SoundFileError:
                stored[zname] = ""                  # a format this system cannot play
        for pg in s.pad["pages"].values():
            for key in pg["keys"].values():
                key["action"] = sound_files.map_sound_files(key["action"], lambda n: stored.get(n, ""))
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
                        key["action"] = share.map_action_pictures(
                            key["action"], lambda n: paths.get(n, ""))
                data = dict(s.pad, id=pad_id, name=name)
                pad = Pad.from_json(data)
                self.store.save(pad)
            except (OSError, ValueError, KeyError) as e:
                shutil.rmtree(folder, ignore_errors=True)
                raise CommandError("the pad could not be imported: %s" % e) from None
            pads[pad_id] = pad
            self._save_order()
            self._changed(pad, "list")
            return {"pad": pad_id, "name": name, "commands": s.commands,
                    "stripped": stripped}
        return self._on_scheduler(run)

    def commands(self):
        return {n: getattr(self, n) for n in (
            "list", "templates", "create", "rename", "reorder", "delete", "set_grid", "keys", "set_key",
            "clear_key", "set_state", "press", "switch_page", "create_page", "rename_page",
            "delete_page", "export_pad", "import_inspect", "import_pad", "set_home")}
