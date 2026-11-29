"""The sound outputs (sinks) and which one is the default.

    outputs()            -> [{"id": name, "label": description}], [] if none can be read
    default_output()     -> the default output's id, or None
    set_output(id)       -> make it the default and move what is playing there;
                            raises AudioOutputError

Linux: pactl (PulseAudio, and PipeWire's pipewire-pulse), run with LC_ALL=C
because its text output is translated otherwise. Windows: not yet (switching
the default device needs an interface Windows does not document); the calls
say so instead of failing quietly.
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


def available():
    return not sys.platform.startswith("win")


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
    return parse_sinks(runner("list", "sinks"))


def default_output():
    if not available():
        return None
    name = (runner("get-default-sink") or "").strip()
    return name or None


def set_output(sink):
    if not available():
        raise AudioOutputError("switching the sound output is not available on Windows yet")
    known = [o["id"] for o in outputs()]
    if sink not in known:
        raise AudioOutputError("the sound output is not there (unplugged?)")
    if runner("set-default-sink", sink) is None:
        raise AudioOutputError("pactl could not switch the output")
    for idx in parse_short_inputs(runner("list", "short", "sink-inputs")):
        runner("move-sink-input", idx, sink)     # a stream that went away meanwhile is fine
