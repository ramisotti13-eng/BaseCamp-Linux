"""Opening the Mountain devices: pyusb on Linux, hidapi on Windows (spec 2026-11-28 W1).

The two pyusb controllers (emax_controller.py, core/devices/displaypad/protocol.py) call
these instead of usb.core.find and usb.util.*, and keep their protocol code. On Windows
find_usb returns a HidUsbDevice (hidusb.py); claim takes a named mutex so that, as with
the kernel's claim on Linux, one process at a time drives an interface.
"""
import errno
import os

from core import brand
from core.platform import IS_WINDOWS

#: Linux needs the kernel-driver steps (detach, SET_IDLE, the DisplayPad's IF0 handshake);
#: Windows' HID driver does them and refuses them from applications.
KERNEL_DRIVER_STEPS = not IS_WINDOWS

#: (vid, pid, iface) -> mutex handle this process holds.
_mutexes = {}


def find_usb(vid, pid):
    """The device as the controllers use it, or None when it is not there."""
    if IS_WINDOWS:
        from core.hw import hidusb
        return hidusb.find(vid, pid)
    import usb.core
    return usb.core.find(idVendor=vid, idProduct=pid)


def claim(dev, iface):
    """Take the interface for this process; usb.core.USBError (errno EBUSY) when
    another process has it."""
    if IS_WINDOWS:
        _take_mutex(dev.idVendor, dev.idProduct, iface)
        return
    import usb.util
    usb.util.claim_interface(dev, iface)


def release(dev, iface):
    if IS_WINDOWS:
        _drop_mutex(dev.idVendor, dev.idProduct, iface)
        return
    import usb.util
    usb.util.release_interface(dev, iface)


def dispose(dev):
    if IS_WINDOWS:
        close = getattr(dev, "close", None)
        if close:
            close()
        return
    import usb.util
    usb.util.dispose_resources(dev)


def driver_bound(vid, pid, iface):
    """True if the system has a driver on interface `iface` of vid:pid, asked of the
    system rather than of a device handle (which may be dead after a port reset).

    Linux reads sysfs; on Windows the HID driver never lets go of an interface.
    """
    if IS_WINDOWS:
        return True
    import os
    root = "/sys/bus/usb/devices"
    try:
        for entry in os.listdir(root):
            path = f"{root}/{entry}:1.{iface}/driver"
            if entry.count(":") == 0 and os.path.islink(path):
                with open(f"{root}/{entry}/idVendor") as f:
                    v = f.read()
                with open(f"{root}/{entry}/idProduct") as f:
                    p = f.read()
                if v.strip() == f"{vid:04x}" and p.strip() == f"{pid:04x}":
                    return True
    except OSError:
        pass
    return False


def _mutex_name(vid, pid, iface):
    # KEEP: the old prefix (core/brand.py WIN_OBJECT_PREFIX).
    name = brand.WIN_OBJECT_PREFIX + "%04x-%04x-%d" % (vid, pid, iface)
    # A test run (tools/run_tests.ps1) claims names of its own: the installed app running beside
    # it holds the real devices' names, and a test must neither fail on nor take them.
    if os.environ.get("BASECAMP_TEST_RUNNER"):
        name += "-test"
    return name


def _kernel32():
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    k32.WaitForSingleObject.restype = ctypes.c_uint32
    k32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    k32.ReleaseMutex.argtypes = (ctypes.c_void_p,)
    k32.CloseHandle.argtypes = (ctypes.c_void_p,)
    return k32


_WAIT_OBJECT_0 = 0x00000000
_WAIT_ABANDONED = 0x00000080


def _take_mutex(vid, pid, iface):
    import usb.core
    key = (vid, pid, iface)
    if key in _mutexes:
        return
    k32 = _kernel32()
    h = k32.CreateMutexW(None, False, _mutex_name(vid, pid, iface))
    if not h:
        raise usb.core.USBError("mutex failed", errno=errno.EIO)
    # A mutex left behind by a process that died is "abandoned": ours now, as on Linux,
    # where the kernel drops a dead process's claim.
    if k32.WaitForSingleObject(h, 0) not in (_WAIT_OBJECT_0, _WAIT_ABANDONED):
        k32.CloseHandle(h)
        raise usb.core.USBError("Resource busy", errno=errno.EBUSY)
    _mutexes[key] = h


def _drop_mutex(vid, pid, iface):
    h = _mutexes.pop((vid, pid, iface), None)
    if h:
        k32 = _kernel32()
        # ReleaseMutex fails from a thread that does not own it; closing the last
        # handle still removes the name, so another process can take it.
        k32.ReleaseMutex(h)
        k32.CloseHandle(h)
