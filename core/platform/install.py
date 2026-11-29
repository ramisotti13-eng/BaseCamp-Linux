"""How this copy of the application was installed, and how it restarts itself.

Linux specifics of the update flow: the AppImage and the distro packages, the
source overlay under ~/.local/share, and the re-exec of the AppImage. Moved
out of gui.py without changes in behaviour.

Windows: the frozen build is "windows-installer" when Inno Setup's
uninstaller lies beside the program and "windows-portable" otherwise; a start
from source is "source". The installer kind is updated by running the new
setup silently (start_setup): the setup asks the running application to quit
through the control channel, replaces the files and starts it again.
"""
import os
import re
import subprocess
import sys

from core import brand
from core.platform import DETACHED_PROCESS, IS_WINDOWS

#: The install kinds of the frozen Windows build.
WINDOWS_INSTALLER = "windows-installer"
WINDOWS_PORTABLE = "windows-portable"
WINDOWS_KINDS = (WINDOWS_INSTALLER, WINDOWS_PORTABLE)

#: Inno Setup's uninstaller in the program folder: unins000.exe, or the next
#: free number when a folder holds more than one installation's.
_INNO_UNINSTALLER = re.compile(r"^unins\d{3}\.exe$", re.IGNORECASE)

#: The switches of a silent setup (packaging/windows/alpenglow.iss): no
#: wizard, no message boxes, no reboot; the setup starts the program again.
SETUP_SWITCHES = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")

#: subprocess creation flag: the setup does not get our Ctrl+C / Ctrl+Break.
CREATE_NEW_PROCESS_GROUP = 0x00000200


def detect_install_type(environ=None, exists=os.path.exists, run=subprocess.run,
                        windows=None, frozen=None, executable=None, listdir=os.listdir):
    """Return one of 'appimage' | 'arch' | 'debian' | 'windows-installer' |
    'windows-portable' | 'source'.
    Picked at runtime so the same code works across all packaging formats.
    `windows`, `frozen`, `executable` and `listdir` are for tests (default:
    this system, sys.frozen, sys.executable, os.listdir)."""
    env = os.environ if environ is None else environ
    # Only an AppImage's runtime sets APPIMAGE (on Linux); checked first on
    # every system, so a test can pretend to be one anywhere.
    if env.get("APPIMAGE"):
        return "appimage"
    if IS_WINDOWS if windows is None else windows:
        return windows_install_type(frozen, executable, listdir)
    # AUR builds install a binary at /usr/bin/basecamp-linux, but Arch users
    # could also be running from source. Check the pacman db for our package.
    if exists("/etc/arch-release"):
        try:
            r = run(["pacman", "-Q", "basecamp-linux"],
                    capture_output=True, timeout=2)
            if r.returncode == 0:
                return "arch"
        except Exception:
            pass
    if exists("/etc/debian_version"):
        try:
            r = run(["dpkg", "-s", "basecamp-linux"],
                    capture_output=True, timeout=2)
            if r.returncode == 0:
                return "debian"
        except Exception:
            pass
    return "source"


def windows_install_type(frozen=None, executable=None, listdir=os.listdir):
    """'windows-installer' when the frozen program has Inno Setup's
    uninstaller beside it, 'windows-portable' for any other frozen build,
    'source' when not frozen."""
    if frozen is None:
        frozen = getattr(sys, "frozen", False)
    if not frozen:
        return "source"
    folder = os.path.dirname(os.path.abspath(executable or sys.executable))
    try:
        names = listdir(folder)
    except OSError:
        names = []
    if any(_INNO_UNINSTALLER.match(n) for n in names):
        return WINDOWS_INSTALLER
    return WINDOWS_PORTABLE


def is_windows_kind(install_type):
    return install_type in WINDOWS_KINDS


def can_replace_itself(environ=None, isfile=os.path.isfile, windows=None,
                       frozen=None, executable=None, listdir=os.listdir):
    """True when this copy can install an update of itself: an AppImage that
    exists, or the Windows installer kind (through the new setup). The
    others are updated by their package manager, git or by hand."""
    env = os.environ if environ is None else environ
    appimg = env.get("APPIMAGE", "")
    if appimg:
        return isfile(appimg)
    if IS_WINDOWS if windows is None else windows:
        return windows_install_type(frozen, executable, listdir) == WINDOWS_INSTALLER
    return False


def appimage_variant(appimage_path, read_os_release=None):
    """'debian' or 'fedora': which AppImage build suits this machine.

    The file name of the running AppImage wins if it explicitly says
    -debian/-fedora (the user picked it on download); otherwise
    /etc/os-release decides: ID, then each word of ID_LIKE (a quoted list on
    most systems, ID_LIKE="ubuntu debian"), read as the system check reads
    it (core/platform/osrelease.py). Debian-family glibc is older than
    Fedora's, so the wrong variant fails to start with cryptic ld errors.
    """
    base = os.path.basename(appimage_path or "").lower()
    if "debian" in base:
        return "debian"
    if "fedora" in base:
        return "fedora"
    from core.platform.osrelease import family_of, parse_os_release
    try:
        if read_os_release is None:
            with open("/etc/os-release") as f:
                text = f.read()
        else:
            text = read_os_release()
        if family_of(parse_os_release(text)) == "debian":
            return "debian"
    except OSError:
        pass
    return "fedora"


def overlay_root(home):
    """Where the source overlay of an updated AppImage lives."""
    return os.path.join(home, ".local", "share", "basecamp-linux")


def download_cache(home, name):
    return os.path.join(home, ".cache", name)


def setup_download_dir(home):
    r"""Where the Windows updater puts the downloaded setup: a folder of its
    own in the user's temp folder (%USERPROFILE%\AppData\Local\Temp)."""
    return os.path.join(home, "AppData", "Local", "Temp", brand.NAME + "-update")


def start_setup(path, run=None):
    """Start the downloaded setup `path` silently and detached, so it outlives
    this process: the setup asks the running application to quit (the
    control channel's quit, as the tray does), replaces its files and starts
    it again (packaging/windows/alpenglow.iss). Raises when the setup cannot
    be started. `run` (subprocess.Popen) is for tests."""
    from core.platform.launcher import clean_child_env
    if run is None and os.environ.get("BASECAMP_TEST_RUNNER"):
        # tools/run_tests.* set it: a test never starts a real setup.
        raise RuntimeError("no real setup is started in a test")
    kwargs = {"close_fds": True}
    if IS_WINDOWS:
        kwargs["creationflags"] = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    (run or subprocess.Popen)([path] + list(SETUP_SWITCHES), env=clean_child_env(),
                              cwd=os.path.dirname(path) or None, **kwargs)


def restart_self(appimage, env, execve=os.execve, popen=subprocess.Popen):
    """Start the (now updated) program again with environment `env`.

    Replaces the process when it can (the AppImage); otherwise starts a new
    one and returns, and the caller closes the old window.
    """
    try:
        if appimage and os.path.isfile(appimage):
            execve(appimage, [appimage], env)
    except Exception:
        pass
    try:
        popen([appimage] if appimage else [sys.executable, entry_script()], env=env)
    except Exception:
        pass


def entry_script():
    """gui.py of this tree: what a start from source runs (a bare
    sys.executable would start an interactive Python)."""
    return os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "gui.py")
