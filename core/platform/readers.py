"""Which reader a service uses for input the devices send outside our protocol:
the Everest Max's F13-F24 software trigger and the Makalu's DPI button report.

Linux reads both from device nodes (/dev/input, hidraw); Windows hears the
F-keys through Raw Input and reads the mouse's report through hidapi.
"""
from core.platform import IS_WINDOWS


def key_trigger_factory():
    """The KeyTrigger class (core/devices/everest_max/keytrigger.py) of this system."""
    if IS_WINDOWS:
        from core.platform.keytrigger_win import RawInputTrigger
        return RawInputTrigger
    from core.devices.everest_max.keytrigger import EvdevTrigger
    return EvdevTrigger


def dpi_watch_factory():
    """The DPI watcher class (core/devices/makalu/dpi_watch.py) of this system:
    called as factory(on_level)."""
    if IS_WINDOWS:
        from core.platform.dpi_watch_win import HidDpiWatcher
        return HidDpiWatcher
    from core.devices.makalu.dpi_watch import DpiWatcher
    return DpiWatcher
