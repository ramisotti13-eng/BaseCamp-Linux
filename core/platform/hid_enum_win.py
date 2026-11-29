r"""HID enumeration on Windows without asking the devices anything.

hidapi's hid_enumerate reads the manufacturer and product string of every
interface that matches the VID:PID it is given. Those are control transfers to
the device, and a DisplayPad that is busy with panel data (an upload, a
fullscreen GIF) does not answer them: each read waits for its 5 s timeout, two
strings on six collections made one enumerate take a minute. Device scans and
opens went through it, so the whole application stood still while a GIF ran.

What the callers use is known to Windows without the device: the interface
paths (cfgmgr32, as hidapi lists them), VID, PID and version (HidD_GetAttributes)
and the top-level usage (HidD_GetPreparsedData + HidP_GetCaps, the parsed report
descriptor the HID driver keeps). This module returns hidapi's dictionaries with
those and empty strings.

The interface number comes from the path's "&MI_xx" (-1 without one). The
paths are the ones hidapi itself hands out and opens (a keyboard collection's
"\KBD" included, which Windows' list already carries).
"""
import ctypes
import re

from core.platform import IS_WINDOWS

#: shared/hid_compat.enumerate asks this module instead of the installed hidapi.
USED = IS_WINDOWS

_GUID_HID = "{4D1E55B2-F16F-11CF-88CB-001111000030}"
_PRESENT = 0x0                      # CM_GET_DEVICE_INTERFACE_LIST_PRESENT
_CR_SUCCESS = 0
_HIDP_STATUS_SUCCESS = 0x00110000
_SHARE_RW = 0x1 | 0x2
_OPEN_EXISTING = 3
_MI = re.compile(r"&MI_([0-9A-F]{2})", re.I)
_IDS = re.compile(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", re.I)


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]


class _ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", ctypes.c_ulong), ("VendorID", ctypes.c_ushort),
                ("ProductID", ctypes.c_ushort), ("VersionNumber", ctypes.c_ushort)]


class _CAPS(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
                ("rest", ctypes.c_ushort * 30)]          # 64 bytes in all


_api = None


def _load():
    global _api
    if _api is None:
        from ctypes import wintypes as W
        cfg = ctypes.WinDLL("cfgmgr32")
        hid = ctypes.WinDLL("hid")
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        cfg.CM_Get_Device_Interface_List_SizeW.argtypes = [
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(_GUID), W.LPCWSTR, ctypes.c_ulong]
        cfg.CM_Get_Device_Interface_ListW.argtypes = [
            ctypes.POINTER(_GUID), W.LPCWSTR, ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong]
        k32.CreateFileW.restype = W.HANDLE
        k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.c_void_p, W.DWORD,
                                    W.DWORD, W.HANDLE]
        k32.CloseHandle.argtypes = [W.HANDLE]
        hid.HidD_GetAttributes.argtypes = [W.HANDLE, ctypes.POINTER(_ATTRIBUTES)]
        hid.HidD_GetPreparsedData.argtypes = [W.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
        hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
        hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_CAPS)]
        hid.HidP_GetCaps.restype = ctypes.c_long
        ole = ctypes.WinDLL("ole32")
        guid = _GUID()
        ole.CLSIDFromString(ctypes.c_wchar_p(_GUID_HID), ctypes.byref(guid))
        _api = (cfg, hid, k32, guid)
    return _api


def interface_paths():
    """The paths of the present HID interfaces, as Windows lists them."""
    cfg, _hid, _k32, guid = _load()
    for _ in range(3):                         # the list can grow between the two calls
        size = ctypes.c_ulong(0)
        if cfg.CM_Get_Device_Interface_List_SizeW(ctypes.byref(size), ctypes.byref(guid),
                                                  None, _PRESENT) != _CR_SUCCESS:
            return []
        buf = ctypes.create_unicode_buffer(size.value + 1)
        if cfg.CM_Get_Device_Interface_ListW(ctypes.byref(guid), None, buf, size.value,
                                             _PRESENT) == _CR_SUCCESS:
            return [p for p in buf[:size.value].split("\0") if p]
    return []


def matches(path, vid, pid):
    """Whether an interface path names this VID:PID (0 = any)."""
    m = _IDS.search(path)
    if not m:
        return False
    return (not vid or int(m.group(1), 16) == vid) and (not pid or int(m.group(2), 16) == pid)


def interface_number(path):
    m = _MI.search(path)
    return int(m.group(1), 16) if m else -1


def _info(path):
    """hidapi's dictionary for one interface, or None when it cannot be read."""
    _cfg, hid, k32, _guid = _load()
    handle = k32.CreateFileW(path, 0, _SHARE_RW, None, _OPEN_EXISTING, 0, None)
    if not handle or handle == ctypes.c_void_p(-1).value:
        return None
    try:
        attrs = _ATTRIBUTES()
        attrs.Size = ctypes.sizeof(_ATTRIBUTES)
        if not hid.HidD_GetAttributes(handle, ctypes.byref(attrs)):
            return None
        usage_page = usage = 0
        pp = ctypes.c_void_p()
        if hid.HidD_GetPreparsedData(handle, ctypes.byref(pp)):
            try:
                caps = _CAPS()
                if hid.HidP_GetCaps(pp, ctypes.byref(caps)) & 0xFFFFFFFF == _HIDP_STATUS_SUCCESS:
                    usage_page, usage = caps.UsagePage, caps.Usage
            finally:
                hid.HidD_FreePreparsedData(pp)
    finally:
        k32.CloseHandle(handle)
    return {"path": path.encode("utf-8"), "vendor_id": attrs.VendorID,
            "product_id": attrs.ProductID, "serial_number": "",
            "release_number": attrs.VersionNumber, "manufacturer_string": "",
            "product_string": "", "usage_page": usage_page, "usage": usage,
            "interface_number": interface_number(path), "bus_type": 1}


def enumerate(vid=0, pid=0):
    """hidapi's enumerate(vid, pid) without the string reads: only the
    interfaces whose path names the VID:PID are opened (with no access
    rights, which sends nothing to the device)."""
    out = []
    for path in interface_paths():
        if not matches(path, vid, pid):
            continue
        info = _info(path)
        if info is not None and (not vid or info["vendor_id"] == vid) \
                and (not pid or info["product_id"] == pid):
            out.append(info)
    return out
