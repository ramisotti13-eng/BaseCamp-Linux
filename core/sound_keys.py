"""The "Sound" key action: play a sound file from the sounds folder.

A key's action value is JSON:

    {"file": "Airhorn-1a2b3c4d.mp3", "volume": 100, "mode": "play", "to_mic": false}

`file` is the plain name in CONFIG_DIR/sounds/ (core/sound_files.py), never a
path. Modes: "play" starts another instance, "toggle" stops the sound when it
plays and starts it when it does not, "restart" stops it and starts it again.
Toggle and restart act per sound file, not per key (the dispatcher does not
know the key). `to_mic` plays a second copy into the virtual microphone when
there is one; without one it plays to the normal output only.

The "sound_stop" type stops "all" (or an empty value) or {"file": name}.

The SoundBoard keeps every player as a handle (core/platform/sound_play.py)
and stops it by that handle only. At most MAX_PLAYING sounds play at once.
"""
import json
import logging
import threading
import time

from core import brand, sound_files
from core.platform import sound_play
from core.service import Service

log = logging.getLogger("basecamp.core.sound_keys")

TYPE = "sound"
STOP_TYPE = "sound_stop"
MODES = ("play", "toggle", "restart")
MAX_PLAYING = 8
TICK_MS = 500


class SoundKeyError(Exception):
    pass


def _as_dict(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            d = json.loads(value)
        except ValueError:
            return None
        return d if isinstance(d, dict) else None
    return None


def _name_ok(name):
    return isinstance(name, str) and bool(sound_files.NAME_RE.fullmatch(name))


def parse(value):
    d = _as_dict(value)
    if d is None:
        raise SoundKeyError("the sound key is not set up right")
    name = d.get("file")
    if not _name_ok(name):
        raise SoundKeyError("the sound key has no sound file")
    try:
        volume = int(d.get("volume", 100))
    except (TypeError, ValueError):
        volume = 100
    volume = max(0, min(100, volume))
    mode = d.get("mode", "play")
    if mode not in MODES:
        raise SoundKeyError("unknown sound mode %r" % (mode,))
    return {"file": name, "volume": volume, "mode": mode, "to_mic": bool(d.get("to_mic", False))}


def parse_stop(value):
    """The file a sound_stop value names, or None for all."""
    if value is None or (isinstance(value, str) and value.strip() in ("", "all")):
        return None
    d = _as_dict(value)
    if d is None:
        raise SoundKeyError("the stop-sound key is not set up right")
    name = d.get("file")
    if name in (None, "", "all"):
        return None
    if not _name_ok(name):
        raise SoundKeyError("the stop-sound key names no sound file")
    return name


def key_file(action):
    """The sound file of a key's own action dict, or None (another type, junk)."""
    if not isinstance(action, dict) or action.get("type") != TYPE:
        return None
    try:
        return parse(action.get("action"))["file"]
    except SoundKeyError:
        return None


def build(file, volume=100, mode="play", to_mic=False):
    return json.dumps({"file": file, "volume": volume, "mode": mode, "to_mic": bool(to_mic)})


class _Instance:
    """One started sound: its player handles (the second is the microphone's)."""

    def __init__(self, file, duration, started, on_error):
        self.file = file
        self.duration = duration
        self.started = started
        self.on_error = on_error
        self.handles = []
        self.stopped = False
        self.mic = False                # a handle plays into the virtual microphone


class SoundBoard:
    def __init__(self, player=None, folder=None, clock=time.monotonic, mic_target=None, on_change=None):
        self.player = player or sound_play
        self.folder = folder
        self.clock = clock
        self.mic_target = mic_target or (lambda: None)
        self.on_change = on_change
        self._lock = threading.RLock()
        self._playing = []
        self.closed = False

    # ── helpers ──────────────────────────────────────────────────────────
    def _changed(self):
        cb = self.on_change
        if cb is not None:
            try:
                cb()
            except Exception:
                log.exception("the sound change callback failed")

    def _stop_instances(self, victims):
        """Called without the lock: ends every handle of each (by handle)."""
        for inst in victims:
            for h in list(inst.handles):
                try:
                    self.player.stop(h)
                except Exception:
                    log.exception("stopping a sound failed")

    def _take(self, pred):
        """Under the lock: remove and mark the matching instances."""
        victims = [i for i in self._playing if pred(i)]
        for i in victims:
            i.stopped = True
            self._playing.remove(i)
        return victims

    def _watch(self, inst, handle, primary):
        def run():
            try:
                rc, text = self.player.wait(handle)
            except Exception as exc:
                rc, text = 1, str(exc)
            gone = False
            with self._lock:
                if handle in inst.handles:
                    inst.handles.remove(handle)
                if not inst.handles and inst in self._playing:
                    self._playing.remove(inst)
                    gone = True
                report = primary and rc not in (0, None) and not inst.stopped
            if report and inst.on_error is not None:
                try:
                    inst.on_error("cannot play %s: %s" % (inst.file, text or ("exit code %s" % rc)))
                except Exception:
                    log.exception("the sound error callback failed")
            if gone:
                self._changed()
        threading.Thread(target=run, name="sound-wait", daemon=True).start()

    # ── the commands ─────────────────────────────────────────────────────
    def press(self, value, on_error=None):
        if self.closed:
            raise SoundKeyError("cannot play sounds: the sound board is closed")
        spec = parse(value)
        why = self.player.available()
        if why:
            raise SoundKeyError("cannot play sounds: " + (
                "neither pw-play nor paplay is installed" if why == "no_player" else str(why)))
        try:
            path = sound_files.path_of(spec["file"], self.folder)
        except sound_files.SoundFileError as exc:
            raise SoundKeyError("sound %s is missing" % spec["file"] if exc.code == "not_found"
                                else "bad sound file name %s" % spec["file"])
        name = spec["file"]
        victims = []
        result = "started"
        with self._lock:
            same = [i for i in self._playing if i.file == name]
            if spec["mode"] == "toggle" and same:
                victims = self._take(lambda i: i.file == name)
                result = "stopped"
            else:
                if spec["mode"] == "restart":
                    victims = self._take(lambda i: i.file == name)
                inst = _Instance(name, sound_files.duration_s(path), self.clock(), on_error)
                try:
                    h = self.player.play(path, spec["volume"], None)
                except sound_play.SoundPlayError as exc:
                    raise SoundKeyError("cannot play %s: %s" % (name, exc))
                inst.handles.append(h)
                self._playing.append(inst)
                self._watch(inst, h, True)
                if spec["to_mic"]:
                    self._start_mic(inst, path, spec["volume"], name)
                while len(self._playing) > MAX_PLAYING:
                    victims += self._take(lambda i, old=self._playing[0]: i is old)
        self._stop_instances(victims)
        self._changed()
        return result

    def _start_mic(self, inst, path, volume, name):
        try:
            target = self.mic_target()
        except Exception:
            log.exception("the microphone target failed")
            return
        if target is None or target == "":
            return
        if getattr(self.player, "WINDOWS", False) and not name.lower().endswith(".wav"):
            return                              # only WAV goes into the Windows cable
        try:
            h = self.player.play(path, volume, target)
        except Exception as exc:
            log.warning("sound %s to the microphone failed: %s", name, exc)
            return
        inst.handles.append(h)
        inst.mic = True
        self._watch(inst, h, False)

    def stop(self, value="all"):
        name = parse_stop(value)
        with self._lock:
            victims = self._take(lambda i: name is None or i.file == name)
        self._stop_instances(victims)
        if victims:
            self._changed()
        return len(victims)

    def stop_all(self):
        return self.stop("all")

    def stop_mic(self):
        """Stop the sounds that play into the virtual microphone (it goes away)."""
        with self._lock:
            victims = self._take(lambda i: i.mic)
        self._stop_instances(victims)
        if victims:
            self._changed()
        return len(victims)

    def progress(self):
        now = self.clock()
        out = {}
        with self._lock:
            for inst in sorted(self._playing, key=lambda i: i.started):
                if inst.duration:
                    out[inst.file] = max(0.0, min(1.0, (now - inst.started) / inst.duration))
                else:
                    out[inst.file] = None
        return out

    def close(self):
        self.closed = True
        self.stop_all()


_board = None
_board_lock = threading.Lock()


def set_board(board):
    global _board
    with _board_lock:
        _board = board


def board():
    global _board
    with _board_lock:
        if _board is None:
            _board = SoundBoard()
        return _board


def run(value, on_error=None):
    return board().press(value, on_error)


def run_stop(value):
    return board().stop(value)


class SoundsService(Service):
    name = "sounds"

    def __init__(self, app):
        super().__init__(app)
        self._board = None
        self._tick_handle = None
        self._tick_lock = threading.Lock()
        self._last_empty = True

    def start(self):
        self._board = SoundBoard(on_change=self._changed, mic_target=self._mic_target)
        set_board(self._board)

    def stop(self):
        b = self._board
        if b is not None:
            try:
                b.close()
            except Exception:
                log.exception("closing the sound board failed")
        set_board(None)
        self._board = None
        with self._tick_lock:
            h, self._tick_handle = self._tick_handle, None
        if h is not None:
            try:
                self.app.scheduler.cancel(h)
            except Exception:
                pass

    def _board_now(self):
        return self._board or board()

    def _changed(self):
        self._publish()
        with self._tick_lock:
            if self._tick_handle is None and self._board_now().progress():
                self._tick_handle = self.app.scheduler.call_later(TICK_MS, self._tick)

    def _tick(self):
        with self._tick_lock:
            self._tick_handle = None
        self._publish()
        if self._board_now().progress():
            with self._tick_lock:
                if self._tick_handle is None:
                    self._tick_handle = self.app.scheduler.call_later(TICK_MS, self._tick)

    def _publish(self):
        files = self._board_now().progress()
        if not files and self._last_empty:
            return
        self._last_empty = not files
        self.publish("playing", files=files)

    def commands(self):
        return {"list": self.cmd_list, "import_file": self.cmd_import_file,
                "delete": self.cmd_delete, "preview": self.cmd_preview,
                "stop_all": self.cmd_stop_all, "state": self.cmd_state}

    def _fail(self, exc):
        from core.commands import CommandError
        return CommandError(str(exc), code=getattr(exc, "code", None))

    def cmd_list(self):
        return {"sounds": sound_files.list_sounds()}

    def cmd_import_file(self, path):
        try:
            return sound_files.import_file(path)
        except sound_files.SoundFileError as exc:
            raise self._fail(exc)

    def cmd_delete(self, file, force=False):
        try:
            sound_files.delete(file, force=bool(force))
        except sound_files.SoundFileError as exc:
            raise self._fail(exc)
        return {"removed": file}

    def cmd_preview(self, file, volume=100):
        try:
            self._board_now().press(build(file, volume, "restart"))
        except (SoundKeyError, sound_files.SoundFileError) as exc:
            raise self._fail(exc)
        return {"file": file}

    def cmd_stop_all(self):
        return {"stopped": self._board_now().stop_all()}

    # ── the microphone (Linux: core/virtual_mic.py; Windows: the VB-Audio cable) ──
    def _cable(self):
        """The cable's device index on Windows, or None."""
        from core.platform import sound_play_win
        return sound_play_win.cable_device()

    def _mic_service(self):
        return self.app.service("virtual_mic")

    def _mic_target(self):
        if sound_play.WINDOWS:
            return self._cable()
        svc = self._mic_service()
        return svc.target() if svc is not None else None

    def mic_state(self):
        if sound_play.WINDOWS:
            cable = self._cable() is not None
            return {"available": cable, "on": cable, "name": "CABLE Input", "cable": cable}
        svc = self._mic_service()
        if svc is None:
            return {"available": False, "on": False, "name": brand.VIRTUAL_MIC_NAME, "cable": False}
        st = svc.state()
        return {"available": bool(st["available"]), "on": bool(st["on"]),
                "name": brand.VIRTUAL_MIC_NAME, "cable": False}

    def cmd_state(self):
        why = sound_play.available()
        return {"available": why is None, "reason": why, "formats": list(sound_play.formats()),
                "mic": self.mic_state()}


def install(app):
    return app.add_service(SoundsService(app))
