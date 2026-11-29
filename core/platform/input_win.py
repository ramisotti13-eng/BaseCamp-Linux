"""Keys, text and the mouse on Windows: SendInput through ctypes.

input.InputInjector's Windows counterpart. SendInputInjector builds INPUT
records for the shared key vocabulary (input.KEY_CHOICES) and hands them to
one `send(inputs)` callable. An input is a plain tuple, so a test can read
what would have been sent without touching the desktop:

    ("key", vk, flags)                     keyboard, flags are KEYEVENTF_*
    ("unicode", code_unit, flags)          a UTF-16 code unit typed as text
    ("mouse", dx, dy, data, flags)         flags are MOUSEEVENTF_*

Every Win32 call (SendInput, GetSystemMetrics, GetCursorPos, GetKeyState)
goes through one _Win32 object, made on first use; a test hands in a stand-in
(SendInputInjector(api=...), lock_state(kind, api=...)) and nothing real is
called. Keys are sent by virtual-key code for the US layout's names; text goes
through KEYEVENTF_UNICODE, so it does not depend on the keyboard layout.

Like the Linux injectors, the methods are fire and forget: a key name that is
not in the vocabulary is logged and skipped (vk_for raises ValueError for
callers that want to know).
"""
import logging
import os
import time

from core.platform.input import InputInjector

log = logging.getLogger("basecamp.core.platform.input_win")

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000
XBUTTON1, XBUTTON2 = 1, 2
WHEEL_DELTA = 120

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79

VK_RETURN = 0x0D
VK_TAB = 0x09
VK_CAPITAL = 0x14
VK_NUMLOCK = 0x90

#: Friendly key name (input.KEY_CHOICES and KEY_MAP) -> virtual-key code.
VK = {
    "ctrl": 0xA2, "ctrl_r": 0xA3, "shift": 0xA0, "shift_r": 0xA1,
    "alt": 0xA4, "alt_r": 0xA5, "win": 0x5B, "super": 0x5B,
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
    "space": 0x20, "backspace": 0x08, "delete": 0x2E,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "insert": 0x2D, "print": 0x2C, "pause": 0x13, "menu": 0x5D,
    "capslock": 0x14, "numlock": 0x90, "scrolllock": 0x91,
    "media_play": 0xB3, "media_next": 0xB0, "media_prev": 0xB1,
    "volume_up": 0xAF, "volume_down": 0xAE, "volume_mute": 0xAD,
    # Punctuation is the US layout's VK_OEM_* (the key's place, not its character).
    "minus": 0xBD, "equal": 0xBB, "bracketleft": 0xDB, "bracketright": 0xDD,
    "backslash": 0xDC, "semicolon": 0xBA, "apostrophe": 0xDE, "grave": 0xC0,
    "comma": 0xBC, "period": 0xBE, "slash": 0xBF,
    # The number pad (not in KEY_CHOICES; a macro file may name them).
    "kp_multiply": 0x6A, "kp_add": 0x6B, "kp_subtract": 0x6D,
    "kp_decimal": 0x6E, "kp_divide": 0x6F,
}
for _i in range(1, 25):
    VK["f%d" % _i] = 0x6F + _i
for _i in range(10):
    VK[str(_i)] = 0x30 + _i
    VK["kp%d" % _i] = 0x60 + _i
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK[_c] = ord(_c.upper())

#: Keys that need KEYEVENTF_EXTENDEDKEY (the grey keys, right-hand modifiers,
#: Win keys, Num Lock, number pad divide).
EXTENDED = frozenset((0xA3, 0xA5, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
                      0x2C, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0x6F, 0x90))

#: input.MOUSE_CLICK_BUTTONS name -> (down flag, up flag, mouseData).
_BUTTONS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, 0),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP, 0),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP, 0),
    "back": (MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP, XBUTTON1),
    "forward": (MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP, XBUTTON2),
}

#: Seconds between two typed characters (the Linux tools wait 12 ms).
TYPE_DELAY_S = 0.004


def vk_for(name):
    """The virtual-key code of a friendly key name. ValueError for a name the
    vocabulary does not have."""
    vk = VK.get(str(name).strip().lower())
    if vk is None:
        raise ValueError("unknown key name: %r" % (name,))
    return vk


def key_input(vk, up=False):
    """The input tuple of one key event."""
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED:
        flags |= KEYEVENTF_EXTENDEDKEY
    return ("key", vk, flags)


def unicode_inputs(text):
    """Inputs that type `text`: UTF-16 code units (a character above U+FFFF is
    a surrogate pair), each pressed and released; "\\n" is Enter, "\\t" is Tab,
    "\\r" is dropped (a "\\r\\n" pair is one Enter)."""
    out = []
    for ch in text:
        if ch == "\r":
            continue
        if ch == "\n":
            out += [key_input(VK_RETURN), key_input(VK_RETURN, up=True)]
        elif ch == "\t":
            out += [key_input(VK_TAB), key_input(VK_TAB, up=True)]
        else:
            data = ch.encode("utf-16-le", errors="replace")
            for i in range(0, len(data), 2):
                unit = data[i] | (data[i + 1] << 8)
                out.append(("unicode", unit, KEYEVENTF_UNICODE))
                out.append(("unicode", unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    return out


class SendInputInjector(InputInjector):
    """input.InputInjector on SendInput; `api` is the Win32 stand-in of a test."""
    name = "sendinput"

    def __init__(self, api=None, sleep=time.sleep):
        self._api = api
        self._sleep = sleep

    @property
    def api(self):
        if self._api is None:
            self._api = _shared_api()
        return self._api

    def _send(self, inputs):
        if inputs:
            self.api.send(inputs)

    # ── Keys ──

    def key_combo(self, combo):
        try:
            vks = [vk_for(k) for k in combo.split("+")]
        except ValueError as e:
            log.warning("key combo %r skipped: %s", combo, e)
            return
        self._send([key_input(v) for v in vks] + [key_input(v, up=True) for v in reversed(vks)])

    def key(self, action, key):
        try:
            vk = vk_for(key)
        except ValueError as e:
            log.warning("key %r skipped: %s", key, e)
            return
        if action == "key_down":
            self._send([key_input(vk)])
        elif action == "key_up":
            self._send([key_input(vk, up=True)])
        else:
            self._send([key_input(vk), key_input(vk, up=True)])

    def type_text(self, text):
        inputs = unicode_inputs(text or "")
        # One press and release per call, so a slow program sees the
        # characters in order.
        for i in range(0, len(inputs), 2):
            if i and self._sleep:
                self._sleep(TYPE_DELAY_S)
            self._send(inputs[i:i + 2])

    # ── Mouse ──

    def mouse_click(self, button):
        down, up, data = _BUTTONS.get(str(button).lower().strip(), _BUTTONS["left"])
        self._send([("mouse", 0, 0, data, down), ("mouse", 0, 0, data, up)])

    def mouse_move(self, x, y):
        """Absolute move in virtual-desktop pixels (all monitors)."""
        try:
            x, y = int(float(x)), int(float(y))
        except (TypeError, ValueError):
            return
        left, top, width, height = self.api.metrics()
        self._send([("mouse", _normalise(x - left, width), _normalise(y - top, height), 0,
                     MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK)])

    def mouse_scroll(self, direction, count):
        delta = WHEEL_DELTA if direction == "up" else -WHEEL_DELTA
        self._send([("mouse", 0, 0, delta, MOUSEEVENTF_WHEEL)] * max(int(count), 0))


def _normalise(offset, size):
    """A pixel offset in a span of `size` pixels as 0..65535 (what absolute
    mouse input takes), rounded to the pixel's middle."""
    if size <= 1:
        return 0
    return max(0, min(65535, (offset * 65536 + 32768) // size))


# ── Lock keys and the cursor ─────────────────────────────────────────────────

_LOCK_VK = {"caps_lock": VK_CAPITAL, "num_lock": VK_NUMLOCK}


def lock_state(kind, api=None):
    """True when Caps Lock / Num Lock ("caps_lock", "num_lock") is on (the low
    bit of GetKeyState), None for another kind or when the call fails."""
    vk = _LOCK_VK.get(kind)
    if vk is None:
        return None
    try:
        return bool((api or _shared_api()).key_state(vk) & 1)
    except Exception:
        log.debug("GetKeyState failed", exc_info=True)
        return None


def cursor_pos(api=None):
    """(x, y) of the mouse in virtual-desktop pixels, or None."""
    try:
        return (api or _shared_api()).cursor()
    except Exception:
        log.debug("GetCursorPos failed", exc_info=True)
        return None


def available():
    """True when user32's SendInput can be loaded (always on Windows)."""
    try:
        _shared_api()
        return True
    except Exception:
        return False


_API = None


def _shared_api():
    global _API
    if _API is None:
        _API = _Win32()
    return _API


# ── The real Win32 calls ─────────────────────────────────────────────────────

class _Win32:
    """user32 through ctypes. Only made where it is used for real."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._ct = ctypes
        ulong_ptr = ctypes.c_size_t

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                        ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ulong_ptr)]

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ulong_ptr)]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                        ("wParamH", wintypes.WORD)]

        class _U(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

        class INPUT(ctypes.Structure):
            _anonymous_ = ("u",)
            _fields_ = [("type", wintypes.DWORD), ("u", _U)]

        self._INPUT, self._MI, self._KI = INPUT, MOUSEINPUT, KEYBDINPUT
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
        u.SendInput.restype = wintypes.UINT
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        u.GetSystemMetrics.restype = ctypes.c_int
        u.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        u.GetCursorPos.restype = wintypes.BOOL
        u.GetKeyState.argtypes = [ctypes.c_int]
        u.GetKeyState.restype = ctypes.c_short
        self._u = u
        self._POINT = wintypes.POINT

    def send(self, inputs):
        if os.environ.get("BASECAMP_BLOCK_INPUT") or os.environ.get("BASECAMP_TEST_NO_DESKTOP"):
            # The test runner sets these: a test that forgot its stand-in must
            # not type, click or move anything on the real desktop.
            log.warning("input blocked (test run): %d inputs dropped", len(inputs))
            return len(inputs)
        ct = self._ct
        arr = (self._INPUT * len(inputs))()
        for rec, item in zip(arr, inputs):
            kind = item[0]
            if kind == "mouse":
                rec.type = 0
                rec.mi = self._MI(item[1], item[2], item[3] & 0xFFFFFFFF, item[4], 0, 0)
            elif kind == "unicode":
                rec.type = 1
                rec.ki = self._KI(0, item[1], item[2], 0, 0)
            else:
                rec.type = 1
                rec.ki = self._KI(item[1], 0, item[2], 0, 0)
        sent = self._u.SendInput(len(inputs), arr, ct.sizeof(self._INPUT))
        if sent != len(inputs):
            log.warning("SendInput took %d of %d inputs (error %d)", sent, len(inputs),
                        ct.get_last_error())
        return sent

    def metrics(self):
        g = self._u.GetSystemMetrics
        return (g(SM_XVIRTUALSCREEN), g(SM_YVIRTUALSCREEN),
                g(SM_CXVIRTUALSCREEN), g(SM_CYVIRTUALSCREEN))

    def cursor(self):
        pt = self._POINT()
        if not self._u.GetCursorPos(self._ct.byref(pt)):
            return None
        return pt.x, pt.y

    def key_state(self, vk):
        return self._u.GetKeyState(vk)
