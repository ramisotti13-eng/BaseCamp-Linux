"""The ScreenCast portal: pick a window or a monitor, get a PipeWire stream.

    sc = ScreenCast()
    sc.info()                         # {"version", "types", "cursor", "persist"} or PortalError no_portal
    got = sc.start("window")          # the desktop's own picker; {"node", "size", "restore_token"}
    fd = sc.open_remote()             # the PipeWire connection, to hand to a child process
    sc.closed()                       # the desktop ended the sharing
    sc.close()

The portal asks the user (the picker is the consent); nothing is accepted
here on the user's behalf. The choice is remembered by the portal when it is
version 4 or newer (persist_mode 2 and a restore_token the caller keeps).
One Connection is kept for the session's life: the portal ends the cast when
our connection closes. Nothing is logged of a stream but its node id and size.
"""
import itertools
import logging
import threading

from core.platform import dbus_client as D

log = logging.getLogger("basecamp.core.screencast")

IFACE = "org.freedesktop.portal.ScreenCast"
SESSION_IFACE = "org.freedesktop.portal.Session"
SOURCE_MONITOR = 1
SOURCE_WINDOW = 2
CURSOR_HIDDEN = 1
CURSOR_EMBEDDED = 2
PERSIST_UNTIL_REVOKED = 2
START_TIMEOUT_S = 180

_NO_PORTAL = ("org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner",
              "org.freedesktop.DBus.Error.UnknownInterface", "org.freedesktop.DBus.Error.UnknownObject",
              "org.freedesktop.DBus.Error.UnknownMethod", "org.freedesktop.DBus.Error.UnknownProperty")
_sessions = itertools.count(1)


class PortalError(Exception):
    """`code`: no_portal, cancelled, failed, no_stream, no_fd, closed."""

    def __init__(self, code, detail=""):
        super().__init__(code if not detail else "%s: %s" % (code, detail))
        self.code = code


def _portal_error(e):
    return PortalError("no_portal" if e.name in _NO_PORTAL else "failed", e.name)


class ScreenCast:
    def __init__(self, connect=D.session):
        self._connect = connect
        self._conn = None
        self._session = None
        self._closed = False
        self._lock = threading.RLock()
        self._info = None

    def _connection(self):
        if self._conn is None:
            try:
                self._conn = self._connect()
            except (OSError, D.DbusError) as e:
                raise PortalError("no_portal", type(e).__name__)
        return self._conn

    def info(self):
        with self._lock:
            if self._info is not None:
                return self._info
            conn = self._connection()
            try:
                version = int(conn.get_property(D.PORTAL_DEST, D.PORTAL_PATH, IFACE, "version", timeout=3.0))
                types = int(conn.get_property(D.PORTAL_DEST, D.PORTAL_PATH, IFACE, "AvailableSourceTypes", timeout=3.0))
                try:
                    cursors = int(conn.get_property(D.PORTAL_DEST, D.PORTAL_PATH, IFACE,
                                                    "AvailableCursorModes", timeout=3.0))
                except D.DbusError:
                    cursors = 0
            except D.DbusError as e:
                raise PortalError("no_portal", e.name)
            self._info = {"version": version,
                          "types": [n for bit, n in ((SOURCE_MONITOR, "monitor"), (SOURCE_WINDOW, "window"))
                                    if types & bit],
                          "cursor": bool(cursors & CURSOR_EMBEDDED),
                          "persist": version >= 4}
            return self._info

    def start(self, kind, restore_token=None, timeout=START_TIMEOUT_S):
        """Show the desktop's picker for a "window" or a "monitor"."""
        if kind not in ("window", "monitor"):
            raise PortalError("failed", "unknown kind")
        with self._lock:
            info = self.info()
            conn = self._connection()
            self._closed = False
            try:
                code, res = D.portal_request(
                    conn, D.PORTAL_PATH, IFACE, "CreateSession", "a{sv}",
                    [{"session_handle_token": D.Variant("s", "bcsession%d" % next(_sessions))}], {}, timeout=30.0)
                if code != 0 or not res.get("session_handle"):
                    raise PortalError("failed", "CreateSession")
                self._session = str(res["session_handle"])
                try:
                    conn.add_match("type='signal',interface='%s',member='Closed',path='%s'"
                                   % (SESSION_IFACE, self._session))
                except D.DbusError:
                    pass
                opts = {"types": D.Variant("u", SOURCE_WINDOW if kind == "window" else SOURCE_MONITOR),
                        "multiple": D.Variant("b", False),
                        "cursor_mode": D.Variant("u", CURSOR_EMBEDDED if info["cursor"] else CURSOR_HIDDEN)}
                if info["persist"]:
                    opts["persist_mode"] = D.Variant("u", PERSIST_UNTIL_REVOKED)
                    if restore_token:
                        opts["restore_token"] = D.Variant("s", str(restore_token))
                code, _res = D.portal_request(conn, D.PORTAL_PATH, IFACE, "SelectSources", "oa{sv}",
                                              [self._session, opts], {}, timeout=30.0)
                if code != 0:
                    raise PortalError("failed", "SelectSources")
                code, res = D.portal_request(conn, D.PORTAL_PATH, IFACE, "Start", "osa{sv}",
                                             [self._session, "", {}], {}, timeout=timeout)
            except D.DbusError as e:
                self._drop()
                raise _portal_error(e)
            except PortalError:
                self._drop()
                raise
            if code == 1:
                self._drop()
                raise PortalError("cancelled")
            if code != 0:
                self._drop()
                raise PortalError("failed", "Start")
            streams = res.get("streams") or []
            if not streams:
                self._drop()
                raise PortalError("no_stream")
            node, props = streams[0]
            size = props.get("size") if isinstance(props, dict) else None
            size = tuple(size) if isinstance(size, (tuple, list)) and len(size) == 2 else None
            log.info("screencast: node %s size %s", node, size)
            return {"node": int(node), "size": size, "restore_token": res.get("restore_token") or None}

    def open_remote(self):
        with self._lock:
            if self._session is None:
                raise PortalError("closed")
            try:
                values, fds = self._connection().call_fds(D.PORTAL_DEST, D.PORTAL_PATH, IFACE,
                                                          "OpenPipeWireRemote", "oa{sv}", [self._session, {}])
            except D.DbusError as e:
                raise _portal_error(e)
            if not fds:
                raise PortalError("no_fd")
            for extra in fds[1:]:
                D._close_fd(extra)
            return fds[0]

    def closed(self):
        with self._lock:
            if self._closed:
                return True
            if self._conn is None or self._session is None:
                return False
            session = self._session
            try:
                msg = self._conn.wait_signal(
                    lambda m: m["member"] == "Closed" and m["interface"] == SESSION_IFACE
                    and m["path"] == session, 0)
            except (D.DbusError, ValueError):
                self._closed = True            # the connection is gone: so is the cast
                return True
            if msg is not None:
                self._closed = True
            return self._closed

    def _drop(self):
        session, self._session = self._session, None
        if session and self._conn is not None:
            try:
                self._conn.call(D.PORTAL_DEST, session, SESSION_IFACE, "Close", timeout=2.0)
            except Exception:
                pass

    def close(self):
        with self._lock:
            try:
                self._drop()
            finally:
                conn, self._conn = self._conn, None
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
