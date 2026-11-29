"""What the PC plays now, on Windows: WASAPI loopback capture of the default output.

core/platform/audio_level.py hands out LoopbackReader as LevelReader and
list_sources from here on Windows; the callers (core/lighting_effects.py)
are the same as on Linux:

    reader = LoopbackReader(meter, on_change)  # on_change(silent), reader's thread
    reader.start()                             # "WASAPI", or None without comtypes/pycaw
    reader.stop()

The reader's thread owns every COM object: it initialises COM, opens an
IAudioClient on the default render endpoint (eRender, eMultimedia) in shared
mode with AUDCLNT_STREAMFLAGS_LOOPBACK and the endpoint's mix format, and
drains its IAudioCaptureClient every POLL_S (a timed wait, no loop that
spins). Nothing is played and nothing is changed: loopback only reads what
the PC plays. No COM pointer leaves the thread; stop() ends the run, and the
thread stops the stream, releases the objects and uninitialises COM itself.

Every packet is converted to the blocks LevelMeter.feed takes on Linux
(audio_level.recorder_argv: 16000 Hz, mono, signed 16 bit little endian,
BLOCK_BYTES each): the channels averaged, the rate brought down by averaging
the samples that fall on each output sample (a box filter), the value scaled
to 16 bit. Float, 8, 16, 24 and 32 bit integer mix formats are understood
(WAVE_FORMAT_EXTENSIBLE too). Silent packets count as zeros. While nothing
plays, loopback delivers no packets at all: after SILENCE_GAP_S without one,
zero blocks are fed for the time that passed, so the meter falls and turns
silent as on Linux.

The default output is asked every DEVICE_CHECK_S; when it changed (or the
device went away and the capture fails), the stream is opened again on the
new one. When it cannot be opened (no output device, Core Audio refuses),
`failed` is set and the run tries again after `retry_s`, longer each time,
as the Linux reader does with a recorder that ends.

Sources: only the default output (list_sources gives no other); a named
source from a Linux setup is reported missing (`source_missing`) and the
default is used.

Every COM call goes through one Loopback object made on the reader's thread
by a factory; tests hand in a stand-in. A real Loopback refuses while
BASECAMP_TEST_NO_DESKTOP is set (tools/run_tests.ps1 sets it). comtypes and
pycaw are imported inside Loopback, on the reader's thread, so Linux never
imports them; without them start() says None (no tool) and nothing starts.
"""
import importlib.util
import logging
import math
import struct
import sys
import threading
import time
from array import array
from operator import add

from core.platform import audio_win

log = logging.getLogger("basecamp.core.platform.audio_level_win")

TOOL = "WASAPI"
POLL_S = 0.05               # how often the capture buffer is drained
DEVICE_CHECK_S = 1.0        # how often the default output is asked
SILENCE_GAP_S = 0.2         # no packet this long: zeros for the time that passed
STOP_WAIT_S = 1.0           # stop() waits this long for the thread at most
BUFFER_100NS = 10000000     # the capture buffer: 1 s (REFERENCE_TIME, 100 ns units)
MAX_PACKETS = 1000          # packets drained per poll at most

AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_BUFFERFLAGS_SILENT = 0x2

WAVE_FORMAT_PCM = 1
WAVE_FORMAT_IEEE_FLOAT = 3
WAVE_FORMAT_EXTENSIBLE = 0xFFFE
#: KSDATAFORMAT_SUBTYPE_* GUIDs after their first four bytes (the format tag).
_KS_TAIL = bytes.fromhex("000010008000" "00aa00389b71")


def _al():
    """audio_level (imported late: it imports this module on Windows)."""
    from core.platform import audio_level
    return audio_level


# ── The mix format and its conversion ─────────────────────────────────────

def format_from_bytes(raw):
    """The mix format from the bytes of a WAVEFORMATEX (with the
    WAVEFORMATEXTENSIBLE part if there is one): {"rate", "channels",
    "kind": "int" | "float", "bits" (per sample, container), "align"}.
    ValueError for a format that cannot be read."""
    if len(raw) < 16:
        raise ValueError("the format is too short")
    tag, channels, rate, _avg, align, bits = struct.unpack_from("<HHIIHH", raw)
    if tag == WAVE_FORMAT_EXTENSIBLE:
        if len(raw) < 40:
            raise ValueError("the extensible format is too short")
        sub = raw[24:40]
        if sub[4:] != _KS_TAIL:
            raise ValueError("unknown sub format")
        tag = struct.unpack_from("<I", sub)[0]
    if tag == WAVE_FORMAT_PCM:
        kind = "int"
        ok_bits = (8, 16, 24, 32)
    elif tag == WAVE_FORMAT_IEEE_FLOAT:
        kind = "float"
        ok_bits = (32, 64)
    else:
        raise ValueError("format tag 0x%04X is not understood" % tag)
    if channels < 1 or rate < 1 or align < 1 or align % channels:
        raise ValueError("bad format: %d channels, %d Hz, block %d" % (channels, rate, align))
    size = align // channels * 8                 # the container decides, not wBitsPerSample
    if size not in ok_bits:
        raise ValueError("%d bit %s samples are not understood" % (size, kind))
    return {"rate": rate, "channels": channels, "kind": kind, "bits": size, "align": align}


class Converter:
    """Packets of one mix format -> s16le mono at audio_level.RATE."""

    def __init__(self, fmt):
        self.fmt = dict(fmt)
        self.channels = fmt["channels"]
        self.align = fmt["align"]
        kind, bits = fmt["kind"], fmt["bits"]
        if (bits not in ({32, 64} if kind == "float" else {8, 16, 24, 32}) or kind not in ("int", "float")
                or self.channels < 1 or fmt["rate"] < 1 or self.align != self.channels * bits // 8):
            raise ValueError("cannot convert %r" % (fmt,))
        if kind == "float":
            self._code, self._full = ("f" if bits == 32 else "d"), 1.0
        elif bits == 8:
            self._code, self._full = "B", 128.0
        elif bits == 16:
            self._code, self._full = "h", 32768.0
        else:                                    # 24 bit is widened to 32
            self._code, self._full = "i", 2147483648.0
        self._packed24 = kind == "int" and bits == 24
        self._ratio = fmt["rate"] / float(_al().RATE)
        k = int(round(self._ratio))
        self._k = k if k >= 1 and abs(self._ratio - k) < 1e-9 else 0
        self._rest = []          # channel sums at the source rate not used yet
        self._pos = 0.0          # where the next output sample starts in _rest
        self._odd = b""          # bytes of an unfinished frame

    def silence(self, frames):
        return self.convert(bytes(frames * self.align))

    def _values(self, data):
        if self._packed24:
            n = len(data) // 3
            wide = bytearray(n * 4)
            wide[1::4] = data[0:n * 3:3]
            wide[2::4] = data[1:n * 3:3]
            wide[3::4] = data[2:n * 3:3]
            data = bytes(wide)
        a = array(self._code)
        a.frombytes(data)
        if sys.byteorder == "big" and a.itemsize > 1:
            a.byteswap()
        if self._code == "B":
            return [x - 128 for x in a]
        return a

    def convert(self, data):
        """The s16le mono bytes of `data` (whole frames are used; a rest is
        kept for the next call, as is what the rate conversion still needs)."""
        data = self._odd + bytes(data)
        whole = len(data) - len(data) % self.align
        data, self._odd = data[:whole], data[whole:]
        v = self._values(data)
        c = self.channels
        if c == 1:
            sums = list(v)
        else:
            sums = list(v[0::c])
            for i in range(1, c):
                sums = list(map(add, sums, v[i::c]))
        buf = self._rest + sums
        scale = 32768.0 / (c * self._full)
        k = self._k
        if k:
            n = len(buf) - len(buf) % k
            out = buf[0:n:k]
            for i in range(1, k):
                out = list(map(add, out, buf[i:n:k]))
            self._rest = buf[n:]
            scale /= k
        else:
            out = []
            r = self._ratio
            pos = self._pos
            end = len(buf)
            while pos + r <= end:
                a = int(pos)
                b = max(a + 1, int(pos + r))
                out.append(sum(buf[a:b]) / (b - a))
                pos += r
            drop = min(int(pos), end)
            self._rest = buf[drop:]
            self._pos = pos - drop
        pcm = array("h", [32767 if x >= 32767 else -32768 if x <= -32768 else int(round(x))
                          for x in (y * scale for y in out)])
        if sys.byteorder == "big":
            pcm.byteswap()
        return pcm.tobytes()


# ── The reader ────────────────────────────────────────────────────────────

def _packages_there():
    """comtypes and pycaw can be imported (found only, not imported: that
    would initialise COM on the caller's thread)."""
    try:
        return all(importlib.util.find_spec(n) is not None for n in ("comtypes", "pycaw"))
    except (ImportError, ValueError):
        return False


def list_sources(**_kw):
    """The sounds that can be followed on Windows: only the default output,
    which the interface always offers, so the list itself is empty."""
    return {"ok": True, "sources": []}


class LoopbackReader:
    """audio_level.LevelReader on Windows (module docstring). `factory()`
    makes the capture object on the reader's thread; `clock` and `poll_s`
    are seams for the tests."""

    def __init__(self, meter, on_change, factory=None, retry_s=None, source="",
                 sources=list_sources, on_source=None, available=None,
                 clock=time.monotonic, poll_s=POLL_S, device_check_s=DEVICE_CHECK_S):
        al = _al()
        self.meter = meter
        self._on_change = on_change
        self._factory = factory or Loopback
        self._retry_s = al.RETRY_S if retry_s is None else retry_s
        self.source = source or ""
        self._sources = sources
        self.on_source = on_source  # called (reader's thread) when source_missing changes
        self._available = available or _packages_there
        self._clock = clock
        self._poll_s = poll_s
        self._device_check_s = device_check_s
        self.source_used = ""
        self.source_missing = False
        self.device_id = None       # the output captured now (plain text)
        self.format = None          # its mix format (a plain dict)
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self.tool = None
        self.failed = False

    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        """Start reading: "WASAPI", or None when comtypes or pycaw is
        missing. Each start is a run of its own (its own stop flag), so a run
        still winding down after stop() never ends a new one."""
        if self.alive() and not self._stop.is_set():
            return self.tool
        if not self._available():
            self.tool = None
            return None
        self.tool = TOOL
        stop = threading.Event()
        self._stop = stop
        self._thread = threading.Thread(target=self._run, args=(stop,), daemon=True,
                                        name="audio-level")
        self._thread.start()
        return TOOL

    def stop(self):
        """Stop the run; its thread releases COM and ends. Waits at most
        STOP_WAIT_S."""
        self._stop.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(STOP_WAIT_S)

    def set_source(self, name):
        """Follow another source: a running reader is restarted once."""
        name = name or ""
        if name == self.source:
            return
        self.source = name
        if self.alive() and not self._stop.is_set():
            self.stop()
            self.start()
        else:
            self.source_used = ""
            self.source_missing = False

    # ── on the reader's thread ───────────────────────────────────────────

    def _resolve_source(self, stop):
        want = self.source
        missing = False
        if want:
            try:
                listed = self._sources()
            except Exception:
                log.exception("the sound sources could not be listed")
                listed = {"ok": False}
            names = {x.get("name") for x in listed.get("sources", [])} if listed.get("ok") else set()
            missing = want not in names
            if missing:
                log.info("the sound source %s is not there on Windows, the default output is used",
                         want)
        changed = False
        with self._lock:
            if not stop.is_set():
                changed = missing != self.source_missing
                self.source_used = ""
                self.source_missing = missing
        if changed:
            try:
                if self.on_source is not None:
                    self.on_source()
            except Exception:
                log.exception("sound source handler failed")

    def _run(self, stop):
        al = _al()
        self._resolve_source(stop)
        delay = self._retry_s
        api = None
        try:
            while not stop.is_set():
                if api is None:
                    try:
                        api = self._factory()
                    except Exception as e:
                        log.info("the sound level cannot be read: %s", audio_win._reason(e))
                again = False
                if api is not None:
                    again = self._capture(api, stop)
                if stop.is_set():
                    break
                if self.meter.silent is False:
                    self.meter.reset()
                    self._tell(True)
                if again:
                    delay = self._retry_s
                    continue        # another default output: open it at once
                self.failed = True
                if stop.wait(delay):
                    break
                delay = min(delay * 2, al.RETRY_MAX_S)
        finally:
            if api is not None:
                try:
                    api.close()
                except Exception:
                    log.debug("closing the loopback capture failed", exc_info=True)
            self.device_id = None

    def _changed(self, api, dev_id):
        try:
            return api.default_id() != dev_id
        except Exception:
            return False

    def _capture(self, api, stop):
        """Capture the default output until the run stops (False), the
        default output changes (True) or the capture fails (False)."""
        al = _al()
        try:
            dev_id, fmt = api.open()
        except Exception as e:
            log.info("the default output cannot be captured: %s", audio_win._reason(e))
            return False
        if dev_id is None:
            log.info("there is no default output to capture")
            return False
        try:
            conv = Converter(fmt)
        except Exception as e:
            log.info("the mix format of the default output is not understood: %s", e)
            return False
        self.device_id, self.format = dev_id, dict(fmt)
        self.failed = False
        log.info("capturing what %s plays (%d Hz, %d channels, %d bit %s)", dev_id,
                 fmt["rate"], fmt["channels"], fmt["bits"], fmt["kind"])
        pending = bytearray()
        block = al.BLOCK_BYTES
        heard = self._clock()           # the last poll with packets, or the silence fed up to
        next_check = heard + self._device_check_s
        most = int(math.ceil(al.SILENCE_S / al.BLOCK_S)) + 2
        while not stop.wait(self._poll_s):
            now = self._clock()
            try:
                packets = api.packets()
            except Exception as e:
                log.info("the loopback capture failed: %s", audio_win._reason(e))
                return self._changed(api, dev_id)
            if packets:
                heard = now
                try:
                    for data, frames in packets:
                        pending += conv.convert(data) if data is not None else conv.silence(frames)
                except Exception:
                    log.exception("the captured sound could not be converted")
                    return False
            elif now - heard >= SILENCE_GAP_S:
                # Nothing plays: loopback says nothing at all. Zeros for the time that passed.
                n = int((now - heard) / al.BLOCK_S)
                heard += n * al.BLOCK_S
                if n > most:
                    n, heard = most, now
                pending = bytearray(n * block)
            while len(pending) >= block and not stop.is_set():
                chunk = bytes(pending[:block])
                del pending[:block]
                if self.meter.feed(chunk):
                    self._tell(self.meter.silent)
            if now >= next_check:
                next_check = now + self._device_check_s
                if self._changed(api, dev_id):
                    log.info("the default output changed")
                    return True
        return False

    def _tell(self, silent):
        try:
            self._on_change(silent)
        except Exception:
            log.exception("sound level handler failed")


# ── The real capture object ───────────────────────────────────────────────

_CAPTURE = None


def _capture_interface(comtypes):
    """IAudioCaptureClient (pycaw does not declare it), made once."""
    global _CAPTURE
    if _CAPTURE is None:
        from ctypes import HRESULT, POINTER, c_ubyte, c_uint32, c_uint64
        from ctypes.wintypes import DWORD

        class IAudioCaptureClient(comtypes.IUnknown):
            _iid_ = comtypes.GUID("{C8ADBD64-E71E-48A0-A4DE-185C395CD317}")
            _methods_ = (
                comtypes.COMMETHOD([], HRESULT, "GetBuffer",
                                   (["out"], POINTER(POINTER(c_ubyte)), "ppData"),
                                   (["out"], POINTER(c_uint32), "pNumFramesToRead"),
                                   (["out"], POINTER(DWORD), "pdwFlags"),
                                   (["out"], POINTER(c_uint64), "pu64DevicePosition"),
                                   (["out"], POINTER(c_uint64), "pu64QPCPosition")),
                comtypes.COMMETHOD([], HRESULT, "ReleaseBuffer",
                                   (["in"], c_uint32, "NumFramesRead")),
                comtypes.COMMETHOD([], HRESULT, "GetNextPacketSize",
                                   (["out"], POINTER(c_uint32), "pNumFramesInNextPacket")),
            )
        _CAPTURE = IAudioCaptureClient
    return _CAPTURE


class Loopback:
    """The WASAPI calls, on the thread that made it (the reader's)."""

    def __init__(self):
        audio_win._refuse_in_tests()
        self._uninit, flags = audio_win.co_initialize()
        self._enum = self._client = self._cap = None
        self._align = 0
        try:
            self._m = audio_win._com_modules(flags)
            from pycaw.api.audioclient import IAudioClient
            self._IAudioClient = IAudioClient
            self._ICapture = _capture_interface(self._m.comtypes)
            self._enum = self._m.comtypes.CoCreateInstance(
                self._m.CLSID_MMDeviceEnumerator, self._m.IMMDeviceEnumerator,
                self._m.comtypes.CLSCTX_INPROC_SERVER)
        except BaseException:
            self.close()
            raise

    def _device(self):
        try:
            return self._enum.GetDefaultAudioEndpoint(audio_win.RENDER, audio_win.ROLE)
        except self._m.COMError as e:
            if e.hresult == audio_win.E_NOTFOUND:
                return None
            raise

    def _id(self, dev):
        k = audio_win._win()
        p = k.ctypes.c_wchar_p()
        dev._IMMDevice__com_GetId(k.ctypes.byref(p))
        try:
            return p.value or ""
        finally:
            k.ole32.CoTaskMemFree(k.ctypes.cast(p, k.ctypes.c_void_p))

    def default_id(self):
        dev = self._device()
        return None if dev is None else self._id(dev)

    def open(self):
        """Start loopback capture of the default output: (its id, the mix
        format), (None, None) without one."""
        self.close_stream()
        dev = self._device()
        if dev is None:
            return None, None
        dev_id = self._id(dev)
        k = audio_win._win()
        unk = dev.Activate(self._IAudioClient._iid_, audio_win.CLSCTX_ALL, None)
        client = unk.QueryInterface(self._IAudioClient)
        pfmt = client.GetMixFormat()
        try:
            head = pfmt.contents
            raw = k.ctypes.string_at(pfmt, 18 + head.cbSize)
            fmt = format_from_bytes(raw)
            client.Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK,
                              BUFFER_100NS, 0, pfmt, None)
        finally:
            k.ole32.CoTaskMemFree(k.ctypes.cast(pfmt, k.ctypes.c_void_p))
        cap = client.GetService(self._ICapture._iid_).QueryInterface(self._ICapture)
        client.Start()
        self._client, self._cap, self._align = client, cap, fmt["align"]
        return dev_id, fmt

    def packets(self):
        """Everything captured since the last call: [(bytes or None for a
        silent packet, frames)]."""
        cap = self._cap
        if cap is None:
            return []
        ctypes = audio_win._win().ctypes
        out = []
        n = cap.GetNextPacketSize()
        while n and len(out) < MAX_PACKETS:
            data, frames, flags, _dev_pos, _qpc = cap.GetBuffer()
            try:
                if frames and (flags & AUDCLNT_BUFFERFLAGS_SILENT or not data):
                    out.append((None, frames))
                elif frames:
                    out.append((ctypes.string_at(data, frames * self._align), frames))
            finally:
                cap.ReleaseBuffer(frames)
            n = cap.GetNextPacketSize()
        return out

    def close_stream(self):
        client, self._client, self._cap = self._client, None, None
        if client is not None:
            try:
                client.Stop()
            except Exception:
                log.debug("stopping the loopback stream failed", exc_info=True)

    def close(self):
        self.close_stream()
        self._enum = None
        import gc
        gc.collect()                         # no pointer may outlive COM
        if self._uninit:
            self._uninit = False
            audio_win._win().ole32.CoUninitialize()
