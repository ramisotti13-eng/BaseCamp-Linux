"""Where Windows keeps Steam's settings, for core/steam.py.

The registry is the only platform part of reading Steam's files: on Linux
everything is a plain folder. `winreg` in the callers' signatures is for the
tests, a stand-in with OpenKey, QueryValueEx and HKEY_CURRENT_USER.
"""
from core.platform import IS_WINDOWS

KEY = r"Software\Valve\Steam"
#: Where Steam is when the registry does not say.
DEFAULT_ROOT = r"C:\Program Files (x86)\Steam"


def module(winreg=None):
    """The registry module: `winreg` when given, the real one on Windows, else None."""
    if winreg is not None:
        return winreg
    if not IS_WINDOWS:
        return None
    try:
        import winreg as real
        return real
    except ImportError:
        return None


def default_root():
    """Steam's usual folder on Windows, None elsewhere."""
    return DEFAULT_ROOT if IS_WINDOWS else None


def value(reg, name):
    """A value of HKCU\\Software\\Valve\\Steam, or None."""
    try:
        key = reg.OpenKey(reg.HKEY_CURRENT_USER, KEY)
        try:
            return reg.QueryValueEx(key, name)[0]
        finally:
            close = getattr(key, "Close", None)
            if close is not None:
                close()
    except Exception:
        return None
