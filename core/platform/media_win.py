"""Now playing and the player's buttons on Windows, through the media session.

core/platform/media.py hands out SESSIONS below on Windows: the Now Playing
tile (core/dashboard/media.SessionPlayer), the Now Playing plugin and the
Spotify keys (core/spotify_keys.py) read and press through it, where Linux
asks MPRIS.

What is read (Windows.Media.Control, GlobalSystemMediaTransportControls-
SessionManager):

  which session   the current one (what Windows' own media flyout shows),
      else one that plays, else the first; for the Spotify keys only a
      session whose source app id names Spotify ("Spotify.exe", the Store
      app's "SpotifyAB.SpotifyMusic_...!Spotify"), never another player
  per session     title, artist, album (TryGetMediaPropertiesAsync), the
      playback status as MPRIS says it (Playing, Paused, Stopped), position
      and length in seconds (GetTimelineProperties; Windows gives the
      position at LastUpdatedTime, so while playing the time since is
      added), the player's name from its app id
  the cover       the session's thumbnail, written once per picture to a
      file in the runtime folder (paths.runtime_dir()/media-covers, the
      newest KEEP kept) and handed on as a file:// address, the way MPRIS
      hands over a local cover; core/dashboard/media.local_cover_ok accepts
      that folder
  the buttons     TryTogglePlayPauseAsync, TrySkipNextAsync,
      TrySkipPreviousAsync

WinRT and threads: every WinRT object of this module lives on one thread,
"media-winrt", which joins the multithreaded apartment and makes them; no
WinRT object leaves it. An async call is waited for there (IAsyncInfo.wait)
at most OP_WAIT_S and cancelled when it takes longer. Callers hand the thread
plain functions (Worker.call) and get plain results back (dicts, strings,
bools), waiting at most CALL_WAIT_S; stop() waits at most STOP_WAIT_S.

Every WinRT call goes through one API object made on that thread by a
factory; a test hands in a stand-in (set_factory) and nothing real is called.
The real WinRtSessions refuses to be made while BASECAMP_TEST_NO_DESKTOP is
set (tools/run_tests.ps1 sets it). The winrt packages are imported inside it,
on the worker thread, so Linux never imports them; a missing package makes
the functions unavailable (None, False, Unavailable) without breaking the
start.
"""
import hashlib
import logging
import os
import pathlib
import queue
import threading
import time

log = logging.getLogger("basecamp.core.platform.media_win")

#: Set in test runs: no real media session.
NO_DESKTOP_ENV = "BASECAMP_TEST_NO_DESKTOP"

#: GlobalSystemMediaTransportControlsSessionPlaybackStatus -> MPRIS's word.
STATUS = {4: "Playing", 5: "Paused"}
STOPPED = "Stopped"
ACTIONS = ("play_pause", "next", "previous")
MAX_TEXT = 200
#: A cover larger than this is not written (core/dashboard/media.MAX_COVER_BYTES).
MAX_COVER_BYTES = 4 * 1024 * 1024
COVER_DIR = "media-covers"
#: Seconds before trying again after the media session could not be started.
RETRY_S = 30.0
#: Before this a LastUpdatedTime is "never" (WinRT's zero is the year 1601).
_EPOCH_SANE = 946684800.0              # 2000-01-01

_EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/gif": ".gif",
        "image/bmp": ".bmp", "image/webp": ".webp"}


class Unavailable(Exception):
    """The media session cannot be used now: no package, a test run, no answer."""


# ── What is done with an API object (WinRtSessions or a test's stand-in) ──
#
# A session (_Session or a stand-in) has:
#   app_id                      its source app user model id
#   playback() -> (status, rate)     status a PlaybackStatus number, rate or None
#   timeline() -> (start, end, position, updated)   seconds; updated the epoch
#                                    time of `position`, or None
#   properties() -> {"title", "artist", "album"}
#   thumbnail() -> (bytes, content type) of the properties read last, or None
#   control(action) -> bool          the session took it
# The API object has current() -> session or None, sessions() -> [session],
# and may have reset() (called after a failed call) and close().

def is_spotify(app_id):
    """True for Spotify's session: its source app id names Spotify."""
    return "spotify" in str(app_id or "").lower()


_KNOWN = (("spotify", "spotify"), ("chrome", "chrome"), ("msedge", "msedge"),
          ("firefox", "firefox"), ("vlc", "vlc"), ("zunemusic", "media player"))


def player_name(app_id):
    """A short lowercase name of the player, as MPRIS's player name: the
    known ones by name, else the app id without its package or ".exe"."""
    a = str(app_id or "").strip()
    low = a.lower()
    for word, name in _KNOWN:
        if word in low:
            return name
    if "!" in a:                       # Package.Name_publisherid!App
        a = a.split("!", 1)[0].split("_", 1)[0].rsplit(".", 1)[-1]
    a = a.replace("\\", "/").rsplit("/", 1)[-1]
    if a.lower().endswith(".exe"):
        a = a[:-4]
    return a.lower()[:64]


def status_of(code):
    """MPRIS's word for a PlaybackStatus number."""
    try:
        return STATUS.get(int(code), STOPPED)
    except (TypeError, ValueError):
        return STOPPED


def progress(timeline, playing, rate, now):
    """(position, length) in whole seconds from a timeline reading, or
    (None, None) when the session gives no length. While playing, the time
    since the reading is added (times the rate)."""
    try:
        start, end, pos, updated = timeline
        length = float(end) - float(start)
        pos = float(pos) - float(start)
    except (TypeError, ValueError):
        return None, None
    if length <= 0:
        return None, None
    if playing and updated is not None and updated > _EPOCH_SANE and now > updated:
        try:
            r = float(rate) if rate is not None else 1.0
        except (TypeError, ValueError):
            r = 1.0
        pos += (now - updated) * max(0.0, r)
    return int(max(0.0, min(length, pos))), int(length)


def pick(api, spotify=False):
    """The session to read or press: Spotify's (spotify=True; a playing one
    first), or the current one, else one that plays, else the first. None
    when there is none."""
    if not spotify:
        cur = api.current()
        if cur is not None:
            return cur
    found = list(api.sessions() or ())
    if spotify:
        found = [s for s in found if is_spotify(s.app_id)]
    for s in found:
        try:
            if s.playback()[0] == 4:
                return s
        except Exception:
            log.debug("a session's playback state could not be read", exc_info=True)
    return found[0] if found else None


def describe(session, covers=None, now=None):
    """What a session plays: {title, artist, album, status, player, app_id,
    art_url, position, length}; art_url is "" without a cover (or covers)."""
    props = session.properties() or {}
    status, rate = session.playback()
    st = status_of(status)
    try:
        position, length = progress(session.timeline(), st == "Playing", rate,
                                    time.time() if now is None else now)
    except Exception:
        log.debug("a session's timeline could not be read", exc_info=True)
        position, length = None, None
    info = {"title": str(props.get("title") or "")[:MAX_TEXT],
            "artist": str(props.get("artist") or "")[:MAX_TEXT],
            "album": str(props.get("album") or "")[:MAX_TEXT],
            "status": st, "player": player_name(session.app_id), "app_id": str(session.app_id or ""),
            "art_url": "", "position": position, "length": length}
    if covers is not None:
        try:
            info["art_url"] = covers.url_for(session, info)
        except Exception:
            log.debug("the cover could not be kept", exc_info=True)
    return info


def read_info(api, spotify=False, covers=None, now=None):
    """describe() of pick(), or None when there is no session."""
    s = pick(api, spotify)
    return None if s is None else describe(s, covers, now)


def send(api, action, spotify=False):
    """Press `action` on pick()'s session: True when it took it, False when
    it refused, None when there is no session."""
    if action not in ACTIONS:
        raise ValueError("unknown action %r" % (action,))
    s = pick(api, spotify)
    if s is None:
        return None
    return bool(s.control(action))


class Covers:
    """The covers written for the file:// addresses (worker thread only).
    `folder()` is where they go (default: paths.runtime_dir()/COVER_DIR);
    the picture of a track is asked for once and kept, and its file is named
    after its content, so the same picture is one file."""

    KEEP = 8

    def __init__(self, folder=None):
        self._folder = folder
        self._known = {}                # (app id, title, artist, album) -> path

    def _dir(self):
        if self._folder is not None:
            return self._folder()
        from core.platform import paths
        base = paths.runtime_dir()
        return os.path.join(base, COVER_DIR) if base else None

    def url_for(self, session, info):
        key = (info.get("app_id"), info.get("title"), info.get("artist"), info.get("album"))
        path = self._known.get(key)
        if path and os.path.isfile(path):
            return pathlib.Path(path).as_uri()
        got = session.thumbnail()
        if not got:
            return ""                   # asked again next time: a thumbnail can come late
        data, ctype = got
        if not data or len(data) > MAX_COVER_BYTES:
            return ""
        folder = self._dir()
        if not folder:
            return ""
        os.makedirs(folder, exist_ok=True)
        ext = _EXT.get(str(ctype or "").split(";", 1)[0].strip().lower()) or _sniff(data)
        if not ext:
            return ""
        path = os.path.join(folder, "cover-%s%s" % (hashlib.sha1(data).hexdigest()[:16], ext))
        if not os.path.isfile(path):
            tmp = path + ".part"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
            self._prune(folder, path)
        self._known[key] = path
        while len(self._known) > self.KEEP:
            self._known.pop(next(iter(self._known)))
        return pathlib.Path(path).as_uri()

    def _prune(self, folder, keep):
        try:
            names = [os.path.join(folder, n) for n in os.listdir(folder) if n.startswith("cover-")]
            names.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        except OSError:
            return
        for p in names[self.KEEP:]:
            if p != keep:
                try:
                    os.remove(p)
                except OSError:
                    pass


def _sniff(data):
    if data.startswith(b"\x89PNG"):
        return ".png"
    if data.startswith(b"\xff\xd8"):
        return ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if data.startswith(b"BM"):
        return ".bmp"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ""


# ── The worker thread ─────────────────────────────────────────────────────

class _Box:
    """One call's answer, handed from the worker thread to the caller."""

    def __init__(self):
        self.done = threading.Event()
        self.result = None
        self.error = None

    def wait(self, timeout, thread):
        end = time.monotonic() + timeout
        while not self.done.wait(0.05):
            if time.monotonic() >= end or not thread.is_alive():
                return self.done.is_set()
        return True


class Worker:
    """The thread that owns every WinRT object (module docstring).
    `factory()` makes the API object; it runs on this thread."""

    START_WAIT_S = 3.0
    CALL_WAIT_S = 4.0
    STOP_WAIT_S = 2.0

    def __init__(self, factory, name="media-winrt"):
        self._factory = factory
        self._q = queue.Queue()
        self._ready = threading.Event()
        self.error = None               # Unavailable when the factory failed
        self.cause = None               # the factory's exception type
        self._thread = threading.Thread(target=self._main, name=name, daemon=True)

    def start(self):
        """Start the thread and make the API object. False when that failed."""
        self._thread.start()
        if not self._ready.wait(self.START_WAIT_S):
            self.error = Unavailable("the media session did not start in time")
            self._q.put(("stop",))
            return False
        return self.error is None

    def alive(self):
        return self._ready.is_set() and self.error is None and self._thread.is_alive()

    def call(self, fn, timeout=None):
        """fn(api) on the worker thread; its result. Raises Unavailable."""
        if not self.alive():
            raise self.error or Unavailable("the media session is not running")
        box = _Box()
        self._q.put(("call", fn, box))
        if not box.wait(timeout or self.CALL_WAIT_S, self._thread):
            raise Unavailable("the media session did not answer")
        if box.error is not None:
            raise box.error
        return box.result

    def stop(self):
        """End the thread: objects released, the apartment left. Waits at
        most STOP_WAIT_S."""
        self._q.put(("stop",))
        if self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(self.STOP_WAIT_S)

    def joined(self):
        return not self._thread.is_alive()

    def _main(self):
        api = None
        try:
            try:
                api = self._factory()
            except Exception as e:
                self.cause = type(e)
                self.error = Unavailable(_reason(e))
                return
            finally:
                self._ready.set()
            self._loop(api)
        finally:
            if api is not None:
                try:
                    close = getattr(api, "close", None)
                    if close is not None:
                        close()
                except Exception:
                    log.debug("closing the media session failed", exc_info=True)
            self._fail_pending()

    def _loop(self, api):
        while True:
            item = self._q.get()
            if item[0] == "stop":
                return
            _kind, fn, box = item
            try:
                box.result = fn(api)
            except Exception as e:
                log.debug("a media session call failed", exc_info=True)
                box.error = Unavailable(_reason(e))
                reset = getattr(api, "reset", None)
                if reset is not None:
                    try:
                        reset()
                    except Exception:
                        log.debug("resetting the media session failed", exc_info=True)
            box.done.set()

    def _fail_pending(self):
        while True:
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                return
            if item[0] == "call":
                item[2].error = Unavailable("the media session stopped")
                item[2].done.set()


def _reason(e):
    if isinstance(e, ImportError):
        return "the winrt packages are missing (%s)" % e
    return "%s: %s" % (type(e).__name__, e)


# ── The process's one worker ──────────────────────────────────────────────

_lock = threading.Lock()
_factory = None                 # None: the real WinRtSessions
_worker = None
_failed_at = None
_failed_for_good = False
_said = set()


def set_factory(factory):
    """A test's stand-in for WinRtSessions (None puts the real one back).
    Stops the running worker."""
    global _factory, _failed_at, _failed_for_good
    shutdown()
    with _lock:
        _factory = factory
        _failed_at = None
        _failed_for_good = False


def _say_once(text):
    if text not in _said:
        _said.add(text)
        log.info("media session: %s", text)


def _running():
    """The running Worker; Unavailable when there is none and none can be
    started now."""
    global _worker, _failed_at, _failed_for_good
    with _lock:
        w = _worker
        if w is not None and w.alive():
            return w
        factory = _factory
        if factory is None:
            if os.environ.get(NO_DESKTOP_ENV):
                raise Unavailable("not used in a test run (%s)" % NO_DESKTOP_ENV)
            factory = WinRtSessions
        if _failed_for_good:
            raise Unavailable("not available on this system")
        if _failed_at is not None and time.monotonic() - _failed_at < RETRY_S:
            raise Unavailable("could not be started a moment ago")
        w = Worker(factory)
        if not w.start():
            _failed_at = time.monotonic()
            _failed_for_good = w.cause is not None and issubclass(w.cause, ImportError)
            _say_once(str(w.error))
            raise w.error
        _worker = w
        return w


def call(fn, timeout=None):
    """fn(api) on the worker thread. Raises Unavailable."""
    return _running().call(fn, timeout)


def shutdown():
    """End the worker thread (bounded wait)."""
    global _worker
    with _lock:
        w, _worker = _worker, None
    if w is not None:
        w.stop()


class Sessions:
    """The media sessions for code outside core/platform (through
    core/platform/media.sessions()). Every answer is plain data."""

    def __init__(self, covers=None, clock=time.time):
        self._covers = covers if covers is not None else Covers()
        self._clock = clock

    def info(self, spotify=False, cover=True):
        """What plays (describe()), Spotify's session only with spotify=True;
        None when nothing does or the session cannot be asked. cover=False
        reads no thumbnail (art_url "")."""
        covers = self._covers if cover else None
        now = self._clock()
        try:
            return call(lambda api: read_info(api, spotify, covers, now))
        except Unavailable as e:
            _say_once(str(e))
            return None

    def has(self, spotify=True):
        """True when there is such a session (Spotify's: Spotify runs)."""
        try:
            return call(lambda api: pick(api, spotify) is not None)
        except Unavailable as e:
            _say_once(str(e))
            return False

    def control(self, action, spotify=False):
        """Press play_pause, next or previous: True when the player took it,
        False when it refused, None when there is no such session. Raises
        Unavailable."""
        if action not in ACTIONS:
            raise ValueError("unknown action %r" % (action,))
        return call(lambda api: send(api, action, spotify))


SESSIONS = Sessions()


# ── The real API object ───────────────────────────────────────────────────

#: Seconds one WinRT async call may take on the worker thread.
OP_WAIT_S = 1.0


def _refuse_in_tests():
    if os.environ.get(NO_DESKTOP_ENV):
        raise RuntimeError("the real media session is not used in a test run (%s)" % NO_DESKTOP_ENV)


def _wait(op, timeout=None):
    """The result of a WinRT async operation, waited for at most `timeout`
    seconds on this thread; cancelled and TimeoutError when it takes longer."""
    status = op.wait(OP_WAIT_S if timeout is None else timeout)
    if int(status) == 0:                         # AsyncStatus.STARTED: still running
        try:
            op.cancel()
        except Exception:
            pass
        raise TimeoutError("a media session call took too long")
    return op.get_results()                      # raises for ERROR and CANCELED


def _seconds(value):
    try:
        return value.total_seconds()
    except AttributeError:
        return float(value or 0)


class _Session:
    """One WinRT media session (worker thread only)."""

    def __init__(self, session, reader_type):
        self._s = session
        self._reader = reader_type
        self._thumb = None
        self.app_id = session.source_app_user_model_id or ""

    def playback(self):
        pi = self._s.get_playback_info()
        rate = None
        try:
            rate = pi.playback_rate
        except Exception:
            pass
        return int(pi.playback_status), rate

    def timeline(self):
        t = self._s.get_timeline_properties()
        try:
            updated = t.last_updated_time.timestamp()
        except (AttributeError, OSError, OverflowError, ValueError):
            updated = None
        return _seconds(t.start_time), _seconds(t.end_time), _seconds(t.position), updated

    def properties(self):
        p = _wait(self._s.try_get_media_properties_async())
        if p is None:
            self._thumb = None
            return {}
        self._thumb = p.thumbnail
        return {"title": p.title or "", "artist": p.artist or "", "album": p.album_title or ""}

    def thumbnail(self):
        ref = self._thumb
        if ref is None:
            return None
        stream = _wait(ref.open_read_async())
        try:
            size = int(stream.size)
            if size <= 0 or size > MAX_COVER_BYTES:
                return None
            ctype = stream.content_type or ""
            reader = self._reader(stream)
            try:
                n = _wait(reader.load_async(size))
                data = bytes(memoryview(reader.read_buffer(n)))
            finally:
                reader.close()
            return data, ctype
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def control(self, action):
        s = self._s
        op = {"play_pause": s.try_toggle_play_pause_async, "next": s.try_skip_next_async,
              "previous": s.try_skip_previous_async}[action]()
        return bool(_wait(op))


class WinRtSessions:
    """The WinRT calls, on the thread that made it (the worker thread)."""

    def __init__(self):
        _refuse_in_tests()
        from winrt.runtime import MTA, init_apartment, uninit_apartment
        self._uninit_apartment = uninit_apartment
        try:
            init_apartment(MTA)
            self._uninit = True
        except OSError:                          # this thread is in another apartment
            self._uninit = False
        self._mgr = None
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as manager)
            from winrt.windows.storage.streams import DataReader
            import winrt.windows.foundation.collections  # noqa: F401  (the session list's type)
            self._manager_type = manager
            self._reader = DataReader
            self._manager()
        except BaseException:
            self.close()
            raise

    def _manager(self):
        if self._mgr is None:
            self._mgr = _wait(self._manager_type.request_async(), 2.0)
            if self._mgr is None:
                raise OSError("the media session manager is not there")
        return self._mgr

    def current(self):
        s = self._manager().get_current_session()
        return _Session(s, self._reader) if s is not None else None

    def sessions(self):
        return [_Session(s, self._reader) for s in self._manager().get_sessions()]

    def reset(self):
        """After a failed call: ask for the manager again next time."""
        self._mgr = None

    def close(self):
        self._mgr = None
        import gc
        gc.collect()                             # no WinRT object may outlive the apartment
        if self._uninit:
            self._uninit = False
            self._uninit_apartment()
