"""Discord's local IPC: the framing, where Discord listens, the transports.

Discord (and Vesktop, Canary, a Flatpak) listens on a Unix socket named
discord-ipc-N (N = 0..9) on Linux, on a named pipe \\\\.\\pipe\\discord-ipc-N on
Windows. A frame is a little endian opcode and length (4 bytes each) and a
JSON object. Stdlib only; ctypes and msvcrt are imported inside the Windows
code path, never at module level.
"""
import glob
import json
import os
import select
import socket
import stat
import struct
import time

from core.platform import IS_WINDOWS

OP_HANDSHAKE, OP_FRAME, OP_CLOSE, OP_PING, OP_PONG = 0, 1, 2, 3, 4
MAX_FRAME = 1024 * 1024
SLOTS = range(10)


class IpcError(OSError):
    """The framing is broken or the connection is gone."""


def encode(op, payload):
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return struct.pack("<II", op, len(body)) + body


class FrameReader:
    """Collects bytes and hands out whole frames as (opcode, dict)."""

    def __init__(self):
        self._buf = b""

    def feed(self, data):
        self._buf += data
        out = []
        while len(self._buf) >= 8:
            op, n = struct.unpack("<II", self._buf[:8])
            if n > MAX_FRAME:
                self._buf = b""
                raise IpcError("frame too large")
            if len(self._buf) < 8 + n:
                break
            body, self._buf = self._buf[8:8 + n], self._buf[8 + n:]
            try:
                obj = json.loads(body.decode("utf-8"))
            except ValueError as e:
                raise IpcError("frame is not JSON") from e
            if not isinstance(obj, dict):
                raise IpcError("frame is not an object")
            out.append((op, obj))
        return out


def candidates(environ=None, glob_fn=glob.glob, is_windows=IS_WINDOWS):
    """Every place a Discord may listen, in the order to try them."""
    if is_windows:
        return [r"\\.\pipe\discord-ipc-%d" % n for n in SLOTS]
    env = os.environ if environ is None else environ
    out = []
    run = env.get("XDG_RUNTIME_DIR")
    if run:
        for n in SLOTS:
            out.append("%s/discord-ipc-%d" % (run, n))
        for n in SLOTS:
            out.append("%s/app/com.discordapp.Discord/discord-ipc-%d" % (run, n))
        for n in SLOTS:
            try:
                out.extend(sorted(glob_fn("%s/app/*/discord-ipc-%d" % (run, n))))
            except OSError:
                pass
        for n in SLOTS:
            out.append("%s/snap.discord/discord-ipc-%d" % (run, n))
    for var in ("TMPDIR", "TMP", "TEMP"):
        d = env.get(var)
        if d:
            for n in SLOTS:
                out.append("%s/discord-ipc-%d" % (d.rstrip("/"), n))
    for n in SLOTS:
        out.append("/tmp/discord-ipc-%d" % n)
    seen, uniq = set(), []
    for p in out:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


class Transport:
    def send(self, data):
        raise NotImplementedError

    def recv(self, timeout_s):
        """What arrived within the timeout, b"" when nothing; IpcError when closed."""
        raise NotImplementedError

    def close(self):
        pass


class UnixTransport(Transport):
    def __init__(self, sock):
        self.sock = sock

    def send(self, data):
        try:
            self.sock.sendall(data)
        except OSError as e:
            raise IpcError(str(e)) from e

    def recv(self, timeout_s):
        try:
            r, _w, _x = select.select([self.sock], [], [], max(0.0, timeout_s))
            if not r:
                return b""
            data = self.sock.recv(65536)
        except (OSError, ValueError) as e:
            raise IpcError(str(e)) from e
        if not data:
            raise IpcError("closed")
        return data

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def _peek_default(fileobj):
    import ctypes
    import msvcrt
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = msvcrt.get_osfhandle(fileobj.fileno())

    def peek():
        avail = wintypes.DWORD(0)
        ok = k32.PeekNamedPipe(wintypes.HANDLE(handle), None, 0, None, ctypes.byref(avail), None)
        if not ok:
            raise IpcError("pipe closed")
        return avail.value
    return peek


class PipeTransport(Transport):
    """A Windows named pipe. A pending read would block a write on the
    synchronous handle, so only what PeekNamedPipe says is waiting is read."""

    POLL_S = 0.02

    def __init__(self, fileobj, peek=None):
        self.f = fileobj
        self._peek = peek if peek is not None else _peek_default(fileobj)

    def send(self, data):
        try:
            self.f.write(data)
            self.f.flush()
        except (OSError, ValueError) as e:
            raise IpcError(str(e)) from e

    def recv(self, timeout_s):
        end = time.monotonic() + max(0.0, timeout_s)
        while True:
            try:
                n = self._peek()
            except IpcError:
                raise
            except Exception as e:
                raise IpcError(str(e)) from e
            if n:
                try:
                    data = self.f.read(n)
                except (OSError, ValueError) as e:
                    raise IpcError(str(e)) from e
                if not data:
                    raise IpcError("closed")
                return data
            if time.monotonic() >= end:
                return b""
            time.sleep(min(self.POLL_S, max(0.0, end - time.monotonic())))

    def close(self):
        try:
            self.f.close()
        except (OSError, ValueError):
            pass


def trusted(path):
    """May a program connect to `path`? On Linux and macOS only a socket of
    this very user: another user's process (or a plain file) that sits on a
    discord-ipc-N name in a shared folder such as /tmp could otherwise take
    the access token. Pipes (Windows) are not checked here."""
    if path.startswith("\\\\.\\pipe\\") or IS_WINDOWS or not hasattr(os, "getuid"):
        return True
    try:
        st = os.stat(path)
    except OSError:
        return False
    return stat.S_ISSOCK(st.st_mode) and st.st_uid == os.getuid()


def connect(path, timeout_s=2.0):
    """A transport to what listens at `path`, IpcError when nothing does."""
    if path.startswith("\\\\.\\pipe\\"):
        try:
            return PipeTransport(open(path, "r+b", buffering=0))
        except OSError as e:
            raise IpcError(str(e)) from e
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout_s)
    try:
        s.connect(path)
    except (OSError, ValueError) as e:
        s.close()
        raise IpcError(str(e)) from e
    s.settimeout(None)
    return UnixTransport(s)
