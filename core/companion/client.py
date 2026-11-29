"""The connection to Companion: one worker thread with the socket.

SatelliteClient(host, port, on_event) connects, waits for BEGIN, keeps the
link alive (PING every PING_S, answers the server's PING) and connects
again after a break, waiting BACKOFF seconds (2, 4, 8, 16, then 30). The
thread owns the socket; send() only queues a line and wakes the thread
through a socket pair, so a caller (the scheduler) never waits on the
network.

on_event(kind, *args) is called on the worker thread:
  ("state", status, message)    status: connecting, unreachable, error,
                                disconnected
  ("begin", version, api)       the server greeted us: the link is up
  ("line", cmd, fields)         any other line (PING and PONG are handled)
It must return quickly; the service posts what it needs to the scheduler.
"""
import errno
import logging
import os
import select
import socket
import threading
import time

from core.companion.protocol import LineReader, MAX_LINE, format_line, parse_line

log = logging.getLogger("basecamp.core.companion")


def _os_error(err):
    """The OSError (ConnectionRefusedError and so on) for a socket error code;
    Windows' strerror does not know the socket codes, their name is shown then."""
    text = os.strerror(err)
    if text.startswith("Unknown error"):
        text = errno.errorcode.get(err, text)
    return OSError(err, text)


class SatelliteClient:
    PING_S = 2.0
    #: No byte from the server for this long: the link is dead.
    DEAD_S = 7.0
    CONNECT_TIMEOUT_S = 3.0
    BACKOFF = (2.0, 4.0, 8.0, 16.0, 30.0)

    def __init__(self, host, port, on_event, connect=None, backoff=None,
                 clock=time.monotonic, max_line=MAX_LINE):
        self.host = host
        self.port = int(port)
        self.on_event = on_event
        self._connect = connect or self._open
        self.backoff = tuple(backoff or self.BACKOFF)
        self._clock = clock
        self.max_line = max_line
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._out = []
        self._wake_r, self._wake_w = socket.socketpair()
        self._wake_r.setblocking(False)
        self._wake_w.setblocking(False)
        self._thread = None
        self.connected = False      # BEGIN seen on the current socket
        self.attempts = 0           # connection attempts since the last BEGIN
        self.dropped = 0            # lines over max_line thrown away

    # ── From any thread ───────────────────────────────────────────────────
    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="companion-satellite",
                                        daemon=True)
        self._thread.start()

    def stop(self, timeout=2.0):
        self._stop.set()
        self._poke()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout)
        for s in (self._wake_r, self._wake_w):
            try:
                s.close()
            except OSError:
                pass

    @property
    def alive(self):
        return self._thread is not None and self._thread.is_alive()

    def send(self, line):
        """Queue a line for the server. Dropped while not connected."""
        if not self.connected:
            return False
        with self._lock:
            self._out.append(line)
        self._poke()
        return True

    def _poke(self):
        try:
            self._wake_w.send(b"x")
        except OSError:
            pass

    # ── The worker ────────────────────────────────────────────────────────
    def _open(self, address, timeout):
        """socket.create_connection that stop() cuts short. Windows takes two
        seconds to report a refused port on this machine (it retries the
        SYN), longer than stop() waits for the thread."""
        host, port = address
        end = time.monotonic() + timeout
        last = None
        for family, kind, proto, _name, addr in socket.getaddrinfo(host, port, 0,
                                                                   socket.SOCK_STREAM):
            sock = socket.socket(family, kind, proto)
            try:
                sock.setblocking(False)
                err = sock.connect_ex(addr)
                if err not in (0, errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY):
                    raise _os_error(err)
                while err:
                    left = end - time.monotonic()
                    if left <= 0:
                        raise TimeoutError("timed out")
                    _r, w, x = select.select([self._wake_r], [sock], [sock], left)
                    if self._stop.is_set():
                        raise OSError("stopped")
                    if w or x:              # Windows reports a failed connect in x
                        err = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                        if err:
                            raise _os_error(err)
                        break
                    try:                    # a stale wake-up byte: drop it, wait on
                        while self._wake_r.recv(256):
                            pass
                    except OSError:
                        pass
                sock.setblocking(True)
                return sock
            except OSError as e:
                sock.close()
                last = e
                if self._stop.is_set():
                    break
        raise last or OSError("no address for %s" % host)

    def _emit(self, kind, *args):
        try:
            self.on_event(kind, *args)
        except Exception:
            log.exception("companion event %s failed", kind)

    def _run(self):
        while not self._stop.is_set():
            self._emit("state", "connecting", "")
            try:
                sock = self._connect((self.host, self.port), self.CONNECT_TIMEOUT_S)
            except OSError as e:
                if self._stop.is_set():
                    break
                status = "unreachable" if isinstance(
                    e, (ConnectionRefusedError, socket.timeout, TimeoutError)) else "error"
                self._emit("state", status, str(e) or type(e).__name__)
                self._wait()
                continue
            reason = self._session(sock)
            try:
                sock.close()
            except OSError:
                pass
            was = self.connected
            self.connected = False
            with self._lock:
                self._out.clear()
            if self._stop.is_set():
                break
            self._emit("state", "disconnected" if was else "error", reason)
            self._wait()
        self.connected = False

    def _wait(self):
        delay = self.backoff[min(self.attempts, len(self.backoff) - 1)]
        self.attempts += 1
        self._stop.wait(delay)

    def _session(self, sock):
        """Talk on one socket until it breaks. Returns why it ended."""
        sock.settimeout(5.0)        # for sendall; reads only follow select
        reader = LineReader(self.max_line)
        now = self._clock()
        last_rx = last_ping = now
        with self._lock:
            self._out.clear()
        while not self._stop.is_set():
            try:
                ready, _, _ = select.select([sock, self._wake_r], [], [], 0.5)
            except (OSError, ValueError):
                return "socket closed"
            if self._wake_r in ready:
                try:
                    while self._wake_r.recv(256):
                        pass
                except (BlockingIOError, OSError):
                    pass
            with self._lock:
                out, self._out = self._out, []
            try:
                for line in out:
                    sock.sendall((line + "\n").encode("utf-8"))
            except OSError as e:
                return "send failed: %s" % e
            now = self._clock()
            if sock in ready:
                try:
                    data = sock.recv(65536)
                except (BlockingIOError, socket.timeout):
                    data = None
                except OSError as e:
                    return "receive failed: %s" % e
                if data == b"":
                    return "closed by Companion"
                if data:
                    last_rx = now
                    for line in reader.feed(data):
                        if not self._handle(sock, line):
                            return "send failed"
                    self.dropped = reader.dropped
            if now - last_rx > self.DEAD_S:
                return "no answer" if self.connected else "no greeting from Companion"
            if self.connected and now - last_ping >= self.PING_S:
                last_ping = now
                try:
                    sock.sendall(b"PING basecamp\n")
                except OSError as e:
                    return "send failed: %s" % e
        return "stopped"

    def _handle(self, sock, line):
        parsed = parse_line(line)
        if parsed is None:
            return True
        cmd, raw, fields = parsed
        if cmd == "BEGIN":
            self.connected = True
            self.attempts = 0
            self._emit("begin", fields.get("COMPANIONVERSION", ""), fields.get("APIVERSION", ""))
        elif cmd == "PING":
            try:
                sock.sendall((format_line("PONG", *raw) + "\n").encode("utf-8"))
            except OSError:
                return False
        elif cmd == "PONG":
            pass
        elif self.connected:
            self._emit("line", cmd, fields)
        return True


def probe(host, port, timeout=3.0, connect=None):
    """Connect once and wait for BEGIN: {"ok": True, "version", "api"} or
    {"ok": False, "error": code, "message"}. Blocks up to `timeout` seconds;
    adds no device and says QUIT before it goes."""
    connect = connect or socket.create_connection
    end = time.monotonic() + timeout
    try:
        sock = connect((host, int(port)), timeout)
    except ConnectionRefusedError as e:
        return {"ok": False, "error": "refused", "message": str(e)}
    except (socket.timeout, TimeoutError) as e:
        return {"ok": False, "error": "timeout", "message": str(e) or "timeout"}
    except OSError as e:
        return {"ok": False, "error": "unreachable", "message": str(e)}
    reader = LineReader()
    try:
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return {"ok": False, "error": "no_begin", "message": "no greeting"}
            sock.settimeout(left)
            try:
                data = sock.recv(65536)
            except (socket.timeout, TimeoutError):
                return {"ok": False, "error": "no_begin", "message": "no greeting"}
            if not data:
                return {"ok": False, "error": "no_begin", "message": "closed"}
            for line in reader.feed(data):
                p = parse_line(line)
                if p and p[0] == "BEGIN":
                    try:
                        sock.sendall(b"QUIT\n")
                    except OSError:
                        pass
                    return {"ok": True, "version": p[2].get("COMPANIONVERSION", ""),
                            "api": p[2].get("APIVERSION", "")}
    except OSError as e:
        return {"ok": False, "error": "unreachable", "message": str(e)}
    finally:
        try:
            sock.close()
        except OSError:
            pass
