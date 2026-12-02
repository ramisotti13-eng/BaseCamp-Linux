"""Step lists and states of a key: the data rules and the runner.

A key runs its own action (step 0), then the steps of its "actions" list, each
with an optional pause before it ("delay_ms"). A key may also have 2 to 8
states ("states"), each with its own action, steps and picture. This module
holds the rules every pad shares (DisplayPad, virtual pads, MacroPad) and the
StepRunner that walks a list on the core scheduler, never sleeping on the
caller's thread. Stdlib only; it does not import core.devices.
"""
import threading
import time

MAX_STEPS = 20
MAX_EXTRA = 19
MAX_DELAY_MS = 60000
MIN_STATES = 2
MAX_STATES = 8
MAX_NAME = 40
AGAIN = ("ignore", "restart")
ON_ERROR = ("go_on", "stop")
DEFAULT_RUN = {"again": "ignore", "on_error": "go_on"}
PROGRESS_TICK_MS = 500
PROGRESS_MIN_WAIT_MS = 1000
#: Dispatcher answers that mean the step did not run.
FAIL_CODES = frozenset({"off", "unknown", "macro_missing", "obs_unavailable"})


class StepError(ValueError):
    """A step list, a state list or a run option that is not allowed."""

    def __init__(self, code, message=""):
        super().__init__(message or code)
        self.code = code


# ── Steps ────────────────────────────────────────────────────────────────────

def delay_of(step):
    """The pause before `step` in ms, clamped to 0..60000 (unreadable: 0)."""
    if not isinstance(step, dict):
        return 0
    v = step.get("delay_ms")
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return 0
    return max(0, min(MAX_DELAY_MS, int(v)))


def clean_steps(steps, *, strict):
    """The step list `steps` as stored: every step {type, action} plus
    "target" when present and "delay_ms" when > 0; "none" steps dropped.
    strict raises StepError (bad_step, too_many_steps, bad_delay,
    page_not_last); lenient truncates, clamps and keeps page steps where they
    are (files from before 4.2 may hold anything)."""
    if steps is None:
        return []
    if not isinstance(steps, (list, tuple)):
        if strict:
            raise StepError("bad_step", "steps must be a list")
        return []
    out = []
    for s in steps:
        if not isinstance(s, dict) or not isinstance(s.get("type"), str):
            if strict:
                raise StepError("bad_step", "a step needs a type")
            continue
        if s["type"] == "none":
            continue
        if strict and "delay_ms" in s:
            d = s["delay_ms"]
            if isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= MAX_DELAY_MS:
                raise StepError("bad_delay", "delay_ms must be 0..%d" % MAX_DELAY_MS)
        a = s.get("action", "")
        e = {"type": s["type"], "action": a if isinstance(a, str) else ""}
        if s.get("target") is not None:
            e["target"] = s["target"]
        d = delay_of(s)
        if d > 0:
            e["delay_ms"] = d
        out.append(e)
    if len(out) > MAX_EXTRA:
        if strict:
            raise StepError("too_many_steps", "at most %d steps" % MAX_STEPS)
        out = out[:MAX_EXTRA]
    if strict:
        for i, e in enumerate(out):
            if e["type"] == "page" and i != len(out) - 1:
                raise StepError("page_not_last", "a page switch can only be the last step")
    return out


def clean_run(run):
    """Only the non-default known run options, None when nothing is left."""
    if not isinstance(run, dict):
        return None
    out = {}
    if run.get("again") in AGAIN and run["again"] != DEFAULT_RUN["again"]:
        out["again"] = run["again"]
    if run.get("on_error") in ON_ERROR and run["on_error"] != DEFAULT_RUN["on_error"]:
        out["on_error"] = run["on_error"]
    return out or None


def run_options(entry):
    """DEFAULT_RUN updated with the options stored on `entry`."""
    out = dict(DEFAULT_RUN)
    if isinstance(entry, dict):
        out.update(clean_run(entry.get("run")) or {})
    return out


def _step0(entry):
    t = entry.get("type") if isinstance(entry.get("type"), str) else "none"
    a = entry.get("action", "")
    s = {"type": t, "action": a if isinstance(a, str) else ""}
    if entry.get("target") is not None:
        s["target"] = entry["target"]
    return s


def steps_of(entry):
    """[the entry's own step (no pause)] + its cleaned "actions". An entry of
    type none still gives its step 0; callers skip none when running."""
    if not isinstance(entry, dict):
        return [{"type": "none", "action": ""}]
    return [_step0(entry)] + clean_steps(entry.get("actions"), strict=False)


def total_delay_ms(steps):
    """The sum of the pauses of every step but the first."""
    return sum(delay_of(s) for s in steps[1:])


# ── States ───────────────────────────────────────────────────────────────────

def _name(v):
    return v[:MAX_NAME] if isinstance(v, str) and v else None


def clean_states(states, *, strict, forbidden=()):
    """The states list as stored (all states, 2..8). None for "no states"
    (falsy input). states[0] keeps only its name. strict raises bad_states,
    bad_state_type and the step codes; lenient gives None for a bad length
    and turns forbidden types into none."""
    if not states:
        return None
    if not isinstance(states, (list, tuple)) or not MIN_STATES <= len(states) <= MAX_STATES:
        if strict:
            raise StepError("bad_states", "a key has 2 to %d states" % MAX_STATES)
        return None
    out = []
    for n, st in enumerate(states):
        if not isinstance(st, dict):
            if strict:
                raise StepError("bad_states", "a state is a dict")
            st = {}
        e = {}
        if n >= 1:
            t = st.get("type") if isinstance(st.get("type"), str) else "none"
            if t in forbidden:
                if strict:
                    raise StepError("bad_state_type", "a state cannot be of type %s" % t)
                t = "none"
            a = st.get("action", "")
            e = {"type": t, "action": a if isinstance(a, str) else ""}
            if st.get("target") is not None:
                e["target"] = st["target"]
            acts = clean_steps(st.get("actions"), strict=strict)
            if acts:
                e["actions"] = acts
            img = st.get("image")
            if isinstance(img, str) and img:
                e["image"] = img
        nm = _name(st.get("name"))
        if nm:
            e["name"] = nm
        out.append(e)
    return out


def states_of(entry, forbidden=()):
    """The cleaned states of `entry`, or the two states a legacy toggle
    stands for, or None."""
    if not isinstance(entry, dict):
        return None
    if entry.get("states"):
        return clean_states(entry["states"], strict=False, forbidden=forbidden)
    tog = entry.get("toggle")
    if isinstance(tog, dict) and isinstance(tog.get("type"), str):
        t = tog["type"]
        if t in ("page", "back", "") or t in forbidden:
            t = "none"
        a = tog.get("action", "") if t != "none" else ""
        e = {"type": t, "action": a if isinstance(a, str) else ""}
        if isinstance(tog.get("image"), str) and tog["image"]:
            e["image"] = tog["image"]
        return [{}, e]
    return None


def state_index(entry, count):
    """The state the key is in, 0..count-1."""
    if not isinstance(entry, dict) or count < 1:
        return 0
    if not entry.get("states") and isinstance(entry.get("toggle"), dict):
        return 1 if entry["toggle"].get("on") else 0
    v = entry.get("state", 0)
    if isinstance(v, bool) or not isinstance(v, int):
        return 0
    return max(0, min(count - 1, v))


def state_steps(entry, n):
    """The steps the key runs in state n."""
    if n == 0:
        return steps_of(entry)
    sts = states_of(entry)
    if not sts or not 0 < n < len(sts):
        return steps_of(entry)
    return steps_of(sts[n])


def parse_set_state(value, current_page, host_idx):
    """(page, key, want) from the value of a set_state action: a JSON string
    or a dict {"page"?, "key"?, "state"}. want is an int >= 0 or "next".
    None when unreadable."""
    d = value
    if isinstance(value, str):
        import json
        try:
            d = json.loads(value)
        except ValueError:
            return None
    if not isinstance(d, dict):
        return None

    def num(v, default):
        if v is None:
            return default
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            return None
        return v

    page = num(d.get("page"), current_page)
    key = num(d.get("key"), host_idx)
    want = d.get("state")
    if page is None or key is None:
        return None
    if want != "next":
        want = num(want, None)
        if want is None:
            return None
    return page, key, want


def check_key_action(action, *, forbidden_state_types):
    """Strict cleaning of one key action dict as a command delivers it.
    Returns a cleaned copy (unknown fields kept); raises StepError."""
    out = dict(action)
    if "actions" in out:
        steps = clean_steps(out["actions"], strict=True)
        if steps:
            out["actions"] = steps
        else:
            del out["actions"]
    if "run" in out:
        run = clean_run(out["run"])
        if run:
            out["run"] = run
        else:
            del out["run"]
    if "states" in out:
        if out["states"]:
            if out.get("type") in forbidden_state_types:
                raise StepError("states_with_live", "this type cannot have states")
            out["states"] = clean_states(out["states"], strict=True, forbidden=forbidden_state_types)
        else:
            del out["states"]
    if "menu" in out:
        from core import key_menu       # here: key_menu imports this module
        out["menu"] = key_menu.clean_menu(out["menu"], strict=True)
    return out


# ── The runner ───────────────────────────────────────────────────────────────

class StepRun:
    """One running step list."""

    def __init__(self, run_key, idx, steps, opts):
        self.run_key = run_key
        self.idx = idx
        self.steps = steps
        self.opts = opts
        self.pos = 0
        self.total_ms = total_delay_ms(steps)
        self.done_ms = 0
        self.failed = False
        self.handle = None
        self.tick = None
        self.wait_started = None
        self.cancelled = False
        self.finished = False


class StepRunner:
    """Runs step lists on the scheduler: a step with a pause waits with
    call_later, never sleep."""

    def __init__(self, scheduler, run_step, on_progress=None, on_failed=None, clock_ms=None):
        self.scheduler = scheduler
        self.run_step = run_step
        self.on_progress = on_progress
        self.on_failed = on_failed
        self.clock_ms = clock_ms or (lambda: time.monotonic() * 1000.0)
        self._lock = threading.RLock()
        self._runs = {}

    # -- state --
    def running(self, run_key):
        with self._lock:
            return run_key in self._runs

    def active(self):
        with self._lock:
            return list(self._runs.values())

    def cancel(self, run_key):
        with self._lock:
            run = self._runs.get(run_key)
        if run is None:
            return False
        self._end(run, cancelled=True)
        return True

    def cancel_all(self):
        n = 0
        for run in self.active():
            self._end(run, cancelled=True)
            n += 1
        return n

    def fail(self, run):
        """An asynchronous failure of a step of `run`."""
        run.failed = True
        if self.on_failed:
            self.on_failed(run.idx)

    # -- running --
    def start(self, run_key, idx, steps, opts):
        opts = dict(DEFAULT_RUN, **(opts or {}))
        with self._lock:
            active = self._runs.get(run_key)
        if active is not None:
            if opts.get("again") != "restart":
                return None
            self._end(active, cancelled=True)
        run = StepRun(run_key, idx, list(steps), opts)
        with self._lock:
            self._runs[run_key] = run
        if run.total_ms > 0 and self.on_progress:
            self.on_progress(run_key, idx, 0.0)
        self._advance(run)
        return run

    def _progress(self, run, fraction):
        if run.total_ms > 0 and self.on_progress:
            self.on_progress(run.run_key, run.idx, fraction)

    def _end(self, run, cancelled=False):
        with self._lock:
            if run.finished:
                return
            run.finished = True
            run.cancelled = cancelled
            if self._runs.get(run.run_key) is run:
                del self._runs[run.run_key]
            handle, tick = run.handle, run.tick
            run.handle = run.tick = None
        self.scheduler.cancel(handle)
        self.scheduler.cancel(tick)
        self._progress(run, None)

    def _stopped(self, run):
        return run.finished or (run.pos > 0 and run.failed and run.opts.get("on_error") == "stop")

    def _advance(self, run):
        """Run steps until one has to wait, or the list is over."""
        while not run.finished:
            if run.pos >= len(run.steps) or self._stopped(run):
                self._end(run)
                return
            step = run.steps[run.pos]
            delay = delay_of(step) if run.pos > 0 else 0
            if delay > 0 and run.wait_started is None:
                run.wait_started = self.clock_ms()
                run.handle = self.scheduler.call_later(delay, self._after_wait, run)
                if delay >= PROGRESS_MIN_WAIT_MS and run.total_ms > 0:
                    run.tick = self.scheduler.call_later(PROGRESS_TICK_MS, self._tick, run)
                return
            run.wait_started = None
            run.pos += 1
            run.done_ms += delay
            ok = True
            if step.get("type") != "none":
                try:
                    ok = bool(self.run_step(step, run))
                except Exception:
                    ok = False
            if run.finished:
                return
            if not ok:
                run.failed = True
                if self.on_failed:
                    self.on_failed(run.idx)
            self._progress(run, run.done_ms / run.total_ms if run.total_ms else None)

    def _after_wait(self, run):
        if run.finished:
            return
        self.scheduler.cancel(run.tick)
        run.tick = None
        run.handle = None
        self._advance(run)

    def _tick(self, run):
        if run.finished or run.wait_started is None:
            return
        waited = max(0.0, self.clock_ms() - run.wait_started)
        self._progress(run, min(1.0, (run.done_ms + waited) / run.total_ms))
        run.tick = self.scheduler.call_later(PROGRESS_TICK_MS, self._tick, run)
