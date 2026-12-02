"""Window operations on Windows: next monitor, maximise / restore, snap,
minimise, close, and the snipping tool. The Windows half of window_ops.py.

The geometry is pure functions (tested without Windows); the Win32 calls are
in `_Win32`, made only where they are used. The calls run per-monitor DPI
aware for their thread (SetThreadDpiAwarenessContext -4, the old context put
back), so all coordinates are physical pixels even on monitors of different
scaling. Snap and next monitor compensate the invisible resize frame of a
window (the difference between GetWindowRect and DWMWA_EXTENDED_FRAME_BOUNDS).
The desktop and the taskbar are never moved or closed. A window title is
never read or logged.

All rectangles are (left, top, width, height).
"""
import logging
import os

from core.platform.window_ops import WINDOW_OPS, WindowOpError

log = logging.getLogger("basecamp.core.window_ops_win")

SHELL_CLASSES = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")
SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 3, 6, 9
WM_CLOSE = 0x10
SWP_NOZORDER, SWP_NOACTIVATE = 0x4, 0x10
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DPI_PER_MONITOR_V2 = -4
SCREENCLIP = "ms-screenclip:"


# ── Geometry ─────────────────────────────────────────────────────────────────

def monitor_order(monitors):
    """Indexes of `monitors` ordered by (left, top)."""
    return sorted(range(len(monitors)), key=lambda i: (monitors[i][0], monitors[i][1]))


def snap_rect(work, side):
    """The left or right half of a work area."""
    x, y, w, h = work
    half = w // 2
    if side == "left":
        return (x, y, half, h)
    return (x + half, y, w - half, h)


def next_monitor_rect(win, src_work, dst_work):
    """`win` moved from one work area to another, keeping its relative place
    and size, clamped into the target."""
    sx, sy, sw, sh = src_work
    dx, dy, dw, dh = dst_work
    rx = dw / float(sw or 1)
    ry = dh / float(sh or 1)
    w = max(1, min(dw, int(round(win[2] * rx))))
    h = max(1, min(dh, int(round(win[3] * ry))))
    x = dx + int(round((win[0] - sx) * rx))
    y = dy + int(round((win[1] - sy) * ry))
    x = max(dx, min(x, dx + dw - w))
    y = max(dy, min(y, dy + dh - h))
    return (x, y, w, h)


def with_frame(target, window, visible):
    """`target` (what should be visible) grown by the invisible frame: the
    window rectangle minus the visible (extended frame) bounds."""
    left = visible[0] - window[0]
    top = visible[1] - window[1]
    right = (window[0] + window[2]) - (visible[0] + visible[2])
    bottom = (window[1] + window[3]) - (visible[1] + visible[3])
    return (target[0] - left, target[1] - top, target[2] + left + right, target[3] + top + bottom)


# ── The operations ───────────────────────────────────────────────────────────

class WinWindowOps:
    backend = "win32"

    def __init__(self, api=None, opener=None):
        self._api = api
        self._opener = opener

    def _win(self):
        if self._api is None:
            self._api = _Win32()
        return self._api

    def state(self):
        return {"backend": self.backend, "ops": {op: None for op in WINDOW_OPS}}

    def do(self, op):
        if op not in WINDOW_OPS:
            raise ValueError("unknown window operation")
        if op == "screenshot":
            opener = self._opener
            if opener is None:
                from core.platform import launcher
                opener = launcher.open_target
            opener(SCREENCLIP)
            return None
        api = self._win()
        api.dpi_context(True)
        try:
            hwnd = api.foreground()
            if not hwnd or api.class_name(hwnd) in SHELL_CLASSES:
                raise WindowOpError("no_window")
            self._run(api, hwnd, op)
        finally:
            api.dpi_context(False)
        return None

    @staticmethod
    def _run(api, hwnd, op):
        if op == "maximize":
            api.show(hwnd, SW_RESTORE if api.is_zoomed(hwnd) else SW_MAXIMIZE)
        elif op == "minimize":
            api.show(hwnd, SW_MINIMIZE)
        elif op == "close":
            api.post_close(hwnd)
        elif op in ("snap_left", "snap_right"):
            mons = api.monitors()
            if not mons:
                raise WindowOpError("win32_failed", "no monitors")
            if api.is_zoomed(hwnd):
                api.show(hwnd, SW_RESTORE)
            work = mons[min(api.monitor_of(hwnd), len(mons) - 1)]
            target = snap_rect(work, "left" if op == "snap_left" else "right")
            api.set_pos(hwnd, with_frame(target, api.rect(hwnd), api.frame_rect(hwnd)))
        elif op == "next_monitor":
            mons = api.monitors()
            if len(mons) < 2:
                return
            order = monitor_order(mons)
            cur = min(api.monitor_of(hwnd), len(mons) - 1)
            dst = order[(order.index(cur) + 1) % len(order)]
            was_zoomed = api.is_zoomed(hwnd)
            if was_zoomed:
                api.show(hwnd, SW_RESTORE)
            win, frame = api.rect(hwnd), api.frame_rect(hwnd)
            target = next_monitor_rect(frame, mons[cur], mons[dst])
            api.set_pos(hwnd, with_frame(target, win, frame))
            if was_zoomed:
                api.show(hwnd, SW_MAXIMIZE)


# ── The real Win32 calls ─────────────────────────────────────────────────────

class _Win32:
    """user32 and dwmapi through ctypes. Only made where it is used for real."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._ct = ctypes
        self._wt = wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        hwnd, rectp = wintypes.HWND, ctypes.POINTER(wintypes.RECT)

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        self._MI = MONITORINFO
        u.GetForegroundWindow.argtypes = []
        u.GetForegroundWindow.restype = hwnd
        u.GetClassNameW.argtypes = [hwnd, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.restype = ctypes.c_int
        u.GetWindowRect.argtypes = [hwnd, rectp]
        u.GetWindowRect.restype = wintypes.BOOL
        u.IsZoomed.argtypes = [hwnd]
        u.IsZoomed.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [hwnd, ctypes.c_int]
        u.ShowWindow.restype = wintypes.BOOL
        u.PostMessageW.argtypes = [hwnd, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.PostMessageW.restype = wintypes.BOOL
        u.SetWindowPos.argtypes = [hwnd, hwnd, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   wintypes.UINT]
        u.SetWindowPos.restype = wintypes.BOOL
        u.MonitorFromWindow.argtypes = [hwnd, wintypes.DWORD]
        u.MonitorFromWindow.restype = wintypes.HANDLE
        self._enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                             ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        u.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, self._enum_proc, wintypes.LPARAM]
        u.EnumDisplayMonitors.restype = wintypes.BOOL
        u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
        u.GetMonitorInfoW.restype = wintypes.BOOL
        dwm.DwmGetWindowAttribute.argtypes = [hwnd, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        try:
            u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            self._has_dpi = True
        except AttributeError:
            self._has_dpi = False
        self._u, self._dwm = u, dwm
        self._old_dpi = None

    def _fail(self, what):
        raise WindowOpError("win32_failed", "%s error %d" % (what, self._ct.get_last_error()))

    @staticmethod
    def _blocked():
        # The test runner sets this: a test that forgot its stand-in must not
        # move or close a real window.
        return bool(os.environ.get("BASECAMP_BLOCK_INPUT") or os.environ.get("BASECAMP_TEST_NO_DESKTOP"))

    def dpi_context(self, on):
        if not self._has_dpi:
            return
        if on:
            self._old_dpi = self._u.SetThreadDpiAwarenessContext(self._ct.c_void_p(DPI_PER_MONITOR_V2))
        elif self._old_dpi is not None:
            self._u.SetThreadDpiAwarenessContext(self._ct.c_void_p(self._old_dpi))
            self._old_dpi = None

    def foreground(self):
        return int(self._u.GetForegroundWindow() or 0)

    def class_name(self, hwnd):
        buf = self._ct.create_unicode_buffer(256)
        self._u.GetClassNameW(hwnd, buf, 256)
        return buf.value

    @staticmethod
    def _tuple(r):
        return (r.left, r.top, r.right - r.left, r.bottom - r.top)

    def rect(self, hwnd):
        r = self._wt.RECT()
        if not self._u.GetWindowRect(hwnd, self._ct.byref(r)):
            self._fail("GetWindowRect")
        return self._tuple(r)

    def frame_rect(self, hwnd):
        r = self._wt.RECT()
        hr = self._dwm.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, self._ct.byref(r),
                                             self._ct.sizeof(r))
        if hr != 0:
            return self.rect(hwnd)
        return self._tuple(r)

    def is_zoomed(self, hwnd):
        return bool(self._u.IsZoomed(hwnd))

    def show(self, hwnd, cmd):
        if self._blocked():
            return
        self._u.ShowWindow(hwnd, cmd)

    def post_close(self, hwnd):
        if self._blocked():
            return
        if not self._u.PostMessageW(hwnd, WM_CLOSE, 0, 0):
            self._fail("PostMessage")

    def set_pos(self, hwnd, rect):
        if self._blocked():
            return
        x, y, w, h = rect
        if not self._u.SetWindowPos(hwnd, None, x, y, w, h, SWP_NOZORDER | SWP_NOACTIVATE):
            self._fail("SetWindowPos")

    def _enum(self):
        """[(handle, work area)] of every monitor."""
        out = []

        def cb(hmon, _hdc, _rect, _lp):
            info = self._MI()
            info.cbSize = self._ct.sizeof(info)
            if self._u.GetMonitorInfoW(hmon, self._ct.byref(info)):
                out.append((hmon, self._tuple(info.rcWork)))
            return True
        self._u.EnumDisplayMonitors(None, None, self._enum_proc(cb), 0)
        return out

    def monitors(self):
        return [work for _h, work in self._enum()]

    def monitor_of(self, hwnd):
        hmon = self._u.MonitorFromWindow(hwnd, 2)       # MONITOR_DEFAULTTONEAREST
        for i, (h, _work) in enumerate(self._enum()):
            if h == hmon:
                return i
        return 0
