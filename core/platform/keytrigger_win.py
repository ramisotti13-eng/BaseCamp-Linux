"""The software trigger on Windows: hears the F13-F24 the Everest Max sends.

keytrigger.EvdevTrigger reads the keyboard's /dev/input nodes on Linux.
Windows has no such node an application may read; Raw Input is its
counterpart. RawInputTrigger runs a thread with a hidden message-only
window that registers for keyboard input (usage page 1, usage 6) with
RIDEV_INPUTSINK, so WM_INPUT arrives whichever window has the focus. Like
evdev it is passive: Windows still gets every key, the trigger only hears
them. Only presses (no releases, no auto-repeat) of VK_F13..VK_F24 from a
device whose name holds the Everest Max's USB id are passed on; input
another program injects (SendInput, our own macros) has no device and is
left alone.

Raw Input registrations are per process and usage: nothing else in the
application may register for keyboard Raw Input, or one would take the
other's window.

Every Win32 call goes through one _Win32 object, made in start(); a test
hands in a stand-in (RawInputTrigger(win32=...)) and nothing real is called.
"""
import logging
import threading

from core.devices.everest_max.keytrigger import FKEY_FIRST, PID, VID, KeyTrigger

log = logging.getLogger("basecamp.core.platform.keytrigger_win")

VK_F13 = 0x7C
VK_F24 = 0x87
RI_KEY_BREAK = 0x01
#: What the name of an Everest Max input device holds, e.g.
#: \\?\HID#VID_3282&PID_0001&MI_00#7&...#{884b96c3-...}
DEVICE_ID = "VID_%s&PID_%s" % (VID, PID)

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_INPUT = 0x00FF
HWND_MESSAGE = -3
RIDEV_REMOVE = 0x00000001
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIM_TYPEKEYBOARD = 1
USAGE_PAGE_GENERIC = 0x01
USAGE_KEYBOARD = 0x06


def fkey_for(vkey, flags, device_name):
    """The SDK number (230-241) of a key press of F13-F24 from the Everest
    Max, else None (a release, another key, another device)."""
    if not VK_F13 <= vkey <= VK_F24 or flags & RI_KEY_BREAK:
        return None
    if not device_name or DEVICE_ID not in device_name.upper():
        return None
    return FKEY_FIRST + vkey - VK_F13


class RawInputTrigger(KeyTrigger):
    """keytrigger.KeyTrigger on Raw Input. `state` is "listening" while the
    window's message loop runs, "off" otherwise; never "denied" (Raw Input
    needs no permission) and never "no_device" (the service only starts the
    trigger while the keyboard is plugged in)."""

    STOP_WAIT_S = 2.0

    def __init__(self, win32=None):
        self._given = win32
        self._run_ctx = None         # the run in progress: _Run
        self.state = "off"

    def start(self, on_key):
        run = self._run_ctx
        if run is not None and run.thread.is_alive():
            return
        w = self._given if self._given is not None else _Win32()
        run = _Run(w, on_key)
        run.thread = threading.Thread(target=self._run, args=(run,),
                                      name="everest_max-keytrigger", daemon=True)
        self._run_ctx = run
        run.thread.start()

    def stop(self, wait=True):
        run, self._run_ctx = self._run_ctx, None
        if run is not None:
            run.stopping.set()
            # The window may not exist yet: the run sees `stopping` once it does.
            run.ready.wait(self.STOP_WAIT_S)
            if run.hwnd:
                try:
                    run.w.close(run.hwnd)
                except Exception:
                    log.exception("closing the key trigger's window failed")
            if wait and run.thread is not threading.current_thread():
                run.thread.join(timeout=self.STOP_WAIT_S)
        self.state = "off"

    def _run(self, run):
        try:
            try:
                run.hwnd = run.w.open_window(lambda lparam: self._on_input(run, lparam))
            except Exception:
                log.exception("the key trigger could not register for keyboard input")
                return
            finally:
                run.ready.set()
            if run.stopping.is_set():
                return
            if self._run_ctx is run:
                self.state = "listening"
            try:
                run.w.pump()
            except Exception:
                log.exception("the key trigger's message loop failed")
        finally:
            if run.hwnd:
                try:
                    # A newer run (start() after a stop() whose join timed
                    # out) holds the registration now: leave it to that one.
                    current = self._run_ctx
                    run.w.cleanup(run.hwnd, unregister=current is None or current is run)
                except Exception:
                    log.exception("cleaning up the key trigger's window failed")
            if self._run_ctx is run:
                self.state = "off"

    def _on_input(self, run, lparam):
        """WM_INPUT on the window's thread."""
        got = run.w.keyboard(lparam)
        if got is None:
            return
        hdevice, vkey, flags = got
        if not VK_F13 <= vkey <= VK_F24:
            return                  # every other key: dropped before anything else
        key = (hdevice, vkey)
        if flags & RI_KEY_BREAK:
            run.down.discard(key)
            return
        if key in run.down:
            return                  # auto-repeat of a held key (evdev's value 2)
        if hdevice not in run.names:
            try:
                run.names[hdevice] = run.w.device_name(hdevice)
            except Exception:
                run.names[hdevice] = None
        fk = fkey_for(vkey, flags, run.names[hdevice])
        if fk is None:
            return
        run.down.add(key)
        try:
            run.on_key(fk)
        except Exception:
            log.exception("handling F-key %d failed", fk)


class _Run:
    """One start() to stop(): its thread, Win32 object, window and what it
    has learnt (device names per handle, keys held down)."""

    def __init__(self, w, on_key):
        self.w = w
        self.on_key = on_key
        self.thread = None
        self.hwnd = None
        self.ready = threading.Event()      # the window exists, or could not be made
        self.stopping = threading.Event()
        self.names = {}                     # device handle -> name (None: unknown)
        self.down = set()                   # (device handle, vkey) held down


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

    class RAWINPUTDEVICE(ctypes.Structure):
        _fields_ = [("usUsagePage", W.USHORT), ("usUsage", W.USHORT),
                    ("dwFlags", W.DWORD), ("hwndTarget", W.HWND)]

    class RAWINPUTHEADER(ctypes.Structure):
        _fields_ = [("dwType", W.DWORD), ("dwSize", W.DWORD),
                    ("hDevice", W.HANDLE), ("wParam", W.WPARAM)]

    class RAWKEYBOARD(ctypes.Structure):
        _fields_ = [("MakeCode", W.USHORT), ("Flags", W.USHORT), ("Reserved", W.USHORT),
                    ("VKey", W.USHORT), ("Message", W.UINT), ("ExtraInformation", W.ULONG)]

    class RAWINPUTKEYBOARD(ctypes.Structure):
        """RAWINPUT with its union read as the keyboard member."""
        _fields_ = [("header", RAWINPUTHEADER), ("keyboard", RAWKEYBOARD)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    def decl(dll, name, restype, *argtypes):
        f = getattr(dll, name)
        f.restype, f.argtypes = restype, list(argtypes)
        return f

    _API = SimpleNamespace(
        ctypes=ctypes, W=W, WNDPROC=WNDPROC, WNDCLASSW=WNDCLASSW,
        RAWINPUTDEVICE=RAWINPUTDEVICE, RAWINPUTHEADER=RAWINPUTHEADER,
        RAWINPUTKEYBOARD=RAWINPUTKEYBOARD,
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
        RegisterRawInputDevices=decl(user32, "RegisterRawInputDevices", W.BOOL,
                                     ctypes.POINTER(RAWINPUTDEVICE), W.UINT, W.UINT),
        GetRawInputData=decl(user32, "GetRawInputData", W.UINT, W.HANDLE, W.UINT, W.LPVOID,
                             ctypes.POINTER(W.UINT), W.UINT),
        GetRawInputDeviceInfoW=decl(user32, "GetRawInputDeviceInfoW", W.UINT, W.HANDLE,
                                    W.UINT, W.LPVOID, ctypes.POINTER(W.UINT)),
    )
    return _API


#: _Win32 objects whose window class could not be unregistered: the class
#: still points at their window procedure, which must then stay alive.
_KEEP = []


class _Win32:
    """The Win32 calls of one run of the trigger. open_window, pump and
    cleanup run on the trigger's thread, close on any thread."""

    def __init__(self):
        self.api = _api()
        self.hinstance = self.api.GetModuleHandleW(None)
        self.class_name = "BaseCampKeyTrigger.%x" % id(self)
        self._proc = None           # the WNDPROC; alive as long as the class

    def _error(self, what):
        return OSError("%s failed (error %d)" % (what, self.api.ctypes.get_last_error()))

    def open_window(self, on_input):
        """A message-only window registered for keyboard Raw Input (also
        in the background); on_input(lparam) is called for every WM_INPUT."""
        a = self.api

        def proc(hwnd, msg, wparam, lparam):
            if msg == WM_INPUT:
                try:
                    on_input(lparam)
                except Exception:
                    log.exception("reading keyboard input failed")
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
        hwnd = a.CreateWindowExW(0, self.class_name, "Base Camp key trigger", 0, 0, 0, 0, 0,
                                 a.W.HWND(HWND_MESSAGE), None, self.hinstance, None)
        if not hwnd:
            err = self._error("CreateWindowExW")
            self._unregister_class()
            raise err
        rid = a.RAWINPUTDEVICE(USAGE_PAGE_GENERIC, USAGE_KEYBOARD, RIDEV_INPUTSINK, hwnd)
        if not a.RegisterRawInputDevices(a.ctypes.byref(rid), 1, a.ctypes.sizeof(rid)):
            err = self._error("RegisterRawInputDevices")
            a.DestroyWindow(hwnd)
            self._unregister_class()
            raise err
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

    def cleanup(self, hwnd, unregister=True):
        """Unregister the Raw Input (unless told not to), destroy the window
        if it still exists, unregister the class. On the window's thread,
        after the loop."""
        a = self.api
        if unregister:
            rid = a.RAWINPUTDEVICE(USAGE_PAGE_GENERIC, USAGE_KEYBOARD, RIDEV_REMOVE, None)
            a.RegisterRawInputDevices(a.ctypes.byref(rid), 1, a.ctypes.sizeof(rid))
        if a.IsWindow(hwnd):
            a.DestroyWindow(hwnd)
        self._unregister_class()

    def _unregister_class(self):
        if self._proc is not None and not self.api.UnregisterClassW(self.class_name,
                                                                    self.hinstance):
            _KEEP.append(self)

    def keyboard(self, lparam):
        """(device handle, VKey, Flags) of a WM_INPUT's keyboard input, or None."""
        a = self.api
        size = a.W.UINT(0)
        hdr = a.ctypes.sizeof(a.RAWINPUTHEADER)
        if a.GetRawInputData(lparam, RID_INPUT, None, a.ctypes.byref(size), hdr) != 0:
            return None
        if size.value < a.ctypes.sizeof(a.RAWINPUTKEYBOARD):
            return None
        buf = a.ctypes.create_string_buffer(size.value)
        got = a.GetRawInputData(lparam, RID_INPUT, buf, a.ctypes.byref(size), hdr)
        if got == 0xFFFFFFFF or got < a.ctypes.sizeof(a.RAWINPUTKEYBOARD):
            return None
        ri = a.RAWINPUTKEYBOARD.from_buffer(buf)
        if ri.header.dwType != RIM_TYPEKEYBOARD:
            return None
        return ri.header.hDevice or 0, ri.keyboard.VKey, ri.keyboard.Flags

    def device_name(self, hdevice):
        """The device's interface name (\\\\?\\HID#VID_...), or None."""
        a = self.api
        if not hdevice:
            return None
        n = a.W.UINT(0)
        if a.GetRawInputDeviceInfoW(hdevice, RIDI_DEVICENAME, None, a.ctypes.byref(n)) != 0 \
                or not n.value:
            return None
        buf = a.ctypes.create_unicode_buffer(n.value + 1)
        if a.GetRawInputDeviceInfoW(hdevice, RIDI_DEVICENAME, buf, a.ctypes.byref(n)) \
                in (0, 0xFFFFFFFF):
            return None
        return buf.value
