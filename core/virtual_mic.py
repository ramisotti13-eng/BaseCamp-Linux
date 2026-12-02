"""The virtual microphone service (Linux only; the Features switch "soundboard_mic").

Owns the three pactl modules of core/platform/virtual_mic.py. The switch is
`enabled` in CONFIG_DIR/virtual_mic.json, default off. At start the leftovers
of a crashed run are unloaded even with the switch off; the modules are set
up when it is on and unloaded at stop. Publishes `virtual_mic.changed`.
The switch is features.set. Commands: `sources` (the real microphones by
description, the chosen name and the one in use) and `set_source` (the name
of the microphone to loop, "" = the system default). The choice is kept by
the source's name in the same file and found again when a headset is plugged
back in; a chosen microphone that is missing falls back to the default.
"""
import json
import logging
import os
import shutil
import threading

from core import brand
from core.commands import CommandError
from core.platform import virtual_mic as vm
from core.service import Service

log = logging.getLogger("basecamp.core.virtual_mic")

FILE = "virtual_mic.json"
FALLBACK_NOTE = "chosen microphone not found, using the default"


class VirtualMicService(Service):
    name = "virtual_mic"

    def __init__(self, app, config_dir=None, mic=None):
        super().__init__(app)
        if config_dir is None:
            from shared.config import CONFIG_DIR
            config_dir = CONFIG_DIR
        self.path = os.path.join(config_dir, FILE)
        self.mic = mic or vm.VirtualMic()
        self._lock = threading.Lock()
        self.chosen = ""
        self.enabled = self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        src = data.get("source")
        self.chosen = src.strip() if isinstance(src, str) else ""
        return data.get("enabled") is True

    def _save(self, on, chosen=None):
        chosen = self.chosen if chosen is None else chosen
        data = {"enabled": bool(on)}
        if chosen:
            data["source"] = chosen
        tmp = self.path + ".tmp"
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f)
        os.replace(tmp, self.path)

    # ── the switch (core/features.py) ────────────────────────────────────
    def feature_enabled(self):
        return self.enabled

    def set_feature_enabled(self, on):
        on = bool(on)
        with self._lock:
            if on:
                try:
                    self.mic.setup(self.chosen)
                except vm.VirtualMicError as e:
                    raise CommandError("the virtual microphone could not be set up: %s" % e,
                                       code="mic_failed") from None
            else:
                self._stop_mic_sounds()
                self.mic.teardown()
            try:
                self._save(on)
            except OSError as e:
                if on:
                    self.mic.teardown()
                raise CommandError("the settings could not be saved: %s" % e) from None
            self.enabled = on
        self.publish("changed", **self.state())

    # ── what the sound keys use ──────────────────────────────────────────
    def target(self):
        return brand.SOUNDBOARD_SINK if self.mic.active else None

    def state(self):
        return {"available": shutil.which("pactl") is not None, "on": self.mic.active,
                "name": brand.VIRTUAL_MIC_NAME, "source": self.mic.source,
                "chosen": self.chosen, "fallback": bool(self.mic.fallback),
                "note": FALLBACK_NOTE if self.mic.fallback else ""}

    # ── the commands: which microphone goes in ───────────────────────────
    def commands(self):
        return {"sources": self.cmd_sources, "set_source": self.cmd_set_source}

    def cmd_sources(self):
        return {"sources": self.mic.list_sources(), "chosen": self.chosen,
                "active_source": self.mic.source, "on": self.mic.active,
                "fallback": bool(self.mic.fallback),
                "note": FALLBACK_NOTE if self.mic.fallback else ""}

    def cmd_set_source(self, name=""):
        if not isinstance(name, str) or len(name) > 256 or any(c.isspace() or ord(c) < 32 for c in name):
            raise CommandError("not a microphone name", code="bad_source")
        name = name.strip()
        with self._lock:
            if self.mic.active:
                try:
                    self.mic.change_source(name)
                except vm.VirtualMicError as e:
                    raise CommandError("the microphone could not be changed: %s" % e,
                                       code="mic_failed") from None
            try:
                self._save(self.enabled, name)
            except OSError as e:
                raise CommandError("the settings could not be saved: %s" % e) from None
            self.chosen = name
        self.publish("changed", **self.state())
        return self.cmd_sources()

    def _stop_mic_sounds(self):
        """Sounds that play into the microphone end before its modules go."""
        try:
            from core import sound_keys
            sound_keys.board().stop_mic()
        except Exception:
            log.exception("stopping the sounds into the microphone failed")

    RETRY_MS = (2000, 5000, 10000)

    def _setup_at_start(self, attempt=0):
        """Set up at autostart; pipewire-pulse may not be up yet (no_pactl):
        try again after 2, 5 and 10 s while the switch is on and it is not."""
        if not self.enabled or self.mic.active:
            return
        try:
            self.mic.setup(self.chosen)
        except vm.VirtualMicError as e:
            log.warning("the virtual microphone could not be set up: %s", e)
            if e.code == "no_pactl" and attempt < len(self.RETRY_MS):
                self.app.scheduler.call_later(self.RETRY_MS[attempt], self._setup_at_start, attempt + 1)
        except Exception as e:
            log.warning("the virtual microphone could not be set up: %s", e)
            return
        if self.mic.active:
            self.publish("changed", **self.state())

    # ── life ─────────────────────────────────────────────────────────────
    def start(self):
        try:
            n = self.mic.cleanup_leftovers()
            if n:
                log.info("unloaded %d leftover sound module(s)", n)
        except Exception:
            log.exception("cleaning up the virtual microphone failed")
        self._setup_at_start()

    def stop(self):
        try:
            self.mic.teardown()
        except Exception:
            log.exception("unloading the virtual microphone failed")
