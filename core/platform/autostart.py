"""Starting the application with the user's session.

    is_enabled(desktop_file)            is there an entry (that is not switched off)
    command(desktop_file)               the command line the entry starts, or None
    enable(desktop_file, command)       write the entry
    disable(desktop_file)               remove it
    migrate(desktop_file)               carry an entry of the former name over

Linux: the XDG autostart desktop entry `desktop_file`
(~/.config/autostart/basecamp-linux.desktop, shared.config.AUTOSTART_FILE),
the file 3.x wrote. Windows: the value RUN_VALUE under
HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run with the command line;
`desktop_file` is not used there. The caller builds the command line
(shared.config._autostart_exec: the frozen program or python with the entry,
plus --minimized).

Windows lets the user switch an entry off in Task Manager (Startup apps)
without removing it: Explorer\\StartupApproved\\Run then holds a value of the
same name whose first byte is odd. Such an entry counts as off here, and
enable() and disable() remove that mark, so switching it on in the
application really switches it on.

The product was called BaseCamp Linux up to 4.0 (core/brand.py). An entry it
wrote keeps working: on Windows a Run value of a former name
(FORMER_RUN_VALUES) counts as the entry, and migrate(), called once at start
(SettingsService.start), moves it to RUN_VALUE together with Task Manager's
on/off mark; enable() and disable() clear the former values too. On Linux the
desktop file keeps its name (brand.LINUX_DESKTOP_ID), and migrate() only
changes its visible Name= from the former name.

A test never touches the real registry: under BASECAMP_TEST_NO_DESKTOP the
real winreg is refused (writes raise RegistryRefused, reads find nothing). A
test sets WINREG to a stand-in, and FORCE_RUN_KEY to take the Windows path
on Linux.
"""
import os

from core import brand
from core.platform import IS_WINDOWS

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
#: The name of the Run value (the product name, shown in Task Manager).
RUN_VALUE = brand.WIN_RUN_VALUE
#: Run value names of earlier versions, moved to RUN_VALUE by migrate().
FORMER_RUN_VALUES = brand.FORMER_WIN_RUN_VALUES

#: A stand-in for the winreg module (tests). None: the real one.
WINREG = None
#: Use the Run value where it is not Windows (tests, with WINREG set).
FORCE_RUN_KEY = False


class RegistryRefused(RuntimeError):
    """The real registry is not written in a test (BASECAMP_TEST_NO_DESKTOP)."""


def _use_run_key():
    return FORCE_RUN_KEY or IS_WINDOWS


def _winreg(writing):
    """The winreg module to use, or None when a read must not look (a test
    without a stand-in). A write in that case raises RegistryRefused."""
    if WINREG is not None:
        return WINREG
    if os.environ.get("BASECAMP_TEST_NO_DESKTOP"):
        if writing:
            raise RegistryRefused("the real registry is not written in a test")
        return None
    import winreg
    return winreg


# ── The API ────────────────────────────────────────────────────────────────

def is_enabled(desktop_file):
    if not _use_run_key():
        return os.path.exists(desktop_file)
    reg = _winreg(False)
    if reg is None:
        return False
    return _run_value(reg) is not None and not _switched_off(reg)


def command(desktop_file):
    """The command line of the entry, or None when there is none."""
    if not _use_run_key():
        try:
            with open(desktop_file, encoding="utf-8") as f:
                for line in f:
                    if line.startswith("Exec="):
                        return line[len("Exec="):].rstrip("\n")
        except OSError:
            return None
        return None
    reg = _winreg(False)
    if reg is None:
        return None
    return _run_value(reg)


def enable(desktop_file, command_line):
    if not _use_run_key():
        os.makedirs(os.path.dirname(desktop_file), exist_ok=True)
        with open(desktop_file, "w") as f:
            f.write(desktop_entry(command_line))
        return
    reg = _winreg(True)
    with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
        reg.SetValueEx(key, RUN_VALUE, 0, reg.REG_SZ, command_line)
    _clear_switch(reg, RUN_VALUE)
    _drop_former(reg)


def disable(desktop_file):
    if not _use_run_key():
        try:
            os.remove(desktop_file)
        except FileNotFoundError:
            pass
        return
    reg = _winreg(True)
    _delete_value(reg, RUN_KEY, RUN_VALUE)
    _clear_switch(reg, RUN_VALUE)
    _drop_former(reg)


def migrate(desktop_file):
    """Carry an entry an earlier version wrote over to the current name.
    True when something changed.

    Windows: a Run value of a former name becomes RUN_VALUE with the same
    command line, and Task Manager's on/off mark goes with it, so an entry
    the user switched off stays off. When RUN_VALUE is there already, the
    former values are only removed (both would start the application).
    Linux: the desktop file keeps its name; a visible Name= of the former
    name becomes the current one, every other line stays as it is.

    In a test without a stand-in registry nothing is read, so nothing is
    written either."""
    if not _use_run_key():
        try:
            with open(desktop_file, encoding="utf-8") as f:
                lines = f.read().split("\n")
        except OSError:
            return False
        # A former name, or the other system's (a Linux test build of 4.1 wrote "Alpenglow").
        olds = {"Name=" + n for n in (brand.FORMER_NAME, brand.WINDOWS_NAME) if n != brand.NAME}
        if not olds.intersection(lines):
            return False
        lines = [("Name=" + brand.NAME) if ln in olds else ln for ln in lines]
        with open(desktop_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return True
    reg = _winreg(False)
    if reg is None:
        return False
    if _query(reg, RUN_KEY, RUN_VALUE) is not None:
        return _drop_former(reg)
    for name in FORMER_RUN_VALUES:
        value = _query(reg, RUN_KEY, name)
        if value is None:
            continue
        mark = _query(reg, APPROVED_KEY, name)
        with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
            reg.SetValueEx(key, RUN_VALUE, 0, reg.REG_SZ, value)
        if isinstance(mark, (bytes, bytearray)):
            with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, APPROVED_KEY, 0,
                                 reg.KEY_SET_VALUE) as key:
                reg.SetValueEx(key, RUN_VALUE, 0, reg.REG_BINARY, bytes(mark))
        _drop_former(reg)
        return True
    return False


def desktop_entry(command_line):
    """The Linux desktop entry starting `command_line`."""
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={brand.NAME}\n"
            f"Comment={brand.SUBTITLE}\n"
            f"Exec={command_line}\n"
            f"Icon={brand.LINUX_DESKTOP_ID}\n"
            "Hidden=false\n"
            "NoDisplay=false\n"
            "X-GNOME-Autostart-enabled=true\n")


# ── The registry ───────────────────────────────────────────────────────────

def _query(reg, path, name):
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, path, 0, reg.KEY_READ) as key:
            return reg.QueryValueEx(key, name)[0]
    except FileNotFoundError:
        return None


def _entry_name(reg):
    """The name of the Run value that is the entry: RUN_VALUE, else one of a
    former name (an entry not migrated yet still starts the application),
    else None."""
    for name in (RUN_VALUE,) + tuple(FORMER_RUN_VALUES):
        value = _query(reg, RUN_KEY, name)
        if isinstance(value, str) and value.strip():
            return name
    return None


def _run_value(reg):
    name = _entry_name(reg)
    return None if name is None else _query(reg, RUN_KEY, name)


def _switched_off(reg):
    """Task Manager's "Disabled": the first byte of the StartupApproved
    value is odd (3 disabled, 2 enabled)."""
    mark = _query(reg, APPROVED_KEY, _entry_name(reg) or RUN_VALUE)
    return isinstance(mark, (bytes, bytearray)) and len(mark) > 0 and bool(mark[0] & 1)


def _clear_switch(reg, name):
    _delete_value(reg, APPROVED_KEY, name)


def _drop_former(reg):
    """Remove the Run values of former names and their marks. True when one
    was there."""
    found = False
    for name in FORMER_RUN_VALUES:
        if _query(reg, RUN_KEY, name) is not None:
            found = True
            _delete_value(reg, RUN_KEY, name)
        _clear_switch(reg, name)
    return found


def _delete_value(reg, path, name):
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, path, 0, reg.KEY_SET_VALUE) as key:
            reg.DeleteValue(key, name)
    except FileNotFoundError:
        pass
