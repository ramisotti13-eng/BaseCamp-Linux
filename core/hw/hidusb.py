"""A pyusb-shaped device on hidapi, for Windows (spec: Transport and detection).

Windows binds every interface of the Mountain devices to HidUsb, so the endpoint
writes and reads the Linux controllers do with pyusb become HID reports with id 0
on the vendor collection of the same interface. Only what emax_controller.py and
core/devices/displaypad/protocol.py call is here. Errors are pyusb's own classes
(pure Python, no libusb needed), so the controllers' except lines stay as they are.
"""
import errno

import usb.core

from shared import hid_compat

#: (vid, pid) -> {endpoint: (interface, usage page)}; "feature" is where feature reports go.
ROUTES = {
    (0x3282, 0x0001): {0x05: (3, 0xFF00), 0x84: (3, 0xFF00), "feature": (3, 0xFF00)},   # Everest Max
}
#: DisplayPad: pixels (EP 0x02) on interface 1's 1024-byte output report, commands and
#: key events on interface 3 (opened by protocol.py through hid_compat, not here).
_DISPLAYPAD_ROUTE = {0x02: (1, 0xFF01), "feature": (3, 0xFF00)}

_UNSET = object()


def _routes(vid, pid):
    from core.devices.displaypad import protocol as dp
    if (vid, pid) == (dp.VID, dp.PID):
        return _DISPLAYPAD_ROUTE
    return ROUTES.get((vid, pid))


def find(vid, pid, module=_UNSET):
    """A HidUsbDevice for this VID:PID, or None (not plugged in, no route, no hid module)."""
    routes = _routes(vid, pid)
    if routes is None:
        return None
    kwargs = {} if module is _UNSET else {"module": module}
    try:
        entries = hid_compat.enumerate(vid, pid, **kwargs)
    except Exception:
        return None
    paths = {}
    for key, (iface, page) in routes.items():
        for e in entries:
            if e.get("interface_number") == iface and e.get("usage_page") == page:
                paths[key] = e["path"]
                break
        else:
            return None
    return HidUsbDevice(vid, pid, paths, module)


def _lost(exc):
    return usb.core.USBError(str(exc) or exc.__class__.__name__, errno=errno.EIO)


class HidUsbDevice:
    """The part of a pyusb device the two controllers use, on hidapi.

    Each collection is opened on first use and stays open until close().
    """

    def __init__(self, vid, pid, paths, module=_UNSET):
        self.idVendor = vid
        self.idProduct = pid
        self._paths = paths
        self._module = module
        self._open = {}

    def _dev(self, key):
        path = self._paths[key]
        dev = self._open.get(path)
        if dev is None:
            kwargs = {} if self._module is _UNSET else {"module": self._module}
            try:
                dev = hid_compat.open_path(path, **kwargs)
            except Exception as e:
                raise usb.core.USBError(str(e), errno=errno.ENODEV)
            self._open[path] = dev
        return dev

    # pyusb's device API, the part the controllers use

    def write(self, ep, data, timeout=None):
        """Endpoint write as an output report with id 0. Returns len(data) like pyusb;
        hidapi counts the report id byte and Windows pads to the report length."""
        data = bytes(data)
        dev = self._dev(ep)
        try:
            n = dev.write(b"\0" + data)
        except Exception as e:
            raise _lost(e)
        if n is None or n < 0:
            raise usb.core.USBError("write failed", errno=errno.EIO)
        return len(data)

    def read(self, ep, size, timeout=None):
        """hidapi read; nothing within the timeout raises USBTimeoutError as pyusb does.
        pyusb's timeout=None is its 1000 ms default; 0 blocks in both."""
        dev = self._dev(ep)
        try:
            data = dev.read(size, timeout=1000 if timeout is None else timeout)
        except Exception as e:
            raise _lost(e)
        if not data:
            raise usb.core.USBTimeoutError("timeout", errno=errno.ETIMEDOUT)
        return bytearray(data)

    def ctrl_transfer(self, bm, req, value, index, data_or_len=None, timeout=None):
        """HID SET_REPORT/GET_REPORT feature (wValue 0x03xx) map to feature reports;
        every other class request (SET_IDLE, output reports on IF0) does nothing here:
        Windows' HID driver sent SET_IDLE itself and the DisplayPad needs no handshake."""
        if (value >> 8) != 0x03:
            return 0 if bm & 0x80 == 0 else bytearray()
        rid = value & 0xFF
        if bm == 0x21 and req == 0x09:
            payload = bytes(data_or_len or b"")
            dev = self._dev("feature")
            try:
                n = dev.send_feature_report(bytes([rid]) + payload)
            except Exception as e:
                raise _lost(e)
            if n is None or n < 0:
                raise usb.core.USBError("feature write failed", errno=errno.EIO)
            return len(payload)
        if bm == 0xA1 and req == 0x01:
            dev = self._dev("feature")
            try:
                got = dev.get_feature_report(rid, int(data_or_len) + 1)
            except Exception as e:
                raise _lost(e)
            return bytearray(got[1:])
        return 0 if bm & 0x80 == 0 else bytearray()

    def is_kernel_driver_active(self, _iface):
        return False

    def detach_kernel_driver(self, _iface):
        pass

    def attach_kernel_driver(self, _iface):
        pass

    def close(self):
        for dev in self._open.values():
            try:
                dev.close()
            except Exception:
                pass
        self._open.clear()
