"""The `livekeys` service: weather and calendar feeds, and countdowns at zero.

Feeds, not keys, are fetched. The interfaces say which feeds their shown keys
need (set_shown: the DisplayPad's page on the pad, a virtual pad's shown
page); a feed is `w:<lat>,<lon>` or `c:<hash of the source>`, so two keys with
the same place or calendar share one fetch. Only while a feed is shown and
the feature `info_keys` is on, a fetch runs on a worker thread (never on the
scheduler) and its result is applied on the scheduler:

- weather every 30 min, a calendar every 10 min;
- a failed fetch keeps the last good value and retries after 5, 10, 20, then
  30 minutes (a value older than 3 h is drawn as unknown by core/livekeys/
  draw.py);
- events and states carry feed ids only: a calendar's source (a secret) is
  never in a payload, a log line or an error text.

Countdowns: every owner (the DisplayPad, the virtual pads) reports the
countdown keys of all its pages; at zero `on_zero(key_id)` is called on the
scheduler, once. A zero missed by more than GRACE_S (the PC was off) does not
fire; a fired zero is remembered in CONFIG_DIR/livekeys_fired.json so a
restart does not fire it again. While `timer_keys` is off nothing fires and
nothing is marked.
"""
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone

from core import features
from core.commands import CommandError
from core.livekeys import feeds as fd
from core.livekeys import ics
from core.service import Service

log = logging.getLogger("basecamp.core.livekeys")

WEATHER_S = 1800
CALENDAR_S = 600
RETRY_S = (300, 600, 1200, 1800)
GRACE_S = 600
FIRED_FILE = "livekeys_fired.json"
FIRED_KEEP_S = 2 * 86400
MIN_REFRESH_S = 30
MIN_SEARCH_S = 1.0
#: A countdown's timer never sleeps longer than this: the scheduler's clock stops in
#: a suspend, the wall clock does not, so it looks at the wall clock this often.
CD_RECHECK_S = 30


def _kind(feed_id):
    return "weather" if feed_id.startswith("w:") else "calendar"


class LiveFeeds(Service):
    name = "livekeys"

    def __init__(self, app, weather=None, calendar=None, places=None, now=time.time,
                 spawn=None, play=None, config_dir=None):
        super().__init__(app)
        self._now = now
        self._weather = weather or fd.weather
        self._calendar = calendar or self._default_calendar
        self._places = places or fd.find_places
        self._spawn = spawn or self._thread
        self._play = play
        self._config_dir = config_dir
        self._owners = {}            # owner -> {feed id: spec}
        self._data = {}              # feed id -> {"ok", "at", "value", "error"}
        self._next = {}              # feed id -> epoch of its next fetch
        self._fails = {}
        self._busy = set()
        self._tried = {}             # feed id -> epoch of the last attempt
        self._handle = None
        self._cd = {}                # owner -> (items, on_zero)
        self._cd_handle = None
        self._fired = None           # loaded on first use
        self._armed = {}             # fired key -> when it was first reported (-1: at start)
        self._seen = set()           # owners that reported once
        self._stopped = False
        self._unsub = None
        self._last_search = -1e9

    # ---- life ---------------------------------------------------------------

    @staticmethod
    def _thread(fn, *args):
        threading.Thread(target=fn, args=args, name="livekeys", daemon=True).start()

    def start(self):
        self._stopped = False
        self._unsub = self.app.bus.subscribe("features.changed", self._features_changed)

    def stop(self):
        self._stopped = True
        unsub, self._unsub = self._unsub, None
        if unsub is not None:
            unsub()
        self._cancel()
        self._cd_cancel()

    def commands(self):
        return {"find_place": self.cmd_find_place, "state": self.cmd_state, "refresh": self.cmd_refresh}

    def _on(self):
        return features.is_on("info_keys", self.app)

    def _idle(self):
        return self._stopped or not self._on()

    def _features_changed(self, _topic=None, _payload=None):
        self.app.scheduler.call_soon(self._follow_features)

    def _follow_features(self):
        if self._stopped:
            return
        if self._idle():
            self._cancel()
        else:
            self._tick()
        self._cd_check()

    # ---- the default calendar reader -----------------------------------------

    def _default_calendar(self, source):
        events = ics.parse(fd.read_source(source))
        return ics.next_event(events, datetime.fromtimestamp(self._now(), timezone.utc))

    # ---- what is shown --------------------------------------------------------

    def _shown(self):
        out = {}
        for specs in self._owners.values():
            out.update(specs)
        return out

    def set_shown(self, owner, feeds):
        if feeds:
            self._owners[owner] = dict(feeds)
        else:
            self._owners.pop(owner, None)
        if self._idle():
            return
        self._tick()

    def data(self, feed_id):
        d = self._data.get(feed_id)
        return dict(d) if d is not None else None

    # ---- timers ----------------------------------------------------------------

    def _cancel(self):
        if self._handle is not None:
            self.app.scheduler.cancel(self._handle)
            self._handle = None

    def _tick(self):
        """Fetch what is due, then arm the timer for the next due feed."""
        self._cancel()
        if self._idle():
            return
        now = self._now()
        shown = self._shown()
        for fid, spec in shown.items():
            if fid not in self._busy and self._next.get(fid, 0) <= now:
                self._start(fid, spec)
        self._cancel()      # a fetch that ended inline has armed it already
        waits = [self._next.get(f, 0) - now for f in shown if f not in self._busy]
        if waits:
            self._handle = self.app.scheduler.call_later(max(0.0, min(waits)) * 1000 + 20, self._tick)

    def _start(self, fid, spec):
        self._busy.add(fid)
        self._tried[fid] = self._now()
        self._spawn(self._work, fid, dict(spec))

    def _work(self, fid, spec):
        """On a worker thread."""
        value, err = None, None
        try:
            if spec["kind"] == "weather":
                value = self._weather(spec["lat"], spec["lon"])
            else:
                value = self._calendar(spec["source"])
        except fd.FeedError as e:
            err = e.code
        except ics.IcsError as e:
            err = e.code
        except Exception:
            log.debug("a live key feed failed", exc_info=False)
            err = "bad_answer"
        sched = self.app.scheduler
        if sched.in_scheduler_thread():
            self._apply(fid, value, err)
        else:
            sched.call_soon(self._apply, fid, value, err)

    def _apply(self, fid, value, err):
        self._busy.discard(fid)
        now = self._now()
        old = self._data.get(fid)
        if err is None:
            new = {"ok": True, "at": now, "value": value, "error": None}
            self._fails[fid] = 0
            period = WEATHER_S if fid.startswith("w:") else CALENDAR_S
            self._next[fid] = now + period
            end = value.get("end") if isinstance(value, dict) else None
            if isinstance(end, (int, float)) and now < end < self._next[fid]:
                self._next[fid] = end + 1       # when the event is over, ask for the next one
        else:
            n = self._fails.get(fid, 0) + 1
            self._fails[fid] = n
            self._next[fid] = now + RETRY_S[min(n - 1, len(RETRY_S) - 1)]
            new = {"ok": False, "at": old["at"] if old else 0, "value": old["value"] if old else None, "error": err}
        self._data[fid] = new
        if not self._stopped and (old is None or (old["ok"], old["value"], old["error"]) != (new["ok"], new["value"], new["error"])):
            self.publish("changed", feed=fid)
        if not self._stopped:
            self._tick()

    # ---- commands --------------------------------------------------------------

    def _lang(self):
        svc = self.app.service("i18n")
        return getattr(svc, "code", "en") if svc is not None else "en"

    def cmd_find_place(self, query, lang=None):
        if not self._on():
            raise CommandError("Switch on \"Weather and calendar keys\" first.", code="off")
        now = self._now()
        if now - self._last_search < MIN_SEARCH_S:
            raise CommandError("busy: one search at a time", code="busy")
        self._last_search = now
        q = str(query or "").strip()
        if not q:
            return {"places": []}
        try:
            return {"places": self._places(q, lang if isinstance(lang, str) else self._lang())}
        except fd.FeedError as e:
            raise CommandError("%s: the search failed" % e.code, code=e.code) from None

    def cmd_state(self):
        return {"on": self._on(),
                "feeds": {fid: {"kind": _kind(fid), "ok": d["ok"], "at": d["at"], "error": d["error"]}
                          for fid, d in self._data.items()}}

    def cmd_refresh(self, feed=None):
        if not self._on():
            raise CommandError("Switch on \"Weather and calendar keys\" first.", code="off")
        now = self._now()
        queued = 0
        for fid in self._shown():
            if feed not in (None, fid) or fid in self._busy:
                continue
            if now - self._tried.get(fid, -1e9) < MIN_REFRESH_S:
                continue
            self._next[fid] = now
            queued += 1
        if queued:
            self._tick()
        return {"queued": queued}

    # ---- countdowns ---------------------------------------------------------------

    def _fired_path(self):
        return os.path.join(self._config_dir, FIRED_FILE) if self._config_dir else None

    def _load_fired(self):
        if self._fired is None:
            self._fired = {}
            p = self._fired_path()
            if p:
                try:
                    with open(p, encoding="utf-8") as f:
                        raw = json.load(f).get("fired", {})
                    self._fired = {k: float(v) for k, v in raw.items() if isinstance(k, str)}
                except (OSError, ValueError, AttributeError, TypeError):
                    self._fired = {}
        return self._fired

    def _save_fired(self):
        p = self._fired_path()
        if not p:
            return
        now = self._now()
        self._fired = {k: v for k, v in self._load_fired().items() if now - v < FIRED_KEEP_S}
        tmp = p + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump({"fired": self._fired}, f)
            os.replace(tmp, p)
        except OSError as e:
            log.warning("saving %s failed: %s", FIRED_FILE, e)

    @staticmethod
    def _fired_key(owner, key_id, at):
        return "%s|%s|%d" % (owner, key_id, int(at))

    def set_countdowns(self, owner, items, on_zero):
        first = owner not in self._seen
        self._seen.add(owner)
        now = self._now()
        for key_id, it in (items or {}).items():
            at = it.get("at")
            if isinstance(at, (int, float)):
                # A time that was already past when the key was set (an edit) does not fire;
                # one found at start does, within GRACE_S (the PC was off).
                self._armed.setdefault(self._fired_key(owner, key_id, at), -1.0 if first else now)
        if items:
            self._cd[owner] = (dict(items), on_zero)
        else:
            self._cd.pop(owner, None)
        self.app.scheduler.call_soon(self._cd_check)

    def _cd_cancel(self):
        if self._cd_handle is not None:
            self.app.scheduler.cancel(self._cd_handle)
            self._cd_handle = None

    def _cd_check(self):
        """Fire what is due, then arm the timer for the earliest zero ahead."""
        self._cd_handle = None
        if self._stopped:
            return
        now = self._now()
        fired = self._load_fired()
        ahead = []
        on = features.is_on("timer_keys", self.app)
        due = []
        for owner, (items, on_zero) in list(self._cd.items()):
            for key_id, it in list(items.items()):
                at = it.get("at")
                if not isinstance(at, (int, float)):
                    continue
                if at > now:
                    ahead.append(at - now)
                    continue
                if now - at > GRACE_S or not on:
                    continue
                k = self._fired_key(owner, key_id, at)
                if self._armed.get(k, -1.0) >= at:
                    continue            # set after its zero: never fires
                if k not in fired:
                    due.append((owner, key_id, it, on_zero, k))
        for owner, key_id, it, on_zero, k in due:
            fired[k] = now
            self._save_fired()
            if it.get("sound"):
                self._sound()
            try:
                on_zero(key_id)
            except Exception:
                log.exception("a countdown's steps failed")
        self._cd_cancel()
        if ahead:
            self._cd_handle = self.app.scheduler.call_later(min(min(ahead), CD_RECHECK_S) * 1000 + 50, self._cd_check)

    def _sound(self):
        play = self._play
        if play is None:
            from core import timer_keys
            play = timer_keys.play_sound
        try:
            play()
        except Exception:
            log.debug("the countdown sound failed", exc_info=True)


def install(app):
    from shared.config import CONFIG_DIR
    return app.add_service(LiveFeeds(app, config_dir=CONFIG_DIR))
