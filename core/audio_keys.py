"""The "Sound output" key action: switch where the sound goes.

A key's action value is one string; for the type "audio_output" it is JSON:

    {"mode": "set", "output": "<sink id>", "label": "<its name then>"}
    {"mode": "cycle", "outputs": ["<sink id>", ...]}     # [] = all outputs

"set" makes that output the default and moves what is playing there; "cycle"
goes to the next of the listed outputs after the current default (outputs that
are not plugged in are skipped). The label is kept only to show the key when
the output is not there. Nothing in the value is secret.

run() starts pactl (core/platform/audio_outputs.py), so a caller runs it on a
thread of its own. A problem raises AudioKeyError with a short message; the
key then flashes red.
"""
import json

from core.platform import audio_outputs as ao
from core.service import Service

TYPE = "audio_output"


class AudioKeyError(Exception):
    pass


def build_set(output, label=""):
    return json.dumps({"mode": "set", "output": output, "label": label})


def build_cycle(outputs):
    return json.dumps({"mode": "cycle", "outputs": list(outputs)})


def parse(value):
    if isinstance(value, dict):
        d = value
    else:
        try:
            d = json.loads(value) if isinstance(value, str) and value.strip() else None
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise AudioKeyError("the action is not set up right")
    mode = d.get("mode", "set")
    if mode == "set":
        out = d.get("output")
        if not isinstance(out, str) or not out:
            raise AudioKeyError("the action has no sound output")
        return {"mode": "set", "output": out, "label": str(d.get("label") or "")}
    if mode == "cycle":
        outs = d.get("outputs") or []
        if not isinstance(outs, list) or not all(isinstance(o, str) and o for o in outs):
            raise AudioKeyError("the action's outputs are not set up right")
        return {"mode": "cycle", "outputs": outs}
    raise AudioKeyError("unknown mode %r" % (mode,))


def next_output(current, wanted, present):
    """The output a cycle goes to: the one after `current` among `wanted`
    (all of `present` when `wanted` is empty) that is plugged in."""
    ring = [o for o in (wanted or present) if o in present]
    if not ring:
        return None
    if current in ring:
        return ring[(ring.index(current) + 1) % len(ring)]
    return ring[0]


def run(value):
    """Do what the key says; returns the output switched to."""
    spec = parse(value)
    present = [o["id"] for o in ao.outputs()]
    if spec["mode"] == "set":
        target = spec["output"]
    else:
        target = next_output(ao.default_output(), spec["outputs"], present)
        if target is None:
            raise AudioKeyError("none of the key's sound outputs is there")
    try:
        ao.set_output(target)
    except ao.AudioOutputError as e:
        raise AudioKeyError(str(e))
    return target


class AudioKeys(Service):
    """audiokeys.outputs: what the key form offers."""
    name = "audiokeys"

    def commands(self):
        return {"outputs": self.cmd_outputs}

    def cmd_outputs(self):
        return {"available": ao.available(), "outputs": ao.outputs(),
                "default": ao.default_output()}


def install(app):
    return app.add_service(AudioKeys(app))
