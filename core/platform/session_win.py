"""When the desktop session locks and the computer goes to sleep, on Windows.

session.GdbusSessionEvents follows logind on Linux. Windows tells a window:
WinSessionEvents runs a thread with a hidden message-only window that
registers with WTSRegisterSessionNotification (NOTIFY_FOR_THIS_SESSION) and
RegisterSuspendResumeNotification. A message-only window gets no broadcast
messages, so the suspend and resume messages come through that registration,
which sends them to this window (and which also reaches a process the
Desktop Activity Moderator holds back). They arrive as:

    WM_WTSSESSION_CHANGE  WTS_SESSION_LOCK / UNLOCK     -> ("lock", True / False)
    WM_POWERBROADCAST     PBT_APMSUSPEND                -> ("sleep", True)
                          PBT_APMRESUMEAUTOMATIC, PBT_APMRESUMESUSPEND,
                          PBT_APMRESUMECRITICAL         -> ("sleep", False), once

As on Linux, notify runs on the caller's scheduler (call_soon from the
window's thread), and never after stop(). query_locked() asks once whether
the session is locked now (WTSQuerySessionInformation, WTSSessionInfoEx).

lock_session() locks the session (LockWorkStation): launcher.run_shell
hands it the Linux lock command (`loginctl lock-session`, the Everest Max's
"lock" OS action), so callers do not change.

Every Win32 call goes through one _Win32 object, made per start(); a test
hands in a stand-in (WinSessionEvents(scheduler, win32=...)) and nothing real
is called. A real _Win32 refuses to be made while BASECAMP_TEST_NO_DESKTOP
is set (tools/run_tests.ps1 sets it), so a test that builds a service without
its own watcher gets no window and no registration: the watcher is off then.
"""
import logging
import os
import threading

from core.platform.session import SessionEvents

log = logging.getLogger("basecamp.core.platform.session_win")

#: Set in test runs: no real window, registration or lock.
NO_DESKTOP_ENV = "BASECAMP_TEST_NO_DESKTOP"

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_POWERBROADCAST = 0x0218
WM_WTSSESSION_CHANGE = 0x02B1
HWND_MESSAGE = -3

WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
NOTIFY_FOR_THIS_SESSION = 0

PBT_APMSUSPEND = 0x4
PBT_APMRESUMECRITICAL = 0x6
PBT_APMRESUMESUSPEND = 0x7
PBT_APMRESUMEAUTOMATIC = 0x12
DEVICE_NOTIFY_WINDOW_HANDLE = 0

WTS_CURRENT_SESSION = 0xFFFFFFFF
WTS_SESSION_INFO_EX = 25            # WTSSessionInfoEx
WTS_SESSIONSTATE_LOCK = 0
WTS_SESSIONSTATE_UNLOCK = 1

_RESUMES = (PBT_APMRESUMEAUTOMATIC, PBT_APMRESUMESUSPEND, PBT_APMRESUMECRITICAL)


def event_of(msg, wparam):
    """(kind, active) a window message says, else None."""
    if msg == WM_WTSSESSION_CHANGE:
        if wparam == WTS_SESSION_LOCK:
            return "lock", True
        if wparam == WTS_SESSION_UNLOCK:
            return "lock", False
    elif msg == WM_POWERBROADCAST:
        if wparam == PBT_APMSUSPEND:
            return "sleep", True
        if wparam in _RESUMES:
            return "sleep", False
    return None


def locked_of(flags):
    """True or False from WTSINFOEX_LEVEL1's SessionFlags, None when unknown."""
    if flags == WTS_SESSIONSTATE_LOCK:
        return True
    if flags == WTS_SESSIONSTATE_UNLOCK:
        return False
    return None


class WinSessionEvents(SessionEvents):
    """session.SessionEvents on a hidden window's messages (module docstring).
    `win32` is a stand-in for _Win32 (tests)."""

    START_WAIT_S = 2.0
    STOP_WAIT_S = 2.0

    def __init__(self, scheduler, win32=None):
        self.scheduler = scheduler
        self._given = win32
        self._run_ctx = None        # the run in progress: _Run
        self._notify = None
        self.watching = False

    def start(self, notify):
        if self.watching:
            return True
        self._end_run()             # what a start that failed may have left
        try:
            w = self._given if self._given is not None else _Win32()
        except Exception as e:
            log.info("the session lock and sleep are not followed: %s", e)
            return False
        run = _Run(w)
        run.thread = threading.Thread(target=self._run, args=(run,),
                                      name="session-events", daemon=True)
        self._notify = notify
        self._run_ctx = run
        run.thread.start()
        if not run.ready.wait(self.START_WAIT_S) or not run.hwnd:
            self._end_run()
            self._notify = None
            return False
        self.watching = True
        return True

    def stop(self):
        self.watching = False
        self._notify = None
        self._end_run()

    def _end_run(self):
        run, self._run_ctx = self._run_ctx, None
        if run is None:
            return
        run.stopping.set()
        # The window may not exist yet: the run sees `stopping` once it does.
        run.ready.wait(self.STOP_WAIT_S)
        if run.hwnd:
            try:
                run.w.close(run.hwnd)
            except Exception:
                log.exception("closing the session window failed")
        if run.thread is not threading.current_thread():
            run.thread.join(timeout=self.STOP_WAIT_S)

    def query_locked(self):
        """Whether this session is locked now, or None when Windows does not
        say. Call it off the scheduler, like the Linux one."""
        try:
            w = self._given if self._given is not None else _Win32()
            return w.locked()
        except Exception:
            return None

    # ── on the window's thread ────────────────────────────────────────────

    def _run(self, run):
        try:
            try:
                run.hwnd = run.w.open_window(
                    lambda msg, wparam: self._on_message(run, msg, wparam))
            except Exception:
                log.exception("the session window could not be made or registered")
                return
            finally:
                run.ready.set()
            if run.stopping.is_set():
                return
            try:
                run.w.pump()
            except Exception:
                log.exception("the session window's message loop failed")
        finally:
            if run.hwnd:
                try:
                    run.w.cleanup(run.hwnd)
                except Exception:
                    log.exception("cleaning up the session window failed")

    def _on_message(self, run, msg, wparam):
        event = event_of(msg, wparam)
        if event is None:
            return
        kind, active = event
        if kind == "sleep":
            # Windows sends two resumes (automatic, then on user input) and
            # a resume without a suspend before it is not one we can use.
            if active == run.asleep:
                return
            run.asleep = active
        try:
            self.scheduler.call_soon(self._deliver, run, kind, active)
        except Exception:
            log.exception("handing a session event to the scheduler failed")

    # ── on the scheduler ──────────────────────────────────────────────────

    def _deliver(self, run, kind, active):
        notify = self._notify
        if run is not self._run_ctx or notify is None:
            return                  # stopped meanwhile
        try:
            notify(kind, active)
        except Exception:
            log.exception("a session event's receiver failed")


class _Run:
    """One start() to stop(): its thread, Win32 object and window."""

    def __init__(self, w):
        self.w = w
        self.thread = None
        self.hwnd = None
        self.ready = threading.Event()      # the window exists, or could not be made
        self.stopping = threading.Event()
        self.asleep = False                 # the last sleep event said True


def lock_session(api=None):
    """Lock the session (LockWorkStation). True when Windows took it; the
    lock itself happens a moment later. `api` is a stand-in (tests)."""
    if api is None:
        _refuse_in_tests()
        api = _api()
    try:
        return bool(api.LockWorkStation())
    except Exception:
        log.exception("locking the session failed")
        return False


def _refuse_in_tests():
    if os.environ.get(NO_DESKTOP_ENV):
        raise RuntimeError("the real desktop session is not used in a test run (%s)"
                           % NO_DESKTOP_ENV)


_API = None


def _api():
    """The ctypes declarations, made on first use (they only exist on Windows)."""
    global _API
    if _API is not None:
        return _API
    import ctypes
    from ctypes import wintypes as W
    from types import SimpleNamespace

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE),
                    ("hIcon", W.HICON), ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH),
                    ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR)]

    class WTSINFOEX_LEVEL1_W(ctypes.Structure):
        _fields_ = [("SessionId", W.ULONG), ("SessionState", ctypes.c_int),
                    ("SessionFlags", W.LONG), ("WinStationName", W.WCHAR * 33),
                    ("UserName", W.WCHAR * 21), ("DomainName", W.WCHAR * 18),
                    ("LogonTime", W.LARGE_INTEGER), ("ConnectTime", W.LARGE_INTEGER),
                    ("DisconnectTime", W.LARGE_INTEGER), ("LastInputTime", W.LARGE_INTEGER),
                    ("CurrentTime", W.LARGE_INTEGER), ("IncomingBytes", W.DWORD),
                    ("OutgoingBytes", W.DWORD), ("IncomingFrames", W.DWORD),
                    ("OutgoingFrames", W.DWORD), ("IncomingCompressedBytes", W.DWORD),
                    ("OutgoingCompressedBytes", W.DWORD)]

    class WTSINFOEX_LEVEL_W(ctypes.Union):
        _fields_ = [("WTSInfoExLevel1", WTSINFOEX_LEVEL1_W)]

    class WTSINFOEXW(ctypes.Structure):
        """Its union holds LARGE_INTEGERs, so Data starts at offset 8."""
        _fields_ = [("Level", W.DWORD), ("Data", WTSINFOEX_LEVEL_W)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)

    def decl(dll, name, restype, *argtypes):
        f = getattr(dll, name)
        f.restype, f.argtypes = restype, list(argtypes)
        return f

    _API = SimpleNamespace(
        ctypes=ctypes, W=W, WNDPROC=WNDPROC, WNDCLASSW=WNDCLASSW, WTSINFOEXW=WTSINFOEXW,
        GetModuleHandleW=decl(kernel32, "GetModuleHandleW", W.HMODULE, W.LPCWSTR),
        RegisterClassW=decl(user32, "RegisterClassW", W.ATOM, ctypes.POINTER(WNDCLASSW)),
        UnregisterClassW=decl(user32, "UnregisterClassW", W.BOOL, W.LPCWSTR, W.HINSTANCE),
        CreateWindowExW=decl(user32, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR,
                             W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID),
        DestroyWindow=decl(user32, "DestroyWindow", W.BOOL, W.HWND),
        IsWindow=decl(user32, "IsWindow", W.BOOL, W.HWND),
        DefWindowProcW=decl(user32, "DefWindowProcW", LRESULT, W.HWND, W.UINT, W.WPARAM,
                            W.LPARAM),
        GetMessageW=decl(user32, "GetMessageW", W.BOOL, ctypes.POINTER(W.MSG), W.HWND,
                         W.UINT, W.UINT),
        TranslateMessage=decl(user32, "TranslateMessage", W.BOOL, ctypes.POINTER(W.MSG)),
        DispatchMessageW=decl(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(W.MSG)),
        PostMessageW=decl(user32, "PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM),
        PostQuitMessage=decl(user32, "PostQuitMessage", None, ctypes.c_int),
        RegisterSuspendResumeNotification=decl(user32, "RegisterSuspendResumeNotification",
                                               W.HANDLE, W.HANDLE, W.DWORD),
        UnregisterSuspendResumeNotification=decl(user32, "UnregisterSuspendResumeNotification",
                                                 W.BOOL, W.HANDLE),
        LockWorkStation=decl(user32, "LockWorkStation", W.BOOL),
        WTSRegisterSessionNotification=decl(wtsapi32, "WTSRegisterSessionNotification",
                                            W.BOOL, W.HWND, W.DWORD),
        WTSUnRegisterSessionNotification=decl(wtsapi32, "WTSUnRegisterSessionNotification",
                                              W.BOOL, W.HWND),
        WTSQuerySessionInformationW=decl(wtsapi32, "WTSQuerySessionInformationW", W.BOOL,
                                         W.HANDLE, W.DWORD, ctypes.c_int,
                                         ctypes.POINTER(ctypes.c_void_p),
                                         ctypes.POINTER(W.DWORD)),
        WTSFreeMemory=decl(wtsapi32, "WTSFreeMemory", None, ctypes.c_void_p),
    )
    return _API


#: _Win32 objects whose window class could not be unregistered: the class
#: still points at their window procedure, which must then stay alive.
_KEEP = []


class _Win32:
    """The Win32 calls of one run of the watcher. open_window, pump and
    cleanup run on the watcher's thread, close and locked on any thread."""

    def __init__(self):
        _refuse_in_tests()
        self.api = _api()
        self.hinstance = self.api.GetModuleHandleW(None)
        self.class_name = "BaseCampSessionEvents.%x" % id(self)
        self._proc = None           # the WNDPROC; alive as long as the class
        self._wts = False           # registered for session changes
        self._power = None          # the suspend/resume registration

    def _error(self, what):
        return OSError("%s failed (error %d)" % (what, self.api.ctypes.get_last_error()))

    def open_window(self, on_message):
        """A message-only window registered for this session's changes and
        for suspend and resume; on_message(msg, wparam) hears every message."""
        a = self.api

        def proc(hwnd, msg, wparam, lparam):
            if msg in (WM_WTSSESSION_CHANGE, WM_POWERBROADCAST):
                try:
                    on_message(msg, wparam)
                except Exception:
                    log.exception("reading a session message failed")
            elif msg == WM_CLOSE:
                # Unregister before the window goes, as Windows asks.
                self._unregister(hwnd)
                a.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                a.PostQuitMessage(0)
                return 0
            return a.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._proc = a.WNDPROC(proc)
        wc = a.WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = self.hinstance
        wc.lpszClassName = self.class_name
        if not a.RegisterClassW(a.ctypes.byref(wc)):
            raise self._error("RegisterClassW")
        hwnd = a.CreateWindowExW(0, self.class_name, "Base Camp session events", 0, 0, 0, 0, 0,
                                 a.W.HWND(HWND_MESSAGE), None, self.hinstance, None)
        if not hwnd:
            err = self._error("CreateWindowExW")
            self._unregister_class()
            raise err
        if not a.WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION):
            err = self._error("WTSRegisterSessionNotification")
            a.DestroyWindow(hwnd)
            self._unregister_class()
            raise err
        self._wts = True
        self._power = a.RegisterSuspendResumeNotification(hwnd, DEVICE_NOTIFY_WINDOW_HANDLE)
        if not self._power:
            # The lock still works; only sleep is not followed.
            log.warning("%s: sleep and wake-up are not followed",
                        self._error("RegisterSuspendResumeNotification"))
        return hwnd

    def pump(self):
        """The thread's message loop, until the window is destroyed."""
        a = self.api
        msg = a.W.MSG()
        while True:
            r = a.GetMessageW(a.ctypes.byref(msg), None, 0, 0)
            if r == 0:
                return              # WM_QUIT
            if r == -1:
                raise self._error("GetMessageW")
            a.TranslateMessage(a.ctypes.byref(msg))
            a.DispatchMessageW(a.ctypes.byref(msg))

    def close(self, hwnd):
        """Ask the window to close (from another thread): its loop then ends."""
        self.api.PostMessageW(hwnd, WM_CLOSE, 0, 0)

    def _unregister(self, hwnd):
        a = self.api
        if self._wts:
            self._wts = False
            a.WTSUnRegisterSessionNotification(hwnd)
        if self._power:
            power, self._power = self._power, None
            a.UnregisterSuspendResumeNotification(power)

    def cleanup(self, hwnd):
        """Unregister what is still registered, destroy the window if it
        still exists, unregister the class. On the window's thread, after
        the loop."""
        a = self.api
        self._unregister(hwnd)
        if a.IsWindow(hwnd):
            a.DestroyWindow(hwnd)
        self._unregister_class()

    def _unregister_class(self):
        if self._proc is not None and not self.api.UnregisterClassW(self.class_name,
                                                                    self.hinstance):
            _KEEP.append(self)

    def locked(self):
        """WTSINFOEX_LEVEL1's SessionFlags of this session as True / False,
        or None."""
        a = self.api
        buf = a.ctypes.c_void_p()
        size = a.W.DWORD(0)
        if not a.WTSQuerySessionInformationW(None, WTS_CURRENT_SESSION, WTS_SESSION_INFO_EX,
                                             a.ctypes.byref(buf), a.ctypes.byref(size)):
            return None
        try:
            if not buf.value or size.value < a.ctypes.sizeof(a.WTSINFOEXW):
                return None
            info = a.WTSINFOEXW.from_address(buf.value)
            if info.Level != 1:
                return None
            return locked_of(info.Data.WTSInfoExLevel1.SessionFlags)
        finally:
            a.WTSFreeMemory(buf)
