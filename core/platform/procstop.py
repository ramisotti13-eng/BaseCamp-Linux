"""Asking a helper process of ours to stop, so that it runs its `finally`.

The Everest Max controller (Monitor Mode, the LED stream) restores the
lighting and releases the keyboard on its way out. On Linux the application
asks with SIGTERM and the controller turns that into KeyboardInterrupt. On
Windows Popen.terminate() is TerminateProcess, which ends a process where it
stands, and console control events do not reach a process started without a
console (launcher.popen_flags()). There the request is a named event instead:

    child:   install_stop_handler(on_stop)   # once, early in main()
    parent:  request_stop(proc)              # where it called terminate()

on_stop is called once per request, like a signal handler. When it raises
KeyboardInterrupt the main thread leaves through KeyboardInterrupt, on both
systems: on Linux it runs in the main thread as the SIGTERM handler, on
Windows a waiting thread calls it and interrupts the main thread.

request_stop never waits. On Linux it sends SIGTERM, exactly as terminate()
did, and the caller's own waiting and killing stay as they were. On Windows a
process that has no stop event (not started yet that far, or not one of ours)
is terminated at once, as SIGTERM without a handler would end it; one that
has the event gets `timeout` seconds before it is terminated
(TERMINATES_AFTER_TIMEOUT).

stop_matching() is the stray clean-up: pkill -f on Linux, the same through
psutil and the stop event on Windows.
"""
import os
import re
import subprocess
import threading

from core import brand
from core.platform import IS_WINDOWS
from core.platform.launcher import popen_flags

#: True where request_stop itself ends a process that does not stop within
#: its timeout (Windows). On Linux the caller does that (wait_for_exit).
TERMINATES_AFTER_TIMEOUT = IS_WINDOWS

_EVENT_PREFIX = brand.WIN_OBJECT_PREFIX + "stop-"     # KEEP (core/brand.py)
_EVENT_MODIFY_STATE = 0x0002
_INFINITE = 0xFFFFFFFF
_WAIT_OBJECT_0 = 0

# Windows, the child side: its stop event (kept open for the life of the
# process) and the callback the waiting thread calls.
_handler_event = [None]
_handler = [None]


def event_name(pid):
    """The name of the stop event of process `pid` (Windows)."""
    return "%s%d" % (_EVENT_PREFIX, pid)


def request_stop(proc, timeout=3.0):
    """Ask the Popen `proc` to stop; returns at once.

    Linux: proc.terminate(), which is SIGTERM. Windows: set its stop event,
    and terminate it if it has not ended after `timeout` seconds; without an
    event, terminate it now.
    """
    if not IS_WINDOWS:
        proc.terminate()
        return
    pid = getattr(proc, "pid", None)
    if pid is None or not signal_stop(pid):
        proc.terminate()
        return

    def _last_resort():
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                proc.terminate()
            except Exception:
                pass
        except Exception:
            pass

    threading.Thread(target=_last_resort, name="procstop-%d" % pid,
                     daemon=True).start()


def signal_stop(pid):
    """Deliver one stop request to process `pid` without any fallback.

    Linux: SIGTERM. Windows: set the stop event of the process, or else of
    the first of its descendants that has one: the python.exe of a venv and
    a one-file PyInstaller build are launchers that run the interpreter as a
    child (and take it down with them when they are terminated). True if it
    was delivered (on Windows: an event was found).
    """
    if not IS_WINDOWS:
        import signal
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return False
        return True
    k = _kernel32()
    for target in _self_and_descendants(pid):
        h = k.OpenEventW(_EVENT_MODIFY_STATE, False, event_name(target))
        if not h:
            continue
        try:
            return bool(k.SetEvent(h))
        finally:
            k.CloseHandle(h)
    return False


def _self_and_descendants(pid):
    """`pid`, then its descendants (Windows: where a stop event may be)."""
    yield pid
    try:
        import psutil
        children = psutil.Process(pid).children(recursive=True)
    except Exception:
        return
    for child in children:
        yield child.pid


def install_stop_handler(on_stop):
    """Call `on_stop()` on every stop request this process receives.

    Linux: the SIGTERM handler, in the main thread, so a KeyboardInterrupt it
    raises lands in the main thread. Windows: creates this process's stop
    event and a daemon thread that waits on it; a KeyboardInterrupt from
    on_stop() is passed on to the main thread with _thread.interrupt_main().
    Call it from the main thread.
    """
    if not IS_WINDOWS:
        import signal
        signal.signal(signal.SIGTERM, lambda _sig, _frame: on_stop())
        return
    _handler[0] = on_stop
    if _handler_event[0] is not None:
        return          # the waiting thread is there already, now calling on_stop
    k = _kernel32()
    # Auto-reset: one wake-up per request, as one handler call per signal.
    h = k.CreateEventW(None, False, False, event_name(os.getpid()))
    if not h:
        raise OSError("could not create the stop event")
    _handler_event[0] = h

    def _wait():
        import _thread
        while k.WaitForSingleObject(h, _INFINITE) == _WAIT_OBJECT_0:
            try:
                _handler[0]()
            except KeyboardInterrupt:
                _thread.interrupt_main()
            except Exception:
                pass

    threading.Thread(target=_wait, name="procstop-handler", daemon=True).start()


def stop_matching(patterns):
    """Stop every process whose command line matches one of `patterns`
    (regular expressions, as pkill -f takes them), this one excepted.

    Linux: pkill -f, as before. Windows: the processes are found with psutil
    and get a stop request (signal_stop), or are terminated when they have no
    stop event. Neither waits for them.
    """
    if not IS_WINDOWS:
        for pattern in patterns:
            try:
                subprocess.run(["pkill", "-f", pattern], capture_output=True, **popen_flags())
            except Exception:
                pass
        return
    try:
        import psutil
    except ImportError:
        return
    regexes = [re.compile(p) for p in patterns]
    me = os.getpid()
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            pid, cmdline = p.info["pid"], p.info["cmdline"]
            if pid == me or not cmdline:
                continue
            line = " ".join(cmdline)
            if not any(r.search(line) for r in regexes):
                continue
            if not signal_stop(pid):
                p.terminate()
        except Exception:
            pass


_k32 = None


def _kernel32():
    global _k32
    if _k32 is None:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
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
        _k32 = k
    return _k32
