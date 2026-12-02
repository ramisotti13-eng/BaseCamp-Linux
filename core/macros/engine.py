"""Plays a macro: its steps in order, each followed by its delay, repeated as
its mode says.

    execute_macro(macro)                       # once / repeat N
    execute_macro(macro, stop_event)           # toggle: until stop_event is set

Blocking: callers run it on a thread of their own (MacroService does). Keys,
text and the mouse go through core/platform/input, shell, URL and folder
steps through core/platform/launcher, so the engine reads the same on every
OS. A stop event is honoured between steps and inside every wait, so a
toggle macro stops within 50 ms even in the middle of a long delay.
"""
import threading
import time

from core import net_actions, profile_keys, scene_keys, spotify_keys
from core.openrgb import keys as openrgb_keys
from core.macros import recordings
from core.platform import input as _input
from core.platform import launcher as _launcher


NO_INPUT_TOOL = "No input tool found (install xdotool or ydotool)"


class NoInputTool(RuntimeError):
    """A toggle macro cannot run: there is no xdotool or ydotool."""

    def __init__(self):
        super().__init__(NO_INPUT_TOOL)


def execute_macro(macro_data, stop_event=None):
    """Execute a macro's action sequence.

    macro_data: dict with 'actions', 'repeat_mode', 'repeat_count'
    stop_event: threading.Event for toggle mode cancellation

    A toggle macro raises NoInputTool when there is no input tool: every
    round would end at once and the loop would spin. One with no steps
    waits for its stop event, for the same reason.
    """
    repeat_mode = macro_data.get("repeat_mode", "once")
    repeat_count = macro_data.get("repeat_count", 1)

    if repeat_mode == "once":
        run_actions(macro_data.get("actions", []), stop_event)
    elif repeat_mode == "repeat":
        for _ in range(int(repeat_count)):
            if stop_event and stop_event.is_set():
                break
            run_actions(macro_data.get("actions", []), stop_event)
    elif repeat_mode == "toggle":
        actions = macro_data.get("actions", [])
        if not actions:
            if stop_event is not None:
                stop_event.wait()
            return
        if _input.injector() is None:
            print("[Macro] ERROR: toggle macro stopped: " + NO_INPUT_TOOL)
            raise NoInputTool()
        while not (stop_event and stop_event.is_set()):
            if run_actions(actions, stop_event) is False:
                raise NoInputTool()         # the tool went away meanwhile


def run_actions(actions, stop_event=None):
    """Play the steps once. False when there is no input tool (nothing ran)."""
    inj = _input.injector()
    if inj is None:
        print("[Macro] ERROR: " + NO_INPUT_TOOL)
        return False

    for act in actions:
        if stop_event and stop_event.is_set():
            return
        atype = act.get("type", "")
        value = str(act.get("value", ""))
        delay = int(act.get("delay", 0))

        run_step(inj, atype, value, stop_event, wait=bool(act.get("wait")))

        if delay > 0 and atype != "delay":
            sleep_ms(delay, stop_event)


def run_step(inj, atype, value, stop_event=None, wait=False):
    """One step of a macro, with the injector the macro runs on. `wait` only
    matters to http and mqtt steps. A step of a switched-off feature
    (core/features.py) is skipped."""
    from core import features
    if not features.type_allowed(atype):
        return
    if atype in ("key_down", "key_up", "key_tap"):
        inj.key(atype, value)
    elif atype == "delay":
        try:
            sleep_ms(int(float(value)), stop_event)
        except (ValueError, TypeError):
            pass
    elif atype == "text":
        inj.type_text(value)
    elif atype == "mouse_click":
        inj.mouse_click(value)
    elif atype == "mouse_move":
        mouse_move_step(inj, value)
    elif atype == "mouse_path":
        play_mouse_path(inj, value, stop_event)
    elif atype == "mouse_scroll":
        mouse_scroll_step(inj, value)
    elif atype == "shell":
        _launcher.run_shell(value)
    elif atype in ("url", "folder"):
        _launcher.open_target(value)
    elif atype in net_actions.NET_TYPES:
        net_step(atype, value, wait, stop_event)
    elif atype == "profile":
        profile_step(value)
    elif atype == "spotify":
        spotify_step(value)
    elif atype == "openrgb":
        openrgb_step(value)
    elif atype == "scene":
        scene_step(value)
    elif atype == "audio_output":
        audio_step(value)
    elif atype == "window":
        window_step(value)
    elif atype in ("sound", "sound_stop"):
        sound_step(atype, value)


def profile_step(value):
    """A "Switch profile" step (core/profile_keys.py). It runs on the macro's
    own thread and returns when the switch is done, so the steps after it see
    the new profile. A profile that is gone is printed and does not stop the
    macro."""
    try:
        profile_keys.run(value)
    except Exception as e:                                       # noqa: BLE001
        print("[Macro] profile step failed: %s" % e)


def spotify_step(value):
    """A Spotify step (core/spotify_keys.py). It runs on the macro's own
    thread and returns when the command is done. A problem is printed and
    does not stop the macro."""
    try:
        spotify_keys.run(value)
    except Exception as e:                                       # noqa: BLE001
        print("[Macro] spotify step failed: %s" % e)


def scene_step(value):
    """A "Scene" step (core/scene_keys.py). It runs on the macro's own thread
    and returns when the scene is applied. A scene that is gone is printed and
    does not stop the macro."""
    try:
        scene_keys.run(value)
    except Exception as e:                                       # noqa: BLE001
        print("[Macro] scene step failed: %s" % e)


def audio_step(value):
    """A "Sound output" step (core/audio_keys.py), on the macro's own thread.
    An output that is not there is printed and does not stop the macro."""
    from core import audio_keys
    try:
        audio_keys.run(value)
    except Exception as e:                                       # noqa: BLE001
        print("[Macro] sound output step failed: %s" % e)


def window_step(value):
    """A "Window" step (core/window_keys.py), on the macro's own thread. A
    refusal is printed and does not stop the macro."""
    from core import window_keys
    try:
        window_keys.run(value)
    except Exception as e:                                       # noqa: BLE001
        print("[Macro] window step failed: %s" % e)


def sound_step(atype, value):
    """A "Sound" or "Stop sounds" step (core/sound_keys.py). The player runs
    on its own, so the macro goes on at once. A problem is printed and does
    not stop the macro."""
    from core import sound_keys
    try:
        if atype == "sound":
            sound_keys.run(value)
        else:
            sound_keys.run_stop(value)
    except Exception as e:                                       # noqa: BLE001
        print("[Macro] sound step failed: %s" % e)


def openrgb_step(value):
    """An OpenRGB step (core/openrgb/keys.py). It runs on the macro's own
    thread and returns when the command is done. A problem is printed and
    does not stop the macro."""
    try:
        openrgb_keys.run(value)
    except Exception as e:                                       # noqa: BLE001
        print("[Macro] openrgb step failed: %s" % e)


def net_step(atype, value, wait=False, stop_event=None):
    """An http or mqtt step. The request goes out on a thread of its own, so
    the timeline is not held: with `wait` off (the default) the macro goes on
    at once; with it on, the step waits for the answer, at most the timeout
    of net_actions (5 s), and a stop event ends the wait. A failure is
    printed, it never stops the macro."""
    def work():
        try:
            net_actions.run(atype, value)
        except Exception as e:                                   # noqa: BLE001
            print("[Macro] %s step failed: %s" % (atype, e))

    th = threading.Thread(target=work, daemon=True)
    th.start()
    if not wait:
        return
    deadline = time.monotonic() + net_actions.TIMEOUT + 1.0
    while th.is_alive() and time.monotonic() < deadline:
        if stop_event and stop_event.is_set():
            return
        th.join(0.05)


def mouse_move_step(inj, value):
    """"x, y" or "x y"; anything else is ignored."""
    parts = value.replace(",", " ").split()
    if len(parts) != 2:
        return
    inj.mouse_move(parts[0].strip(), parts[1].strip())


def mouse_scroll_step(inj, value):
    """"up 3", "down 5"; the direction defaults to up and the count to 3."""
    parts = value.lower().strip().split()
    direction = parts[0] if parts else "up"
    count = int(parts[1]) if len(parts) > 1 else 3
    inj.mouse_scroll(direction, count)


def play_mouse_path(inj, filename, stop_event=None):
    """Play back a mouse recording file."""
    loaded = recordings.load_recording(filename)
    if loaded is None:
        return
    positions, add_click = loaded
    prev_t = positions[0][2] if positions else 0
    for x, y, t in positions:
        if stop_event and stop_event.is_set():
            return
        delay_ms = int((t - prev_t) * 1000)
        if delay_ms > 5:
            sleep_ms(delay_ms, stop_event)
        inj.mouse_move(str(x), str(y))
        prev_t = t
    if add_click:
        inj.mouse_click("left")


def sleep_ms(ms, stop_event=None):
    """Sleep for ms milliseconds, checking stop_event every 50ms."""
    remaining = ms / 1000.0
    while remaining > 0:
        if stop_event and stop_event.is_set():
            return
        chunk = min(remaining, 0.05)
        time.sleep(chunk)
        remaining -= chunk
