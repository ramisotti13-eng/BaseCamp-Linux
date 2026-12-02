"""What a DisplayPad key does: the action types, building one from an
editor's fields, and running it when the key is pressed.

The catalogue is ids and translation keys; an interface turns the keys into
words (the CustomTkinter panel with app.T). build_action() and
inspector_page_choice() are the parts of the two editors (the button actions
window and the key inspector) that decided what gets stored, out of the
widgets. ActionRunner is what happens on a key press: the action, its "also
on press" chain, the double-click window and the page timeouts, timed on the
core scheduler instead of Tk's after().

Running a macro, a keystroke, a text, a shell command, a URL, OBS or a
plugin's handler goes through an ActionEnv. DispatcherActionEnv hands them
to the application's one key action dispatcher (core/actions.py, the
MacroPad and the Everest Max use it too); the runner keeps only what is the
DisplayPad's own: page switches, 'set_key', chains, double clicks and page
timeouts. An env without dispatch() (a test's recorder) is asked method by
method, as the panel did before 4.0.

One thing changed with the shared dispatcher: a key bound to a type nobody
provides (a plugin that has been removed) does nothing. The DisplayPad used
to run its stored value as a shell command, a value that was written for the
plugin, not for a shell; the MacroPad already refused it.

Moved here from devices/displaypad/panel.py (4.0), unchanged in what it does.
"""
import json
import threading
import time
import unicodedata

from core import key_steps

ACTION_TYPES = ["none", "shell", "url", "folder", "app", "page", "obs", "macro",
                "http", "mqtt", "profile", "spotify", "openrgb", "scene", "audio_output", "media", "sound", "sound_stop",
                "keypress", "text", "set_key", "clock", "pc_info",
                "timer", "stopwatch", "counter", "status", "weather", "calendar", "countdown",
                "set_state", "popup", "discord", "window", "steam"]
# Types only the web interface offers (the classic CustomTkinter panel does not).
WEB_ONLY_TYPES = ("set_state", "popup", "discord", "window", "steam")
# Keys that draw themselves and keep doing so (live.py): a press runs only
# their "also on press" steps.
LIVE_TYPES = ("clock", "pc_info", "timer", "stopwatch", "counter", "status",
              "weather", "calendar", "countdown")
# Steps a countdown does not run at zero (livekeys): they need the pad's own
# runner (a page, back, set_key, a state or a menu) or draw the key themselves.
ZERO_SKIP = ("page", "back", "set_key", "set_state", "popup") + LIVE_TYPES
# The live types a press changes (core/timer_keys.py): press, double press = reset.
COUNT_TYPES = ("timer", "stopwatch", "counter")
# Types that talk to the network (core/net_actions.py): a failure flashes the key.
NET_TYPES = ("http", "mqtt")
# Types whose failure flashes the key red: the network ones, and a profile
# switch to a profile that is gone (core/profile_keys.py), a Spotify key that
# cannot do its job (core/spotify_keys.py), an OpenRGB key whose server is not
# there (core/openrgb/keys.py).
FLASH_TYPES = NET_TYPES + ("profile", "spotify", "openrgb", "scene", "audio_output", "media", "sound", "discord", "window", "steam")
# Secondary "also on press" action types (issue #16). A key that otherwise only
# renders a widget (System Monitor, plugin keys) can additionally fire one of
# these on press, so it is no longer a dead key. Kept to the simple free-text
# actions that need just one entry field.
SECONDARY_TYPES = ["none", "keypress", "text", "shell", "url", "page", "http", "mqtt"]

#: Actions that repeat while their key is held, like a keyboard's volume key,
#: without "repeat while held" being set (ren: holding "quieter" went down
#: once and stopped). Every this many ms after repeat_delay_ms.
AUTO_REPEAT = {("media", "volume_up"), ("media", "volume_down")}
AUTO_REPEAT_MS = 150


def auto_repeats(step):
    """Whether an action dict repeats by itself while held (AUTO_REPEAT)."""
    return isinstance(step, dict) and (step.get("type"), step.get("action")) in AUTO_REPEAT


SEPARATOR = "_separator"
SEPARATOR_LABEL = "-- Plugins --"


def label_key(type_id):
    """Translation key of a built-in type's name; None for OBS, whose name is
    "OBS" in every language."""
    return None if type_id == "obs" else f"action_type_{type_id}"


def menu_order(label):
    """Where a label sorts in a menu: by its letters, an umlaut or an accent
    with its base letter rather than after z, case ignored (#109). The same
    as shared.ui_helpers.menu_order, which an interface may pass instead."""
    plain = unicodedata.normalize("NFKD", str(label))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return (plain.casefold(), str(label))


def action_type_entries(translate, plugin_labels=(), include_page=True, sort_key=menu_order,
                        include_web_only=False):
    """(id, label) pairs of the action menu, in menu order.

    None first, since it is what a key starts as and how one is cleared. Then
    the built-in actions and, below a separator, the plugins', each by name in
    the language the interface is in (#109). They came in the order they had
    been written, which with a dozen plugin actions meant reading the whole
    list to find one.

    Ids and labels come from here together, because the menu is matched back
    to an id by position and two lists kept in step by hand would drift.
    `plugin_labels` is [(id, label)] of the plugins' action types.
    """
    ids = [t for t in ACTION_TYPES if (include_page or t != "page")
           and (include_web_only or t not in WEB_ONLY_TYPES)]

    def label(tid):
        key = label_key(tid)
        return "OBS" if key is None else translate(key)

    entries = [(ids[0], label(ids[0]))]
    entries += sorted(((t, label(t)) for t in ids[1:]),
                      key=lambda e: sort_key(e[1]))
    plugin = sorted(plugin_labels or (), key=lambda e: sort_key(e[1]))
    if plugin:
        entries.append((SEPARATOR, SEPARATOR_LABEL))
        entries.extend(plugin)
    return entries


# ── Building an action from an editor's fields ───────────────────────────────

def build_action(btype, value, sec_type="none", sec_value="", dbl_type="none",
                 dbl_value="", page_target=None, hue_target="", page_exists=None,
                 old_chain=None):
    """What the button actions window stores for one key, from its fields:
    the type, the value field, the "also on press" row (#16/#17), the
    double-click row (#47), the page picked for a page key (#30) and, for
    "hue_bri", the light or group picked beside the percentage.

    `page_exists(name)` tells whether a page of that name exists; an "also on
    press" or double-click step to a page that does not is left out, as there
    is nothing to jump to. Returns the keyword arguments for
    save_page_action(): btype, action, extra, target, double.
    """
    action = (value or "").strip()
    # For hue_bri, assemble "target:pct" from combo + entry
    if btype == "hue_bri":
        pct = action.replace("%", "").strip()
        try:
            pct = str(max(0, min(100, int(pct))))
        except ValueError:
            pct = "50"
        action = f"{hue_target}:{pct}" if hue_target else ""
    exists = page_exists or (lambda _name: True)
    # Secondary "also on press" action (issue #16/#17)
    sectype = sec_type or "none"
    secval = (sec_value or "").strip()
    extra = []
    if sectype and sectype != "none":
        step = {"type": sectype, "action": secval}
        if sectype == "page":
            # 'also on press → go to page' (#17): the entry holds a page
            # name, stored directly (#52) -- page_target() resolves it
            # back to an id when the chain actually runs.
            if exists(secval):
                step["target"] = secval
                extra = [step]
            # unresolved / 'New page' name → skip (nothing to jump to)
        elif secval:
            extra = [step]
    # Double-click action (issue #47): authoritative dict from this key's
    # double-click row ({"type":"none"} clears it).
    dbltype = dbl_type or "none"
    dblval = (dbl_value or "").strip()
    double = {"type": "none", "action": ""}
    if dbltype and dbltype != "none":
        step = {"type": dbltype, "action": dblval}
        if dbltype == "page":
            if exists(dblval):
                step["target"] = dblval
                double = step
        elif dblval:
            double = step
    # Primary 'page' action carries the target picked in the combo (#30).
    target = page_target if btype == "page" else None
    if old_chain and (len(old_chain) > 1 or any(
            isinstance(st, dict) and key_steps.delay_of(st) for st in old_chain)):
        extra = None
    return {"btype": btype, "action": action, "extra": extra,
            "target": target, "double": double}


def inspector_page_choice(choice, new_page_label, new_page_caption, page_id_by_name):
    """(value, target) the key inspector stores for a page key: the page
    picked by name, or a new page (minted on save) captioned
    `new_page_caption` when the "new page" entry was picked."""
    if choice == new_page_label:
        return new_page_caption, "new"
    pid = page_id_by_name(choice)
    return choice, (pid if pid is not None else "new")


def parse_set_key(action_json, current_page, host_idx):
    """(page, key, type, action) a 'set_key' action redefines (#18), from its
    JSON {"page":P,"key":K,"type":T,"action":A}; page and key default to the
    current page and the key pressed. None when it cannot be read."""
    try:
        d = json.loads(action_json)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict):
        return None
    try:
        page = int(d.get("page", current_page))
        key = int(d.get("key", host_idx))
    except (TypeError, ValueError):
        return None
    return page, key, d.get("type", "none"), d.get("action", "")


# ── Running actions ───────────────────────────────────────────────────────────

class ActionEnv:
    """What running an action needs from outside the DisplayPad. Every
    method may block; ActionRunner decides which run in a thread of their
    own (as the panel did: macros, keystrokes, texts and plugin handlers)."""

    def run_obs(self, action):
        """"scene:<name>", "record" or "stream"."""

    def load_macro(self, macro_id):
        """The stored macro, or None."""
        return None

    def execute_macro(self, macro, stop_event=None):
        """Play a macro; a toggle macro until `stop_event` is set."""

    def keypress(self, combo):
        pass

    def type_text(self, text):
        pass

    def plugin_handler(self, type_id):
        """The handler a plugin registered for this action type, or None."""
        return None

    def run_shell(self, command):
        pass

    def open_target(self, target):
        """Open a URL or a folder with the desktop's handler."""


class DispatcherActionEnv(ActionEnv):
    """Runs the DisplayPad's actions through the shared key action
    dispatcher (core.actions.ActionDispatcher), as the DisplayPad's keys.

    `dispatcher` is the ActionDispatcher, or a callable returning it, looked
    up for every action: the application wires OBS and the plugins into the
    one it owns, and a test may replace it.
    """

    OWNER = "displaypad"

    def __init__(self, dispatcher):
        self._dispatcher = dispatcher

    def dispatcher(self):
        d = self._dispatcher
        return d() if callable(d) and not hasattr(d, "run") else d

    def dispatch(self, type_id, value, on_error=None):
        """Run one action; returns the dispatcher's result code. `on_error`
        (message) is called, on another thread, when an HTTP request or MQTT
        publish fails."""
        if on_error is not None:
            return self.dispatcher().run(type_id, value, owner=self.OWNER,
                                         on_error=on_error)
        return self.dispatcher().run(type_id, value, owner=self.OWNER)

    def plugin_handler(self, type_id):
        return self.dispatcher().plugin_handler(type_id)


class ActionRunner:
    """A key press, from the pad to what it does.

    `model` is the PageModel, `scheduler` the core scheduler every method
    here runs on, `env` an ActionEnv. Page switches and 'set_key' edits are
    handed back through `switch_page(page, show_hints[, origin])` and
    `set_key(action_json, key)`, scheduled rather than called, as the panel
    did with after(0).
    """

    def __init__(self, model, scheduler, env, switch_page, set_key):
        self.model = model
        self.scheduler = scheduler
        self.env = env
        self.switch_page = switch_page
        self.set_key = set_key
        # Double-click support (issue #47): a key with a 'double' action fires
        # that on a quick second press; a lone press fires the primary only after
        # the window elapses. Keys without a double action stay instant.
        self.dc_timers = {}      # key idx -> pending single-press handle
        self.dc_window = 0.6     # seconds to wait for a second press
        self.dc_antibounce = 0.12  # min gap between the two taps (filters bounce)
        # Per-page auto-timeout (issue #45): jump to a target page after N seconds
        # (mode 'after') or N seconds of no keypress (mode 'idle').
        self.timeout_handle = None
        self.macro_toggle_events = {}   # macro id -> stop Event of a running toggle macro
        # (key idx) -> None, called on the scheduler when the HTTP request or
        # MQTT publish of that key failed: the owner flashes the key red.
        self.flash_error = None
        # (key idx, "press" | "reset", type, value) -> None: a timer,
        # stopwatch or counter key was pressed. The owner keeps its state.
        self.live_key = None
        # (value) -> None: a status key was pressed; the owner toggles its kind.
        self.status_toggle = None
        # (key idx) -> None: a toggle key flipped to its other state (stored
        # already); the owner puts that state's picture on the pad.
        self.toggled = None
        # (run_key, key idx, fraction | None) -> None: a running step list
        # moved on (None: it ended or was stopped). The owner draws the ring.
        self.progress = None
        # (value_json, key idx) -> None: a "set_state" action ran; the owner
        # puts the key in that state. Called on the scheduler.
        self.set_state = None
        # (key idx) -> None: a "popup" key was pressed (the menu, Part D).
        self.popup = None
        # Step lists (core/key_steps.py): run on the scheduler, never sleeping.
        self.steps = key_steps.StepRunner(
            scheduler, self._run_step, on_progress=self._on_progress, on_failed=self._on_failed)
        self.press_clock = time.monotonic
        self._last_press = {}    # key idx -> when a counting key was last pressed
        # Hold, release and repeat (plan beyond K2, phase 1 item 2): key idx ->
        # {"hold": handle or None, "held": bool, "repeat": handle or None,
        #  "since": when it went down}. Only for presses whose release will be
        # reported (the pad's own keys while nothing else holds the device).
        self.down = {}
        self.repeat_delay_ms = 400      # first repeat after this long
        self.repeat_max_s = 30          # a release that never comes ends repeats here

    def _model_opt(self, name, idx):
        """model.<name>(idx), or None for a model without it (an older or a
        test model: such keys have no hold, release or repeat)."""
        fn = getattr(self.model, name, None)
        return fn(idx) if fn is not None else None

    # ── A key press ───────────────────────────────────────────────────────────

    def key_pressed(self, idx, releases=True):
        """A key went down. `releases`: its release will be reported
        (key_released); without that (a phone's press, a press met during an
        upload) a hold key acts as a tap and repeats do not start."""
        self.note_keypress()
        if idx in self.down:
            self.key_released(idx)       # its release was missed
        if self._model_opt("get_states", idx):
            self._state_press(idx)       # no double press, hold, release or repeat
            return
        hold = self._model_opt("get_hold_action", idx)
        if hold is not None and releases:
            st = {"hold": None, "held": False, "repeat": None, "since": self.press_clock(),
                  "release": self._model_opt("get_release_action", idx)}
            st["hold"] = self.scheduler.call_later(int(hold["ms"]), self._hold_fired, idx)
            self.down[idx] = st
            return
        self._tap(idx)
        every = self._model_opt("get_repeat_ms", idx)
        if not every and auto_repeats(self.model.get_action_dict(idx)):
            every = AUTO_REPEAT_MS
        if releases and (every or self._model_opt("get_release_action", idx) is not None):
            st = {"hold": None, "held": False, "repeat": None, "since": self.press_clock(),
                  "release": self._model_opt("get_release_action", idx)}
            if every:
                st["repeat"] = self.scheduler.call_later(self.repeat_delay_ms, self._repeat, idx, every)
            self.down[idx] = st
        elif not releases:
            self._run_release(idx)

    def _state_press(self, idx):
        """A key with states: the steps of the state it is in, then the next
        state, stored, and its picture on the pad. A press while its list
        still runs does nothing when the key ignores re-presses."""
        opts = self._run_options(idx)
        if self.steps.running(idx) and opts.get("again") != "restart":
            return
        steps = self._model_opt("state_steps", idx)
        if steps is None:
            steps = self._steps_of(idx)
        self.run_steps(idx, idx, steps, opts)
        self.model.advance_state(idx)
        if self.toggled is not None:
            self.toggled(idx)

    def key_released(self, idx):
        """A key went up: a hold key held shorter than its time is a tap; a
        repeat stops; the release action runs."""
        st = self.down.pop(idx, None)
        if st is None:
            return
        if st.get("hold") is not None:
            self.scheduler.cancel(st["hold"])
        if st.get("repeat") is not None:
            self.scheduler.cancel(st["repeat"])
        if self._model_opt("get_hold_action", idx) is not None and not st.get("held"):
            self._tap(idx)
        rel = st.get("release")
        if isinstance(rel, dict):
            self.run_one(rel.get("type", "none"), rel.get("action", ""), idx, step=rel)

    def _hold_fired(self, idx):
        st = self.down.get(idx)
        if st is None:
            return
        st["hold"] = None
        st["held"] = True
        hold = self._model_opt("get_hold_action", idx)
        if hold is not None:
            self.run_one(hold.get("type", "none"), hold.get("action", ""), idx, step=hold)
            if auto_repeats(hold):
                # held "quieter": on down as long as the key is
                st["repeat"] = self.scheduler.call_later(AUTO_REPEAT_MS, self._repeat, idx, AUTO_REPEAT_MS, hold)

    def _repeat(self, idx, every, step=None):
        """Run the key's action (or `step`, a held hold action) again, and
        again after `every` ms, until the key is let go."""
        st = self.down.get(idx)
        if st is None:
            return
        if self.press_clock() - st["since"] > self.repeat_max_s:
            st["repeat"] = None          # the release must have been lost
            return
        act = step if step is not None else self.model.get_action_dict(idx)
        self.run_one(act.get("type", "none"), act.get("action", ""), idx, step=act)
        st["repeat"] = self.scheduler.call_later(every, self._repeat, idx, every, step)

    def _run_release(self, idx):
        rel = self._model_opt("get_release_action", idx)
        if rel is not None:
            self.run_one(rel.get("type", "none"), rel.get("action", ""), idx, step=rel)

    def cancel_holds(self):
        """Forget keys held down (a page switch, a menu opening): their hold
        and repeats end. The release action of a key still held runs now, as
        captured when it went down: a release that never reaches the key (it
        belongs to a page or a menu that is gone) must not leave a push to
        talk open."""
        held, self.down = self.down, {}
        for idx, st in held.items():
            for h in (st.get("hold"), st.get("repeat")):
                if h is not None:
                    self.scheduler.cancel(h)
            if st.get("hold") is not None and not st.get("held"):
                continue        # a hold key whose hold has not fired: its press never acted, nothing to undo
            rel = st.get("release")
            if isinstance(rel, dict):
                self.run_one(rel.get("type", "none"), rel.get("action", ""), idx, step=rel)

    def _tap(self, idx):
        """A press as it always was: the double press, a counting key, or the
        press and its "also on press" chain."""
        # Double-click (issue #47): if this key has a 'double' action, delay the
        # primary until the window elapses so a quick second press can trigger the
        # double action instead. Keys with no double action fire instantly.
        dbl = self.model.get_double_action(idx)
        if dbl is None:
            if self._count_press(idx):
                return
            self.fire_chain(idx)
            return
        h = self.dc_timers.pop(idx, None)
        if h is not None:
            # Second press inside the window → double-click action, cancel single.
            self.scheduler.cancel(h)
            self.run_one(dbl.get("type", "none"), dbl.get("action", ""), idx, step=dbl)
        else:
            self.dc_timers[idx] = self.scheduler.call_later(
                int(self.dc_window * 1000), self._dc_fire_single, idx)

    def _count_press(self, idx):
        """A timer, stopwatch or counter key without a double-press action of
        its own: the press acts at once (no wait for a second one), and a
        second press within the double-click window resets the key. True when
        it was that second press."""
        if self.live_key is None:
            return False
        act = self.model.get_action_dict(idx)
        kind = act.get("type")
        if kind not in COUNT_TYPES:
            return False
        from core import features
        if not features.is_type_on(kind):
            return False                         # run_one says it is off
        now = self.press_clock()
        last = self._last_press.pop(idx, None)
        if last is not None and now - last < self.dc_antibounce:
            self._last_press[idx] = last         # a bounce: not a press
            return True
        if last is not None and now - last <= self.dc_window:
            self.live_key(idx, "reset", kind, act.get("action", ""))
            return True
        self._last_press[idx] = now
        return False

    def _dc_fire_single(self, idx):
        """Window elapsed with no second press → treat as a single click."""
        self.dc_timers.pop(idx, None)
        self.fire_chain(idx)

    def cancel_double_clicks(self):
        """Forget pending single presses: they belong to the page being left.
        Left armed, a stale timer would fire the primary against the wrong
        page, or a later single press on the new page would be mistaken for
        its second click (issue #47, surfaced by the #30/#45 page switches)."""
        for h in self.dc_timers.values():
            self.scheduler.cancel(h)
        self.dc_timers.clear()
        self.cancel_holds()
        self.cancel_runs()

    # ── Step lists ────────────────────────────────────────────────────────────

    def _steps_of(self, idx):
        """The steps of key idx: its own action first, then its chain."""
        fn = getattr(self.model, "get_steps", None)
        if fn is not None:
            return fn(idx)
        primary = self.model.get_action_dict(idx)
        steps = [primary]
        for step in self.model.get_extra_actions(idx):
            if isinstance(step, dict) and step.get("type", "none") not in ("none", ""):
                steps.append(step)
        return steps

    def _run_options(self, idx):
        opts = self._model_opt("get_run_options", idx)
        return opts if isinstance(opts, dict) else dict(key_steps.DEFAULT_RUN)

    def fire_chain(self, idx):
        """Run the key's own action, then its steps (with their pauses).
        False when a press was ignored because its list still runs."""
        get = getattr(self.model, "get_action_dict", None)
        if get is not None and get(idx).get("type") == "countdown":
            return True          # its steps run at zero (core/livekeys), not on a press
        return self.run_steps(idx, idx, self._steps_of(idx), self._run_options(idx))

    def run_steps(self, run_key, idx, steps, opts):
        """Start a step list of key `idx` under `run_key`. A single step runs
        as one action (nothing more to do). False when ignored."""
        if len(steps) == 1:
            st = steps[0]
            if st.get("type", "none") not in ("none", ""):
                self.run_one(st.get("type", "none"), st.get("action", ""), idx, step=st)
            return True
        return self.steps.start(run_key, idx, steps, opts) is not None

    def _run_step(self, step, run):
        """The StepRunner's callback: one step of a list. False: it failed."""
        return self.run_one(step.get("type", "none"), step.get("action", ""),
                            run.idx, step=step, run=run)

    def _on_progress(self, run_key, idx, fraction):
        if self.progress is not None:
            self.progress(run_key, idx, fraction)

    def _on_failed(self, idx):
        if self.flash_error is not None:
            self.flash_error(idx)

    def cancel_run(self, idx):
        """Stop the step list running for key idx. True when one did."""
        return self.steps.cancel(idx)

    def cancel_runs(self):
        """Stop every running step list (a page switch)."""
        return self.steps.cancel_all()

    def run_one(self, btype, action, idx=0, step=None, run=None):
        """Run one action. False when it failed at once (the dispatcher said
        so); `run`, the step list it belongs to, hears of a later failure."""
        # Redefine another key on demand (issue #18). action is JSON:
        #   {"page":P,"key":K,"type":T,"action":A}  (page/key optional → current/idx)
        if btype == "set_key" and action:
            self.scheduler.call_soon(self.set_key, action, idx)
            return True
        # Put a key in a state, or open a menu (4.2): the owner does it.
        if btype == "set_state":
            if self.set_state is not None:
                self.scheduler.call_soon(self.set_state, action, idx)
            return True
        if btype == "popup":
            if self.popup is not None:
                self.scheduler.call_soon(self.popup, idx)
            return True
        # Page navigation — target any page id (#30 carousel). Legacy actions
        # with no explicit target fall back to the old idx+1 sub-page.
        if btype == "page":
            target = self.model.page_target(step if step is not None else {}, idx)
            self.scheduler.call_soon(self.switch_page, target, True)
            return True
        if btype == "back":
            self.scheduler.call_soon(self.switch_page, 0, True)
            return True
        if btype in LIVE_TYPES:
            # A clock or PC info shows and does nothing; a timer, stopwatch
            # or counter changes its state. Not while its feature is off
            # (core/features.py).
            from core import features
            if not features.type_allowed(btype):
                return True
            if btype in COUNT_TYPES and self.live_key is not None:
                self.live_key(idx, "press", btype, action)
            elif btype == "status" and self.status_toggle is not None:
                self.status_toggle(action)
            return True
        # Everything else is the shared dispatcher's (core/actions.py).
        dispatch = getattr(self.env, "dispatch", None)
        if dispatch is not None:
            if btype in FLASH_TYPES and self.flash_error is not None:
                res = dispatch(btype, action,
                               on_error=lambda _msg, i=idx, r=run: self._net_failed(i, r))
            else:
                res = dispatch(btype, action)
            return not (isinstance(res, str) and res in key_steps.FAIL_CODES)
        # An env of the 3.x shape, asked method by method.
        # OBS action
        if btype == "obs" and action:
            self.env.run_obs(action)
            return True
        # Macro action
        if btype == "macro" and action:
            macro = self.env.load_macro(action)
            if macro:
                if action in self.macro_toggle_events:
                    self.macro_toggle_events[action].set()
                    del self.macro_toggle_events[action]
                else:
                    stop_ev = None
                    if macro.get("repeat_mode") == "toggle":
                        stop_ev = threading.Event()
                        self.macro_toggle_events[action] = stop_ev
                    threading.Thread(
                        target=self.env.execute_macro, args=(macro, stop_ev),
                        daemon=True).start()
            return True
        # Keypress / Text action – uses xdotool (X11) or ydotool (Wayland) automatically
        if btype == "keypress" and action:
            threading.Thread(target=self.env.keypress, args=(action,), daemon=True).start()
            return True
        if btype == "text" and action:
            threading.Thread(target=self.env.type_text, args=(action,), daemon=True).start()
            return True
        # Plugin action types
        handler = self.env.plugin_handler(btype)
        if handler:
            threading.Thread(target=handler, args=(action,), daemon=True).start()
            return True
        if btype == "none" or not action:
            return True
        # Built-in shell/url/folder/app — dispatch via shared helpers that
        # handle the SUDO_USER / Wayland / X11 environment juggling.
        try:
            if btype in ("url", "folder"):
                self.env.open_target(action)
            else:
                self.env.run_shell(action)
        except Exception:
            pass
        return True

    def _net_failed(self, idx, run=None):
        """Called from the thread of a failed request or switch: flash on the
        scheduler. A step of a list tells its list (which may stop at an
        error), and the flash comes from there."""
        if run is not None:
            self.scheduler.call_soon(self.steps.fail, run)
            return
        flash = self.flash_error
        if flash is not None:
            self.scheduler.call_soon(flash, idx)

    # ── Per-page auto-timeout (issue #45) ─────────────────────────────────────

    def arm_page_timeout(self, page):
        """(Re)start the auto-timeout timer for `page`, cancelling any pending
        one. No-op unless the page has an 'after'/'idle' timeout configured."""
        if self.timeout_handle is not None:
            self.scheduler.cancel(self.timeout_handle)
            self.timeout_handle = None
        to = self.model.page_timeout.get(page)
        if not to:
            return
        secs = int(to.get("seconds", 0) or 0)
        if to.get("mode", "off") in ("after", "idle") and secs > 0:
            self.timeout_handle = self.scheduler.call_later(
                secs * 1000, self._fire_page_timeout, page)

    def _fire_page_timeout(self, page):
        self.timeout_handle = None
        if self.model.current_page != page:
            return
        tgt = self.model.timeout_target(page)
        if tgt != page:
            self.switch_page(tgt, False, "timeout")

    def note_keypress(self):
        """Idle-mode timeout restarts its countdown on every keypress (#45)."""
        to = self.model.page_timeout.get(self.model.current_page)
        if to and to.get("mode") == "idle" and int(to.get("seconds", 0) or 0) > 0:
            self.arm_page_timeout(self.model.current_page)
