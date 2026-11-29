"""Timers of the controller processes: a one-shot watchdog and a clock that
counts suspend.

watchdog(): signal.alarm where it exists, a timer thread elsewhere.
emax_controller.py arms one when the application stops it, so that a release
that never comes back cannot keep the process alive. Windows has no SIGALRM.

boot_clock(): seconds that keep counting while the machine is suspended.
boot_clock() - time.monotonic() grows by the time spent asleep, which is how
the Monitor Mode and stream loops notice a suspend (the USB port was reset).
"""
import os
import signal
import threading
import time

from core.platform import IS_WINDOWS


def watchdog(seconds, on_fire=None):
    """End the process after `seconds` unless cancel() is called on the result.

    `on_fire` replaces the kill (tests). With SIGALRM the default action ends
    the process as the kernel does it; the timer thread ends it with os._exit.
    """
    if hasattr(signal, "SIGALRM") and on_fire is None:
        signal.signal(signal.SIGALRM, signal.SIG_DFL)
        signal.alarm(seconds)
        return _AlarmHandle()
    t = threading.Timer(seconds, on_fire or (lambda: os._exit(1)))
    t.daemon = True
    t.start()
    return t


class _AlarmHandle:
    def cancel(self):
        signal.alarm(0)


def boot_clock():
    """Seconds on a clock that counts time spent suspended.

    Linux: CLOCK_BOOTTIME. Windows has no such clock next to time.monotonic()
    (on Python 3.11 that is GetTickCount64, which counts suspend too, so
    GetTickCount64 alone would make the difference stand still): the time
    spent suspended since boot is added to time.monotonic() instead. That is
    the interrupt time with suspend (GetTickCount64) minus the one without
    (QueryUnbiasedInterruptTime), so boot_clock() - time.monotonic() grows by
    the length of every suspend, as it does on Linux.
    """
    if IS_WINDOWS:
        return time.monotonic() + _suspended_windows()
    return time.clock_gettime(time.CLOCK_BOOTTIME)


_kernel32 = None


def _suspended_windows():
    """Seconds this Windows machine has spent suspended since it booted."""
    global _kernel32
    import ctypes
    if _kernel32 is None:
        k = ctypes.WinDLL("kernel32")
        k.GetTickCount64.restype = ctypes.c_uint64
        k.GetTickCount64.argtypes = []
        k.QueryUnbiasedInterruptTime.restype = ctypes.c_int
        k.QueryUnbiasedInterruptTime.argtypes = [ctypes.POINTER(ctypes.c_uint64)]
        _kernel32 = k
    awake = ctypes.c_uint64(0)
    _kernel32.QueryUnbiasedInterruptTime(ctypes.byref(awake))   # 100 ns units
    return max(0.0, _kernel32.GetTickCount64() / 1000.0 - awake.value / 1e7)
