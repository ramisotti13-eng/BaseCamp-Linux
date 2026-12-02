"""The virtual microphone for sound keys (Linux: PulseAudio or PipeWire).

Three pactl modules, owned by core/virtual_mic.py:

    null sink      basecamp_soundboard      the sounds are played into it
    loopback       real microphone -> that sink (so the microphone is heard too)
    remap source   basecamp_mic             the sink's monitor, as a microphone

Discord, a game or OBS picks "<product name> Microphone" once. The ids of the
modules are kept and unloaded one by one; a crash leaves them behind, and
cleanup_leftovers() finds ours by the sink and source names (never a foreign
module-loopback). The loopback never takes our own source or any monitor as
"the real microphone": that would feed the sound back.

Nothing here talks to the real system unless the default runner is used;
tests give VirtualMic a runner.
"""
import json
import os
import subprocess

from core import brand

TIMEOUT = 5


def supported():
    """The virtual microphone exists on Linux only (Windows uses the VB-Audio cable)."""
    from core.platform import IS_WINDOWS
    return not IS_WINDOWS


class VirtualMicError(Exception):
    """.code: no_pactl, load_failed."""

    def __init__(self, code, text=""):
        super().__init__(text or code)
        self.code = code


def _prop(text):
    """A property value for a module argument. PipeWire's pulse server cuts a
    quoted value at its first space (Discord listed the microphone by the
    first word of its name only); a space escaped with a backslash survives,
    in PipeWire and in PulseAudio alike."""
    return '"%s"' % str(text).replace("\\", "\\\\").replace('"', "").replace(" ", "\\ ")


def null_sink_args():
    return ["module-null-sink", "sink_name=%s" % brand.SOUNDBOARD_SINK,
            "sink_properties=device.description=%s" % _prop(brand.SOUNDBOARD_SINK_NAME)]


def loopback_args(source):
    return ["module-loopback", "source=%s" % source, "sink=%s" % brand.SOUNDBOARD_SINK,
            "latency_msec=30", "source_dont_move=true", "sink_dont_move=true"]


def remap_args():
    return ["module-remap-source", "master=%s.monitor" % brand.SOUNDBOARD_SINK,
            "source_name=%s" % brand.VIRTUAL_MIC_SOURCE,
            "source_properties=device.description=%s" % _prop(brand.VIRTUAL_MIC_NAME)]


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
        done = subprocess.run(("pactl",) + tuple(args), capture_output=True, text=True,
                              timeout=TIMEOUT, env=_env())
    except Exception:
        return None
    return done.stdout if done.returncode == 0 else None


def parse_modules(text):
    """[(id, name, args)] from `pactl list short modules`."""
    out = []
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0].strip().isdigit():
            out.append((parts[0].strip(), parts[1].strip(), parts[2].strip() if len(parts) > 2 else ""))
    return out


def ours(modules):
    """The ids of our modules in unload order: remap source, loopback, null sink."""
    sink, mic = brand.SOUNDBOARD_SINK, brand.VIRTUAL_MIC_SOURCE
    remap, loop, null = [], [], []
    for mid, name, args in modules:
        toks = args.split()
        if name == "module-remap-source" and ("source_name=" + mic) in toks:
            remap.append(mid)
        elif name == "module-loopback" and ("sink=" + sink) in toks:
            loop.append(mid)
        elif name == "module-null-sink" and ("sink_name=" + sink) in toks:
            null.append(mid)
    return remap + loop + null


def _source_names(text):
    names = []
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[1].strip():
            names.append(parts[1].strip())
    return names


def pick_source(default, short_sources_text):
    """The real microphone to loop into the sink: the default source unless it
    is ours or a monitor, else the first real source, else None."""
    real = [n for n in _source_names(short_sources_text)
            if n != brand.VIRTUAL_MIC_SOURCE and not n.endswith(".monitor")]
    default = (default or "").strip()
    if default in real:
        return default
    return real[0] if real else None


def _real(name):
    return bool(name) and name != brand.VIRTUAL_MIC_SOURCE and not name.endswith(".monitor")


def parse_sources_json(text):
    """[{name, description}] of the real sources from `pactl --format=json list
    sources`, or None when the text is not that listing."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, list):
        return None
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not _real(name) or item.get("monitor_of_sink") not in (None, "", 4294967295):
            continue
        out.append({"name": name, "description": str(item.get("description") or "").strip() or name})
    return out


def parse_sources_long(text):
    """The same from the long listing (`pactl list sources`): Name: and
    Description: (German: Beschreibung:) lines of each Source block."""
    out, name, desc = [], None, None

    def flush():
        if _real(name or ""):
            out.append({"name": name, "description": desc or name})

    for line in (text or "").splitlines():
        if line.startswith("Source #") or line.startswith("Quelle #"):
            flush()
            name = desc = None
            continue
        key, _, val = line.strip().partition(":")
        val = val.strip()
        if key == "Name" and name is None:
            name = val
        elif key in ("Description", "Beschreibung") and desc is None:
            desc = val
    flush()
    return out


class VirtualMic:
    def __init__(self, runner=None):
        self.runner = runner or _pactl
        self.modules = []
        self.source = None
        self.loop_id = None
        self.fallback = False       # the chosen microphone was not there: the default is used

    def list_sources(self):
        """[{name, description}]: every real source (no monitor, never our own
        virtual microphone), by its description."""
        out = parse_sources_json(self.runner("--format=json", "list", "sources"))
        if out is None:
            out = parse_sources_long(self.runner("list", "sources"))
        if not out:
            out = [{"name": n, "description": n}
                   for n in _source_names(self.runner("list", "short", "sources")) if _real(n)]
        return out

    def _resolve(self, chosen):
        """The source to loop: the chosen one when it exists, else the default's pick."""
        self.fallback = False
        short = self.runner("list", "short", "sources")
        chosen = (chosen or "").strip()
        if chosen:
            if chosen in [n for n in _source_names(short) if _real(n)]:
                return chosen
            self.fallback = True
        return pick_source(self.runner("get-default-source"), short)

    @property
    def active(self):
        return bool(self.modules)

    def _load(self, args):
        out = self.runner("load-module", *args)
        mid = (out or "").strip().splitlines()[0].strip() if (out or "").strip() else ""
        if not mid.isdigit():
            raise VirtualMicError("load_failed", "pactl could not load %s" % args[0])
        self.modules.append(mid)

    def setup(self, chosen=""):
        if self.modules:
            return {"modules": list(self.modules), "source": self.source}
        if self.runner("list", "short", "modules") is None:
            raise VirtualMicError("no_pactl", "pactl is not available")
        source = self._resolve(chosen)
        try:
            self._load(null_sink_args())
            if source:
                self._load(loopback_args(source))
                self.loop_id = self.modules[-1]
            self._load(remap_args())
        except VirtualMicError:
            self.teardown()
            raise
        self.source = source
        return {"modules": list(self.modules), "source": source}

    def change_source(self, chosen):
        """Loop another microphone while active: only the loopback is replaced,
        the sink and the virtual microphone stay. Returns the source in use."""
        if not self.modules:
            return None
        source = self._resolve(chosen)
        if source == self.source:
            return source
        if self.loop_id is not None:
            self.runner("unload-module", self.loop_id)
            self.modules = [m for m in self.modules if m != self.loop_id]
            self.loop_id = None
            self.source = None
        if source:
            out = self.runner("load-module", *loopback_args(source))
            mid = (out or "").strip().splitlines()[0].strip() if (out or "").strip() else ""
            if not mid.isdigit():
                raise VirtualMicError("load_failed", "pactl could not load module-loopback")
            self.modules.insert(1, mid)       # unloaded before the remap source, like at setup
            self.loop_id = mid
            self.source = source
        return source

    def teardown(self):
        n = 0
        for mid in reversed(self.modules):
            if self.runner("unload-module", mid) is not None:
                n += 1
        self.modules = []
        self.source = None
        self.loop_id = None
        self.fallback = False
        return n

    def cleanup_leftovers(self):
        """Unload modules a crashed run left (ours, by name); how many."""
        text = self.runner("list", "short", "modules")
        n = 0
        for mid in ours(parse_modules(text)):
            if self.runner("unload-module", mid) is not None:
                n += 1
        return n
