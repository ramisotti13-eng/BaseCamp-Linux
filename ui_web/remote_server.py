"""Remote access: the page and a narrow bridge for paired phones in the LAN.

It decides nothing itself: who is paired, what a phone may call, what it may
see and which pictures it may name all come from the `remote` core service
(core/remote). Built from the development server's pieces (devserver.py).

    GET  /, /pair             remote.html (the phone page), without a cookie
    GET  /app                 index.html (the whole interface) for a paired
                              device; without a cookie a redirect to /
    GET  /dashboard           dashboard.html (the tablet dashboard), the same
    GET  /<file>              the other static files (public app code)
    POST /api/pair            {code, name} -> {ok}, and the cookie bc_remote
    POST /api/call            {"cmd", "params"} (or the parameters beside
                              "cmd"): only what remote.check() allows for
                              the device's rights (pads, or menu with the
                              box), the reply through remote.redact();
                              remote.whoami answers {device, rights,
                              allow_shell} itself, and sets the cookie again
                              (Max-Age a year from this visit)
    GET  /api/events          server-sent events: the topics the rights
                              allow (policy.topic_allowed: never remote.*),
                              payloads redacted; ends when the device is
                              removed or the server stops; phone.rights
                              {rights, allow_shell} when the PC changed the
                              box for the whole menu or the shell box
    GET  /api/image?path=&size=[&animated=1][&raw=1]
                              (animated=1: an animated GIF keeps its frames)
                              DisplayPad key pictures, the DisplayPad
                              library, the virtual pads' pictures and the
                              device's own uploads; with the whole menu
                              also what the window may show, but never
                              another device's uploads
    POST /api/upload?kind=&name=
                              the file as the body (application/octet-
                              stream, at most 20 MB) -> {ok, path}: an
                              upload of this device (core/remote/
                              uploads.py; kinds image and gif with pads
                              rights, also profile, pad and json with menu)
    POST /api/save            {name} -> {ok, path, url}: a path an export
                              may write, fetched once from url
                              (/api/download/<token>) within 2 minutes
    GET  /api/download/<token>
                              that file, once, to the device that asked

At most MAX_CONNECTIONS (32) connections are served at once, at most
MAX_PER_ADDRESS (8) from one address; one more is closed as soon as it is
accepted. The request line and headers must be in within HEAD_TIMEOUT_S
(10 s, in all, not per read) until the connection has shown a paired
device's cookie; after that the next request may take IDLE_TIMEOUT_S (60 s)
to come, and an event stream, whose head is in, lives on. A POST body is at most 64 KiB (an upload
20 MB), its Content-Length checked before anything is read (411 without
one, 413 above it). Every other /api/ request needs a paired device's
cookie, else 401 {ok: false, error: "not paired"}. A refusal by the guard or
the allowlist is 403 with the reason in {ok: false, error} ("locked" while
the PC is locked).

The guard: the Host header must be an address of this machine or its
hostname (also with .local) with the server's port (no DNS rebinding), an
Origin must be http://<that Host> (no foreign page), a POST must be
application/json, an upload application/octet-stream (a foreign form needs a
CORS preflight, never granted).

It listens on IPv4 only (0.0.0.0), so a bracketed IPv6 Host is never one of
its own. Remote access is for the home network only: a connection from any
other address than this PC, a private LAN address (RFC 1918) or a link-local
one is closed as soon as it is accepted (_is_local_peer), so a forwarded
router port or a public address on the PC does not open it to the internet.
RemoteHost runs a server exactly while remote access is on.
"""
import errno
import ipaddress
import json
import logging
import os
import queue
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core.remote import policy
from core.remote.service import lan_addresses
from core.remote.uploads import MAX_BYTES as MAX_UPLOAD, PAD_KINDS, UPLOAD_KINDS, UploadError
from ui_web.devserver import read_json, send, serve_static, stream_events

log = logging.getLogger("basecamp.ui_web.remote")

# Windows answers a taken port with WSAEADDRINUSE (10048) or, when the other
# program holds it in a way SO_REUSEADDR cannot share, WSAEACCES (10013).
_WIN_PORT_TAKEN = (10013, 10048)


def _port_taken(exc):
    """Did binding fail because another program has the port?"""
    return exc.errno == errno.EADDRINUSE or getattr(exc, "winerror", None) in _WIN_PORT_TAKEN

COOKIE = "bc_remote"
COOKIE_MAX_AGE = 31536000
#: The phone page, for / and /pair.
PAGE = "remote.html"
#: The whole interface, for /app.
APP_PAGE = "index.html"
#: The tablet dashboard, for /dashboard.
DASHBOARD_PAGE = "dashboard.html"
WHOAMI = "remote.whoami"
#: The event a phone gets when its rights or the shell box changed:
#: {rights, allow_shell}, the same as remote.whoami says.
RIGHTS_EVENT = "phone.rights"
DOWNLOAD = "/api/download/"
PRESS = "displaypad.press_key"
#: A Host that is not among the known addresses makes them be looked up
#: again, at most this often (an address the DHCP server just handed out).
ADDRESSES_TTL_S = 2.0
#: A kept-alive connection that sends nothing for this long is closed.
IDLE_TIMEOUT_S = 60
NOT_PAIRED = {"ok": False, "error": "not paired"}
#: The largest request body taken (pairing is reachable without a cookie).
MAX_BODY = 64 * 1024
#: An open event stream asks again this often whether its device is still
#: paired (beside the remote.device_removed event, which ends it at once).
REAUTH_S = 15.0
#: Connections served at once; one more is closed at once (a phone page
#: needs a few: its event stream, a call, some pictures).
MAX_CONNECTIONS = 32
#: Connections served at once from one address: one device in the LAN
#: cannot take every slot.
MAX_PER_ADDRESS = 8
#: The request line and headers of a connection that has not shown a paired
#: device's cookie yet must have arrived this many seconds after the server
#: started to wait for them (in all, not per read).
HEAD_TIMEOUT_S = 10.0


class _CappedServer(ThreadingHTTPServer):
    """A ThreadingHTTPServer that serves at most MAX_CONNECTIONS
    connections at once, at most MAX_PER_ADDRESS from one address, and
    closes any more as soon as it accepts them. A request head that is late
    (head_started/head_done) is cut on the serving loop (service_actions)."""

    daemon_threads = True

    def server_bind(self):
        # Where the system has SO_EXCLUSIVEADDRUSE (Windows), SO_REUSEADDR would let
        # another program bind the same port beside us and take our phones' requests:
        # bind exclusively there instead. Elsewhere SO_REUSEADDR only skips TIME_WAIT.
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        super().server_bind()

    def __init__(self, address, handler, cap=MAX_CONNECTIONS):
        self._slots = threading.BoundedSemaphore(cap)
        self._count_lock = threading.Lock()
        self._per_address = {}          # address -> connections served now
        self._heads = {}                # connection -> deadline of its request head
        self._late = set()              # connections cut for a late head
        super().__init__(address, handler)

    def _take_address(self, address):
        with self._count_lock:
            n = self._per_address.get(address, 0)
            if n >= MAX_PER_ADDRESS:
                return False
            self._per_address[address] = n + 1
            return True

    def _free_address(self, address):
        with self._count_lock:
            n = self._per_address.get(address, 0) - 1
            if n > 0:
                self._per_address[address] = n
            else:
                self._per_address.pop(address, None)

    def verify_request(self, request, client_address):
        """Only this PC and the home network (see the module's doc)."""
        return _is_local_peer(client_address[0] if client_address else "")

    def process_request(self, request, client_address):
        address = client_address[0] if client_address else ""
        if not self._take_address(address):
            self.shutdown_request(request)
            return
        if not self._slots.acquire(blocking=False):
            self._free_address(address)
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()       # no thread took it
            self._free_address(address)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._count_lock:
                self._heads.pop(request, None)
                self._late.discard(request)
            self._slots.release()
            self._free_address(client_address[0] if client_address else "")

    # ── The request head's deadline ──────────────────────────────────────────
    def head_started(self, conn, seconds):
        with self._count_lock:
            self._heads[conn] = time.monotonic() + seconds

    def head_done(self, conn):
        """False when the head came too late (the connection was cut)."""
        with self._count_lock:
            self._heads.pop(conn, None)
            return conn not in self._late

    def was_cut(self, conn):
        with self._count_lock:
            return conn in self._late

    def service_actions(self):
        """Every poll of the serving loop: cut the connections whose request
        head is late (a read blocked on them returns at once)."""
        super().service_actions()
        now = time.monotonic()
        with self._count_lock:
            late = [c for c, t in self._heads.items() if t <= now]
            for c in late:
                del self._heads[c]
                self._late.add(c)
        for c in late:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class _Stream:
    """One device's event stream."""

    def __init__(self, device_id):
        self.device_id = device_id
        self.q = queue.Queue(maxsize=1000)
        self.closed = threading.Event()
        self.checked = time.monotonic()

    def end(self):
        self.closed.set()
        try:
            self.q.put_nowait(None)     # wakes the stream at once
        except queue.Full:
            pass                        # it is busy and sees `closed` next


class RemoteServer:
    """The phone page and the bridge for paired devices, on `host`:`port`.
    Raises OSError when the port cannot be had (errno EADDRINUSE: taken)."""

    def __init__(self, bridge, static_dir, remote, port, host="0.0.0.0"):
        self.bridge = bridge
        self.remote = remote
        self.static_dir = os.path.realpath(static_dir)
        self.closing = threading.Event()
        self._lock = threading.Lock()
        self._streams = set()
        self._conns = set()
        self._addrs = frozenset()
        self._addrs_at = None
        self._stopped = False
        self._stop_lock = threading.Lock()
        self._stop_done = set()         # the steps of stop() that went through
        self.httpd = _CappedServer((host, port), _handler_for(self))
        self.port = self.httpd.server_address[1]
        self.host = host
        self._remove_sink = bridge.events.add_sink(self._broadcast)
        # Straight from the bus, not through the bridge's batches: a burst
        # past the bridge's bounded queue must not drop a removal.
        self._unsubscribe = remote.bus.subscribe("remote.device_removed",
                                                 self._device_removed)
        # A change of the rights or the shell box is told to the open phones
        # (the event "phone.rights"), which draw their menus again.
        self._rights = self._rights_now()
        self._unsubscribe_rights = remote.bus.subscribe("remote.changed", self._settings_changed)
        self._thread = None

    @property
    def url(self):
        host = self.host
        if host in ("", "0.0.0.0"):
            found = lan_addresses()
            host = found[0] if found else "127.0.0.1"
        return "http://%s:%d/" % (host, self.port)

    # ── What a request may name ───────────────────────────────────────────────
    def _names(self, refresh=False):
        now = time.monotonic()
        with self._lock:
            stale = self._addrs_at is None or (refresh and now - self._addrs_at >= ADDRESSES_TTL_S)
        if stale:
            names = {"127.0.0.1"}
            try:
                names.update(lan_addresses())
            except Exception:
                log.exception("listing this machine's addresses failed")
            hostname = (socket.gethostname() or "").strip().lower().rstrip(".")
            for h in (hostname, hostname.split(".")[0]):
                if h:
                    names.update((h, h + ".local"))
            with self._lock:
                self._addrs = frozenset(names)
                self._addrs_at = now
        with self._lock:
            return self._addrs

    def host_ok(self, host, client=None):
        """Is `host` (the Host header, lower case) <own address or
        hostname>:<port>? `localhost` only when the request comes from this
        PC itself (`client`, the peer's address): a phone in the LAN has no
        business with that name."""
        suffix = ":%d" % self.port
        if not host.endswith(suffix):
            return False
        name = host[:-len(suffix)]
        if not name or name.startswith("["):
            return False                # IPv6: not listened on
        if name == "localhost":
            return _is_loopback(client)
        return name in self._names() or name in self._names(refresh=True)

    def picture_ok(self, path):
        """A picture a phone may see or name: the DisplayPad library or a
        virtual pad's folder (remote.image_ok), or one a DisplayPad key or a
        virtual pad's key carries now."""
        try:
            return bool(self.remote.image_ok(path) or self.bridge.key_picture(path))
        except Exception:
            log.exception("checking a picture for a phone failed")
            return False

    def shown_ok(self, device_id, path):
        """A picture /api/image shows to `device_id`: picture_ok, its own
        uploads, and with the whole menu what the window may show
        (Bridge.allowed) except other devices' uploads."""
        uploads = self.remote.uploads
        if uploads.owns(device_id, path):
            return True
        if self.picture_ok(path):
            return True
        try:
            if self.remote.rights() != "menu" or not self.bridge.allowed(path):
                return False
        except Exception:
            log.exception("checking a picture for a phone failed")
            return False
        real = os.path.realpath(path)
        root = os.path.realpath(uploads.root)
        return not (real == root or real.startswith(root + os.sep))

    # ── Event streams ─────────────────────────────────────────────────────────
    def _device_removed(self, _topic, payload):
        self.end_device({payload.get("id")})

    def _rights_now(self):
        """What a phone's menus depend on: {rights, allow_shell}."""
        try:
            return {"rights": self.remote.rights(),
                    "allow_shell": bool(self.remote.settings()["allow_shell"])}
        except Exception:
            log.exception("reading the phones' rights failed")
            return {"rights": "pads", "allow_shell": False}

    def _settings_changed(self, _topic, _payload):
        now = self._rights_now()
        with self._lock:
            if now == self._rights:
                return
            self._rights = now
            streams = list(self._streams)
        data = json.dumps([{"topic": RIGHTS_EVENT, "payload": now}])
        for st in streams:
            if st.closed.is_set():
                continue
            try:
                st.q.put_nowait(data)
            except queue.Full:
                pass            # that phone is not reading: its next whoami tells it

    def _broadcast(self, batch):
        try:
            rights = self.remote.rights()
        except Exception:
            rights = "pads"
        events = [ev for ev in batch if policy.topic_allowed(ev.get("topic"), rights)]
        if not events:
            return
        data = json.dumps(self.remote.redact(events), ensure_ascii=True)
        with self._lock:
            streams = list(self._streams)
        for st in streams:
            if st.closed.is_set():
                continue
            try:
                st.q.put_nowait(data)
            except queue.Full:
                pass            # that phone is not reading: it loses events

    def open_stream(self, device_id):
        st = _Stream(device_id)
        with self._lock:
            self._streams.add(st)
        return st

    def close_stream(self, st):
        with self._lock:
            self._streams.discard(st)

    def end_device(self, device_ids):
        """End the event streams of these devices."""
        with self._lock:
            streams = [st for st in self._streams if st.device_id in device_ids]
        for st in streams:
            st.end()

    @property
    def streams(self):
        with self._lock:
            return len(self._streams)

    # ── Connections ───────────────────────────────────────────────────────────
    def _track(self, conn):
        with self._lock:
            self._conns.add(conn)

    def _untrack(self, conn):
        with self._lock:
            self._conns.discard(conn)

    # ── Running ───────────────────────────────────────────────────────────────
    def start(self):
        """Serve on a thread of its own."""
        try:
            self.remote.uploads.cleanup()
        except Exception:
            log.exception("cleaning the phones' uploads failed")
        self._thread = threading.Thread(target=self.httpd.serve_forever,
                                        kwargs={"poll_interval": 0.25},
                                        daemon=True, name="remote-server")
        self._thread.start()
        return self

    def _step(self, name, fn):
        """Run one step of stop() once: a step that went through is not run
        again by a retry, one that raised is."""
        if name not in self._stop_done:
            fn()
            self._stop_done.add(name)

    def stop(self):
        """Stop serving: every stream ends, every connection is cut, the
        port is free. When a step fails the error is raised and the server
        is not marked as stopped: calling stop() again does what is left."""
        with self._stop_lock:
            if self._stopped:
                return
            self.closing.set()
            with self._lock:
                streams = list(self._streams)
            self._step("sink", self._remove_sink)
            self._step("bus", self._unsubscribe)
            self._step("bus_rights", self._unsubscribe_rights)
            for st in streams:
                st.end()
            if self._thread is not None:
                self._step("shutdown", self.httpd.shutdown)
            self._step("close", self.httpd.server_close)
            with self._lock:
                conns = list(self._conns)
            for conn in conns:
                # A kept-alive connection must not outlive the server: its next
                # request would still reach the core.
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            if self._thread is not None:
                self._thread.join(2.0)
            self._stopped = True


def _is_loopback(address):
    """Is `address` (a peer's IP as text) this PC: 127.0.0.0/8, ::1, or an
    IPv4-mapped IPv6 address of the same?"""
    try:
        addr = ipaddress.ip_address(str(address).split("%", 1)[0])
    except ValueError:
        return False
    if getattr(addr, "ipv4_mapped", None) is not None:
        addr = addr.ipv4_mapped
    return addr.is_loopback


_LOCAL_NETS = (ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("172.16.0.0/12"),
               ipaddress.ip_network("192.168.0.0/16"), ipaddress.ip_network("169.254.0.0/16"))


def _is_local_peer(address):
    """May a peer at `address` (its IP as text) connect: this PC, or the home
    network (RFC 1918 private or link-local IPv4; IPv4-mapped IPv6 the same)?
    Public addresses, carrier NAT (100.64.0.0/10) and anything else: no."""
    if _is_loopback(address):
        return True
    try:
        addr = ipaddress.ip_address(str(address).split("%", 1)[0])
    except ValueError:
        return False
    if getattr(addr, "ipv4_mapped", None) is not None:
        addr = addr.ipv4_mapped
    return addr.version == 4 and any(addr in net for net in _LOCAL_NETS)


def _cookie(token):
    """The Set-Cookie value for the pairing token: a year from now."""
    return "%s=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d" % (COOKIE, token, COOKIE_MAX_AGE)


def _name_from_agent(agent):
    """A device name from a User-Agent, when the page sent none."""
    agent = agent or ""
    for needle, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
                         ("Windows", "Windows PC"), ("Macintosh", "Mac"), ("Linux", "Linux")):
        if needle in agent:
            return name
    return "Device"


def _handler_for(server):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = IDLE_TIMEOUT_S
        srv = server
        #: This connection has shown a paired device's cookie: its next
        #: request may come after the idle time, not the short head time.
        known = False

        def log_message(self, fmt, *args):
            pass

        def setup(self):
            super().setup()
            self.srv._track(self.connection)

        def finish(self):
            try:
                super().finish()
            finally:
                self.srv._untrack(self.connection)

        def handle(self):
            try:
                super().handle()
            except OSError:
                if not self.srv.httpd.was_cut(self.connection):
                    raise               # cut for a late head: nothing to say

        def handle_one_request(self):
            # The request line and the headers must be in by a deadline (in
            # all): HEAD_TIMEOUT_S before the connection was known, else the
            # idle time. An event stream is not touched: its head is in.
            self.srv.httpd.head_started(self.connection,
                                        IDLE_TIMEOUT_S if self.known else HEAD_TIMEOUT_S)
            super().handle_one_request()

        def parse_request(self):
            ok = super().parse_request()
            if not self.srv.httpd.head_done(self.connection):
                self.close_connection = True
                return False
            return ok

        # ── Guards ─────────────────────────────────────────────────────────
        def _guard(self, post=False, ctype_wanted="application/json"):
            if self.srv.closing.is_set():
                send(self, 503, {"ok": False, "error": "remote access is stopping"})
                return False
            host = (self.headers.get("Host") or "").strip().lower()
            if not self.srv.host_ok(host, self.client_address[0]):
                send(self, 403, {"ok": False, "error": "wrong host"})
                return False
            origin = self.headers.get("Origin")
            if origin is not None and origin.strip().rstrip("/").lower() != "http://" + host:
                send(self, 403, {"ok": False, "error": "foreign origin"})
                return False
            if post:
                ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if ctype != ctype_wanted:
                    send(self, 415, {"ok": False, "error": "%s only" % ctype_wanted})
                    return False
            return True

        def _token(self):
            for header in self.headers.get_all("Cookie") or []:
                for part in header.split(";"):
                    name, sep, value = part.strip().partition("=")
                    if sep and name.strip() == COOKIE:
                        return value.strip().strip('"')
            return None

        def _device(self):
            """The paired device of the cookie, or None after answering 401."""
            token = self._token()
            dev = None
            if token:
                try:
                    dev = self.srv.remote.authorize(token)
                except Exception:
                    log.exception("authorizing a device failed")
            if dev is None:
                send(self, 401, NOT_PAIRED)
            else:
                self.known = True
            return dev

        def _reply(self, obj):
            send(self, 200, self.srv.remote.redact(obj))

        # ── GET ────────────────────────────────────────────────────────────
        def do_GET(self):
            if not self._guard():
                return
            parts = urllib.parse.urlsplit(self.path)
            path = parts.path
            if path.startswith("/api/"):
                dev = self._device()
                if dev is None:
                    return
                if path == "/api/events":
                    return self._events(dev)
                if path == "/api/image":
                    return self._image(dev, urllib.parse.parse_qs(parts.query))
                if path.startswith(DOWNLOAD):
                    return self._download(dev, path[len(DOWNLOAD):])
                return send(self, 404, {"ok": False, "error": "no such endpoint"})
            return self._static(path)

        def do_HEAD(self):
            if not self._guard():
                return
            path = urllib.parse.urlsplit(self.path).path
            if path.startswith("/api/"):
                if self._device() is None:
                    return
                return send(self, 405, {"ok": False, "error": "not here"})
            return self._static(path)

        def _static(self, path):
            if path in ("/", "/pair"):
                return serve_static(self, self.srv.static_dir, PAGE)
            if path == "/app/":
                return send(self, 302, body=b"", ctype="text/plain", headers=[("Location", "/app")])
            if path == "/dashboard/":
                return send(self, 302, body=b"", ctype="text/plain", headers=[("Location", "/dashboard")])
            if path in ("/app", "/dashboard"):
                # The whole interface and the dashboard only for a paired
                # device; the pairing page otherwise.
                token = self._token()
                dev = None
                if token:
                    try:
                        dev = self.srv.remote.authorize(token)
                    except Exception:
                        log.exception("authorizing a device failed")
                if dev is None:
                    return send(self, 302, body=b"", ctype="text/plain", headers=[("Location", "/")])
                return serve_static(self, self.srv.static_dir,
                                    APP_PAGE if path == "/app" else DASHBOARD_PAGE)
            serve_static(self, self.srv.static_dir, urllib.parse.unquote(path).lstrip("/"))

        def _download(self, dev, token):
            uploads = self.srv.remote.uploads
            path = uploads.take_download(dev["id"], token)
            if path is None:
                return send(self, 404, {"ok": False, "error": "no such download"})
            try:
                with open(path, "rb") as f:
                    body = f.read()
            except OSError:
                return send(self, 404, {"ok": False, "error": "no such download"})
            finally:
                uploads.discard(path)
            name = os.path.basename(path)
            ascii_name = "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "_" for c in name)
            disp = "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (
                ascii_name, urllib.parse.quote(name))
            send(self, 200, body=body, ctype="application/octet-stream",
                 headers=[("Content-Disposition", disp)])

        def _image(self, dev, query):
            path = (query.get("path") or [""])[0]
            size = (query.get("size") or [None])[0]
            if not self.srv.shown_ok(dev["id"], path):
                return send(self, 403, {"ok": False,
                                        "error": "that picture cannot be used from a phone"})
            animated = (query.get("animated") or ["0"])[0] in ("1", "true")
            url = self.srv.bridge.image(path, size, animated)
            if (query.get("raw") or ["0"])[0] in ("1", "true"):
                if url is None:
                    return send(self, 404, body=b"", ctype="image/png")
                import base64
                return send(self, 200, body=base64.b64decode(url.split(",", 1)[1]),
                            ctype="image/gif" if url.startswith("data:image/gif") else "image/png")
            self._reply({"url": url})

        def _events(self, dev):
            st = self.srv.open_stream(dev["id"])
            try:
                # Removed between the cookie check and now: the removal's
                # event may already have gone by.
                try:
                    still = self.srv.remote.authorize(self._token())
                except Exception:
                    still = None
                if still is None:
                    st.end()
                stream_events(self, st.q, lambda: self._stream_over(st))
            finally:
                self.srv.close_stream(st)

        def _stream_over(self, st):
            """Should stream `st` end? Its device is asked for again every
            REAUTH_S seconds."""
            if self.srv.closing.is_set() or st.closed.is_set():
                return True
            now = time.monotonic()
            if now - st.checked >= REAUTH_S:
                st.checked = now
                try:
                    still = self.srv.remote.authorize(self._token())
                except Exception:
                    still = None
                if still is None or still.get("id") != st.device_id:
                    st.end()
                    return True
            return False

        # ── POST ───────────────────────────────────────────────────────────
        def do_POST(self):
            parts = urllib.parse.urlsplit(self.path)
            path = parts.path
            if path == "/api/upload":
                return self._upload(urllib.parse.parse_qs(parts.query))
            if not self._guard(post=True):
                return
            if path == "/api/pair":
                body = self._json()
                if body is not False:
                    self._pair(body)
                return
            dev = self._device()
            if dev is None:
                return
            if path not in ("/api/call", "/api/save"):
                return send(self, 404, {"ok": False, "error": "no such endpoint"})
            body = self._json()
            if body is False:
                return
            if path == "/api/save":
                return self._save(dev, body)
            self._call(dev, body)

        def _length(self, limit):
            """The Content-Length, or None after answering 400, 411 or 413:
            none is 411, one that is not a number 400, more than `limit`
            413. Checked before anything is read."""
            given = self.headers.get("Content-Length")
            if given is None:
                send(self, 411, {"ok": False, "error": "Content-Length needed"})
                return None
            given = given.strip()
            if not given.isdigit() or not given.isascii():
                send(self, 400, {"ok": False, "error": "bad Content-Length"})
                return None
            if len(given) > 12 or int(given) > limit:
                send(self, 413, {"ok": False, "error": "the request is too large"})
                return None
            return int(given)

        def _upload(self, query):
            if not self._guard(post=True, ctype_wanted="application/octet-stream"):
                return
            dev = self._device()
            if dev is None:
                return
            remote = self.srv.remote
            kind = (query.get("kind") or [""])[0]
            name = (query.get("name") or [""])[0]
            kinds = UPLOAD_KINDS if remote.rights() == "menu" else PAD_KINDS
            if kind not in kinds:
                return send(self, 403, {"ok": False, "error": "that kind of file cannot be sent "
                                                             "from this phone: %s" % kind[:20]})
            n = self._length(MAX_UPLOAD)
            if n is None:
                return
            data = self.rfile.read(n) if n else b""
            if len(data) != n:
                return send(self, 400, {"ok": False, "error": "the file was cut short"})
            try:
                path = remote.uploads.save(dev["id"], kind, data, name)
            except UploadError as e:
                return send(self, 400, {"ok": False, "error": str(e), "code": e.code})
            except OSError as e:
                log.warning("an upload could not be stored: %s", e)
                return send(self, 500, {"ok": False, "error": "the file could not be stored"})
            send(self, 200, {"ok": True, "path": path, "name": os.path.basename(path)})

        def _save(self, dev, body):
            name = body.get("name") if isinstance(body, dict) else None
            if not isinstance(name, str) or not name.strip():
                return send(self, 400, {"ok": False, "error": "send {name}"})
            try:
                slot = self.srv.remote.uploads.new_download(dev["id"], name)
            except (UploadError, OSError) as e:
                return send(self, 500, {"ok": False, "error": str(e)})
            send(self, 200, {"ok": True, "path": slot["path"], "url": DOWNLOAD + slot["token"]})

        def _json(self):
            """The JSON body, or False after answering 400, 411 or 413 (see
            _length; at most MAX_BODY)."""
            if self._length(MAX_BODY) is None:
                return False
            try:
                return read_json(self)
            except (ValueError, UnicodeDecodeError) as e:
                send(self, 400, {"ok": False, "error": "bad JSON: %s" % e})
                return False

        def _pair(self, body):
            if not isinstance(body, dict):
                return send(self, 400, {"ok": False, "error": "send {code, name}"})
            name = body.get("name")
            if not isinstance(name, str) or not name.strip():
                name = _name_from_agent(self.headers.get("User-Agent"))
            try:
                token = self.srv.remote.redeem(body.get("code"), name, self.client_address[0],
                                                self._token())
            except Exception:
                log.exception("redeeming a pairing code failed")
                token = None
            if token is None:
                return send(self, 403, {"ok": False, "error": "wrong or expired code"})
            send(self, 200, {"ok": True}, headers=[("Set-Cookie", _cookie(token))])

        def _call(self, dev, body):
            if not isinstance(body, dict):
                return send(self, 400, {"ok": False, "error": "a command must be a JSON object"})
            cmd = body.get("cmd")
            params = body.get("params")
            if not isinstance(params, dict):
                params = {k: v for k, v in body.items() if k != "cmd"}
            if not isinstance(cmd, str) or not cmd:
                return send(self, 400, {"ok": False, "error": "missing \"cmd\""})
            remote = self.srv.remote
            try:
                why = remote.check(cmd, params, self.srv.picture_ok, dev["id"])
            except Exception:
                log.exception("checking %s for a phone failed", cmd)
                why = "not allowed from a phone: %s" % cmd
            if why is not None:
                reply = {"ok": False, "error": why}
                if why.startswith(policy.PC_ONLY_FIELD):
                    reply["code"] = policy.PC_ONLY_FIELD
                return send(self, 403, reply)
            if cmd == WHOAMI:
                # The visit renews the cookie: a year from the last one, not from pairing.
                return send(self, 200, remote.redact(dict(remote.whoami(dev), ok=True)),
                            headers=[("Set-Cookie", _cookie(self._token()))])
            try:
                params = remote.prepare(cmd, params, dev["id"])
            except Exception as e:
                return send(self, 200, {"ok": False, "error": str(e)})
            if cmd == PRESS:
                params = dict(params, remote=True)
            self._reply(self.srv.bridge.call(cmd, params))

    return Handler


class RemoteHost:
    """Runs a RemoteServer exactly while remote access is on, on the port
    the settings name, and moves it when the port changes. Follows
    `remote.changed` on a thread of its own (a bus handler must return at
    once). A port that cannot be had is published as `remote.error {code:
    "port_in_use" | "cannot_listen", port, error}` and kept on the service
    (remote.set_server_error, in settings()["server_error"]) until a server
    runs or access is switched off, so a settings page opened later shows
    it too."""

    def __init__(self, app, bridge, static_dir):
        self.app = app
        self.bridge = bridge
        self.static_dir = static_dir
        self.remote = app.service("remote")
        self.server = None
        self.error = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._quit = threading.Event()
        self._unsubscribe = None
        self._thread = None

    def start(self):
        if self.remote is None or self._thread is not None:
            return self
        self._unsubscribe = self.app.bus.subscribe("remote.changed",
                                                   lambda _t, _p: self._wake.set())
        self._thread = threading.Thread(target=self._loop, daemon=True, name="remote-host")
        self._thread.start()
        self._wake.set()
        return self

    def _loop(self):
        while True:
            self._wake.wait()
            if self._quit.is_set():
                return
            self._wake.clear()
            try:
                self.reconcile()
            except Exception:
                log.exception("following the remote access settings failed")

    def reconcile(self):
        """Start, stop or move the server to match the settings now."""
        with self._lock:
            if self._quit.is_set():
                return
            s = self.remote.settings()
            port = s["port"]
            cur = self.server
            if cur is not None and (not s["enabled"] or cur.port != port):
                cur.stop()              # raises: kept, the next reconcile tries again
                self.server = None
            if not s["enabled"] or self.server is not None:
                # Off, or already serving: nothing has failed now.
                self.error = None
                if s["server_error"]:
                    self.remote.set_server_error(None)
                return
            try:
                srv = RemoteServer(self.bridge, self.static_dir, self.remote, port)
            except OSError as e:
                code = "port_in_use" if _port_taken(e) else "cannot_listen"
                log.warning("remote access cannot listen on port %d: %s", port, e)
                self.error = {"code": code, "port": port, "error": str(e)}
                # Kept on the service first, so a page reading settings() on the event sees it.
                self.remote.set_server_error(self.error)
                self.app.bus.publish("remote.error", **self.error)
                return
            self.server = srv.start()
            self.error = None
            self.remote.set_server_error(None)
            log.info("remote access on %s", srv.url)

    def stop(self):
        """Stop following the settings and stop the server. Never raises."""
        self._quit.set()
        unsub, self._unsubscribe = self._unsubscribe, None
        if unsub is not None:
            unsub()
        self._wake.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(3.0)
        with self._lock:
            cur, self.server = self.server, None
        if cur is not None:
            try:
                cur.stop()
            except Exception:
                log.exception("stopping the remote server failed")
