"""Questions about the Windows system that the rest of the core asks by name.

Nothing here runs on Linux; winreg and psutil are imported inside the
functions that use them, so the module imports everywhere.
"""
import os

from core.platform import IS_WINDOWS

#: The runtime's product id in the Edge updater's client list.
WEBVIEW2_GUID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_DOWNLOAD = "https://developer.microsoft.com/microsoft-edge/webview2/"

_KEY = r"SOFTWARE\%sMicrosoft\EdgeUpdate\Clients\%s"
#: (hive, key): the machine-wide install (64-bit Windows keeps it under
#: WOW6432Node), then the per-user one.
_LOCATIONS = (
    ("HKLM", _KEY % ("WOW6432Node\\", WEBVIEW2_GUID)),
    ("HKLM", _KEY % ("", WEBVIEW2_GUID)),
    ("HKCU", _KEY % ("", WEBVIEW2_GUID)),
)


def _registry_reader(hive, key, value):
    """The registry value as a string, or None. The real reader."""
    import winreg
    root = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}[hive]
    try:
        with winreg.OpenKey(root, key) as k:
            return winreg.QueryValueEx(k, value)[0]
    except OSError:
        return None


def webview2_version(reader=None):
    """The installed WebView2 runtime's version string, or None when there is
    none (no key, empty value or the placeholder "0.0.0.0").

    `reader(hive, key, value)` returns a string or None; tests pass a fake."""
    read = reader or _registry_reader
    for hive, key in _LOCATIONS:
        try:
            pv = read(hive, key, "pv")
        except Exception:
            pv = None
        pv = str(pv).strip() if pv else ""
        if pv and pv != "0.0.0.0":
            return pv
    return None


# ── Mountain's own software ──────────────────────────────────────────────────

#: Mountain Base Camp's Windows service (the device service). The DisplayPad
#: worker is a process, not a service (checked on a real install, 2026-11-29).
MOUNTAIN_SERVICES = ("BaseCampService",)
#: Their processes, and Mountain's own window (BaseCamp.exe), which drives the devices too.
#: Stopping them: core/platform/mountain_win.py.
MOUNTAIN_PROCESSES = ("BaseCamp.Service.exe", "MountainDisplayPadWorker.exe", "BaseCamp.exe")


def _real_services():
    import psutil
    return psutil.win_service_iter()


def _real_processes():
    import psutil
    return psutil.process_iter(["name"])


def _nothing():
    return ()


def _service_name(svc):
    try:
        if svc.status() != "running":
            return None
        return svc.name()
    except Exception:
        return None


def _process_name(proc):
    info = getattr(proc, "info", None)
    name = info.get("name") if isinstance(info, dict) else None
    if name is None:
        try:
            name = proc.name()
        except Exception:
            return None
    return name if isinstance(name, str) else None


def mountain_services(iter_services=None, iter_procs=None):
    """The names of Mountain Base Camp's services and processes that run now
    (MOUNTAIN_SERVICES, then MOUNTAIN_PROCESSES, each once), [] when none.

    `iter_services()` yields psutil's WindowsService objects (name(),
    status()), `iter_procs()` psutil's Process objects (info["name"]); tests
    pass fakes. Off Windows, and when the service manager or the process list
    cannot be read, the part is empty. Our own process and its parent are
    never counted (a packaged BaseCamp.exe of ours has Mountain's file name)."""
    if iter_services is None:
        iter_services = _real_services if IS_WINDOWS else _nothing
    if iter_procs is None:
        iter_procs = _real_processes if IS_WINDOWS else _nothing
    found = set()
    try:
        for svc in iter_services():
            name = _service_name(svc)
            if name in MOUNTAIN_SERVICES:
                found.add(name)
    except Exception:
        pass
    own = {os.getpid(), os.getppid()}
    wanted = {n.lower(): n for n in MOUNTAIN_PROCESSES}
    try:
        for proc in iter_procs():
            name = _process_name(proc)
            if not name or name.lower() not in wanted:
                continue
            if getattr(proc, "pid", None) in own:
                continue
            found.add(wanted[name.lower()])
    except Exception:
        pass
    return [n for n in MOUNTAIN_SERVICES + MOUNTAIN_PROCESSES if n in found]


# ── The device library ───────────────────────────────────────────────────────

def hid_module_ok(flavour=None):
    """True when a usable `hid` module is installed (either of the two
    packages, shared/hid_compat.py). `flavour()` is replaced in tests."""
    if flavour is None:
        from shared.hid_compat import flavour
    try:
        return flavour() in ("hid.Device", "hid.device")
    except Exception:
        return False



# ── The Python packages of the Windows functions ─────────────────────────────

#: (id, package names for pip, the modules to look for). audio: volume, mute,
#: the music level and Spotify's own volume; media: now playing and the
#: Spotify keys' player part.
WIN_PACKAGES = (
    ("audio", ("comtypes", "pycaw"), ("comtypes", "pycaw")),
    ("media", ("winrt-runtime", "winrt-Windows.Media.Control"), ("winrt",)),
)


def _winrt_part_there(find_spec):
    """winrt is a namespace of one package per part: the media control part is
    a folder inside it. Looked for on disk, nothing is imported."""
    spec = find_spec("winrt")
    if spec is None:
        return False
    for base in list(spec.submodule_search_locations or ()):
        if os.path.isdir(os.path.join(base, "windows", "media", "control")):
            return True
    return False


def missing_packages(find_spec=None):
    """The Windows function groups whose Python packages are not installed:
    [{"id": "audio"|"media", "packages": [pip names]}], empty when all are
    there. Found with importlib.util.find_spec, which does not import the
    packages (so no COM or WinRT runtime is loaded on the caller's thread).
    `find_spec` is replaced in tests."""
    if find_spec is None:
        import importlib.util
        find_spec = importlib.util.find_spec
    out = []
    for gid, pip_names, modules in WIN_PACKAGES:
        try:
            ok = all(_winrt_part_there(find_spec) if m == "winrt" else find_spec(m) is not None
                     for m in modules)
        except Exception:
            ok = False
        if not ok:
            out.append({"id": gid, "packages": list(pip_names)})
    return out
