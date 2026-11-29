"""Operating-system seams of the core.

Everything that differs between Linux and Windows goes through a module in
here, so that the rest of the core reads the same on both. A module in this
package imports OS-specific modules (pwd, winreg, ...) inside the functions
that need them, never at the top, so the package imports everywhere.
"""
import sys

IS_LINUX = sys.platform.startswith("linux")
IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

#: What a program file's name ends in: the frozen helpers beside the frozen
#: application are basecamp-controller.exe etc. on Windows (core/runtime.py
#: helper_program).
EXE_SUFFIX = ".exe" if IS_WINDOWS else ""

#: subprocess creation flags (Windows).
CREATE_NEW_CONSOLE = 0x00000010
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008


def child_flags(flags, has_console):
    """The creation flags a child process gets on Windows. A program without a
    console of its own (the windowed Alpenglow.exe and its helpers) would give
    every console child (nvidia-smi, powershell, cmd...) a console window that
    flashes up and closes, every time it runs. Without a console of our own,
    a child gets CREATE_NO_WINDOW unless the caller asked for a console or a
    detached process itself."""
    flags = int(flags or 0)
    if has_console or flags & (CREATE_NEW_CONSOLE | DETACHED_PROCESS | CREATE_NO_WINDOW):
        return flags
    return flags | CREATE_NO_WINDOW


def _hide_child_consoles():
    """Windows: make child_flags() the default of every subprocess.Popen in
    this process (subprocess.run and friends go through Popen)."""
    import ctypes
    import subprocess

    if getattr(subprocess.Popen, "_alpenglow_no_window", False):
        return
    original = subprocess.Popen.__init__
    console = ctypes.WinDLL("kernel32").GetConsoleWindow

    def __init__(self, *args, **kwargs):
        if len(args) < 14:      # args[13] would be creationflags given by position
            kwargs["creationflags"] = child_flags(kwargs.get("creationflags", 0),
                                                  bool(console()))
        original(self, *args, **kwargs)

    subprocess.Popen.__init__ = __init__
    subprocess.Popen._alpenglow_no_window = True


if IS_WINDOWS:
    try:
        _hide_child_consoles()
    except Exception:
        pass
