"""Capturing a window or a screen region on Windows with GDI.

    list_windows()                       # [{"hwnd", "title", "size"}] for a picker
    monitors()                           # [{"index", "rect": [x, y, w, h], "primary"}]
    cap = GdiCapture({"kind": "window", "hwnd": 1234})
    cap = GdiCapture({"kind": "region", "monitor": 0, "rect": [x, y, w, h]})   # rect relative to the monitor
    cap.grab()                           # an RGB Pillow image, None while a window is minimised
    cap.close()

A window is read with PrintWindow (PW_RENDERFULLCONTENT, so layered and
hardware accelerated windows work), a region with BitBlt from the screen
(SRCCOPY | CAPTUREBLT). The thread is made per-monitor DPI aware while a
capture exists, so every coordinate is a physical pixel. A window that is
gone, or a monitor that is gone, raises SourceGone; a minimised window gives
None and the pad keeps its last frame. Window titles are only handed to the
picker, never logged. ctypes lives only in `_Gdi`, made where it is used.
"""
import logging
import os

from PIL import Image

log = logging.getLogger("basecamp.core.mirror.gdi")

PW_RENDERFULLCONTENT = 2
SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
DWMWA_CLOAKED = 14
WS_EX_TOOLWINDOW = 0x80
GWL_EXSTYLE = -20
DPI_PER_MONITOR_V2 = -4


class SourceGone(Exception):
    """The window or the monitor is not there any more."""


def list_windows(api=None):
    """Visible, titled windows that are not cloaked, tool windows or ours, by title."""
    api = api or _Gdi()
    me = os.getpid()
    out = []
    api.dpi_context(True)               # the DPI context is per thread: set and put back around this call
    try:
        found = api.enum_windows()
    finally:
        api.dpi_context(False)
    for hwnd, title, size, cloaked, tool, pid in found:
        if not title or cloaked or tool or pid == me:
            continue
        out.append({"hwnd": int(hwnd), "title": title, "size": [int(size[0]), int(size[1])]})
    out.sort(key=lambda w: w["title"].casefold())
    return out


def monitors(api=None):
    api = api or _Gdi()
    api.dpi_context(True)               # per thread: set and put back around this call
    try:
        found = api.enum_monitors()
    finally:
        api.dpi_context(False)
    return [{"index": i, "rect": [int(v) for v in rect], "primary": bool(primary)}
            for i, (rect, primary) in enumerate(found)]


class GdiCapture:
    """The DPI context is per thread, so a capture does not set it on creation:
    the thread that grabs (and the one that asks size()) wraps its work in
    `with cap.aware():`, which sets per-monitor awareness and puts the old
    context back on that same thread."""

    def __init__(self, target, api=None):
        self._t = dict(target)
        self._api = api or _Gdi()

    def aware(self):
        return _Aware(self._api)

    def size(self):
        if self._t["kind"] == "window":
            return tuple(self._api.window_size(self._t["hwnd"]))
        r = self._t["rect"]
        return (int(r[2]), int(r[3]))

    def grab(self):
        api = self._api
        if self._t["kind"] == "window":
            hwnd = self._t["hwnd"]
            if not api.is_window(hwnd):
                raise SourceGone("window")
            if api.is_iconic(hwnd):
                return None
            w, h = api.window_size(hwnd)
            if w <= 0 or h <= 0:
                return None
            data = api.print_window(hwnd, w, h)
        else:
            mons = api.enum_monitors()
            idx = int(self._t["monitor"])
            if idx < 0 or idx >= len(mons):
                raise SourceGone("monitor")
            mx, my = mons[idx][0][0], mons[idx][0][1]
            x, y, w, h = [int(v) for v in self._t["rect"]]
            data = api.blit(mx + x, my + y, w, h)
        return Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)

    def close(self):
        """Nothing is held between grabs (every grab releases its own DCs)."""


class _Aware:
    def __init__(self, api):
        self._api = api

    def __enter__(self):
        self._api.dpi_context(True)
        return self

    def __exit__(self, *exc):
        self._api.dpi_context(False)
        return False


# ── The real GDI calls ───────────────────────────────────────────────────────

class _Gdi:
    """user32, gdi32 and dwmapi through ctypes. Only made where it is used for real."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._ct, self._wt = ctypes, wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        g = ctypes.WinDLL("gdi32", use_last_error=True)
        dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        vp = ctypes.c_void_p

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                        ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                        ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        self._BIH, self._MI = BITMAPINFOHEADER, MONITORINFO
        u.GetDC.argtypes, u.GetDC.restype = [vp], vp
        u.ReleaseDC.argtypes, u.ReleaseDC.restype = [vp, vp], ctypes.c_int
        u.IsWindow.argtypes, u.IsWindow.restype = [vp], wintypes.BOOL
        u.IsIconic.argtypes, u.IsIconic.restype = [vp], wintypes.BOOL
        u.IsWindowVisible.argtypes, u.IsWindowVisible.restype = [vp], wintypes.BOOL
        u.GetWindowRect.argtypes, u.GetWindowRect.restype = [vp, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL
        u.GetWindowTextW.argtypes, u.GetWindowTextW.restype = [vp, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int
        u.GetWindowLongW.argtypes, u.GetWindowLongW.restype = [vp, ctypes.c_int], ctypes.c_long
        u.GetWindowThreadProcessId.argtypes = [vp, ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        u.PrintWindow.argtypes, u.PrintWindow.restype = [vp, vp, wintypes.UINT], wintypes.BOOL
        self._wnd_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, vp, vp)
        u.EnumWindows.argtypes, u.EnumWindows.restype = [self._wnd_proc, vp], wintypes.BOOL
        self._mon_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, vp, vp, ctypes.POINTER(wintypes.RECT), vp)
        u.EnumDisplayMonitors.argtypes = [vp, vp, self._mon_proc, vp]
        u.EnumDisplayMonitors.restype = wintypes.BOOL
        u.GetMonitorInfoW.argtypes, u.GetMonitorInfoW.restype = [vp, ctypes.POINTER(MONITORINFO)], wintypes.BOOL
        g.CreateCompatibleDC.argtypes, g.CreateCompatibleDC.restype = [vp], vp
        g.CreateDIBSection.argtypes = [vp, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
                                       ctypes.POINTER(vp), vp, wintypes.DWORD]
        g.CreateDIBSection.restype = vp
        g.SelectObject.argtypes, g.SelectObject.restype = [vp, vp], vp
        g.DeleteObject.argtypes, g.DeleteObject.restype = [vp], wintypes.BOOL
        g.DeleteDC.argtypes, g.DeleteDC.restype = [vp], wintypes.BOOL
        g.BitBlt.argtypes = [vp, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, vp,
                             ctypes.c_int, ctypes.c_int, wintypes.DWORD]
        g.BitBlt.restype = wintypes.BOOL
        dwm.DwmGetWindowAttribute.argtypes = [vp, wintypes.DWORD, vp, wintypes.DWORD]
        dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        try:
            u.SetThreadDpiAwarenessContext.argtypes = [vp]
            u.SetThreadDpiAwarenessContext.restype = vp
            self._has_dpi = True
        except AttributeError:
            self._has_dpi = False
        self._u, self._g, self._dwm = u, g, dwm
        self._old_dpi = None

    @staticmethod
    def _blocked():
        # The test runner sets this: a test that forgot its stand-in must not
        # read the real screen.
        return bool(os.environ.get("BASECAMP_BLOCK_INPUT") or os.environ.get("BASECAMP_TEST_NO_DESKTOP"))

    def dpi_context(self, on):
        if not self._has_dpi:
            return
        ct = self._ct
        if on:
            self._old_dpi = self._u.SetThreadDpiAwarenessContext(ct.c_void_p(DPI_PER_MONITOR_V2))
        elif self._old_dpi is not None:
            self._u.SetThreadDpiAwarenessContext(ct.c_void_p(self._old_dpi))
            self._old_dpi = None

    def is_window(self, hwnd):
        return bool(self._u.IsWindow(hwnd))

    def is_iconic(self, hwnd):
        return bool(self._u.IsIconic(hwnd))

    def window_size(self, hwnd):
        r = self._wt.RECT()
        if not self._u.GetWindowRect(hwnd, self._ct.byref(r)):
            raise SourceGone("window")
        return (r.right - r.left, r.bottom - r.top)

    def _dib(self, dc, w, h):
        ct = self._ct
        bih = self._BIH()
        bih.biSize, bih.biWidth, bih.biHeight = ct.sizeof(bih), w, -h        # top-down
        bih.biPlanes, bih.biBitCount, bih.biCompression = 1, 32, 0
        bits = ct.c_void_p()
        bmp = self._g.CreateDIBSection(dc, ct.byref(bih), 0, ct.byref(bits), None, 0)
        if not bmp or not bits.value:
            raise OSError("CreateDIBSection error %d" % ct.get_last_error())
        return bmp, bits

    def _capture(self, w, h, fill):
        """BGRA bytes of a w x h bitmap that `fill(memdc)` drew into."""
        if self._blocked():
            return b"\0" * (w * h * 4)
        ct, g, u = self._ct, self._g, self._u
        screen = u.GetDC(None)
        mem = g.CreateCompatibleDC(screen)
        bmp = None
        try:
            bmp, bits = self._dib(screen, w, h)
            old = g.SelectObject(mem, bmp)
            try:
                fill(mem)
            finally:
                g.SelectObject(mem, old)
            return ct.string_at(bits.value, w * h * 4)
        finally:
            if bmp:
                g.DeleteObject(bmp)
            g.DeleteDC(mem)
            u.ReleaseDC(None, screen)

    def print_window(self, hwnd, w, h):
        return self._capture(w, h, lambda dc: self._u.PrintWindow(hwnd, dc, PW_RENDERFULLCONTENT))

    def blit(self, x, y, w, h):
        screen = self._u.GetDC(None)
        try:
            return self._capture(w, h, lambda dc: self._g.BitBlt(dc, 0, 0, w, h, screen, x, y,
                                                                 SRCCOPY | CAPTUREBLT))
        finally:
            self._u.ReleaseDC(None, screen)

    def enum_windows(self):
        ct, u = self._ct, self._u
        out = []

        def cb(hwnd, _lp):
            if not u.IsWindowVisible(hwnd):
                return True
            n = ct.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, n, 256)
            cloaked = self._wt.DWORD(0)
            self._dwm.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ct.byref(cloaked), ct.sizeof(cloaked))
            pid = self._wt.DWORD(0)
            u.GetWindowThreadProcessId(hwnd, ct.byref(pid))
            try:
                size = self.window_size(hwnd)
            except SourceGone:
                return True
            tool = bool(u.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW)
            out.append((hwnd or 0, n.value, size, bool(cloaked.value), tool, pid.value))
            return True
        u.EnumWindows(self._wnd_proc(cb), None)
        return out

    def enum_monitors(self):
        ct, u = self._ct, self._u
        out = []

        def cb(hmon, _hdc, _rect, _lp):
            info = self._MI()
            info.cbSize = ct.sizeof(info)
            if u.GetMonitorInfoW(hmon, ct.byref(info)):
                r = info.rcMonitor
                out.append(((r.left, r.top, r.right - r.left, r.bottom - r.top), bool(info.dwFlags & 1)))
            return True
        u.EnumDisplayMonitors(None, None, self._mon_proc(cb), None)
        return out
