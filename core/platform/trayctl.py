"""The tray helper and the application it belongs to.

tray_helper.py (the frozen basecamp-tray) is a process of its own, started by
the application with the application's pid. It needs three things from the
other side, and each differs between the systems:

    is the application still there   process_watch(pid).alive() / .wait(s)
    "Open" and "Quit" from the menu  request_open(pid) / request_quit(pid)
    the application asks it to go    on_stop_request(callback)

Linux, as before: liveness is os.kill(pid, 0) (an error means gone, a
permission error means there under another user, as under sudo), Open and
Quit are SIGUSR1 and SIGUSR2 (ui_web.shell.SignalListener hears them), and
the application ends the helper with SIGTERM (Popen.terminate), whose
default ends the process.

Windows has neither the signals nor a harmless os.kill(pid, 0): there that
call is TerminateProcess and ends the application. Instead:

    liveness   a handle to the process opened once with SYNCHRONIZE and
               waited on (WaitForSingleObject): a pid that is reused later
               cannot fool it, and the wait returns the moment it ends.
    open/quit  two named auto-reset events per application process,
               Local\\BaseCamp-tray-open-<pid> and ...-quit-<pid>, which the
               application creates and waits on (RequestListener). The tray
               sets them; like procstop it looks at the descendants of the
               pid too, since a venv's python.exe is a launcher that runs
               the interpreter as a child.
    stop       the application's request_stop (core.platform.procstop) sets
               the helper's stop event; the helper removes its icon and
               ends. Popen.terminate() would leave the icon standing in the
               notification area until the mouse passes over it.

Every function takes a stand-in for the system (`kernel`, `kill`,
`descendants`, `windows`) so a test drives both paths with nothing real.
"""
import os
import threading
import time

from core import brand
from core.platform import IS_WINDOWS

_EVENT_PREFIX = brand.WIN_OBJECT_PREFIX + "tray-"     # KEEP (core/brand.py)
KINDS = ("open", "quit")

_SYNCHRONIZE = 0x00100000
_EVENT_MODIFY_STATE = 0x0002
_WAIT_OBJECT_0 = 0
_WAIT_TIMEOUT = 0x102
_INFINITE = 0xFFFFFFFF
_ERROR_ACCESS_DENIED = 5

#: Seconds between two looks at a process whose liveness has to be polled
#: (Linux, or a Windows process this user may not open).
POLL_S = 0.5


def event_name(kind, pid):
    """The named event of request `kind` ("open", "quit") of process `pid`."""
    if kind not in KINDS:
        raise ValueError("kind must be one of %s" % ", ".join(KINDS))
    return "%s%s-%d" % (_EVENT_PREFIX, kind, pid)


def _windows(windows):
    return IS_WINDOWS if windows is None else bool(windows)


# ── Liveness ───────────────────────────────────────────────────────────────

class _PosixWatch:
    def __init__(self, pid, kill=None, sleep=time.sleep, clock=time.monotonic):
        self.pid = pid
        self._kill = kill or os.kill
        self._sleep = sleep
        self._clock = clock

    def alive(self):
        try:
            self._kill(self.pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True       # there, but another user's (a start under sudo)
        except OSError:
            return False

    def wait(self, timeout):
        deadline = self._clock() + max(0.0, timeout)
        while True:
            if not self.alive():
                return True
            left = deadline - self._clock()
            if left <= 0:
                return False
            self._sleep(min(POLL_S, left))

    def close(self):
        pass


class _WinWatch:
    def __init__(self, pid, kernel, sleep=time.sleep):
        self.pid = pid
        self._k = kernel
        self._sleep = sleep
        self._gone = False
        self._h = None
        self._open()

    def _open(self):
        h, err = self._k.open_process(self.pid)
        if h:
            self._h = h
        elif err != _ERROR_ACCESS_DENIED:
            # ERROR_INVALID_PARAMETER: no process with this pid (any more).
            self._gone = True

    def alive(self):
        return not self.wait(0)

    def wait(self, timeout):
        """True once the process has ended; waits at most `timeout` s."""
        if self._gone:
            return True
        if self._h is None:
            # There but not ours to open: look again after the timeout.
            if timeout > 0:
                self._sleep(timeout)
            self._open()
            return self._gone
        ms = int(max(0.0, timeout) * 1000)
        r = self._k.wait(self._h, ms)
        if r == _WAIT_OBJECT_0:
            # The handle stays open until close(): another thread may be
            # waiting on it right now (the tray's watcher and its main loop).
            self._gone = True
            return True
        if r != _WAIT_TIMEOUT and timeout > 0:
            self._sleep(timeout)      # WAIT_FAILED: no busy loop for the caller
        return False

    def close(self):
        h, self._h = self._h, None
        if h:
            self._k.close(h)


def process_watch(pid, *, windows=None, kernel=None, kill=None, sleep=time.sleep):
    """An object with alive() and wait(timeout) -> True once `pid` has ended.

    Never sends anything to the process: on Windows os.kill(pid, 0) would
    terminate it.
    """
    if _windows(windows):
        return _WinWatch(pid, kernel or _kernel(), sleep=sleep)
    return _PosixWatch(pid, kill=kill, sleep=sleep)


# ── Open / Quit, the tray's side ───────────────────────────────────────────

def request_open(pid, **kw):
    """The tray's Open: bring the application's window up. True if sent."""
    return _request("open", pid, **kw)


def request_quit(pid, **kw):
    """The tray's Quit: the application leaves. True if sent."""
    return _request("quit", pid, **kw)


def _request(kind, pid, *, windows=None, kernel=None, kill=None, descendants=None):
    if not _windows(windows):
        import signal
        num = getattr(signal, "SIGUSR1" if kind == "open" else "SIGUSR2", None)
        if num is None:
            return False
        try:
            (kill or os.kill)(pid, num)
        except OSError:
            return False
        return True
    k = kernel or _kernel()
    family = descendants or _self_and_descendants
    for target in family(pid):
        h = k.open_event(event_name(kind, target))
        if not h:
            continue
        try:
            return bool(k.set_event(h))
        finally:
            k.close(h)
    return False


def _self_and_descendants(pid):
    from core.platform.procstop import _self_and_descendants as family
    return family(pid)


# ── Open / Quit, the application's side ────────────────────────────────────

class RequestListener:
    """Windows: the application's open and quit events, and a thread that
    waits on them and calls the action. start()/stop() as
    ui_web.shell.SignalListener, whose place it takes where there are no
    SIGUSR1/SIGUSR2."""

    def __init__(self, actions, *, pid=None, kernel=None):
        self._actions = dict(actions)       # {"open": fn, "quit": fn}
        self._pid = os.getpid() if pid is None else pid
        self._kernel = kernel
        self._k = None
        self._handles = []                  # [(kind, handle)]
        self._wake = None
        self._thread = None

    def start(self):
        if self._thread is not None or not self._actions:
            return False
        try:
            self._k = self._kernel or _kernel()
            for kind in KINDS:
                if kind not in self._actions:
                    continue
                h = self._k.create_event(event_name(kind, self._pid))
                if not h:
                    raise OSError("could not create the %s event" % kind)
                self._handles.append((kind, h))
            self._wake = self._k.create_event(None)
            if not self._wake:
                raise OSError("could not create the wake-up event")
        except Exception:
            self._close()
            return False
        self._thread = threading.Thread(target=self._loop, name="tray-requests", daemon=True)
        self._thread.start()
        return True

    def _loop(self):
        handles = [h for _kind, h in self._handles] + [self._wake]
        kinds = [kind for kind, _h in self._handles]
        while True:
            r = self._k.wait_any(handles, _INFINITE)
            if not (_WAIT_OBJECT_0 <= r < _WAIT_OBJECT_0 + len(kinds)):
                return              # the wake-up event, or the wait failed
            fn = self._actions.get(kinds[r - _WAIT_OBJECT_0])
            if fn is not None:
                try:
                    fn()
                except Exception:
                    pass

    def stop(self):
        t, self._thread = self._thread, None
        if t is not None and self._wake:
            self._k.set_event(self._wake)
            t.join(timeout=2.0)
        self._close()

    def _close(self):
        for _kind, h in self._handles:
            try:
                self._k.close(h)
            except Exception:
                pass
        self._handles = []
        if self._wake:
            try:
                self._k.close(self._wake)
            except Exception:
                pass
        self._wake = None


def request_listener(on_open, on_quit, *, windows=None, **kw):
    """The application's listener for the tray's Open and Quit where they
    are events (Windows); None where they are signals."""
    if not _windows(windows):
        return None
    return RequestListener({"open": on_open, "quit": on_quit}, **kw)


# ── Stop, the tray's side ──────────────────────────────────────────────────

def on_stop_request(callback, *, windows=None, install=None):
    """Call `callback()` when the application asks the helper to stop.

    Windows: the helper's stop event (procstop.install_stop_handler), set by
    the application's procstop.request_stop. Linux: nothing to install, the
    application's SIGTERM ends the helper as it always did. Call it from the
    main thread. True if installed.
    """
    if not _windows(windows):
        return False
    if install is None:
        from core.platform.procstop import install_stop_handler as install
    install(callback)
    return True


# ── kernel32 ───────────────────────────────────────────────────────────────

class _Kernel32:
    """The few kernel32 calls above, with Python-shaped results. A test
    passes an object with the same methods instead."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._ctypes = ctypes
        self._HANDLE = wintypes.HANDLE
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenEventW.restype = wintypes.HANDLE
        k.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        k.CreateEventW.restype = wintypes.HANDLE
        k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL,
                                   wintypes.LPCWSTR]
        k.SetEvent.restype = wintypes.BOOL
        k.SetEvent.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.WaitForSingleObject.restype = wintypes.DWORD
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.WaitForMultipleObjects.restype = wintypes.DWORD
        k.WaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE),
                                             wintypes.BOOL, wintypes.DWORD]
        self._k = k

    def open_process(self, pid):
        """(handle, 0) or (None, the error code)."""
        h = self._k.OpenProcess(_SYNCHRONIZE, False, pid)
        if h:
            return h, 0
        return None, self._ctypes.get_last_error()

    def wait(self, h, ms):
        return self._k.WaitForSingleObject(h, ms)

    def wait_any(self, handles, ms):
        arr = (self._HANDLE * len(handles))(*handles)
        return self._k.WaitForMultipleObjects(len(handles), arr, False, ms)

    def create_event(self, name):
        """An auto-reset event, named or not; None on failure."""
        return self._k.CreateEventW(None, False, False, name) or None

    def open_event(self, name):
        return self._k.OpenEventW(_EVENT_MODIFY_STATE, False, name) or None

    def set_event(self, h):
        return bool(self._k.SetEvent(h))

    def close(self, h):
        self._k.CloseHandle(h)


_k32 = None


def _kernel():
    global _k32
    if _k32 is None:
        _k32 = _Kernel32()
    return _k32
