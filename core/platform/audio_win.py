"""System volume, mute and the apps' own volume on Windows, through Core Audio.

core/platform/audio.py answers system_volume() and start_watch() from here on
Windows, and audio.mixer() hands out MIXER below: the status keys read and
toggle the mute of the default microphone and speaker with it, the Spotify
keys change the volume of Spotify's own audio session with it.

What is read:

  default render endpoint (eRender, eMultimedia)   IAudioEndpointVolume: the
      level 0-100 from the master volume scalar, 0 while muted (as wpctl says
      on Linux); its mute (speaker_mute)
  default capture endpoint (eCapture, eMultimedia) its mute (mic_mute)
  the apps' audio sessions                         IAudioSessionManager2 of
      every active render endpoint, ISimpleAudioVolume of each session, the
      session's process image (QueryFullProcessImageNameW)

COM and threads: every COM object of this module lives on one thread,
"audio-com", which initialises COM (multithreaded apartment) and makes them;
no COM pointer leaves it. Callers hand it plain functions (ComThread.call)
and get plain results back, waiting at most CALL_WAIT_S. An error inside
comes back as Unavailable with its text only, never with a traceback that
holds COM pointers.

Watching (start_watch): an IAudioEndpointVolumeCallback on the default
render endpoint and an IMMNotificationClient for a change of the default
device. Both only wake the COM thread (Windows calls them on threads of its
own); the COM thread reads again, moves the endpoint callback to the new
default device when it changed, and reports a level that differs from the
last one. A read every WATCH_POLL_S covers a callback that could not be
registered. stop_watch() and shutdown() wait a bounded time.

Every COM call goes through one CoreAudio object, made on the COM thread by a
factory; a test hands in a stand-in (set_factory) and nothing real is called.
A real CoreAudio refuses to be made while BASECAMP_TEST_NO_DESKTOP is set
(tools/run_tests.ps1 sets it). comtypes and pycaw are imported inside
CoreAudio, on the COM thread, so Linux never imports them; a missing package
makes the functions unavailable (None, False, Unavailable) without breaking
the start.
"""
import logging
import os
import queue
import sys
import threading
import time

log = logging.getLogger("basecamp.core.platform.audio_win")

#: Set in test runs: no real Core Audio.
NO_DESKTOP_ENV = "BASECAMP_TEST_NO_DESKTOP"

RENDER, CAPTURE = 0, 1                 # EDataFlow
ROLE = 1                               # ERole eMultimedia
DEVICE_STATE_ACTIVE = 0x1
SESSION_EXPIRED = 2                    # AudioSessionStateExpired
CLSCTX_ALL = 0x17
COINIT_MULTITHREADED = 0x0
COINIT_APARTMENTTHREADED = 0x2
RPC_E_CHANGED_MODE = -2147417850       # 0x80010106
E_NOTFOUND = -2147023728               # 0x80070490, no such default device
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

#: The devices of the status keys.
FLOWS = {"speaker": RENDER, "mic": CAPTURE}

#: Seconds before trying again after Core Audio could not be started.
RETRY_S = 30.0


class Unavailable(Exception):
    """Core Audio cannot be used now: no package, no COM, a test run, no answer."""


# ── What is done with an API object (CoreAudio or a test's stand-in) ──────

def level_of(reading):
    """The level 0-100 of a (scalar, muted) reading, 0 while muted, None
    when there is no reading."""
    if reading is None:
        return None
    scalar, muted = reading
    if muted:
        return 0
    try:
        return max(0, min(100, int(round(float(scalar) * 100))))
    except (TypeError, ValueError):
        return None


def read_level(api):
    """The level of the default output (system_volume)."""
    return level_of(api.read(RENDER))


def read_muted(api, flow):
    """True when the default device of `flow` is muted, None without one."""
    reading = api.read(flow)
    return None if reading is None else bool(reading[1])


def toggle_muted(api, flow):
    """Flip the mute of the default device of `flow`. False without one."""
    reading = api.read(flow)
    if reading is None:
        return False
    return bool(api.set_mute(flow, not reading[1]))


def set_level(api, level):
    """Set the default output to `level` (0-100). False without one."""
    return bool(api.set_volume(RENDER, max(0, min(100, int(level))) / 100.0))


def change_streams(api, match, volume=None, toggle_mute=False):
    """Change the apps' audio sessions that `match` takes. match({"name",
    "binary"}) -> bool, binary being the process image path; volume(level)
    -> the new level, both 0-100; toggle_mute flips the mute. Returns how
    many sessions matched."""
    count = 0
    for s in api.sessions():
        if not match({"name": s.name, "binary": s.binary}):
            continue
        count += 1
        if volume is not None:
            scalar, _muted = s.read()
            cur = max(0, min(100, int(round(float(scalar) * 100))))
            s.set_volume(max(0, min(100, int(volume(cur)))) / 100.0)
        if toggle_mute:
            _scalar, muted = s.read()
            s.set_mute(not muted)
    return count


# ── The COM thread ────────────────────────────────────────────────────────

class _Box:
    """One call's answer, handed from the COM thread to the caller."""

    def __init__(self):
        self.done = threading.Event()
        self.result = None
        self.error = None

    def wait(self, timeout, thread):
        end = time.monotonic() + timeout
        while not self.done.wait(0.05):
            if time.monotonic() >= end or not thread.is_alive():
                return self.done.is_set()
        return True


class ComThread:
    """The thread that owns every Core Audio object (module docstring).
    `factory()` makes the API object; it runs on this thread."""

    START_WAIT_S = 3.0
    CALL_WAIT_S = 2.0
    STOP_WAIT_S = 2.0
    WATCH_POLL_S = 1.0

    def __init__(self, factory, name="audio-com"):
        self._factory = factory
        self._q = queue.Queue()
        self._ready = threading.Event()
        self._woken = threading.Event()
        self.error = None               # Unavailable when the factory failed
        self.cause = None               # the factory's exception type
        self.watching = False
        self._thread = threading.Thread(target=self._main, name=name, daemon=True)
        # The COM thread's own watching state.
        self._on_level = None
        self._dev_id = None
        self._vol_handle = None
        self._dev_handle = None
        self._last = None

    def start(self):
        """Start the thread and make the API object. False when that failed."""
        self._thread.start()
        if not self._ready.wait(self.START_WAIT_S):
            self.error = Unavailable("Core Audio did not start in time")
            self._q.put(("stop",))
            return False
        return self.error is None

    def alive(self):
        return self._ready.is_set() and self.error is None and self._thread.is_alive()

    def call(self, fn, timeout=None):
        """fn(api) on the COM thread; its result. Raises Unavailable."""
        if not self.alive():
            raise self.error or Unavailable("Core Audio is not running")
        box = _Box()
        self._q.put(("call", fn, box))
        if not box.wait(timeout or self.CALL_WAIT_S, self._thread):
            raise Unavailable("Core Audio did not answer")
        if box.error is not None:
            raise box.error
        return box.result

    def watch(self, on_level):
        """Follow the default output's level: on_level(level) on the COM
        thread whenever it differs from the last one. True when watching."""
        if not self.alive():
            return False
        box = _Box()
        self._q.put(("watch", on_level, box))
        self.watching = box.wait(self.CALL_WAIT_S, self._thread) and bool(box.result)
        return self.watching

    def unwatch(self):
        """Stop following the level (the thread keeps running)."""
        self.watching = False
        if not self.alive():
            return
        box = _Box()
        self._q.put(("unwatch", box))
        box.wait(self.STOP_WAIT_S, self._thread)

    def stop(self):
        """End the thread: callbacks unregistered, objects released, COM
        uninitialised. Waits at most STOP_WAIT_S."""
        self.watching = False
        self._q.put(("stop",))
        if self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(self.STOP_WAIT_S)

    def joined(self):
        return not self._thread.is_alive()

    def _wake(self):
        """From any thread (Windows' callback threads): read again soon."""
        if not self._woken.is_set():
            self._woken.set()
            self._q.put(("wake",))

    # ── on the COM thread ────────────────────────────────────────────────

    def _main(self):
        api = None
        try:
            try:
                api = self._factory()
            except Exception as e:
                self.cause = type(e)
                self.error = Unavailable(_reason(e))
                return
            finally:
                self._ready.set()
            self._loop(api)
        finally:
            if api is not None:
                self._drop_watch(api)
                try:
                    api.close()
                except Exception:
                    log.debug("closing Core Audio failed", exc_info=True)
            self._fail_pending()

    def _loop(self, api):
        while True:
            wait = self.WATCH_POLL_S if self._on_level is not None else None
            try:
                item = self._q.get(timeout=wait)
            except queue.Empty:
                item = ("wake",)
            kind = item[0]
            if kind == "stop":
                return
            if kind == "wake":
                self._woken.clear()
                if self._on_level is not None:
                    self._refresh(api)
            elif kind == "watch":
                _kind, on_level, box = item
                self._on_level = on_level
                if self._dev_handle is None:
                    try:
                        self._dev_handle = api.watch_default(self._wake)
                    except Exception:
                        log.info("a change of the default output is found by the %.0f s read only",
                                 self.WATCH_POLL_S, exc_info=True)
                self._refresh(api)
                box.result = True
                box.done.set()
            elif kind == "unwatch":
                self._drop_watch(api)
                item[1].result = True
                item[1].done.set()
            elif kind == "call":
                _kind, fn, box = item
                try:
                    box.result = fn(api)
                except Exception as e:
                    log.debug("a Core Audio call failed", exc_info=True)
                    box.error = Unavailable(_reason(e))
                box.done.set()

    def _refresh(self, api):
        """Read the level again; follow the default device; report a change."""
        try:
            dev_id = api.default_id(RENDER)
        except Exception:
            log.debug("the default output could not be asked", exc_info=True)
            dev_id = self._dev_id
        if dev_id != self._dev_id:
            self._drop_volume_watch(api)
            self._dev_id = dev_id
            if dev_id is not None:
                try:
                    self._vol_handle = api.watch(dev_id, self._wake)
                except Exception:
                    log.info("volume changes are found by the %.0f s read only",
                             self.WATCH_POLL_S, exc_info=True)
        try:
            level = read_level(api)
        except Exception:
            log.debug("reading the volume failed", exc_info=True)
            level = None
        if level is not None and level != self._last:
            self._last = level
            try:
                self._on_level(level)
            except Exception:
                log.exception("the volume's receiver failed")

    def _drop_volume_watch(self, api):
        handle, self._vol_handle = self._vol_handle, None
        if handle is not None:
            try:
                api.unwatch(handle)
            except Exception:
                log.debug("unregistering the volume callback failed", exc_info=True)

    def _drop_watch(self, api):
        self._on_level = None
        self._drop_volume_watch(api)
        handle, self._dev_handle = self._dev_handle, None
        if handle is not None:
            try:
                api.unwatch_default(handle)
            except Exception:
                log.debug("unregistering the device callback failed", exc_info=True)
        self._dev_id = None
        self._last = None

    def _fail_pending(self):
        while True:
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                return
            box = item[-1] if item[0] in ("call", "watch", "unwatch") else None
            if box is not None:
                box.error = Unavailable("Core Audio stopped")
                box.done.set()


def _reason(e):
    if isinstance(e, ImportError):
        return "comtypes or pycaw is missing (%s)" % e
    return "%s: %s" % (type(e).__name__, e)


# ── The process's one COM thread ──────────────────────────────────────────

_lock = threading.Lock()
_factory = None                 # None: the real CoreAudio
_com = None
_failed_at = None
_failed_for_good = False
_said = set()


def set_factory(factory):
    """A test's stand-in for CoreAudio (None puts the real one back). Stops
    the running COM thread."""
    global _factory, _failed_at, _failed_for_good
    shutdown()
    with _lock:
        _factory = factory
        _failed_at = None
        _failed_for_good = False


def _say_once(text):
    if text not in _said:
        _said.add(text)
        log.info("Core Audio: %s", text)


def _running():
    """The running ComThread; Unavailable when there is none and none can
    be started now."""
    global _com, _failed_at, _failed_for_good
    with _lock:
        com = _com
        if com is not None and com.alive():
            return com
        factory = _factory
        if factory is None:
            if os.environ.get(NO_DESKTOP_ENV):
                raise Unavailable("not used in a test run (%s)" % NO_DESKTOP_ENV)
            factory = CoreAudio
        if _failed_for_good:
            raise Unavailable("not available on this system")
        if _failed_at is not None and time.monotonic() - _failed_at < RETRY_S:
            raise Unavailable("could not be started a moment ago")
        com = ComThread(factory)
        if not com.start():
            _failed_at = time.monotonic()
            _failed_for_good = com.cause is not None and issubclass(com.cause, ImportError)
            _say_once(str(com.error))
            raise com.error
        _com = com
        return com


def call(fn, timeout=None):
    """fn(api) on the COM thread. Raises Unavailable."""
    return _running().call(fn, timeout)


def render_outputs():
    """[{"id", "label"}] of the active sound outputs. Raises Unavailable."""
    return call(lambda api: api.outputs())


def default_render():
    """The default sound output's id or None. Raises Unavailable."""
    return call(lambda api: api.default_id(RENDER))


def set_default_render(device_id):
    """Make it the default sound output. Raises Unavailable (also for a
    refusal of Windows, with its text)."""
    return call(lambda api: api.set_default_output(device_id))


def system_level():
    """The default output's level 0-100, None when it cannot be read."""
    try:
        return call(read_level)
    except Unavailable as e:
        _say_once(str(e))
        return None


def start_watch(on_level):
    """Follow the default output's level (on_level(level) on the COM
    thread). True when watching."""
    try:
        com = _running()
    except Unavailable as e:
        _say_once(str(e))
        return False
    if com.watching:
        return True
    return com.watch(on_level)


def watching():
    com = _com
    return com is not None and com.alive() and com.watching


def stop_watch():
    com = _com
    if com is not None:
        com.unwatch()


def shutdown():
    """End the COM thread (bounded wait)."""
    global _com
    with _lock:
        com, _com = _com, None
    if com is not None:
        com.stop()


class Mixer:
    """The mute of the status keys and the apps' own volume, for code
    outside core/platform (through audio.mixer())."""

    def muted(self, which):
        """True when the default "mic" or "speaker" is muted, None when
        it cannot be read."""
        flow = FLOWS[which]
        try:
            return call(lambda api: read_muted(api, flow))
        except Unavailable as e:
            _say_once(str(e))
            return None

    def toggle_mute(self, which):
        """Flip the mute of the default "mic" or "speaker". True when done."""
        flow = FLOWS[which]
        try:
            return bool(call(lambda api: toggle_muted(api, flow)))
        except Unavailable as e:
            _say_once(str(e))
            return False

    def change_streams(self, match, volume=None, toggle_mute=False):
        """change_streams() above on the COM thread: how many sessions
        matched. Raises Unavailable."""
        return call(lambda api: change_streams(api, match, volume, toggle_mute))


MIXER = Mixer()


# ── The real API object ───────────────────────────────────────────────────

def _refuse_in_tests():
    if os.environ.get(NO_DESKTOP_ENV):
        raise RuntimeError("the real Core Audio is not used in a test run (%s)" % NO_DESKTOP_ENV)


_K = None


def _win():
    """ole32 and kernel32, declared on first use (they only exist on Windows)."""
    global _K
    if _K is not None:
        return _K
    import ctypes
    from ctypes import wintypes as W
    from types import SimpleNamespace
    ole32 = ctypes.WinDLL("ole32")
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, W.DWORD]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoTaskMemFree.restype = None
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k32.OpenProcess.restype = W.HANDLE
    k32.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    k32.QueryFullProcessImageNameW.restype = W.BOOL
    k32.CloseHandle.argtypes = [W.HANDLE]
    k32.CloseHandle.restype = W.BOOL
    _K = SimpleNamespace(ctypes=ctypes, W=W, ole32=ole32, k32=k32)
    return _K


def image_of(pid):
    """The image path of process `pid`, "" when it cannot be read."""
    if not pid:
        return ""
    k = _win()
    h = k.k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = k.ctypes.create_unicode_buffer(32768)
        size = k.W.DWORD(len(buf))
        if k.k32.QueryFullProcessImageNameW(h, 0, buf, k.ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        k.k32.CloseHandle(h)


def co_initialize():
    """CoInitializeEx on this thread: (ours_to_end, flags). ours_to_end says
    whether this thread must call CoUninitialize when it is done; flags is
    the apartment the thread has (for _com_modules)."""
    hr = _win().ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
    if hr in (0, 1):                     # S_OK, S_FALSE: ours to end
        return True, COINIT_MULTITHREADED
    if hr == RPC_E_CHANGED_MODE:         # already single-threaded: usable
        return False, COINIT_APARTMENTTHREADED
    raise OSError("CoInitializeEx failed: 0x%08X" % (hr & 0xFFFFFFFF))


def _com_modules(flags):
    """comtypes and the pycaw interfaces. comtypes initialises COM on the
    thread that imports it first, with sys.coinit_flags: it gets this
    thread's mode, or the import fails on a thread already set up."""
    from types import SimpleNamespace
    if "comtypes" not in sys.modules:
        had = hasattr(sys, "coinit_flags")
        old = getattr(sys, "coinit_flags", None)
        sys.coinit_flags = flags
        try:
            import comtypes                                  # noqa: F401
        finally:
            if had:
                sys.coinit_flags = old
            else:
                del sys.coinit_flags
    import comtypes
    from pycaw.api.audioclient import ISimpleAudioVolume
    from pycaw.api.audiopolicy import IAudioSessionControl2, IAudioSessionManager2
    from pycaw.api.endpointvolume import IAudioEndpointVolume, IAudioEndpointVolumeCallback
    from pycaw.api.mmdeviceapi import IMMDeviceEnumerator, IMMNotificationClient
    from pycaw.constants import CLSID_MMDeviceEnumerator
    return SimpleNamespace(
        comtypes=comtypes, COMError=comtypes.COMError, COMObject=comtypes.COMObject,
        CLSID_MMDeviceEnumerator=CLSID_MMDeviceEnumerator,
        IMMDeviceEnumerator=IMMDeviceEnumerator, IMMNotificationClient=IMMNotificationClient,
        IAudioEndpointVolume=IAudioEndpointVolume,
        IAudioEndpointVolumeCallback=IAudioEndpointVolumeCallback,
        IAudioSessionManager2=IAudioSessionManager2, IAudioSessionControl2=IAudioSessionControl2,
        ISimpleAudioVolume=ISimpleAudioVolume)


def _callback_classes(m):
    """The two COM callback classes (they need comtypes to be defined)."""

    class VolumeCallback(m.COMObject):
        _com_interfaces_ = [m.IAudioEndpointVolumeCallback]

        def __init__(self, wake):
            super().__init__()
            self._wake = wake

        def OnNotify(self, pNotify):
            self._wake()

    class DeviceCallback(m.COMObject):
        _com_interfaces_ = [m.IMMNotificationClient]

        def __init__(self, wake):
            super().__init__()
            self._wake = wake

        def OnDefaultDeviceChanged(self, flow, role, device_id):
            if flow == RENDER and role == ROLE:
                self._wake()

        def OnDeviceStateChanged(self, device_id, state):
            pass

        def OnDeviceAdded(self, device_id):
            pass

        def OnDeviceRemoved(self, device_id):
            pass

        def OnPropertyValueChanged(self, device_id, key):
            pass

    return VolumeCallback, DeviceCallback


class _Session:
    """One app's audio session (COM thread only)."""

    def __init__(self, name, binary, volume):
        self.name = name
        self.binary = binary
        self._v = volume

    def read(self):
        return float(self._v.GetMasterVolume()), bool(self._v.GetMute())

    def set_volume(self, scalar):
        self._v.SetMasterVolume(float(scalar), None)

    def set_mute(self, muted):
        self._v.SetMute(bool(muted), None)


class CoreAudio:
    """The Core Audio calls, on the thread that made it (the COM thread)."""

    def __init__(self):
        _refuse_in_tests()
        self._uninit, flags = co_initialize()
        self._enum = None
        try:
            self._m = _com_modules(flags)
            self._cb = _callback_classes(self._m)
            self._enum = self._m.comtypes.CoCreateInstance(
                self._m.CLSID_MMDeviceEnumerator, self._m.IMMDeviceEnumerator,
                self._m.comtypes.CLSCTX_INPROC_SERVER)
        except BaseException:
            self.close()
            raise

    def close(self):
        self._enum = None
        import gc
        gc.collect()                         # no pointer may outlive COM
        if self._uninit:
            self._uninit = False
            _win().ole32.CoUninitialize()

    def _string(self, raw, *args):
        """An LPWSTR out value of a raw COM method, freed after reading."""
        k = _win()
        p = k.ctypes.c_wchar_p()
        raw(*args, k.ctypes.byref(p))
        try:
            return p.value or ""
        finally:
            k.ole32.CoTaskMemFree(k.ctypes.cast(p, k.ctypes.c_void_p))

    def _device(self, flow):
        try:
            return self._enum.GetDefaultAudioEndpoint(flow, ROLE)
        except self._m.COMError as e:
            if e.hresult == E_NOTFOUND:
                return None
            raise

    def _volume(self, dev):
        m = self._m
        unk = dev.Activate(m.IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return unk.QueryInterface(m.IAudioEndpointVolume)

    def default_id(self, flow):
        dev = self._device(flow)
        if dev is None:
            return None
        return self._string(dev._IMMDevice__com_GetId)

    def read(self, flow):
        dev = self._device(flow)
        if dev is None:
            return None
        ev = self._volume(dev)
        return float(ev.GetMasterVolumeLevelScalar()), bool(ev.GetMute())

    def set_mute(self, flow, muted):
        dev = self._device(flow)
        if dev is None:
            return False
        self._volume(dev).SetMute(bool(muted), None)
        return True

    def set_volume(self, flow, scalar):
        dev = self._device(flow)
        if dev is None:
            return False
        self._volume(dev).SetMasterVolumeLevelScalar(float(scalar), None)
        return True

    def outputs(self):
        """The active render endpoints: [{"id", "label"}] (the friendly name)."""
        from pycaw.utils import AudioUtilities
        coll = self._enum.EnumAudioEndpoints(RENDER, DEVICE_STATE_ACTIVE)
        out = []
        for i in range(coll.GetCount()):
            dev = coll.Item(i)
            dev_id = self._string(dev._IMMDevice__com_GetId)
            try:
                label = AudioUtilities.CreateDevice(dev).FriendlyName or dev_id
            except Exception:
                label = dev_id
            out.append({"id": dev_id, "label": str(label)})
        return out

    def set_default_output(self, device_id):
        """Make a render endpoint the default, as Windows' "Set as default
        device" does (the console and multimedia roles): through
        IPolicyConfig, which Windows uses itself but does not document.
        Programs that follow the default device move with it."""
        from pycaw.constants import ERole
        from pycaw.utils import AudioUtilities
        AudioUtilities.SetDefaultDevice(device_id, [ERole.eConsole, ERole.eMultimedia])

    def watch(self, device_id, wake):
        ev = self._volume(self._enum.GetDevice(device_id))
        cb = self._cb[0](wake)
        ev.RegisterControlChangeNotify(cb)
        return ev, cb

    def unwatch(self, handle):
        ev, cb = handle
        ev.UnregisterControlChangeNotify(cb)

    def watch_default(self, wake):
        cb = self._cb[1](wake)
        self._enum.RegisterEndpointNotificationCallback(cb)
        return cb

    def unwatch_default(self, cb):
        self._enum.UnregisterEndpointNotificationCallback(cb)

    def sessions(self):
        m = self._m
        out = []
        devices = self._enum.EnumAudioEndpoints(RENDER, DEVICE_STATE_ACTIVE)
        for i in range(devices.GetCount()):
            try:
                unk = devices.Item(i).Activate(m.IAudioSessionManager2._iid_, CLSCTX_ALL, None)
                found = unk.QueryInterface(m.IAudioSessionManager2).GetSessionEnumerator()
            except m.COMError:
                log.debug("the sessions of an output could not be listed", exc_info=True)
                continue
            for j in range(found.GetCount()):
                ctl = found.GetSession(j)
                if not ctl:
                    continue
                ctl2 = ctl.QueryInterface(m.IAudioSessionControl2)
                if ctl2.GetState() == SESSION_EXPIRED:
                    continue
                try:
                    pid = ctl2.GetProcessId()
                except m.COMError:
                    pid = 0
                try:
                    name = self._string(ctl2._IAudioSessionControl__com_GetDisplayName)
                except m.COMError:
                    name = ""
                out.append(_Session(name, image_of(pid), ctl2.QueryInterface(m.ISimpleAudioVolume)))
        return out
