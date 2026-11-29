"""Where the application keeps its files.

The configuration directory keeps the name it has had since 1.x,
"mountain-time-sync", on every OS, so that a configuration copied from one
machine to another is found where the application looks for it:

    Linux    ~/.config/mountain-time-sync
    Windows  %APPDATA%\\mountain-time-sync
"""
import os
import sys

from core import brand
from core.platform import IS_WINDOWS

APP_DIR_NAME = brand.CONFIG_DIR_NAME     # KEEP (core/brand.py)

#: The window icon under resources/: pywebview's Windows window (WinForms) takes only
#: an .ico; elsewhere the PNG.
WINDOW_ICON = "app_icon.ico" if IS_WINDOWS else "app_icon_256.png"


def config_dir(home):
    """The configuration directory for the user whose home is `home`."""
    if IS_WINDOWS:
        base = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        return os.path.join(base, APP_DIR_NAME)
    return os.path.join(home, ".config", APP_DIR_NAME)



def real_config_dir():
    """The configuration directory of the logged-in user as the system knows
    it, not as HOME or APPDATA say (those are what a test changes). None when
    it cannot be told."""
    try:
        if IS_WINDOWS:
            import ctypes
            from ctypes import wintypes

            class _GUID(ctypes.Structure):
                _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                            ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

            # FOLDERID_RoamingAppData {3EB685DB-65F9-4CF6-A03A-E3EF65729F3D}
            rid = _GUID(0x3EB685DB, 0x65F9, 0x4CF6,
                        (ctypes.c_ubyte * 8)(0xA0, 0x3A, 0xE3, 0xEF, 0x65, 0x72, 0x9F, 0x3D))
            out = ctypes.c_wchar_p()
            shell32 = ctypes.WinDLL("shell32")
            ole32 = ctypes.WinDLL("ole32")
            shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(_GUID), wintypes.DWORD,
                                                     wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
            if shell32.SHGetKnownFolderPath(ctypes.byref(rid), 0, None, ctypes.byref(out)) != 0:
                return None
            try:
                return os.path.join(out.value, APP_DIR_NAME)
            finally:
                ole32.CoTaskMemFree(out)
        import pwd
        return os.path.join(pwd.getpwuid(os.getuid()).pw_dir, ".config", APP_DIR_NAME)
    except Exception:
        return None


def refuse_real_profile_in_test(config_dir, argv0=None, environ=None, real=None):
    """Stop a test script (tools/test_*.py) that was started outside the test
    runners and is about to use the user's real configuration directory.

    tools/run_tests.ps1 and tools/run_tests.sh set BASECAMP_TEST_RUNNER and
    give every test a profile of its own; a test run by hand without one wrote
    into the real profile twice (2026-11-28). A test that gives itself its own
    HOME/APPDATA before importing passes, because its directory is not the
    real one."""
    env = os.environ if environ is None else environ
    name = os.path.basename(argv0 if argv0 is not None else (sys.argv[0] if sys.argv else ""))
    if not (name.startswith("test_") and name.endswith(".py")) or env.get("BASECAMP_TEST_RUNNER"):
        return
    real = real_config_dir() if real is None else real
    if real and os.path.normcase(os.path.abspath(config_dir)) == os.path.normcase(os.path.abspath(real)):
        raise SystemExit("%s would use the real configuration directory %s: run tests through "
                         "tools/run_tests.ps1 or tools/run_tests.sh" % (name, config_dir))

def runtime_dir():
    r"""A per-user directory for short-lived files that need not survive a
    reboot, or None where there is none we can trust.

    On Linux that is $XDG_RUNTIME_DIR, which is memory; config.py checks its
    ownership before using it. On Windows it is %LOCALAPPDATA%\BaseCamp (the
    user's own profile, not memory, and never roamed), created here; None
    when LOCALAPPDATA is missing or the folder cannot be made.
    """
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA", "")
        if not base or not os.path.isabs(base):
            return None
        path = os.path.join(base, brand.WIN_RUNTIME_DIR)     # KEEP (core/brand.py)
        try:
            os.makedirs(path, exist_ok=True)
        except OSError:
            return None
        return path
    run = os.environ.get("XDG_RUNTIME_DIR", "")
    return run if run and os.path.isabs(run) else None


def usable_runtime_dir(real_uid=None):
    """runtime_dir() when this process may keep files in it, else None.

    On POSIX the directory must belong to the user running us, be writable,
    and not be root's while the files are meant for another user (sudo, with
    `real_uid` the invoking user). On Windows the folder is in the user's own
    profile, so it only has to be writable.
    """
    run = runtime_dir()
    if not run or not os.path.isdir(run):
        return None
    if IS_WINDOWS:
        return run if os.access(run, os.W_OK) else None
    try:
        if (os.stat(run).st_uid == os.geteuid()
                and os.access(run, os.W_OK | os.X_OK)
                and not (os.geteuid() == 0 and real_uid not in (None, 0))):
            return run
    except OSError:
        pass
    return None
