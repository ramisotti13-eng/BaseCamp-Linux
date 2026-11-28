"""The "Spotify" key action: control the Spotify desktop app, with no account.

A key's action value is one string; for the type "spotify" it is JSON:

    {"op": "play_pause"}                       also "next", "previous"
    {"op": "play_uri", "uri": "spotify:track:6rqhFgbbKwnb9MLmUQDhG6"}
    {"op": "volume_up", "step": 5}             also "volume_down"; step is percent
    {"op": "volume_mute"}                      toggles the mute of Spotify's stream
    {"op": "volume_set", "level": 40}          0 to 100
    {"op": "song_info"}                        a live key (see SpotifyKeys below)

Nothing here uses the Spotify Web API, a login or a developer app. Two local
things are used:

- MPRIS over D-Bus, aimed at the player `org.mpris.MediaPlayer2.spotify` only,
  never at another player. `gdbus call` does the calls; when gdbus is missing
  or fails, `playerctl -p spotify` is tried.
- The volume of Spotify's own audio stream (the sink input whose
  application.name or application.process.binary is spotify), through
  `pactl`. The system volume stays as it is.

play_uri takes `spotify:<type>:<id>` or an https://open.spotify.com/<type>/<id>
link and turns both into the URI. Anything else is refused, so only a checked
URI reaches D-Bus or xdg-open. When Spotify is not running, xdg-open starts it
with the URI (Spotify registers the handler).

run() blocks for up to a few seconds (every command has a timeout), so the
caller runs it on a thread of its own. A problem raises SpotifyError with a
short message; the key then flashes red.
"""
import ast
import json
import logging
import re
import subprocess
import threading
from urllib.parse import urlparse

from core.service import Service

log = logging.getLogger("basecamp.core.spotify_keys")

TYPE = "spotify"
OPS = ("play_pause", "next", "previous", "play_uri", "volume_up", "volume_down",
       "volume_mute", "volume_set", "song_info")
DEFAULT_STEP = 5
MAX_TEXT = 200

BUS_NAME = "org.mpris.MediaPlayer2.spotify"
OBJECT_PATH = "/org/mpris/MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
TIMEOUT_S = 2.0
OPEN_TIMEOUT_S = 5.0

#: MPRIS method and playerctl word of the three transport ops.
_TRANSPORT = {"play_pause": ("PlayPause", "play-pause"), "next": ("Next", "next"),
              "previous": ("Previous", "previous")}
URI_TYPES = ("track", "album", "playlist", "artist", "episode", "show")
_ID = r"[A-Za-z0-9]{1,64}"
_URI_RE = re.compile(r"^spotify:(%s):(%s)$" % ("|".join(URI_TYPES), _ID))
_PATH_RE = re.compile(r"^/(?:intl-[a-z]{2,5}(?:-[a-z]{2,4})?/)?(%s)/(%s)/?$" % ("|".join(URI_TYPES), _ID))


class SpotifyError(Exception):
    pass


# ── Values ─────────────────────────────────────────────────────────

def build(op, **fields):
    """The value a key stores."""
    d = {"op": op}
    d.update({k: v for k, v in fields.items() if v is not None})
    return json.dumps(d, separators=(",", ":"))


def normalize_uri(text):
    """`spotify:<type>:<id>` for a Spotify URI or an open.spotify.com link;
    SpotifyError for anything else."""
    s = str(text or "").strip()
    if not s:
        raise SpotifyError("the key has no Spotify address")
    if _URI_RE.match(s):
        return s
    u = urlparse(s)
    if u.scheme == "https" and u.netloc.lower() == "open.spotify.com" and not u.params:
        m = _PATH_RE.match(u.path)
        if m:
            return "spotify:%s:%s" % (m.group(1), m.group(2))
    raise SpotifyError("not a Spotify address: use spotify:track:... or an open.spotify.com link")


def _percent(v, name, lo, hi):
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        raise SpotifyError("the key has no %s" % name) from None
    return max(lo, min(hi, n))


def parse(value):
    """The op and its fields from an action value: {"op", "uri"?, "step"?,
    "level"?}. Raises SpotifyError."""
    if isinstance(value, dict):
        d = value
    else:
        try:
            d = json.loads(value) if isinstance(value, str) and value.strip() else None
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise SpotifyError("the action is not set up right")
    op = d.get("op")
    if op not in OPS:
        raise SpotifyError("the action has no known operation")
    out = {"op": op}
    if op == "play_uri":
        out["uri"] = normalize_uri(d.get("uri"))
    elif op in ("volume_up", "volume_down"):
        out["step"] = _percent(d.get("step", DEFAULT_STEP), "step", 1, 100)
    elif op == "volume_set":
        if "level" not in d:
            raise SpotifyError("the key has no level")
        out["level"] = _percent(d.get("level"), "level", 0, 100)
    return out


def is_song_info(value):
    """True for a key value whose op is song_info (a live key)."""
    try:
        return parse(value)["op"] == "song_info"
    except SpotifyError:
        return False


# ── Reading gdbus and pactl output ─────────────────────────────────

_STR = r"""(?:'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")"""
_TITLE_RE = re.compile(r"'xesam:title': <(%s)>" % _STR)
_ARTIST_RE = re.compile(r"'xesam:artist': <\[((?:%s(?:, )?)*)\]>" % _STR)
_ART_RE = re.compile(r"'mpris:artUrl': <(%s)>" % _STR)
_STATUS_RE = re.compile(r"'PlaybackStatus': <(%s)>" % _STR)
_STR_RE = re.compile(_STR)


def _unquote(text):
    try:
        v = ast.literal_eval(text)
        return v if isinstance(v, str) else ""
    except (ValueError, SyntaxError):
        return ""


def parse_properties(text):
    """{title, artist, status, art_url} from `gdbus call ... GetAll` of the
    player interface (GVariant text), or None when it is not that."""
    if not text or "PlaybackStatus" not in text:
        return None
    out = {"title": "", "artist": "", "status": "", "art_url": ""}
    m = _TITLE_RE.search(text)
    if m:
        out["title"] = _unquote(m.group(1))[:MAX_TEXT]
    m = _ARTIST_RE.search(text)
    if m:
        out["artist"] = ", ".join(_unquote(s) for s in _STR_RE.findall(m.group(1)))[:MAX_TEXT]
    m = _ART_RE.search(text)
    if m:
        out["art_url"] = _unquote(m.group(1))
    m = _STATUS_RE.search(text)
    if m:
        out["status"] = _unquote(m.group(1))
    return out


_POS_RE = re.compile(r"'Position': <(?:u?int64 )?(\d+)>")
_LEN_RE = re.compile(r"'mpris:length': <(?:u?int64 )?(\d+)>")


def parse_progress(text):
    """Percent (0-100) of the track played, from the same GetAll text, or
    None when the position or the length is missing."""
    if not text:
        return None
    pos, ln = _POS_RE.search(text), _LEN_RE.search(text)
    if not pos or not ln or int(ln.group(1)) <= 0:
        return None
    return max(0, min(100, int(round(int(pos.group(1)) * 100.0 / int(ln.group(1))))))


def parse_sink_inputs(text):
    """[{id, name, binary, volume, muted}] from `pactl list sink-inputs`
    (read with LC_ALL=C). volume is the first percentage."""
    out = []
    for block in re.split(r"^Sink Input #", text or "", flags=re.M)[1:]:
        m = re.match(r"(\d+)", block)
        if not m:
            continue
        name = re.search(r'^\s*application\.name = "(.*)"\s*$', block, re.M)
        binary = re.search(r'^\s*application\.process\.binary = "(.*)"\s*$', block, re.M)
        vol = re.search(r"^\s*Volume:.*?(\d+)%", block, re.M)
        mute = re.search(r"^\s*Mute:\s*(\w+)", block, re.M)
        out.append({"id": int(m.group(1)), "name": name.group(1) if name else "",
                    "binary": binary.group(1) if binary else "",
                    "volume": int(vol.group(1)) if vol else None,
                    "muted": bool(mute and mute.group(1).lower() == "yes")})
    return out


def is_spotify_stream(stream):
    binary = (stream.get("binary") or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return (stream.get("name") or "").strip().lower() == "spotify" or binary == "spotify"


# ── Running commands ───────────────────────────────────────────────

def default_runner(argv, timeout=TIMEOUT_S):
    """(returncode, stdout) of a command. returncode is None when it ran out
    of time; the whole result is None when it could not be started."""
    try:
        from core.platform.audio import _child_env
        done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              stdin=subprocess.DEVNULL, timeout=timeout, env=_child_env())
    except subprocess.TimeoutExpired:
        return (None, "")
    except Exception:
        return None
    return (done.returncode, done.stdout.decode("utf-8", "replace").strip())


class Spotify:
    """The ops, on a runner: run(argv, timeout) -> (returncode, stdout) | None."""

    def __init__(self, run=None):
        self._run = run or default_runner

    # ── gdbus, then playerctl ────────────────────────────────────────

    def _gdbus(self, method, args=(), path=OBJECT_PATH, dest=BUS_NAME):
        return self._run(["gdbus", "call", "--session", "--dest", dest, "--object-path", path,
                          "--timeout", "2", "--method", method] + list(args), TIMEOUT_S)

    def _playerctl(self, *args):
        return self._run(["playerctl", "-p", "spotify"] + list(args), TIMEOUT_S)

    @staticmethod
    def _ok(r):
        return r is not None and r[0] == 0

    def running(self):
        r = self._gdbus("org.freedesktop.DBus.NameHasOwner", [BUS_NAME],
                        "/org/freedesktop/DBus", "org.freedesktop.DBus")
        if r is not None:
            return self._ok(r) and "true" in r[1]
        r = self._run(["playerctl", "-l"], TIMEOUT_S)
        return self._ok(r) and any(line.split(".")[0] == "spotify" for line in r[1].splitlines())

    def _control(self, method, word):
        g = self._gdbus(PLAYER_IFACE + "." + method)
        if self._ok(g):
            return
        p = self._playerctl(word)
        if self._ok(p):
            return
        if g is None and p is None:
            raise SpotifyError("gdbus or playerctl is needed to control Spotify")
        raise SpotifyError("Spotify is not running")

    # ── The ops ──────────────────────────────────────────────────────

    def play_uri(self, uri):
        uri = normalize_uri(uri)
        if self.running():
            g = self._gdbus(PLAYER_IFACE + ".OpenUri", ["'%s'" % uri])
            if self._ok(g) or self._ok(self._playerctl("open", uri)):
                return
            raise SpotifyError("Spotify did not open the address")
        r = self._run(["xdg-open", uri], OPEN_TIMEOUT_S)
        if r is None:
            raise SpotifyError("xdg-open is needed to start Spotify")
        if r[0] not in (0, None):          # a timeout is a slow start, not a failure
            raise SpotifyError("Spotify could not be started")

    def streams(self):
        """Spotify's audio streams. SpotifyError when there are none."""
        r = self._run(["pactl", "list", "sink-inputs"], TIMEOUT_S)
        if r is None:
            raise SpotifyError("pactl is needed to change the Spotify volume")
        if r[0] != 0:
            raise SpotifyError("the sound server does not answer")
        found = [s for s in parse_sink_inputs(r[1]) if is_spotify_stream(s)]
        if not found:
            raise SpotifyError("Spotify plays nothing")
        return found

    def _pactl(self, *args):
        r = self._run(["pactl"] + list(args), TIMEOUT_S)
        if not self._ok(r):
            raise SpotifyError("the volume could not be changed")

    def set_volume(self, level=None, delta=0):
        for s in self.streams():
            cur = s["volume"] if s["volume"] is not None else 100
            if level is not None:
                new = level
            elif delta > 0:
                new = cur if cur >= 100 else min(100, cur + delta)
            else:
                new = max(0, cur + delta)
            self._pactl("set-sink-input-volume", str(s["id"]), "%d%%" % new)

    def toggle_mute(self):
        for s in self.streams():
            self._pactl("set-sink-input-mute", str(s["id"]), "toggle")

    def read(self):
        """{title, artist, status, art_url} of the player, or None when Spotify
        is not running (or nothing can ask). gdbus first; playerctl only when
        gdbus is not installed."""
        r = self._run(["gdbus", "call", "--session", "--dest", BUS_NAME, "--object-path", OBJECT_PATH,
                       "--timeout", "2", "--method", "org.freedesktop.DBus.Properties.GetAll",
                       PLAYER_IFACE], TIMEOUT_S)
        if r is not None:
            return parse_properties(r[1]) if self._ok(r) else None
        from core.dashboard import media
        p = self._playerctl("metadata", "--format", media.FORMAT)
        if not self._ok(p):
            return None
        info = media.parse(p[1])
        if info is None:
            return None
        return {"title": info["title"], "artist": info["artist"], "status": info["status"],
                "art_url": info["art_url"]}

    def read_progress(self):
        """Percent of the playing track that was played, or None (Spotify not
        running, no gdbus, or no position)."""
        r = self._run(["gdbus", "call", "--session", "--dest", BUS_NAME, "--object-path", OBJECT_PATH,
                       "--timeout", "2", "--method", "org.freedesktop.DBus.Properties.GetAll",
                       PLAYER_IFACE], TIMEOUT_S)
        return parse_progress(r[1]) if self._ok(r) else None

    def run(self, value):
        spec = parse(value)
        op = spec["op"]
        if op in _TRANSPORT:
            self._control(*_TRANSPORT[op])
        elif op == "play_uri":
            self.play_uri(spec["uri"])
        elif op == "volume_up":
            self.set_volume(delta=spec["step"])
        elif op == "volume_down":
            self.set_volume(delta=-spec["step"])
        elif op == "volume_set":
            self.set_volume(level=spec["level"])
        elif op == "volume_mute":
            self.toggle_mute()
        # song_info shows and does nothing


_default = Spotify()


def set_runner(run):
    """A test's stand-in for the commands (None puts the real ones back)."""
    global _default
    _default = Spotify(run)


def run(value):
    """Do what a key or macro step says; blocks, see the module text."""
    _default.run(value)


# ── The live key: song_info ────────────────────────────────────────

class SpotifyKeys(Service):
    """What a song_info key shows: title, artist, status and the cover.

    The interfaces tell it whether they show such a key (set_shown). Only
    then, and while the feature "spotify" is on (core/features.py), it reads MPRIS, once a second, on a worker thread, and publishes
    `spotifykeys.changed` when something differs from the last read. The
    cover comes from core/dashboard/media.py (the checked fetch), once per
    address.
    """
    name = "spotifykeys"

    POLL_MS = 1000

    def __init__(self, app, runner=None, spawn=None, cover=None):
        super().__init__(app)
        self._runner = runner
        self._spawn = spawn or self._thread
        self._cover_fn = cover
        self._player = None
        self._shown = set()
        self._state = {"running": False, "title": "", "artist": "", "status": "", "cover": ""}
        self._handle = None
        self._busy = False
        self._stopped = False

    @staticmethod
    def _thread(fn, *args):
        threading.Thread(target=fn, args=args, name="spotify-keys", daemon=True).start()

    def start(self):
        self._stopped = False
        self._unsub_feature = self.app.bus.subscribe("features.changed", self._feature_changed)

    def stop(self):
        self._stopped = True
        unsub, self._unsub_feature = getattr(self, "_unsub_feature", None), None
        if unsub is not None:
            unsub()
        self._cancel()

    # ── The feature's switch (core/features.py) ─────────────────────

    def _idle(self):
        """Stopped, or the feature is switched off: nothing is read."""
        from core import features
        return self._stopped or not features.is_on('spotify', self.app)

    def _feature_changed(self, _topic=None, _payload=None):
        self.app.scheduler.call_soon(self._follow_feature)

    def _follow_feature(self):
        if self._idle():
            self._cancel()
        elif self._shown and self._handle is None:
            self._poll()
            self._arm()

    def state(self):
        return dict(self._state)

    # ── What is shown ────────────────────────────────────────────────

    def set_shown(self, owner, shown):
        before = bool(self._shown)
        if shown:
            self._shown.add(owner)
        else:
            self._shown.discard(owner)
        if not self._shown:
            self._cancel()
            return
        if not before:
            self._poll()
        if self._handle is None and not self._idle():
            self._arm()

    def _arm(self):
        self._handle = self.app.scheduler.call_later(self.POLL_MS, self._tick)

    def _cancel(self):
        if self._handle is not None:
            self.app.scheduler.cancel(self._handle)
            self._handle = None

    def _tick(self):
        self._handle = None
        if not self._shown or self._idle():
            return
        self._poll()
        self._arm()

    def _poll(self):
        if self._busy or self._idle():
            return
        self._busy = True
        self._spawn(self._work)

    def _work(self):
        """On a worker thread: read, then apply on the scheduler."""
        try:
            new = self._read()
        except Exception:
            log.debug("reading Spotify failed", exc_info=True)
            new = {"running": False, "title": "", "artist": "", "status": "", "cover": ""}
        finally:
            self._busy = False
        sched = self.app.scheduler
        if sched.in_scheduler_thread():
            self._apply(new)
        else:
            sched.call_soon(self._apply, new)

    def _read(self):
        info = (Spotify(self._runner) if self._runner is not None else _default).read()
        if info is None:
            return {"running": False, "title": "", "artist": "", "status": "", "cover": ""}
        return {"running": True, "title": info["title"], "artist": info["artist"],
                "status": info["status"], "cover": self._cover(info["art_url"])}

    def _cover(self, url):
        if not url:
            return ""
        if self._cover_fn is not None:
            return self._cover_fn(url)
        if self._player is None:
            from core.dashboard import media
            self._player = media.MprisPlayer(run=lambda *a: "")
        return self._player.cover(url)

    def _apply(self, new):
        if new != self._state:
            self._state = new
            self.publish("changed")
