"""Service `scenes`: named sets of states, applied at once, on a key, a menu or a schedule.

    scenes.names                      -> {scenes: [{id, name}]}                  pads class
    scenes.apply     scene            -> {ok, scene, name, applied, missing, failed, deferred}
    scenes.list                       -> {scenes, schedule, location, next, ...}
    scenes.save      scene            -> {scene}         create or replace (by id)
    scenes.create    [name]           -> {scene}
    scenes.rename    scene, name
    scenes.duplicate scene [name]     -> {scene}
    scenes.delete    scene            -> {removed_entries}
    scenes.capture                    -> {devices, skipped}   the lighting now, not saved
    scenes.set_schedule [entries] [catchup] [location]

`scene` is an id (six hex characters) or, for apply, a name.

Applying (see core/scenes/model.py for what a scene holds): every device the
scene has an entry for is looked up; one that is not connected is skipped and
listed under "missing"; one that refuses is listed under "failed" with the
reason; the rest of the scene still happens. The device lighting goes through
the devices' own commands (the ones the lighting screens use), a profile
through profiles.activate, the PC lighting through OpenRGB's key operations
(core/openrgb/keys.py). A device that is not in the scene is left alone.

Threads: apply() blocks (a profile switch, OpenRGB) and runs on the caller's
thread; asked on the scheduler thread (the schedule, the unlock) it runs on a
thread of its own. Two applies never overlap.

Session lighting wins (core/session_lighting.py): while it is on and the PC is
locked, or it has dimmed the lighting for idleness, a scene is not applied. The
newest one is kept and applied when session_lighting.state says the lighting is
back. Without session lighting nothing is known about the lock and the scene is
applied at once.

The schedule is read on a tick (TICK_MS) from the wall clock, not from long
timers, because the monotonic clock the scheduler uses stands still while the
PC sleeps. See core/scenes/schedule.py for what a start or a clock jump does.
Events: scenes.changed, scenes.applied {report}, scenes.deferred {scene, name}.

While the feature "scenes" is switched off (core/features.py) there is no
tick and apply refuses (code "feature_off"); the scenes are kept. The PC
lighting part of a scene is left out (failed: "switched off") while the
feature "openrgb" is off.
"""
import datetime as _dt
import logging
import threading
import time

from core.commands import CommandError
from core.scenes import model, schedule
from core.service import Service

log = logging.getLogger("basecamp.core.scenes")

TICK_MS = 20_000
#: More than this between two looks is a jump (a wake from suspend, a new clock).
JUMP_SECONDS = 90
BUSY_TRIES = 4
BUSY_WAIT_S = 0.6


class _Failed(Exception):
    pass


def _hex(rgb):
    return "%02x%02x%02x" % tuple(rgb)


def _rgb(text):
    return [int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)]


def _scale(rgb, percent):
    return [max(0, min(255, int(round(c * percent / 100.0)))) for c in rgb]


def _present(svc):
    for attr in ("present", "device_present"):
        if hasattr(svc, attr):
            return bool(getattr(svc, attr))
    return getattr(svc, "_present", True) is not False


class ScenesService(Service):
    """`store` is (load, save); `clock()` gives the naive local time; `to_local`
    turns naive UTC into naive local; `spawn(fn, *args)` runs off the scheduler;
    `sleep` waits for a busy device; `openrgb` runs an OpenRGB key value."""

    name = "scenes"

    def __init__(self, app, store=None, clock=None, to_local=None, spawn=None,
                 sleep=None, openrgb=None):
        super().__init__(app)
        self._load, self._save = store or (model.load, model.save)
        self._clock = clock or _dt.datetime.now
        self._to_local = to_local or schedule.system_to_local
        self._spawn = spawn or self._spawn_thread
        self._sleep = sleep or time.sleep
        self._openrgb = openrgb
        self.data = self._load()
        self.started = False
        self.pending = None             # the scene a locked session holds back
        self._apply_lock = threading.Lock()
        self._last = None               # the time of the previous look at the schedule
        self._fired = {}                # entry id -> the occurrence last applied
        self._handle = None
        self._unsubscribe = None

    # ── Life cycle ────────────────────────────────────────────────────────────

    def start(self):
        self.started = True
        self._unsubscribe = self.bus.subscribe("session_lighting.state", self._session_state)
        self._unsub_feature = self.bus.subscribe("features.changed", self._feature_changed)
        if self.feature_on():
            self._handle = self.app.scheduler.call_soon(self._tick, True)

    def stop(self):
        self.started = False
        self.app.scheduler.cancel(self._handle)
        self._handle = None
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        unsub, self._unsub_feature = getattr(self, "_unsub_feature", None), None
        if unsub is not None:
            unsub()

    # ── The feature's switch (core/features.py) ───────────────────────────────

    def feature_on(self):
        from core import features
        return features.is_on("scenes", self.app)

    def _feature_changed(self, _topic=None, _payload=None):
        self.app.scheduler.call_soon(self._follow_feature)

    def _follow_feature(self):
        if not self.started:
            return
        if not self.feature_on():
            self.app.scheduler.cancel(self._handle)
            self._handle = None
            self.pending = None
        elif self._handle is None:
            # What fell due while it was off is not caught up.
            self._last = self._clock()
            self._handle = self.app.scheduler.call_soon(self._tick)

    @staticmethod
    def _spawn_thread(fn, *args):
        threading.Thread(target=fn, args=args, daemon=True, name="scenes").start()

    # ── Store ─────────────────────────────────────────────────────────────────

    def _persist(self):
        try:
            self._save(self.data)
        except OSError as e:
            log.warning("saving scenes.json failed: %s", e)
            raise CommandError("the scenes could not be saved: %s" % e) from None
        self.publish("changed")

    def _find(self, ref):
        if isinstance(ref, str):
            for s in self.data["scenes"]:
                if s["id"] == ref:
                    return s
            low = ref.strip().casefold()
            for s in self.data["scenes"]:
                if s["name"].casefold() == low:
                    return s
        raise CommandError("that scene does not exist", code="not_found")

    def _ids(self):
        return {s["id"] for s in self.data["scenes"]}

    # ── Commands ──────────────────────────────────────────────────────────────

    def commands(self):
        return {"names": self.names, "apply": self.apply_command, "list": self.list,
                "save": self.save_scene, "create": self.create, "rename": self.rename,
                "duplicate": self.duplicate, "delete": self.delete,
                "capture": self.capture, "set_schedule": self.set_schedule}

    def names(self):
        return {"scenes": [{"id": s["id"], "name": s["name"]} for s in self.data["scenes"]]}

    def list(self):
        now = self._clock()
        entries = self.data["schedule"]["entries"]
        loc = self.data["location"]
        nxt = schedule.next_runs(entries, now, loc, self._to_local)[:8]
        no_loc = loc["lat"] is None or loc["lon"] is None
        return {"scenes": [dict(s) for s in self.data["scenes"]],
                "schedule": dict(self.data["schedule"]),
                "location": dict(loc),
                "next": [{"entry": e["id"], "scene": e["scene"], "at": t.strftime("%Y-%m-%dT%H:%M")}
                         for t, e in nxt],
                "needs_location": [e["id"] for e in entries
                                   if e["enabled"] and e["kind"] != "time" and no_loc],
                "pending": self.pending,
                "now": now.strftime("%Y-%m-%dT%H:%M")}

    def save_scene(self, scene):
        if not isinstance(scene, dict):
            raise CommandError("a scene is an object")
        old = self._find(scene["id"]) if isinstance(scene.get("id"), str) \
            and scene["id"] in self._ids() else None
        if old is None and len(self.data["scenes"]) >= model.MAX_SCENES:
            raise CommandError("there are too many scenes", code="limit")
        taken = self._ids() - ({old["id"]} if old else set())
        clean = model.normalize_scene(scene, taken)
        if old is not None:
            clean["id"] = old["id"]
            self.data["scenes"][self.data["scenes"].index(old)] = clean
        else:
            self.data["scenes"].append(clean)
        self._persist()
        return {"scene": clean}

    def create(self, name=None):
        return self.save_scene({"name": name or "Scene", "devices": {}})

    def rename(self, scene, name):
        s = dict(self._find(scene))
        n = str(name or "").strip()
        if not n:
            raise CommandError("a scene needs a name", code="bad_name")
        s["name"] = n[:model.MAX_NAME]
        return self.save_scene(s)

    def duplicate(self, scene, name=None):
        s = dict(self._find(scene))
        s.pop("id")
        s["name"] = (name or "%s 2" % s["name"])[:model.MAX_NAME]
        return self.save_scene(s)

    def delete(self, scene):
        s = self._find(scene)
        self.data["scenes"].remove(s)
        entries = self.data["schedule"]["entries"]
        keep = [e for e in entries if e["scene"] != s["id"]]
        removed = len(entries) - len(keep)
        self.data["schedule"]["entries"] = keep
        if self.pending == s["id"]:
            self.pending = None
        self._persist()
        return {"removed_entries": removed}

    def set_schedule(self, entries=None, catchup=None, location=None):
        sched = dict(self.data["schedule"])
        if entries is not None:
            if not isinstance(entries, list):
                raise CommandError("the entries are a list")
            sched["entries"] = entries
        if catchup is not None:
            sched["catchup"] = bool(catchup)
        self.data["schedule"] = model.normalize_schedule(sched, self._ids())
        if location is not None:
            self.data["location"] = model.normalize_location(location)
        self._persist()
        self.app.scheduler.call_soon(self._replan)
        return self.list()

    # ── Capture ───────────────────────────────────────────────────────────────

    def capture(self):
        """The lighting every connected device has now, as scene entries.
        `skipped` says why a device has none (not there, per key colors the
        scene cannot hold, a failed read). The PC lighting through OpenRGB
        cannot be read back, so it is never in it."""
        devices, skipped = {}, {}
        for dev in model.DEVICES:
            svc = self.app.service(dev)
            if svc is None:
                skipped[dev] = "missing"
                continue
            if not _present(svc):
                skipped[dev] = "missing"
                continue
            try:
                entry, why = self._capture_one(dev, svc)
            except Exception as e:
                log.warning("reading the %s lighting failed: %s", dev, e)
                entry, why = None, "failed"
            if entry is None:
                skipped[dev] = why
            else:
                clean = model.normalize_entry(dev, entry)
                if clean is None:
                    skipped[dev] = "failed"
                else:
                    devices[dev] = clean
        return {"devices": devices, "skipped": skipped}

    def _capture_one(self, dev, svc):
        call = self.app.call
        if dev == "displaypad":
            return {"mode": "lighting", "lighting": {"brightness": svc.settings()["brightness"]}}, None
        if dev == "everest_max":
            if getattr(svc, "_lighting", "effect") == "custom":
                return None, "per_key"
            light = call("everest_max.rgb_settings")
            light = {k: v for k, v in light.items() if k != "direction_label"}
        elif dev == "everest60":
            light = call("everest60.lighting")
            if light.get("effect") == "custom":
                return None, "per_key"
        elif dev == "makalu":
            if getattr(svc, "_lighting_mode", "effect") == "custom":
                return None, "per_key"
            light = call("makalu.lighting")
        else:
            light = call("macropad.lighting")["lighting"]
            light = dict(light)
            if _macropad_custom(light):
                return None, "per_key"
            light["effect"] = _macropad_effect_name(light.get("effect"))
            light.pop("colors", None)
        return {"mode": "lighting", "lighting": light}, None

    # ── Apply ─────────────────────────────────────────────────────────────────

    def session_wins(self):
        """True while session lighting is on and the PC is locked or dimmed."""
        sl = self.app.service("session_lighting")
        if sl is None:
            return False
        try:
            st = sl.status()
        except Exception:
            return False
        return bool(st.get("enabled") and (st.get("locked") or st.get("level") is not None))

    def apply_command(self, scene):
        return self.apply(scene, source="command")

    def apply(self, scene, source="command"):
        """Apply a scene (id or name). Returns the report."""
        if not self.feature_on():
            raise CommandError("scenes are switched off (Settings > Features)", code="feature_off")
        sc = self._find(scene)
        head = {"scene": sc["id"], "name": sc["name"]}
        if self.session_wins():
            self.pending = sc["id"]
            self.publish("deferred", **head)
            return dict(head, ok=True, deferred=True, applied=[], missing=[], failed={})
        self.pending = None
        if self.app.scheduler.in_scheduler_thread():
            self._spawn(self._apply_now, sc, source)
            return dict(head, ok=True, deferred=False, started=True,
                        applied=[], missing=[], failed={})
        return self._apply_now(sc, source)

    def _apply_now(self, sc, source="command"):
        with self._apply_lock:
            report = {"scene": sc["id"], "name": sc["name"], "ok": True, "deferred": False,
                      "applied": [], "missing": [], "failed": {}, "source": source}
            for dev in model.DEVICES:
                entry = sc["devices"].get(dev)
                if entry is None:
                    continue
                svc = self.app.service(dev)
                if svc is None or not _present(svc):
                    report["missing"].append(dev)
                    continue
                try:
                    self._apply_device(dev, entry)
                    report["applied"].append(dev)
                except (_Failed, CommandError) as e:
                    report["failed"][dev] = str(e) or "failed"
                except Exception as e:
                    log.exception("scene %s: %s failed", sc["name"], dev)
                    report["failed"][dev] = str(e) or "failed"
            from core import features
            if sc.get("openrgb") and not features.is_on("openrgb", self.app):
                report["failed"]["openrgb"] = "switched off"
            elif sc.get("openrgb"):
                try:
                    self._apply_openrgb(sc["openrgb"])
                    report["applied"].append("openrgb")
                except Exception as e:
                    report["failed"]["openrgb"] = str(e) or "failed"
            report["ok"] = not report["failed"]
        log.info("scene %s: applied %s, missing %s, failed %s", sc["name"],
                 report["applied"], report["missing"], list(report["failed"]))
        self.publish("applied", report=report)
        return report

    def _apply_many(self, scenes, source):
        for sc in scenes:
            try:
                self._apply_now(sc, source)
            except Exception:
                log.exception("applying scene %s failed", sc.get("name"))

    # ── One device ────────────────────────────────────────────────────────────

    def _apply_device(self, dev, entry):
        call = self.app.call
        mode = entry["mode"]
        if mode == "profile":
            try:
                call("profiles.activate", device=dev, id=entry["profile"])
            except CommandError as e:
                if getattr(e, "code", "") == "not_found":
                    raise _Failed("that profile no longer exists") from None
                raise
            return
        if dev == "displaypad":
            pct = 0 if mode == "off" else int(entry["lighting"]["brightness"])
            call("displaypad.set_brightness", percent=pct)
        elif dev == "everest_max":
            call("everest_max.apply_rgb", **self._em_fields(entry))
        elif dev == "everest60":
            self._check_sent(call("everest60.apply_lighting", settings=self._light(entry)))
        elif dev == "makalu":
            self._makalu(self._light(entry))
        else:
            self._macropad(self._light(entry))

    @staticmethod
    def _light(entry):
        """The lighting fields a device is sent, from an entry."""
        mode = entry["mode"]
        if mode == "off":
            return {"effect": "off"}
        if mode == "color":
            rgb = _rgb(entry["color"])
            return {"effect": "static", "color1": rgb, "color2": rgb,
                    "brightness": entry["brightness"], "color_mode": "single"}
        return dict(entry["lighting"])

    def _em_fields(self, entry):
        light = self._light(entry)
        out = {"effect": light["effect"], "speed": light.get("speed", 50),
               "brightness": light.get("brightness", 100),
               "color1": light.get("color1", [255, 0, 0]),
               "color2": light.get("color2", [0, 0, 255]),
               "direction": light.get("direction", 0)}
        for k in ("color1", "color2"):
            out[k] = _hex(out[k])
        return out

    @staticmethod
    def _check_sent(res):
        if isinstance(res, dict) and res.get("sent") is False and not res.get("busy"):
            raise _Failed("the lighting could not be sent")

    def _makalu(self, light):
        for i in range(BUSY_TRIES):
            res = self.app.call("makalu.set_lighting", settings=light)
            if not (isinstance(res, dict) and res.get("busy")):
                self._check_sent(res)
                return
            self._sleep(BUSY_WAIT_S)
        raise _Failed("the mouse is busy")

    def _macropad(self, light):
        import devices.macropad.controller as mp
        fields = {"effect": mp.EFFECT_OFF if light["effect"] == "off" else
                  (mp.EFFECT_STATIC if light["effect"] == "static" else _macropad_effect_id(light["effect"]))}
        for k in ("brightness", "speed", "direction", "color1", "color2"):
            if k in light:
                fields[k] = light[k]
        self.app.call("macropad.update_lighting", **fields)
        self.app.call("macropad.apply_lighting")

    # ── OpenRGB ───────────────────────────────────────────────────────────────

    def _apply_openrgb(self, entry):
        from core.openrgb import keys
        run = self._openrgb or keys.run
        from core.openrgb.client import OpenRgbError
        mode = entry["mode"]
        try:
            if mode == "off":
                run(keys.build(op="off", target="all"))
            elif mode == "color":
                rgb = _scale(_rgb(entry["color"]), entry["brightness"])
                run(keys.build(op="set_color", color="#" + _hex(rgb), target="all"))
            else:
                run(keys.build(op="load_profile", profile=entry["profile"]))
        except OpenRgbError as e:
            raise _Failed(str(e)) from None

    # ── Session lighting ──────────────────────────────────────────────────────

    def _session_state(self, topic=None, payload=None):
        """Bus: session lighting changed. Applies the scene it held back."""
        if self.pending is None or self.session_wins():
            return
        sid, self.pending = self.pending, None
        try:
            sc = self._find(sid)
        except CommandError:
            return
        self._spawn(self._apply_now, sc, "unlock")

    # ── The schedule ──────────────────────────────────────────────────────────

    def _replan(self):
        """The schedule or the location changed: look at the clock afresh."""
        self._last = self._clock()

    def _tick(self, first=False):
        self._handle = None
        if not self.started or not self.feature_on():
            return
        try:
            self._look(self._clock(), first)
        except Exception:
            log.exception("the scene schedule failed")
        finally:
            if self.started and self.feature_on():
                self._handle = self.app.scheduler.call_later(TICK_MS, self._tick)

    def _look(self, now, first=False):
        last = self._last
        jumped = (first or last is None or now < last
                  or (now - last).total_seconds() > JUMP_SECONDS)
        self._last = now
        sched = self.data["schedule"]
        ids = self._ids()
        entries = [e for e in sched["entries"] if e["scene"] in ids]
        due, missed = schedule.plan(entries, last, now, jumped, self.data["location"],
                                    self._to_local)
        fire = [(t, e) for t, e in due if self._fired.get(e["id"], _dt.datetime.min) < t]
        if jumped and sched["catchup"] and missed and not fire:
            t, e = missed[-1]
            if self._fired.get(e["id"], _dt.datetime.min) < t:
                fire = [(t, e)]
        todo = []
        for t, e in fire:
            self._fired[e["id"]] = t
            try:
                todo.append(self._find(e["scene"]))
            except CommandError:
                continue
        if not todo:
            return
        if self.session_wins():
            self.pending = todo[-1]["id"]
            self.publish("deferred", scene=todo[-1]["id"], name=todo[-1]["name"])
            return
        self._spawn(self._apply_many, todo, "schedule")


def _macropad_custom(light):
    import devices.macropad.controller as mp
    try:
        return int(light.get("effect", mp.EFFECT_STATIC)) == mp.EFFECT_CUSTOM
    except (TypeError, ValueError):
        return False


def _macropad_effect_name(effect):
    """The key the pad's menu has for an effect number (a name travels better
    in a scene file than a firmware number)."""
    import devices.macropad.controller as mp
    for number, key in mp.EFFECTS:
        if number == effect:
            return key
    return "static"


def _macropad_effect_id(name):
    import devices.macropad.controller as mp
    for number, key in mp.EFFECTS:
        if key == name:
            return number
    return mp.EFFECT_STATIC
