"""The sound outputs (sinks) and which one is the default.

    outputs()            -> [{"id": name, "label": description}], [] if none can be read
    default_output()     -> the default output's id, or None
    set_output(id)       -> make it the default and move what is playing there;
                            raises AudioOutputError

Linux: pactl (PulseAudio, and PipeWire's pipewire-pulse), run with LC_ALL=C
because its text output is translated otherwise. Windows: Core Audio through
core/platform/audio_win.py (the active render endpoints, the default one, and
IPolicyConfig to change it, which Windows' own sound settings use but which is
not documented); programs that follow the default device move with it.
"""
import os
import subprocess
import sys

TIMEOUT = 3


class AudioOutputError(Exception):
    pass


def _env():
    try:
        from core.platform.audio import _child_env
        env = dict(_child_env())
    except Exception:
        env = dict(os.environ)
    env["LC_ALL"] = "C"
    return env


def _pactl(*args):
    """stdout of pactl, or None when it is missing or fails."""
    try:
        done = subprocess.run(("pactl",) + args, capture_output=True, text=True,
                              timeout=TIMEOUT, env=_env())
    except Exception:
        return None
    return done.stdout if done.returncode == 0 else None


#: Replaced by the tests: (args) -> stdout or None.
runner = _pactl

#: Which way is used; the tests try both on either system.
WINDOWS = sys.platform.startswith("win")


def _win():
    from core.platform import audio_win
    return audio_win


def available():
    if WINDOWS:
        # Found, not imported: comtypes sets up COM on the thread that imports it first, and
        # that has to be audio_win's COM thread.
        import importlib.util
        return all(importlib.util.find_spec(m) is not None for m in ("comtypes", "pycaw"))
    return True


def parse_sinks(text):
    """[{"id", "label"}] from `pactl list sinks` (LC_ALL=C)."""
    out = []
    cur = None
    for line in (text or "").splitlines():
        s = line.strip()
        if line.startswith("Sink #"):
            cur = {"id": "", "label": ""}
            out.append(cur)
        elif cur is not None and s.startswith("Name:"):
            cur["id"] = s.split(":", 1)[1].strip()
        elif cur is not None and s.startswith("Description:"):
            cur["label"] = s.split(":", 1)[1].strip()
    return [{"id": o["id"], "label": o["label"] or o["id"]} for o in out if o["id"]]


def parse_short_inputs(text):
    """The stream indexes in `pactl list short sink-inputs`."""
    out = []
    for line in (text or "").splitlines():
        first = line.split("\t", 1)[0].strip()
        if first.isdigit():
            out.append(first)
    return out


def outputs():
    if not available():
        return []
    if WINDOWS:
        try:
            return _win().render_outputs()
        except Exception:
            return []
    return parse_sinks(runner("list", "sinks"))


def default_output():
    if not available():
        return None
    if WINDOWS:
        try:
            return _win().default_render()
        except Exception:
            return None
    name = (runner("get-default-sink") or "").strip()
    return name or None


def set_output(sink):
    if not available():
        raise AudioOutputError("switching the sound output needs the Python packages comtypes and pycaw")
    if WINDOWS:
        if sink not in [o["id"] for o in outputs()]:
            raise AudioOutputError("the sound output is not there (unplugged?)")
        try:
            _win().set_default_render(sink)
        except Exception as e:
            raise AudioOutputError("Windows could not switch the output: %s" % e)
        return
    known = [o["id"] for o in outputs()]
    if sink not in known:
        raise AudioOutputError("the sound output is not there (unplugged?)")
    if runner("set-default-sink", sink) is None:
        raise AudioOutputError("pactl could not switch the output")
    for idx in parse_short_inputs(runner("list", "short", "sink-inputs")):
        runner("move-sink-input", idx, sink)     # a stream that went away meanwhile is fine
