"""Follows the Makalu's DPI button on Windows (dpi_watch.py does it on Linux).

The mouse reports a level change as `03 02 <level>` on its second interface.
Windows lists that interface as one path per top-level collection;
two of them are on the vendor page 0xFF02:
usage 1 with a 7-byte input report and usage 2 with a 63-byte one. The
report seen on Linux is 8 bytes, report id 3 and 7 bytes of data
(`03 02 04 00 00 00 00 00`), so it is usage 1's. hidapi opens shared and a
read of an input report is passive: the desktop keeps getting the mouse.

Same interface as dpi_watch.DpiWatcher: HidDpiWatcher(on_level), start(),
stop(wait=True), running. The hidapi module and the search are injectable
for tests; nothing here talks to a device unless start() is called.
"""
import logging
import threading

from core.devices.makalu import dpi_watch
from shared import hid_compat

log = logging.getLogger("basecamp.core.platform.dpi_watch_win")

INTERFACE = 1
VENDOR_PAGE = 0xFF02
#: The collection on page 0xFF02 that carries the DPI report: usage 1, the
#: one whose input report is 7 bytes after the report id (see above). To be
#: confirmed on the mouse in the hardware session; usage 2 is the other
#: candidate.
DPI_USAGE = 0x01
REPORT_LEN = 64


def find_path(module=None):
    """hidapi path of the DPI collection of a Makalu 67 or Max, or None."""
    kw = {} if module is None else {"module": module}
    vid = int(dpi_watch.VID, 16)
    for pid in dpi_watch.PIDS:
        # Looked up when called, so the demo's fence (ui_web/demo.py) reaches it.
        for e in hid_compat.enumerate(vid, int(pid, 16), **kw):
            if e.get("interface_number") == INTERFACE \
                    and e.get("usage_page") == VENDOR_PAGE and e.get("usage") == DPI_USAGE:
                return e["path"]
    return None


def report_level(data):
    """The 0-based level in a report as hidapi read it, else None.

    hidapi on Windows hands the report id over as the first byte, so the
    report is `03 02 <level> ...` as on Linux. hid-layout.md lists this
    collection with report id 0, and hidapi drops an id of 0; should that be
    so on the mouse, the read is the 7 bytes after it, `02 <level> ...`,
    which is taken too.
    """
    data = bytes(data)
    level = dpi_watch.parse(data)
    if level is None and len(data) == 7 and data[0] == dpi_watch.DPI_KIND:
        level = dpi_watch.parse(bytes([dpi_watch.REPORT_ID]) + data)
    return level


class HidDpiWatcher:
    """A thread that reads the DPI collection and calls on_level(level)
    (0-based) for every level change the mouse reports. on_level runs on
    this thread. Without the mouse, or after a read error (unplugged), it
    looks for the collection again every RESCAN_S."""

    READ_MS = 500
    RESCAN_S = 3.0

    def __init__(self, on_level, find=None, module=None):
        self._on_level = on_level
        self._module = module
        self._find = find or (lambda: find_path(module))
        self._stop = threading.Event()
        self._thread = None

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.running:
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,),
                                        name="makalu-dpi-watch", daemon=True)
        self._thread.start()

    def stop(self, wait=True):
        self._stop.set()
        t, self._thread = self._thread, None
        if wait and t is not None and t is not threading.current_thread():
            t.join(timeout=2)

    def _open(self):
        """The opened collection, or None."""
        try:
            path = self._find()
        except Exception:
            log.exception("looking for the Makalu's DPI collection failed")
            return None
        if not path:
            return None
        kw = {} if self._module is None else {"module": self._module}
        try:
            return hid_compat.open_path(path, **kw)
        except Exception as e:
            log.info("cannot read the Makalu's DPI collection: %s", e)
            return None

    def _run(self, stop):
        dev = None
        try:
            while not stop.is_set():
                if dev is None:
                    dev = self._open()
                    if dev is None:
                        stop.wait(self.RESCAN_S)
                        continue
                try:
                    data = dev.read(REPORT_LEN, timeout=self.READ_MS)
                except Exception:
                    dev.close()         # unplugged: look for it again
                    dev = None
                    stop.wait(self.RESCAN_S)
                    continue
                if not data or stop.is_set():
                    continue
                level = report_level(data)
                if level is not None:
                    try:
                        self._on_level(level)
                    except Exception:
                        log.exception("handling a DPI level from the mouse failed")
        finally:
            if dev is not None:
                dev.close()
