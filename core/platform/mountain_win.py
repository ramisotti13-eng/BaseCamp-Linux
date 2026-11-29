"""Stopping Mountain's own Base Camp on Windows, and giving it back (W3, unit M).

On Windows Alpenglow replaces Mountain's Base Camp, and both must not drive
the devices at once. Settings > System offers two actions:

    run(STOP)       stop the service SERVICE, end the PROCESSES and set the
                    service's start type to Manual (Demand), so it does not
                    come back with the next start of Windows
    run(RESTORE)    set the service to Automatic again and start it

Both change a system service, which needs administrator rights, while the
application runs as a normal user. The privileged part is a separate,
elevated Windows PowerShell started with ShellExecuteExW and the verb
"runas" (the UAC prompt). Its script is fixed text built here (script()); the
only variable part is our own process ids, as integers, so the script never
ends our own process (a packaged exe could carry Mountain's file name). No
text of the user's reaches it. The script ends with an exit code (EXIT_*);
run() waits for it and then reads the state again (winsys.mountain_services
and service_state()). A "No" in the UAC prompt is a normal outcome
("cancelled"), not an error.

    service_state(get=None) -> {"installed", "status", "start_type"}
    run(action, elevate=None, read_running=None, read_service=None, keep_pids=None)
        -> {"action", "state", "code", "exit", "message", "running", "service"}

`state` is "done", "cancelled" or "failed"; `code` names the reason of the
latter two (CODES, "timeout", "elevation_failed", "still_running",
"unsupported", "refused").

Tests inject `elevate(file, params, timeout_ms)` and the readers; the real
elevation (_elevate_real) refuses under BASECAMP_TEST_NO_DESKTOP
(tools/run_tests.ps1 sets it) and off Windows, so a test can never start an
elevated process or change a real service.
"""
import base64
import logging
import os

from core.platform import IS_WINDOWS

log = logging.getLogger("basecamp.core.platform.mountain_win")

#: Mountain Base Camp's Windows service (the device service).
SERVICE = "BaseCampService"
#: Its processes as Get-Process names (no ".exe"): the window, the service's
#: process and the DisplayPad worker (a process, not a service).
PROCESSES = ("BaseCamp", "BaseCamp.Service", "MountainDisplayPadWorker")

STOP = "stop"
RESTORE = "restore"
ACTIONS = (STOP, RESTORE)

#: The scripts' exit codes.
EXIT_OK = 0
EXIT_NO_SERVICE = 10
EXIT_START_TYPE = 11
EXIT_SERVICE_STOP = 12
EXIT_PROCESSES_LEFT = 13
EXIT_SERVICE_START = 14
CODES = {
    EXIT_NO_SERVICE: "no_service",
    EXIT_START_TYPE: "start_type_failed",
    EXIT_SERVICE_STOP: "stop_failed",
    EXIT_PROCESSES_LEFT: "processes_left",
    EXIT_SERVICE_START: "start_failed",
}

NO_DESKTOP_ENV = "BASECAMP_TEST_NO_DESKTOP"
#: How long to wait for the elevated script (the UAC prompt is answered before
#: ShellExecuteExW returns, so this is the script's own time).
WAIT_MS = 120000
ERROR_CANCELLED = 1223          # the user answered "No" in the UAC prompt


# ── The state ────────────────────────────────────────────────────────────────

def _real_service_get(name):
    import psutil
    return psutil.win_service_get(name)


def service_state(get=None):
    """{"installed": bool, "status": "running"|"stopped"|... or None,
    "start_type": "automatic"|"manual"|"disabled" or None} of SERVICE. Read
    only. `get(name)` returns a psutil WindowsService (status(),
    start_type()) and raises when there is none; tests pass a fake. Off
    Windows, or when the service cannot be read: not installed."""
    out = {"installed": False, "status": None, "start_type": None}
    if get is None:
        if not IS_WINDOWS:
            return out
        get = _real_service_get
    try:
        svc = get(SERVICE)
    except Exception:
        return out
    out["installed"] = True
    for key, method in (("status", "status"), ("start_type", "start_type")):
        try:
            value = getattr(svc, method)()
            out[key] = value if isinstance(value, str) else None
        except Exception:
            out[key] = None
    return out


def _real_running():
    from core.platform import winsys
    return winsys.mountain_services()


# ── The elevated script ─────────────────────────────────────────────────────

def _quoted(name):
    """A fixed name as a PowerShell single-quoted string."""
    return "'" + name.replace("'", "''") + "'"


def _keep_list(keep_pids):
    return "@(" + ", ".join(str(int(p)) for p in keep_pids) + ")"


def script(action, keep_pids):
    """The PowerShell script of `action`: fixed text, with our own process ids
    (integers) left alone. Raises ValueError for another action and for a
    process id that is not an integer."""
    if action not in ACTIONS:
        raise ValueError("unknown action: %r" % (action,))
    svc = _quoted(SERVICE)
    if action == RESTORE:
        return "\n".join((
            "$ErrorActionPreference = 'Stop'",
            "if (-not (Get-Service -Name %s -ErrorAction SilentlyContinue)) { exit %d }"
            % (svc, EXIT_NO_SERVICE),
            "try { Set-Service -Name %s -StartupType Automatic } catch { exit %d }"
            % (svc, EXIT_START_TYPE),
            "try { Start-Service -Name %s } catch { exit %d }" % (svc, EXIT_SERVICE_START),
            "exit %d" % EXIT_OK,
        ))
    names = "@(" + ", ".join(_quoted(p) for p in PROCESSES) + ")"
    mine = "Get-Process -Name $names -ErrorAction SilentlyContinue | Where-Object { $keep -notcontains $_.Id }"
    return "\n".join((
        "$ErrorActionPreference = 'Stop'",
        "$code = %d" % EXIT_OK,
        "$keep = %s" % _keep_list(keep_pids),
        "$names = %s" % names,
        # Manual first, so nothing starts it again while it stops.
        "if (Get-Service -Name %s -ErrorAction SilentlyContinue) {" % svc,
        "  try { Set-Service -Name %s -StartupType Manual } catch { $code = %d }" % (svc, EXIT_START_TYPE),
        "  Get-Process -Name %s -ErrorAction SilentlyContinue | Where-Object { $keep -notcontains $_.Id }"
        " | Stop-Process -Force -ErrorAction SilentlyContinue" % _quoted(PROCESSES[0]),
        "  try { Stop-Service -Name %s -Force -WarningAction SilentlyContinue }"
        " catch { if ($code -eq 0) { $code = %d } }" % (svc, EXIT_SERVICE_STOP),
        "}",
        mine + " | Stop-Process -Force -ErrorAction SilentlyContinue",
        "Start-Sleep -Milliseconds 1500",
        "if (%s) { if ($code -eq 0) { $code = %d } }" % (mine, EXIT_PROCESSES_LEFT),
        "exit $code",
    ))


def _system_dir():
    """C:\\Windows\\System32 from the system itself (not from the environment)."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        n = ctypes.windll.kernel32.GetSystemDirectoryW(buf, 260)
        if 0 < n < 260:
            return buf.value
    except Exception:
        pass
    return os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32")


def powershell_path():
    """Windows PowerShell, which every Windows 10 and 11 has."""
    return os.path.join(_system_dir(), "WindowsPowerShell", "v1.0", "powershell.exe")


def command(action, keep_pids):
    """(file, parameters) of the elevated step: Windows PowerShell with the
    script as -EncodedCommand (UTF-16LE, base64: no quoting of the script)."""
    encoded = base64.b64encode(script(action, keep_pids).encode("utf-16-le")).decode("ascii")
    params = "-NoProfile -NonInteractive -WindowStyle Hidden -EncodedCommand " + encoded
    return powershell_path(), params


# ── The elevation ────────────────────────────────────────────────────────────

def _shell_execute_runas(file, params, timeout_ms):
    """ShellExecuteExW with "runas" (the UAC prompt), then the wait for the
    process. ("exit", code), ("cancelled", None), ("timeout", None) or
    ("error", winerror)."""
    import ctypes
    from ctypes import wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong),
                    ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                    ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE),
                    ("hProcess", wintypes.HANDLE)]

    SEE_MASK_NOCLOSEPROCESS = 0x00000040
    SEE_MASK_NOASYNC = 0x00000100
    SW_HIDE = 0
    WAIT_OBJECT_0 = 0
    COINIT_APARTMENTTHREADED, COINIT_DISABLE_OLE1DDE = 0x2, 0x4

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    ole32 = ctypes.WinDLL("ole32")
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    user32.GetForegroundWindow.restype = wintypes.HWND
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    ole32.CoInitializeEx.restype = ctypes.c_long

    # The shell may hand the verb to COM parts: this thread gets an apartment.
    hr = ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE)
    try:
        info = SHELLEXECUTEINFOW()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC
        # Our window as the owner brings the UAC prompt to the front.
        info.hwnd = user32.GetForegroundWindow()
        info.lpVerb = "runas"
        info.lpFile = file
        info.lpParameters = params
        info.nShow = SW_HIDE
        if not shell32.ShellExecuteExW(ctypes.byref(info)):
            err = ctypes.get_last_error()
            if err == ERROR_CANCELLED:
                return "cancelled", None
            return "error", err
        if not info.hProcess:
            return "error", 0
        try:
            if kernel32.WaitForSingleObject(info.hProcess, int(timeout_ms)) != WAIT_OBJECT_0:
                return "timeout", None
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code)):
                return "error", ctypes.get_last_error()
            return "exit", int(code.value)
        finally:
            kernel32.CloseHandle(info.hProcess)
    finally:
        if hr in (0, 1):            # S_OK, S_FALSE: this call initialised it
            ole32.CoUninitialize()


#: The ShellExecuteEx step (tests check the guard by putting a recorder here).
SHELL_EXECUTE = _shell_execute_runas


def _elevate_real(file, params, timeout_ms):
    """The real elevation. Refused off Windows ("unsupported") and in a test
    (BASECAMP_TEST_NO_DESKTOP: "refused"): a test never starts an elevated
    process."""
    if not IS_WINDOWS:
        return "unsupported", None
    if os.environ.get(NO_DESKTOP_ENV):
        return "refused", None
    return SHELL_EXECUTE(file, params, timeout_ms)


# ── The action ───────────────────────────────────────────────────────────────

def run(action, elevate=None, read_running=None, read_service=None, keep_pids=None,
        timeout_ms=WAIT_MS):
    """Runs `action` (STOP or RESTORE) in the elevated step, waits for it and
    reads the state again. Blocking (the UAC prompt and the script): call it
    from a worker thread. See the module docstring for the result."""
    if action not in ACTIONS:
        raise ValueError("unknown action: %r" % (action,))
    elevate = elevate or _elevate_real
    read_running = read_running or _real_running
    read_service = read_service or service_state
    if keep_pids is None:
        keep_pids = (os.getpid(), os.getppid())
    file, params = command(action, keep_pids)
    try:
        kind, value = elevate(file, params, timeout_ms)
    except Exception as e:
        log.exception("the elevated step of %s failed", action)
        kind, value = "error", str(e)
    state, code, exit_code, message = "failed", None, None, ""
    if kind == "exit":
        exit_code = value
        if value == EXIT_OK:
            state = "done"
        else:
            code = CODES.get(value, "exit_%s" % value)
            message = "exit code %s" % value
    elif kind == "cancelled":
        state, code = "cancelled", "cancelled"
    elif kind == "timeout":
        code = "timeout"
    elif kind in ("unsupported", "refused"):
        code = kind
    else:
        code, message = "elevation_failed", "Windows error %s" % (value,)
    try:
        running = list(read_running())
    except Exception:
        running = []
    try:
        service = read_service()
    except Exception:
        service = {"installed": False, "status": None, "start_type": None}
    if state == "done" and action == STOP and running:
        state, code, message = "failed", "still_running", ", ".join(running)
    log.info("Mountain's Base Camp %s: %s %s (exit %s)", action, state, code or "", exit_code)
    return {"action": action, "state": state, "code": code, "exit": exit_code,
            "message": message, "running": running, "service": service}
