"""A HID device opened through Windows itself, for devices hidapi opens slowly.

hidapi (0.15) reads the manufacturer and product string of a device when it
opens it on Windows. The DisplayPad does not answer those requests there: each
waits for Windows' 5 s timeout, so one open took 10 s, and hidapi's Python
module holds the interpreter lock meanwhile, so the whole application stood
still for those 10 s, several times at every start. Measured on ren's PC:
open 10.0 s with the Everest Max at 0.0 s; a ticking thread ran once in it.

This class does what hidapi's Windows backend does for the calls this
application makes, and nothing else: CreateFile with overlapped I/O, output
and feature reports padded to the lengths the report descriptor gives, a read
that stays pending across a timeout (as hidapi's does), and the report id 0
taken off a read report. The calls go through ctypes, which lets go of the
interpreter lock while Windows works. Only the devices in SLOW_OPEN take this
way (shared/hid_compat.open_path); the others keep hidapi.
"""
import ctypes
import threading
from ctypes import wintypes as W

from core.platform import IS_WINDOWS

#: (vid, pid) of the devices hidapi opens slowly: the DisplayPad.
SLOW_OPEN = {(0x3282, 0x0009)}

_GENERIC_READ = 0x80000000
_GENERIC_WRITE = 0x40000000
_SHARE_RW = 0x1 | 0x2
_OPEN_EXISTING = 3
_FLAG_OVERLAPPED = 0x40000000
_ERROR_IO_PENDING = 997
_WAIT_OBJECT_0 = 0
_WAIT_TIMEOUT = 0x102
_INFINITE = 0xFFFFFFFF
_HIDP_STATUS_SUCCESS = 0x00110000
_INVALID = ctypes.c_void_p(-1).value


class _OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                ("Offset", W.DWORD), ("OffsetHigh", W.DWORD), ("hEvent", W.HANDLE)]


class _CAPS(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
                ("InputReportByteLength", ctypes.c_ushort),
                ("OutputReportByteLength", ctypes.c_ushort),
                ("FeatureReportByteLength", ctypes.c_ushort),
                ("rest", ctypes.c_ushort * 27)]          # 64 bytes in all


_api = None


def _last_error():
    """Windows' last error of the calling thread (a test replaces this)."""
    return ctypes.get_last_error()


def _load():
    global _api
    if _api is None:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        hid = ctypes.WinDLL("hid", use_last_error=True)
        k32.CreateFileW.restype = W.HANDLE
        k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.c_void_p, W.DWORD,
                                    W.DWORD, W.HANDLE]
        k32.CreateEventW.restype = W.HANDLE
        k32.CreateEventW.argtypes = [ctypes.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR]
        k32.ResetEvent.argtypes = [W.HANDLE]
        k32.CloseHandle.argtypes = [W.HANDLE]
        k32.CancelIoEx.argtypes = [W.HANDLE, ctypes.c_void_p]
        for name in ("ReadFile", "WriteFile"):
            getattr(k32, name).argtypes = [W.HANDLE, ctypes.c_void_p, W.DWORD,
                                           ctypes.POINTER(W.DWORD), ctypes.POINTER(_OVERLAPPED)]
        k32.GetOverlappedResult.argtypes = [W.HANDLE, ctypes.POINTER(_OVERLAPPED),
                                            ctypes.POINTER(W.DWORD), W.BOOL]
        k32.WaitForSingleObject.restype = W.DWORD
        k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
        hid.HidD_GetPreparsedData.argtypes = [W.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
        hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
        hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_CAPS)]
        hid.HidP_GetCaps.restype = ctypes.c_long
        hid.HidD_SetNumInputBuffers.argtypes = [W.HANDLE, W.ULONG]
        hid.HidD_SetFeature.argtypes = [W.HANDLE, ctypes.c_void_p, W.ULONG]
        hid.HidD_GetFeature.argtypes = [W.HANDLE, ctypes.c_void_p, W.ULONG]
        _api = (k32, hid)
    return _api


def wanted(path):
    """Whether shared/hid_compat.open_path should open `path` here."""
    if not IS_WINDOWS:
        return False
    from core.platform import hid_enum_win
    p = path.decode("utf-8", "replace") if isinstance(path, (bytes, bytearray)) else str(path)
    return any(hid_enum_win.matches(p, vid, pid) for vid, pid in SLOW_OPEN)


class WinHidDevice:
    """The part of hidapi's device this application uses: write, read,
    send_feature_report, get_feature_report, nonblocking, close."""

    def __init__(self, path):
        k32, hid = _load()
        p = path.decode("utf-8") if isinstance(path, (bytes, bytearray)) else str(path)
        self._k32, self._hid = k32, hid
        self._lock = threading.Lock()                 # one read at a time, as in hidapi
        h = k32.CreateFileW(p, _GENERIC_READ | _GENERIC_WRITE, _SHARE_RW, None,
                            _OPEN_EXISTING, _FLAG_OVERLAPPED, None)
        if not h or h == _INVALID:
            # A collection Windows keeps for itself (keyboard, mouse) opens only
            # without access rights, as hidapi does it too.
            h = k32.CreateFileW(p, 0, _SHARE_RW, None, _OPEN_EXISTING, _FLAG_OVERLAPPED, None)
        if not h or h == _INVALID:
            raise OSError(_last_error(), "could not open the HID device")
        self._h = h
        try:
            hid.HidD_SetNumInputBuffers(h, 64)
            pp = ctypes.c_void_p()
            if not hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                raise OSError(_last_error(), "could not read the report lengths")
            try:
                caps = _CAPS()
                if hid.HidP_GetCaps(pp, ctypes.byref(caps)) & 0xFFFFFFFF != _HIDP_STATUS_SUCCESS:
                    raise OSError(0, "could not read the report lengths")
            finally:
                hid.HidD_FreePreparsedData(pp)
            self.input_len = caps.InputReportByteLength
            self.output_len = caps.OutputReportByteLength
            self.feature_len = caps.FeatureReportByteLength
            self._read_ol = _OVERLAPPED()
            self._read_ol.hEvent = k32.CreateEventW(None, True, False, None)
            self._write_ol = _OVERLAPPED()
            self._write_ol.hEvent = k32.CreateEventW(None, True, False, None)
            self._read_buf = ctypes.create_string_buffer(max(1, self.input_len))
            self._read_pending = False
            self._nonblocking = False
        except BaseException:
            k32.CloseHandle(h)
            self._h = None
            raise

    # ── reports ─────────────────────────────────────────────────────────────

    def write(self, data):
        """An output report, its id first; padded to the report length as
        hidapi does. Returns the bytes written (the padded length)."""
        k32 = self._k32
        data = bytes(data)
        size = max(len(data), self.output_len)
        buf = ctypes.create_string_buffer(data.ljust(size, b"\0"), size)
        done = W.DWORD(0)
        k32.ResetEvent(self._write_ol.hEvent)
        if not k32.WriteFile(self._h, buf, size, None, ctypes.byref(self._write_ol)):
            if _last_error() != _ERROR_IO_PENDING:
                raise OSError(_last_error(), "HID write failed")
            if k32.WaitForSingleObject(self._write_ol.hEvent, 1000) != _WAIT_OBJECT_0:
                k32.CancelIoEx(self._h, ctypes.byref(self._write_ol))
                k32.GetOverlappedResult(self._h, ctypes.byref(self._write_ol), ctypes.byref(done), True)
                raise OSError(0, "HID write timed out")
        if not k32.GetOverlappedResult(self._h, ctypes.byref(self._write_ol), ctypes.byref(done), False):
            raise OSError(_last_error(), "HID write failed")
        return done.value

    def read(self, size, timeout=None):
        """An input report of at most `size` bytes, b"" when none came within
        `timeout` ms (None or a negative one waits, 0 or nonblocking does not).
        A read that times out stays pending for the next call, as in hidapi;
        report id 0 is taken off the front."""
        if timeout is None or timeout < 0:
            wait = _INFINITE
        else:
            wait = int(timeout)
        if self._nonblocking:
            wait = 0
        k32 = self._k32
        with self._lock:
            got = W.DWORD(0)
            if not self._read_pending:
                ctypes.memset(self._read_buf, 0, len(self._read_buf))
                k32.ResetEvent(self._read_ol.hEvent)
                if k32.ReadFile(self._h, self._read_buf, len(self._read_buf), None,
                                ctypes.byref(self._read_ol)):
                    self._read_pending = True          # done at once: collected below
                elif _last_error() != _ERROR_IO_PENDING:
                    raise OSError(_last_error(), "HID read failed")
                else:
                    self._read_pending = True
            if k32.WaitForSingleObject(self._read_ol.hEvent, wait) != _WAIT_OBJECT_0:
                return b""                             # still pending: the next call collects it
            ok = k32.GetOverlappedResult(self._h, ctypes.byref(self._read_ol), ctypes.byref(got), True)
            self._read_pending = False
            if not ok:
                raise OSError(_last_error(), "HID read failed")
            raw = self._read_buf.raw[:got.value]
        if raw[:1] == b"\0":
            raw = raw[1:]
        return raw[:size]

    def send_feature_report(self, data):
        data = bytes(data)
        size = max(len(data), self.feature_len)
        buf = ctypes.create_string_buffer(data.ljust(size, b"\0"), size)
        if not self._hid.HidD_SetFeature(self._h, buf, size):
            raise OSError(_last_error(), "HID feature write failed")
        return len(data)

    def get_feature_report(self, report_id, size):
        """The feature report, its id first, at most `size` bytes."""
        n = max(int(size), self.feature_len)
        buf = ctypes.create_string_buffer(n)
        buf[0] = int(report_id) & 0xFF
        if not self._hid.HidD_GetFeature(self._h, buf, n):
            raise OSError(_last_error(), "HID feature read failed")
        return buf.raw[:int(size)]

    # ── the rest ────────────────────────────────────────────────────────────

    @property
    def nonblocking(self):
        return self._nonblocking

    @nonblocking.setter
    def nonblocking(self, value):
        self._nonblocking = bool(value)

    def set_nonblocking(self, value):
        self._nonblocking = bool(value)
        return 0

    def close(self):
        h, self._h = self._h, None
        if not h:
            return
        k32 = self._k32
        k32.CancelIoEx(h, None)
        if getattr(self, "_read_pending", False):
            got = W.DWORD(0)
            k32.GetOverlappedResult(h, ctypes.byref(self._read_ol), ctypes.byref(got), True)
            self._read_pending = False
        k32.CloseHandle(h)
        for ol in (self._read_ol, self._write_ol):
            if ol.hEvent:
                k32.CloseHandle(ol.hEvent)
                ol.hEvent = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
