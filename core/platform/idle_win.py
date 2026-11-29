"""How long the user has not touched the keyboard or mouse, on Windows.

GetLastInputInfo gives the tick count (GetTickCount, milliseconds since the
start, a DWORD) of the session's last input. Both wrap around after 49.7
days, so the difference is taken modulo 2**32. idle.IdleReader uses this as
its source "lastinput". Only reads; nothing here changes the system.
"""

TICK_WRAP = 1 << 32


def idle_ms(now_tick, last_input_tick):
    """Milliseconds from the last input to now, across a wrap of the tick count."""
    return (int(now_tick) - int(last_input_tick)) % TICK_WRAP


_API = None


def _api():
    """GetLastInputInfo and GetTickCount through ctypes, made on first use."""
    global _API
    if _API is not None:
        return _API
    import ctypes
    from ctypes import wintypes as W
    from types import SimpleNamespace

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_last = user32.GetLastInputInfo
    get_last.restype, get_last.argtypes = W.BOOL, [ctypes.POINTER(LASTINPUTINFO)]
    tick = kernel32.GetTickCount
    tick.restype, tick.argtypes = W.DWORD, []

    def last_input():
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not get_last(ctypes.byref(info)):
            return None
        return info.dwTime

    _API = SimpleNamespace(last_input=last_input, tick=tick, LASTINPUTINFO=LASTINPUTINFO)
    return _API


def idle_seconds(api=None):
    """Seconds since the session's last input, or None when Windows does not
    say. `api` is a stand-in with last_input() and tick() (tests)."""
    try:
        a = api if api is not None else _api()
        last = a.last_input()
        if last is None:
            return None
        return idle_ms(a.tick(), last) / 1000.0
    except Exception:
        return None
