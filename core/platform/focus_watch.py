"""Which window has the focus: the source of "profiles follow the focused window" (#130).

    ok, reason = available()          # (True, "") or (False, "gnome_wayland")
    watch = FocusWatch()
    watch.start(callback)             # callback(info) on every change, from the watch's thread
    watch.stop()

`info` is None when no window has the focus, else a dict
{"cls": WM_CLASS class / resourceClass, "name": WM_CLASS instance / resourceName,
 "pid": the window's process id (0 when unknown), "exe": the program's file when
the backend knows it (Windows)}. A window's title is never read.

Backends, by desktop:
- kwin (KDE Plasma, Wayland and X11): a KWin script that connects the
  workspace's window-activated signal and calls our unique name on the session
  bus (org.basecamp.Focus.Changed(sss)), loaded and run like the window keys'
  scripts (core/platform/window_ops.py) through our own D-Bus client.
- x11 (every other desktop on X11): the root window's _NET_ACTIVE_WINDOW
  property, then _NET_WM_PID and WM_CLASS of that window, over a small X11
  client of our own (no Xlib needed).
- win32: SetWinEventHook(EVENT_SYSTEM_FOREGROUND) and the process's image path.
- A Wayland session without KDE (GNOME among them) has no API for this without
  an extension: available() says why and nothing is started.

Every backend runs its own daemon thread and hands changes to `emit(info)`;
FocusWatch drops a repeated identical info. A backend that cannot start logs it
and stays silent; the caller sees `FocusWatch.error`.
"""
import logging
import os
import re
import select
import socket
import struct
import threading
import time

from core.platform import IS_WINDOWS, dbus_client, window_ops

log = logging.getLogger("basecamp.core.focus_watch")

#: Why the focus cannot be followed here (the interface has focus_why_<reason>).
REASONS = ("gnome_wayland", "wayland_other", "no_dbus", "no_display", "no_session", "failed")

#: Set by the profiles while the focus source could not start or was lost (the Features row says "failed").
last_failure = ""

BUS_NAME_RE = re.compile(r"^:[0-9A-Za-z._-]{1,60}$")
FOCUS_PATH = "/org/basecamp/Focus"
FOCUS_IFACE = "org.basecamp.Focus"
FOCUS_MEMBER = "Changed"
MAX_FIELD = 256
SCRIPT_NAME = "basecamp_focus"
SCRIPT_RECHECK_S = 30.0


class FocusUnavailable(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def make_info(cls="", name="", pid=0, exe=""):
    """A clean info dict: strings cut to a sane length, the pid a number."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        pid = 0
    return {"cls": str(cls or "")[:MAX_FIELD], "name": str(name or "")[:MAX_FIELD],
            "pid": pid if 0 < pid < 2 ** 31 else 0, "exe": str(exe or "")[:4096]}


# ── Which backend ────────────────────────────────────────────────────────────

def _env(environ):
    return os.environ if environ is None else environ


def backend_name(environ=None, windows=None, exists=None):
    """("kwin" | "x11" | "win32", "") or ("", reason). `exists(path)` tells whether the X socket is there."""
    env = _env(environ)
    if IS_WINDOWS if windows is None else windows:
        return "win32", ""
    names = window_ops.detect(env, None)
    wayland = bool(env.get("WAYLAND_DISPLAY")) or env.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    if names == "kwin":
        return ("kwin", "") if dbus_client.bus_addresses(env) else ("", "no_dbus")
    if wayland:
        return "", ("gnome_wayland" if names == "gnome" else "wayland_other")
    if not env.get("DISPLAY"):
        return "", "no_display" if env.get("XDG_SESSION_TYPE", "").lower() == "x11" else "no_session"
    sock = x11_socket_path(env.get("DISPLAY", ""))
    if sock is None or not (exists or os.path.exists)(sock):
        return "", "no_display"
    return "x11", ""


def available(environ=None, windows=None, exists=None):
    """(True, "") when the focus can be followed here, else (False, reason).
    Looks at the environment only: nothing is connected."""
    name, reason = backend_name(environ, windows, exists)
    return (True, "") if name else (False, reason)


# ── KDE: a KWin script calling back over D-Bus ───────────────────────────────

def kwin_focus_script(unique_name):
    """The script text for KWin. `unique_name` is our connection's name on the
    bus (":1.42"); nothing else is embedded. Plasma 6 has windowActivated,
    Plasma 5 clientActivated."""
    if not BUS_NAME_RE.match(unique_name or ""):
        raise ValueError("odd bus name")
    return (
        "// BaseCamp: tells the application which window has the focus\n"
        "var dest = \"%s\";\n"
        "function report(w) {\n"
        "    if (w === null || w === undefined) {\n"
        "        callDBus(dest, \"%s\", \"%s\", \"%s\", \"\", \"\", \"0\");\n"
        "        return;\n"
        "    }\n"
        "    callDBus(dest, \"%s\", \"%s\", \"%s\", String(w.resourceClass), String(w.resourceName), String(w.pid));\n"
        "}\n"
        "if (workspace.windowActivated) {\n"
        "    workspace.windowActivated.connect(report);\n"
        "    report(workspace.activeWindow);\n"
        "} else {\n"
        "    workspace.clientActivated.connect(report);\n"
        "    report(workspace.activeClient);\n"
        "}\n"
    ) % (unique_name, FOCUS_PATH, FOCUS_IFACE, FOCUS_MEMBER, FOCUS_PATH, FOCUS_IFACE, FOCUS_MEMBER)


def info_from_call(args):
    """The info a Changed(sss) call carries; None for "no window" (empty class and pid 0)."""
    if len(args) != 3 or not all(isinstance(a, str) for a in args):
        return False                       # not ours: ignored
    cls, name, pid = args
    info = make_info(cls, name, pid)
    if not info["cls"] and not info["name"] and not info["pid"]:
        return None
    return info


class KWinBackend:
    def __init__(self, connect=None, script_dir=None, recheck_s=SCRIPT_RECHECK_S):
        self._connect = connect
        self._script_dir = script_dir
        self.recheck_s = recheck_s
        self._stop = threading.Event()
        self._thread = None
        self._ready = threading.Event()
        self.error = ""
        self.loaded = 0                    # how often the script was (re)loaded, for the tests

    def start(self, emit):
        self._emit = emit
        self._stop.clear()
        self._ready.clear()
        self.error = ""
        self._thread = threading.Thread(target=self._run, name="focus-kwin", daemon=True)
        self._thread.start()
        self._ready.wait(5.0)

    def stop(self):
        self._stop.set()
        t, self._thread = self._thread, None
        if t is not None and t is not threading.current_thread():
            t.join(3.0)

    def _scripts(self):
        if self._script_dir:
            return self._script_dir
        from core.platform import paths
        return paths.runtime_dir() or "/tmp"

    def _write(self, text):
        path = os.path.join(self._scripts(), "basecamp-focus.js")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, text.encode("utf-8"))
        finally:
            os.close(fd)
        return path

    def _load(self, conn):
        from core.platform import dbus_client as D
        from core.platform.window_ops import KWIN_DEST
        scripting = ("/Scripting", "org.kde.kwin.Scripting")
        if conn.call(KWIN_DEST, scripting[0], scripting[1], "isScriptLoaded", "s", [SCRIPT_NAME])[0]:
            conn.call(KWIN_DEST, scripting[0], scripting[1], "unloadScript", "s", [SCRIPT_NAME])
        path = self._write(kwin_focus_script(conn.unique_name))
        ident = conn.call(KWIN_DEST, scripting[0], scripting[1], "loadScript", "ss", [path, SCRIPT_NAME])[0]
        try:
            conn.call(KWIN_DEST, "/Scripting/Script%d" % ident, "org.kde.kwin.Script", "run")
        except D.DbusError as e:
            if e.name != "org.freedesktop.DBus.Error.UnknownObject":
                raise
            conn.call(KWIN_DEST, "/%d" % ident, "org.kde.kwin.Script", "run")
        self.loaded += 1

    def _unload(self, conn):
        from core.platform.window_ops import KWIN_DEST
        try:
            conn.call(KWIN_DEST, "/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", [SCRIPT_NAME])
        except Exception:
            pass

    def _run(self):
        conn = None
        try:
            if self._connect is None:
                from core.platform import dbus_client
                conn = dbus_client.session()
            else:
                conn = self._connect()
            self._load(conn)
        except Exception as e:
            self.error = "kwin_failed: %s" % getattr(e, "name", type(e).__name__)
            log.warning("focus watch: the KWin script could not be loaded (%s)", self.error)
            self._ready.set()
            if conn is not None:
                conn.close()
            return
        self._ready.set()
        last_check = time.monotonic()

        def ours(m):
            return (m.get("path") == FOCUS_PATH and m.get("interface") == FOCUS_IFACE
                    and m.get("member") == FOCUS_MEMBER)
        try:
            while not self._stop.is_set():
                msg = conn.wait_method_call(ours, 0.5)
                if msg is not None:
                    try:
                        conn.send_return(msg)
                    except Exception:
                        pass
                    info = info_from_call(msg.get("args") or [])
                    if info is not False:
                        self._emit(info)
                if time.monotonic() - last_check >= self.recheck_s:
                    last_check = time.monotonic()
                    self._recheck(conn)
        except Exception as e:
            self.error = "lost: %s" % type(e).__name__
            log.warning("focus watch: the session bus connection ended (%s)", type(e).__name__)
        finally:
            self._unload(conn)
            conn.close()

    def _recheck(self, conn):
        """KWin restarted (the script is gone): load it again."""
        from core.platform.window_ops import KWIN_DEST
        try:
            loaded = conn.call(KWIN_DEST, "/Scripting", "org.kde.kwin.Scripting", "isScriptLoaded",
                               "s", [SCRIPT_NAME])[0]
            if not loaded:
                self._load(conn)
        except Exception as e:
            log.info("focus watch: checking the KWin script failed (%s)", type(e).__name__)


def cleanup_stale(environ=None, connect=None, script_dir=None, windows=None):
    """On KDE: a KWin script of ours left loaded by a crashed run is unloaded and
    its file removed, once, when the profiles start. Returns True when one was
    unloaded. Anything that goes wrong is ignored."""
    try:
        name, _why = backend_name(environ, windows)
        if name != "kwin":
            return False
        helper = KWinBackend(script_dir=script_dir)
        path = os.path.join(helper._scripts(), "basecamp-focus.js")
        try:
            os.remove(path)
        except OSError:
            pass
        if connect is None:
            from core.platform import dbus_client
            connect = dbus_client.session
        conn = connect()
        try:
            from core.platform.window_ops import KWIN_DEST
            loaded = conn.call(KWIN_DEST, "/Scripting", "org.kde.kwin.Scripting", "isScriptLoaded",
                               "s", [SCRIPT_NAME])[0]
            if loaded:
                helper._unload(conn)
            return bool(loaded)
        finally:
            conn.close()
    except Exception as e:
        log.info("focus watch: no stale script check (%s)", type(e).__name__)
        return False


# ── X11: _NET_ACTIVE_WINDOW on the root window, over our own small client ────

def x11_socket_path(display):
    """The unix socket of a local display (":0", ":0.0", "unix:0"), else None."""
    m = re.match(r"^(?:unix)?:(\d{1,4})(?:\.\d+)?$", display or "")
    return "/tmp/.X11-unix/X%s" % m.group(1) if m else None


def x11_display_number(display):
    m = re.match(r"^(?:unix)?:(\d{1,4})", display or "")
    return m.group(1) if m else ""


def read_xauthority(path, display_number, hostname):
    """The MIT-MAGIC-COOKIE-1 of this display from an .Xauthority file, or b""."""
    try:
        with open(path, "rb") as f:
            data = f.read(1 << 20)
    except OSError:
        return b""
    pos = 0
    try:
        while pos + 2 <= len(data):
            family = struct.unpack(">H", data[pos:pos + 2])[0]
            pos += 2
            parts = []
            for _ in range(4):
                n = struct.unpack(">H", data[pos:pos + 2])[0]
                parts.append(data[pos + 2:pos + 2 + n])
                pos += 2 + n
            addr, number, name, cookie = parts
            if name != b"MIT-MAGIC-COOKIE-1":
                continue
            if number not in (b"", display_number.encode()):
                continue
            if family == 256 and addr.decode("utf-8", "replace") != hostname:
                continue
            if family in (256, 0xFFFF):
                return cookie
    except struct.error:
        return b""
    return b""


class X11Error(Exception):
    pass


class X11Client:
    """The few requests this needs, over a connected `sock` (tests: a fake with
    sendall/recv/settimeout/fileno/close). Replies are read in order; events that
    arrive while a reply is awaited are kept in `events`."""

    PROPERTY_NOTIFY = 28

    def __init__(self, sock):
        self.sock = sock
        self.seq = 0
        self.events = []
        self.root = 0

    # -- wire
    def _read(self, n, timeout=3.0):
        out = b""
        end = time.monotonic() + timeout
        while len(out) < n:
            try:
                chunk = self.sock.recv(n - len(out))
            except (socket.timeout, TimeoutError):
                if time.monotonic() > end:
                    raise X11Error("timeout")
                continue
            if not chunk:
                raise X11Error("the X server closed the connection")
            out += chunk
        return out

    def setup(self, auth_name=b"", auth_data=b""):
        pad = lambda b: b + b"\0" * (-len(b) % 4)       # noqa: E731
        req = struct.pack("<BxHHHHxx", 0x6C, 11, 0, len(auth_name), len(auth_data))
        self.sock.sendall(req + pad(auth_name) + pad(auth_data))
        head = self._read(8)
        body = self._read(struct.unpack("<H", head[6:8])[0] * 4)
        if head[0] != 1:
            raise X11Error("refused: " + body[:80].decode("utf-8", "replace").strip("\0"))
        vendor_len, _maxreq, n_screens, n_formats = struct.unpack("<HHBB", body[16:22])
        at = 32 + vendor_len + (-vendor_len % 4) + 8 * n_formats
        if n_screens < 1 or len(body) < at + 4:
            raise X11Error("odd setup reply")
        self.root = struct.unpack("<I", body[at:at + 4])[0]
        return self.root

    def _send(self, data):
        self.sock.sendall(data)
        self.seq = (self.seq + 1) & 0xFFFF
        return self.seq

    def _message(self, timeout=3.0):
        head = self._read(32, timeout)
        code = head[0] & 0x7F
        if code == 1 or code == 35:
            extra = struct.unpack("<I", head[4:8])[0] * 4
            head += self._read(extra, timeout) if extra else b""
        return code, head

    def _reply(self, seq):
        while True:
            code, data = self._message()
            if code == 0:
                if struct.unpack("<H", data[2:4])[0] == seq:
                    raise X11Error("error %d" % data[1])
                continue
            if code == 1:
                if struct.unpack("<H", data[2:4])[0] == seq:
                    return data
                continue
            self.events.append((code, data))

    # -- requests
    def intern_atom(self, name):
        raw = name.encode("ascii")
        n = len(raw)
        seq = self._send(struct.pack("<BBHHxx", 16, 0, 2 + (n + 3) // 4, n) + raw + b"\0" * (-n % 4))
        return struct.unpack("<I", self._reply(seq)[8:12])[0]

    def select_property_changes(self, window):
        self._send(struct.pack("<BxHIII", 2, 4, window, 0x800, 0x400000))

    def get_property(self, window, prop, max_units=256):
        """(type atom, format, bytes) of a property, None when it is not there or the window is gone."""
        seq = self._send(struct.pack("<BBHIIIII", 20, 0, 6, window, prop, 0, 0, max_units))
        try:
            data = self._reply(seq)
        except X11Error:
            return None
        fmt, typ, _after, units = data[1], *struct.unpack("<III", data[8:20])
        if not fmt or not units:
            return None
        size = units * (fmt // 8)
        return typ, fmt, data[32:32 + size]

    # -- events
    def next_event(self, timeout):
        """The next event (code, data) or None after `timeout` seconds."""
        if self.events:
            return self.events.pop(0)
        r, _w, _x = select.select([self.sock], [], [], timeout) if hasattr(self.sock, "fileno") else ([1], [], [])
        if not r:
            return None
        code, data = self._message()
        return None if code in (0, 1) else (code, data)


class X11Backend:
    def __init__(self, environ=None, connect=None):
        self._environ = environ
        self._connect = connect
        self._stop = threading.Event()
        self._thread = None
        self._ready = threading.Event()
        self.error = ""

    def start(self, emit):
        self._emit = emit
        self._stop.clear()
        self._ready.clear()
        self.error = ""
        self._thread = threading.Thread(target=self._run, name="focus-x11", daemon=True)
        self._thread.start()
        self._ready.wait(5.0)

    def stop(self):
        self._stop.set()
        t, self._thread = self._thread, None
        if t is not None and t is not threading.current_thread():
            t.join(3.0)

    def _open(self):
        env = _env(self._environ)
        display = env.get("DISPLAY", "")
        path = x11_socket_path(display)
        if path is None:
            raise X11Error("no local display")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        try:
            sock.connect(path)
        except OSError:
            sock.close()
            raise
        xauth = env.get("XAUTHORITY") or os.path.join(os.path.expanduser("~"), ".Xauthority")
        cookie = read_xauthority(xauth, x11_display_number(display), socket.gethostname())
        return sock, (b"MIT-MAGIC-COOKIE-1" if cookie else b""), cookie

    def _run(self):
        client = None
        try:
            if self._connect is not None:
                sock, name, cookie = self._connect()
            else:
                sock, name, cookie = self._open()
            client = X11Client(sock)
            root = client.setup(name, cookie)
            atoms = {n: client.intern_atom(n) for n in ("_NET_ACTIVE_WINDOW", "_NET_WM_PID", "WM_CLASS")}
            client.select_property_changes(root)
        except Exception as e:
            self.error = "x11_failed: %s" % type(e).__name__
            log.warning("focus watch: the X server could not be reached (%s)", type(e).__name__)
            self._ready.set()
            return
        self._ready.set()
        try:
            self._emit(self._active(client, root, atoms))
            while not self._stop.is_set():
                ev = client.next_event(0.5)
                if ev is None:
                    continue
                code, data = ev
                if code != X11Client.PROPERTY_NOTIFY:
                    continue
                window, atom = struct.unpack("<II", data[4:12])
                if window == root and atom == atoms["_NET_ACTIVE_WINDOW"]:
                    self._emit(self._active(client, root, atoms))
        except Exception as e:
            self.error = "lost: %s" % type(e).__name__
            log.warning("focus watch: the X connection ended (%s)", type(e).__name__)
        finally:
            try:
                client.sock.close()
            except Exception:
                pass

    @staticmethod
    def _active(client, root, atoms):
        prop = client.get_property(root, atoms["_NET_ACTIVE_WINDOW"], 1)
        if prop is None or prop[1] != 32 or len(prop[2]) < 4:
            return None
        win = struct.unpack("<I", prop[2][:4])[0]
        if not win:
            return None
        pid = 0
        p = client.get_property(win, atoms["_NET_WM_PID"], 1)
        if p is not None and p[1] == 32 and len(p[2]) >= 4:
            pid = struct.unpack("<I", p[2][:4])[0]
        name = cls = ""
        c = client.get_property(win, atoms["WM_CLASS"], 128)
        if c is not None and c[1] == 8:
            parts = c[2].split(b"\0")
            name = parts[0].decode("latin-1") if parts else ""
            cls = parts[1].decode("latin-1") if len(parts) > 1 else ""
        return make_info(cls, name, pid)


# ── Windows: SetWinEventHook(EVENT_SYSTEM_FOREGROUND) ────────────────────────

class WinBackend:
    EVENT_SYSTEM_FOREGROUND = 3
    WINEVENT_OUTOFCONTEXT = 0
    WM_QUIT = 0x12
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    def __init__(self):
        self._thread = None
        self._tid = 0
        self._ready = threading.Event()
        self.error = ""

    def start(self, emit):
        self._emit = emit
        self._ready.clear()
        self.error = ""
        self._thread = threading.Thread(target=self._run, name="focus-win", daemon=True)
        self._thread.start()
        self._ready.wait(5.0)

    def stop(self):
        t, self._thread = self._thread, None
        if self._tid:
            import ctypes
            ctypes.WinDLL("user32").PostThreadMessageW(self._tid, self.WM_QUIT, 0, 0)
        if t is not None and t is not threading.current_thread():
            t.join(3.0)

    @staticmethod
    def image_path(pid):
        """The program file of a process, "" when it cannot be asked (a protected process)."""
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        k32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                   ctypes.POINTER(wintypes.DWORD))
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        h = k32.OpenProcess(WinBackend.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buf))
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return buf.value
            return ""
        finally:
            k32.CloseHandle(h)

    def _report(self, hwnd):
        import ctypes
        from ctypes import wintypes
        if not hwnd:
            self._emit(None)
            return
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = self.image_path(pid.value) if pid.value else ""
        base = os.path.basename(exe.replace("\\", "/"))
        self._emit(make_info(base, base, pid.value, exe))

    def _run(self):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        proc_type = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG,
                                       wintypes.LONG, wintypes.DWORD, wintypes.DWORD)

        def on_event(_hook, _event, hwnd, id_object, _id_child, _thread, _time):
            if id_object == 0 and hwnd:        # OBJID_WINDOW
                try:
                    self._report(hwnd)
                except Exception:
                    log.exception("focus watch: reading the foreground window failed")
        callback = proc_type(on_event)         # kept alive while the hook lives
        user32.SetWinEventHook.restype = wintypes.HANDLE
        user32.SetWinEventHook.argtypes = (wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE, proc_type,
                                           wintypes.DWORD, wintypes.DWORD, wintypes.DWORD)
        user32.UnhookWinEvent.argtypes = (wintypes.HANDLE,)
        user32.GetForegroundWindow.restype = wintypes.HWND
        self._tid = k32.GetCurrentThreadId()
        hook = user32.SetWinEventHook(self.EVENT_SYSTEM_FOREGROUND, self.EVENT_SYSTEM_FOREGROUND, None,
                                      callback, 0, 0, self.WINEVENT_OUTOFCONTEXT)
        if not hook:
            self.error = "win32_failed"
            log.warning("focus watch: SetWinEventHook failed")
            self._ready.set()
            return
        self._ready.set()
        try:
            try:
                self._report(user32.GetForegroundWindow())
            except Exception:
                log.exception("focus watch: reading the foreground window failed")
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            user32.UnhookWinEvent(hook)


# ── The watch ────────────────────────────────────────────────────────────────

class FakeBackend:
    """For tests: `push(info)` is a focus change."""

    def __init__(self):
        self.started = False
        self.stopped = False
        self._emit = None

    def start(self, emit):
        self.started, self.stopped, self._emit = True, False, emit

    def stop(self):
        self.stopped, self.started = True, False

    def push(self, info):
        if self._emit is not None:
            self._emit(info)


def make_backend(environ=None, windows=None):
    name, reason = backend_name(environ, windows)
    if not name:
        raise FocusUnavailable(reason)
    if name == "kwin":
        return KWinBackend()
    if name == "x11":
        return X11Backend(environ)
    return WinBackend()


class FocusWatch:
    def __init__(self, backend=None, environ=None, windows=None):
        self._backend = backend
        self._environ = environ
        self._windows = windows
        self._lock = threading.Lock()
        self._callback = None
        self._have = False
        self._last = None
        self.running = False

    @property
    def error(self):
        return getattr(self._backend, "error", "") if self._backend is not None else ""

    def start(self, callback):
        """Begin to report; FocusUnavailable (with the reason) where this desktop cannot say."""
        if self.running:
            return
        backend = self._backend or make_backend(self._environ, self._windows)
        self._backend = backend
        self._callback, self._have, self._last = callback, False, None
        self.running = True
        try:
            backend.start(self._emit)
        except BaseException:
            self.running = False
            self._callback = None
            raise

    def stop(self):
        if not self.running:
            return
        self.running = False
        self._callback = None
        try:
            self._backend.stop()
        except Exception:
            log.exception("focus watch: stopping failed")

    def _emit(self, info):
        cb = self._callback
        if cb is None:
            return
        with self._lock:
            if self._have and info == self._last:
                return
            self._have, self._last = True, info
        try:
            cb(info)
        except Exception:
            log.exception("focus watch: the callback failed")
