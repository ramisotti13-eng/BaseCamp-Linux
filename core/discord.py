"""Discord keys: the settings file, the RPC client and (below) the service.

Discord's desktop app answers a local RPC (core/platform/discord_ipc.py). To
use it a program needs a Discord application of its own (the user registers it
once; settings/discord shows the guide) and the user's one-time permission.
The only network call is the OAuth token exchange to Discord's API.

Secrets (client secret, access token, refresh token) live only in
CONFIG_DIR/discord.json, mode 0600. They are never logged, never in a command
reply, an event, a backup or a bug report. Logs carry error codes only.
"""
import json
import logging
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from core import brand
from core.commands import CommandError
from core.platform import discord_ipc as ipc
from core.service import Service

log = logging.getLogger("basecamp.core.discord")

SCOPES = ["rpc", "rpc.voice.read", "rpc.voice.write"]
TOKEN_URL = "https://discord.com/api/oauth2/token"
REDIRECT_URI = "http://localhost"
REFRESH_BEFORE_S = 3600
CALL_TIMEOUT_S = 3.0
AUTHORIZE_TIMEOUT_S = 120.0
HIDDEN = "<hidden>"
MAX_REPLY = 64 * 1024

_CLIENT_ID = re.compile(r"^\d{17,20}$")
_SECRET = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


class DiscordError(Exception):
    """.code: no_app, bad_client_id, denied, no_redirect, oauth, needs_auth,
    not_running, timeout, refused, network."""

    def __init__(self, code, text=""):
        super().__init__(text or code)
        self.code = code


# ── Settings ─────────────────────────────────────────────────────────────────

def defaults():
    return {"client_id": "", "client_secret": "", "access_token": "", "refresh_token": "",
            "expires_at": 0, "user": ""}


def _token(v):
    return v if isinstance(v, str) and len(v) <= 200 and v != HIDDEN else ""


def normalize(data):
    d = defaults()
    if not isinstance(data, dict):
        return d
    cid = data.get("client_id")
    d["client_id"] = cid if isinstance(cid, str) and _CLIENT_ID.match(cid) else ""
    sec = data.get("client_secret")
    d["client_secret"] = sec if isinstance(sec, str) and _SECRET.match(sec) else ""
    d["access_token"] = _token(data.get("access_token"))
    d["refresh_token"] = _token(data.get("refresh_token"))
    exp = data.get("expires_at")
    d["expires_at"] = int(exp) if isinstance(exp, (int, float)) and not isinstance(exp, bool) and exp >= 0 else 0
    u = data.get("user")
    d["user"] = u[:64] if isinstance(u, str) and u != HIDDEN else ""
    return d


def settings_file():
    from shared.config import CONFIG_DIR
    return os.path.join(CONFIG_DIR, "discord.json")


def load_settings(path=None):
    try:
        with open(path or settings_file(), encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return normalize(None)


def save_settings(data, path=None):
    """Written through a temporary file that only the user can read."""
    path = path or settings_file()
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    if hasattr(os, "fchmod"):
        os.fchmod(fd, 0o600)          # a leftover .tmp of another mode is made private too
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        json.dump(normalize(data), f, indent=2)
    os.replace(tmp, path)


# ── The token exchange ───────────────────────────────────────────────────────

def default_http_post(url, form, timeout=10):
    """POST a form, (status, JSON object). A connection that fails raises OSError."""
    body = urllib.parse.urlencode(form).encode("ascii")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded", "User-Agent": brand.USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, raw = r.status, r.read(MAX_REPLY)
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read(MAX_REPLY)
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        data = {}
    return status, data if isinstance(data, dict) else {}


def _token_call(settings, extra, http_post, now=None):
    form = {"client_id": settings.get("client_id", ""), "client_secret": settings.get("client_secret", "")}
    form.update(extra)
    try:
        status, data = http_post(TOKEN_URL, form, timeout=10)
    except (OSError, ValueError) as e:
        raise DiscordError("network", type(e).__name__) from None
    if status in (400, 401):
        raise DiscordError("needs_auth", "token refused (%s)" % status)
    if status != 200 or not isinstance(data.get("access_token"), str) or not data["access_token"]:
        raise DiscordError("network", "token endpoint answered %s" % status)
    try:
        ttl = int(data.get("expires_in") or 604800)
    except (TypeError, ValueError):
        ttl = 604800
    rt = data.get("refresh_token")
    return {"access_token": data["access_token"],
            "refresh_token": rt if isinstance(rt, str) else settings.get("refresh_token", ""),
            "expires_at": int((time.time() if now is None else now) + ttl)}


def exchange_code(settings, code, http_post):
    return _token_call(settings, {"grant_type": "authorization_code", "code": code,
                                  "redirect_uri": REDIRECT_URI}, http_post)


def refresh(settings, http_post):
    if not settings.get("refresh_token"):
        raise DiscordError("needs_auth", "no refresh token")
    return _token_call(settings, {"grant_type": "refresh_token",
                                  "refresh_token": settings["refresh_token"]}, http_post)


# ── The client ───────────────────────────────────────────────────────────────

class DiscordClient:
    def __init__(self, transport, client_id, clock=time.time):
        self.t = transport
        self.client_id = client_id
        self.clock = clock
        self.on_event = None
        self._reader = ipc.FrameReader()
        self._queue = []

    def close(self):
        self.t.close()

    # reading
    def _frames(self, timeout_s):
        """Frames that arrived within the timeout (those left over first)."""
        if self._queue:
            out, self._queue = self._queue, []
            return out
        try:
            data = self.t.recv(timeout_s)
            return self._reader.feed(data) if data else []
        except ipc.IpcError as e:
            raise DiscordError("not_running", str(e)) from None

    def _handle_other(self, op, obj):
        """Everything that is not the answer being waited for."""
        if op == ipc.OP_PING:
            try:
                self.t.send(ipc.encode(ipc.OP_PONG, obj))
            except ipc.IpcError as e:
                raise DiscordError("not_running", str(e)) from None
        elif op == ipc.OP_CLOSE:
            raise DiscordError("not_running", "closed by Discord (%s)" % obj.get("code"))
        elif op == ipc.OP_FRAME and obj.get("cmd") == "DISPATCH" and self.on_event is not None:
            data = obj.get("data")
            try:
                self.on_event(str(obj.get("evt")), data if isinstance(data, dict) else {})
            except Exception:
                log.exception("Discord: an event handler failed")

    def pump(self, timeout_s):
        frames = self._frames(timeout_s)
        for i, (op, obj) in enumerate(frames):
            self._queue = frames[i + 1:]
            self._handle_other(op, obj)

    def _send(self, op, payload):
        try:
            self.t.send(ipc.encode(op, payload))
        except ipc.IpcError as e:
            raise DiscordError("not_running", str(e)) from None

    def handshake(self):
        self._send(ipc.OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
        end = time.monotonic() + CALL_TIMEOUT_S
        while time.monotonic() < end:
            frames = self._frames(0.25)
            for i, (op, obj) in enumerate(frames):
                self._queue = frames[i + 1:]       # what follows READY is read next, not lost
                if op == ipc.OP_CLOSE:
                    if obj.get("code") == 4000:
                        raise DiscordError("bad_client_id", "Discord does not know this application")
                    raise DiscordError("not_running", "closed by Discord (%s)" % obj.get("code"))
                if op == ipc.OP_FRAME and obj.get("evt") == "READY":
                    data = obj.get("data")
                    return data if isinstance(data, dict) else {}
                if op == ipc.OP_FRAME and obj.get("evt") == "ERROR":
                    raise DiscordError("bad_client_id", "refused (%s)" % (obj.get("data") or {}).get("code"))
                self._handle_other(op, obj)
        raise DiscordError("timeout", "no READY")

    def call(self, cmd, args=None, evt=None, timeout=CALL_TIMEOUT_S):
        nonce = uuid.uuid4().hex
        msg = {"cmd": cmd, "args": args or {}, "nonce": nonce}
        if evt:
            msg["evt"] = evt
        self._send(ipc.OP_FRAME, msg)
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                raise DiscordError("timeout", cmd)
            frames = self._frames(min(left, 0.25))
            for i, (op, obj) in enumerate(frames):
                self._queue = frames[i + 1:]       # frames after the reply are read next, not lost
                if op == ipc.OP_FRAME and obj.get("nonce") == nonce:
                    if obj.get("evt") == "ERROR":
                        code = (obj.get("data") or {}).get("code")
                        log.info("Discord: %s refused (code %s)", cmd, code)
                        if code in (4006, 4009):
                            raise DiscordError("needs_auth", "code %s" % code)
                        if code == 5000:
                            # 5000 is any OAuth2 error, not only a "no" from the
                            # user: an application without a redirect came back
                            # as "you did not allow it" after the user allowed it.
                            text = str((obj.get("data") or {}).get("message") or "")[:200]
                            low = text.lower()
                            if "redirect" in low:
                                raise DiscordError("no_redirect", text)
                            if not text or "denied" in low or "cancel" in low:
                                raise DiscordError("denied", "code 5000")
                            raise DiscordError("oauth", text)
                        raise DiscordError("refused", "code %s" % code)
                    data = obj.get("data")
                    return data if isinstance(data, dict) else ({} if data is None else {"value": data})
                self._handle_other(op, obj)

    # commands
    def authorize(self, timeout=AUTHORIZE_TIMEOUT_S):
        data = self.call("AUTHORIZE", {"client_id": self.client_id, "scopes": SCOPES}, timeout=timeout)
        code = data.get("code")
        if not isinstance(code, str) or not code:
            raise DiscordError("refused", "no code")
        return code

    def authenticate(self, access_token):
        return self.call("AUTHENTICATE", {"access_token": access_token}).get("user") or {}

    def subscribe(self, evt):
        self.call("SUBSCRIBE", {}, evt=evt)

    @staticmethod
    def _voice(data):
        return {"mute": data.get("mute") is True, "deaf": data.get("deaf") is True}

    def voice_settings(self):
        return self._voice(self.call("GET_VOICE_SETTINGS"))

    def set_voice(self, mute=None, deaf=None):
        args = {}
        if mute is not None:
            args["mute"] = bool(mute)
        if deaf is not None:
            args["deaf"] = bool(deaf)
        return self._voice(self.call("SET_VOICE_SETTINGS", args))

    def selected_channel(self):
        data = self.call("GET_SELECTED_VOICE_CHANNEL")
        if data.get("id"):
            return {"id": str(data["id"]), "name": str(data.get("name") or "")[:100]}
        return None

    def select_channel(self, channel_id):
        if channel_id:
            self.call("SELECT_VOICE_CHANNEL", {"channel_id": str(channel_id), "force": True})
        else:
            self.call("SELECT_VOICE_CHANNEL", {"channel_id": None})

    def guilds(self):
        rows = self.call("GET_GUILDS").get("guilds")
        return [g for g in rows if isinstance(g, dict)] if isinstance(rows, list) else []

    def voice_channels(self, guild_id):
        rows = self.call("GET_CHANNELS", {"guild_id": str(guild_id)}).get("channels")
        return [{"id": str(c["id"]), "name": str(c.get("name") or "")[:100]}
                for c in (rows if isinstance(rows, list) else [])
                if isinstance(c, dict) and c.get("type") in (2, 13) and c.get("id")]


def login(client, settings, http_post, save):
    """The whole sign in on a connected client. Returns the user dict."""
    s = dict(settings)
    if not s.get("access_token") and not s.get("refresh_token"):
        raise DiscordError("needs_auth", "not authorised")
    refreshed = False

    def do_refresh():
        nonlocal s, refreshed
        new = refresh(s, http_post)
        s = dict(s, **new)
        refreshed = True
        save(s)

    if s.get("refresh_token") and (not s.get("access_token")
                                   or s.get("expires_at", 0) - client.clock() < REFRESH_BEFORE_S):
        do_refresh()
    try:
        return client.authenticate(s["access_token"])
    except DiscordError as e:
        if e.code != "needs_auth" or refreshed or not s.get("refresh_token"):
            raise
    do_refresh()
    return client.authenticate(s["access_token"])


# ── The service ──────────────────────────────────────────────────────────────

STATES = ("off", "no_app", "searching", "needs_auth", "authorizing", "ready", "error")
PTT_MAX_MS = 120000
OPS = ("mute", "deafen", "ptt", "ptt_end", "join", "leave")


class _Job:
    def __init__(self, fn):
        self.fn = fn
        self.done = threading.Event()
        self.result = None
        self.error = None


class DiscordService(Service):
    """One worker thread keeps the connection to the Discord app on this PC
    while the feature `discord` is on and an application is set up. The
    worker alone talks to the socket; key threads hand it jobs."""

    name = "discord"
    PTT_MAX_MS = PTT_MAX_MS

    def __init__(self, app, store=None, connect=None, candidates=None, http_post=None,
                 spawn=None, clock=time.time, backoff=(1, 2, 4, 8, 16, 30)):
        super().__init__(app)
        self._load, self._save = store or (load_settings, save_settings)
        self._connect = connect or ipc.connect
        self._candidates = candidates or ipc.candidates
        self._http_post = http_post or default_http_post
        self._spawn = spawn
        self._clock = clock
        self._backoff = tuple(backoff) or (1,)
        self._lock = threading.RLock()
        self._settings = normalize(self._load())
        self._status, self._message = "off", ""
        self._mute = self._deaf = None
        self._channel = None
        self._thread = None
        self._stop_evt = None
        self._wake = threading.Event()
        self._jobs = queue.Queue()
        self._client = None
        self._gen = 0
        self._started = False
        self._want_authorize = False
        self._ptt_end_idle = -1.0   # when a release found no push to talk (it ran first)
        self._ptt = None            # {"restore": bool, "deadline": monotonic seconds}
        self._channel_dirty = False
        self._unsub = None
        self._last_pub = None

    # ── Life ──────────────────────────────────────────────────────────────
    def start(self):
        self._started = True
        self._unsub = self.bus.subscribe("features.changed", lambda _t, _p: self.app.scheduler.call_soon(self._apply))
        self._apply()

    def stop(self):
        self._started = False
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        if self._ptt is not None and self._status == "ready":
            try:
                self._submit(self._ptt_end_job, timeout=1.5)
            except Exception as e:
                log.info("Discord: the microphone could not be muted on quit (%s)", type(e).__name__)
        self._halt()

    def commands(self):
        return {"config": self.config, "set_config": self.set_config, "authorize": self.authorize,
                "logout": self.logout, "state": self.state, "channels": self.channels}

    def _feature_on(self):
        from core import features
        return features.is_on("discord", self.app)

    def _configured(self):
        s = self._settings
        return bool(s["client_id"] and s["client_secret"])

    def _apply(self):
        """The worker follows the switch and the settings."""
        if not self._started:
            return
        if self._feature_on() and self._configured():
            if self._thread is None or not self._thread.is_alive():
                self._launch()
            return
        self._halt()
        self._set_state("off" if not self._feature_on() else "no_app", "")

    def _launch(self):
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._stop_evt = threading.Event()
            self._wake.clear()
            self._status, self._message = "searching", ""
            t = threading.Thread(target=self._worker, args=(gen, self._stop_evt), name="discord", daemon=True)
            self._thread = t
        self._publish()
        t.start()

    def _halt(self):
        with self._lock:
            held = self._ptt is not None and self._status == "ready" and self._thread is not None
            on_worker = self._thread is threading.current_thread()
        if held and not on_worker:
            try:                    # a push to talk held now must not leave the microphone open
                self._submit(self._ptt_end_job, timeout=1.5)
            except Exception as e:
                log.info("Discord: the microphone could not be muted (%s)", getattr(e, "code", type(e).__name__))
        with self._lock:
            t, ev, c = self._thread, self._stop_evt, self._client
            self._thread = None
            self._gen += 1
        if ev is not None:
            ev.set()
        self._wake.set()
        if c is not None:
            c.close()          # breaks a wait inside the worker
        if t is not None and t is not threading.current_thread() and t.ident is not None:
            t.join(2.0)         # (a thread that _launch has made but not started yet has nothing to join)
        self._drain_jobs("not_running")
        with self._lock:
            self._client = None
            self._mute = self._deaf = None
            self._channel = None
            self._ptt = None

    # ── State ─────────────────────────────────────────────────────────────
    def _set_state(self, status, message=""):
        with self._lock:
            changed = (self._status, self._message) != (status, message)
            self._status, self._message = status, message
            if status != "ready":
                self._mute = self._deaf = None
                self._channel = None
        if changed:
            self._publish()

    def _public(self):
        with self._lock:
            return {"status": self._status, "message": self._message, "mute": self._mute,
                    "deaf": self._deaf, "channel": dict(self._channel) if self._channel else None}

    def _publish(self):
        self.app.scheduler.call_soon(self._publish_now)

    def _publish_now(self):
        st = self._public()
        key = json.dumps(st, sort_keys=True)
        self.publish("changed", **st)
        self._last_pub = key

    def state(self):
        return self._public()

    def voice(self):
        st = self._public()
        return {"mute": st["mute"], "deaf": st["deaf"], "channel": st["channel"]}

    # ── Commands ──────────────────────────────────────────────────────────
    def config(self):
        s = self._settings
        return {"client_id": s["client_id"], "secret_set": bool(s["client_secret"]),
                "authorized": bool(s["access_token"] or s["refresh_token"]),
                "user": s["user"], "redirect_uri": REDIRECT_URI}

    def set_config(self, client_id=None, client_secret=None):
        with self._lock:
            new = dict(self._settings)
            before = dict(new)
            if client_id is not None:
                cid = str(client_id).strip()
                if cid and not _CLIENT_ID.match(cid):
                    raise CommandError("the client id is the number of the application (17 to 20 digits)",
                                       code="bad_client_id")
                if cid != new["client_id"]:
                    new.update(access_token="", refresh_token="", expires_at=0, user="")
                new["client_id"] = cid
            if client_secret is not None and client_secret != HIDDEN:
                sec = str(client_secret).strip()
                if sec and not _SECRET.match(sec):
                    raise CommandError("that does not look like a client secret", code="bad_secret")
                if sec != new["client_secret"]:
                    new.update(access_token="", refresh_token="", expires_at=0, user="")
                new["client_secret"] = sec
            if new != before:
                self._store(new)
                changed = True
            else:
                changed = False
        if changed:
            self._restart()
        return self.config()

    def _store(self, new):
        try:
            self._save(new)
        except OSError as e:
            raise CommandError("the settings could not be saved: %s" % e) from None
        self._settings = normalize(new)

    def _restart(self):
        self._halt()
        if self._started:
            if self._feature_on() and self._configured():
                self._launch()
            else:
                self._set_state("off" if not self._feature_on() else "no_app", "")

    def authorize(self):
        with self._lock:
            if self._status != "needs_auth":
                raise CommandError("Discord is not waiting for an authorisation", code=(
                    "not_running" if self._status in ("searching",) else "busy"))
            self._want_authorize = True
        self._wake.set()
        return {"started": True}

    def logout(self):
        with self._lock:
            new = dict(self._settings)
            new.update(access_token="", refresh_token="", expires_at=0, user="")
            self._store(new)
        self._restart()
        return self.state()

    def channels(self):
        def job(client):
            out = []
            for g in client.guilds()[:50]:
                gid = str(g.get("id") or "")
                if not gid:
                    continue
                ch = client.voice_channels(gid)
                if ch:
                    out.append({"id": gid, "name": str(g.get("name") or "")[:100], "channels": ch})
            return {"guilds": out}
        try:
            return self._submit(job, timeout=CALL_TIMEOUT_S * 4)
        except DiscordError as e:
            raise CommandError("Discord: %s" % e.code, code=e.code) from None

    # ── Key actions ───────────────────────────────────────────────────────
    def run(self, op, channel_id=""):
        """From a key thread: blocks up to CALL_TIMEOUT_S. DiscordError when
        Discord is not ready or refuses."""
        if op not in OPS:
            raise DiscordError("refused", "unknown op")
        self._submit(lambda client: self._do(client, op, channel_id))

    def _do(self, client, op, channel_id):
        if op == "mute":
            self._apply_voice(client.set_voice(mute=not bool(self._mute)))
        elif op == "deafen":
            self._apply_voice(client.set_voice(deaf=not bool(self._deaf)))
        elif op == "ptt":
            # A release that ran first (two key threads) was seen at most 150 ms ago.
            # Rare cost: a real press within 150 ms of a release that found nothing to end is ignored.
            if time.monotonic() - self._ptt_end_idle < 0.15:
                self._ptt_end_idle = 0.0
                return           # its release ran first (two threads): nothing to hold
            if self._ptt is None:
                found = client.voice_settings()["mute"]
                self._ptt = {"restore": found}
            self._ptt["deadline"] = time.monotonic() + self.PTT_MAX_MS / 1000.0
            self._apply_voice(client.set_voice(mute=False))
        elif op == "ptt_end":
            self._ptt_end(client)
        elif op == "join":
            client.select_channel(channel_id)
            self._channel_dirty = True
        elif op == "leave":
            client.select_channel(None)
            self._channel_dirty = True

    def _ptt_end(self, client):
        """End a push to talk: the mute it found comes back. It is forgotten
        only after Discord took it; a failure keeps it, and _serve runs it
        again as soon as there is a connection."""
        ptt = self._ptt
        if ptt is None:
            self._ptt_end_idle = time.monotonic()
            return
        self._apply_voice(client.set_voice(mute=ptt["restore"]))
        self._ptt = None

    def _ptt_end_job(self, client):
        self._ptt_end(client)

    def _apply_voice(self, v):
        with self._lock:
            changed = (self._mute, self._deaf) != (v["mute"], v["deaf"])
            self._mute, self._deaf = v["mute"], v["deaf"]
        if changed:
            self._publish()

    # ── Jobs (key threads -> the worker) ──────────────────────────────────
    def _submit(self, fn, timeout=CALL_TIMEOUT_S + 1.0):
        if self._status != "ready":
            raise DiscordError("not_running" if self._status in ("searching", "off", "no_app")
                               else self._status, "Discord is not ready")
        job = _Job(fn)
        self._jobs.put(job)
        self._wake.set()
        if not job.done.wait(timeout):
            raise DiscordError("timeout", "Discord did not answer")
        if job.error is not None:
            raise job.error
        return job.result

    def _run_jobs(self, client):
        while True:
            try:
                job = self._jobs.get_nowait()
            except queue.Empty:
                return
            try:
                job.result = job.fn(client)
            except Exception as e:
                job.error = e
            job.done.set()
            if isinstance(job.error, DiscordError) and job.error.code == "not_running":
                raise job.error

    def _drain_jobs(self, code):
        while True:
            try:
                job = self._jobs.get_nowait()
            except queue.Empty:
                return
            job.error = DiscordError(code, "Discord is gone")
            job.done.set()

    # ── The worker ────────────────────────────────────────────────────────
    def _alive(self, gen, ev):
        return not ev.is_set() and gen == self._gen

    def _save_tokens(self, gen, new):
        with self._lock:
            if gen != self._gen:
                return
            cur = dict(self._settings)
            for k in ("access_token", "refresh_token", "expires_at", "user"):
                if k in new:
                    cur[k] = new[k]
            try:
                self._save(cur)
            except OSError as e:
                log.warning("Discord: saving the settings failed: %s", e)
            self._settings = normalize(cur)

    def _sleep(self, ev, seconds):
        self._wake.wait(seconds)
        self._wake.clear()

    def _worker(self, gen, ev):
        idx = 0
        while self._alive(gen, ev):
            self._set_state("searching", "")
            client, failure = self._find(gen, ev)
            if client is None:
                if not self._alive(gen, ev):
                    return
                if failure == "bad_client_id":
                    self._set_state("error", "bad_client_id")
                    while self._alive(gen, ev):
                        self._sleep(ev, 5)
                    return
                self._sleep(ev, self._backoff[min(idx, len(self._backoff) - 1)])
                idx += 1
                continue
            idx = 0
            try:
                self._serve(gen, ev, client)
            except DiscordError as e:
                log.info("Discord: connection ended (%s)", e.code)
            finally:
                client.close()
                with self._lock:
                    if self._client is client:
                        self._client = None
                self._drain_jobs("not_running")
            if self._alive(gen, ev):
                self._set_state("searching", "")
                self._sleep(ev, self._backoff[0])

    def _find(self, gen, ev):
        """A client that is signed in, or (None, why). A Discord that wants
        the authorisation is waited on until the user gives it."""
        pending = None
        failure = None
        for path in self._candidates():
            if not self._alive(gen, ev):
                break
            if not ipc.trusted(path):
                log.info("Discord: %s is not a socket of this user, skipped", os.path.basename(path))
                continue
            try:
                tr = self._connect(path)
            except OSError:
                continue
            client = DiscordClient(tr, self._settings["client_id"], clock=self._clock)
            try:
                client.handshake()
            except DiscordError as e:
                client.close()
                if e.code == "bad_client_id":
                    failure = "bad_client_id"
                    break
                continue
            try:
                user = login(client, self._settings, self._http_post, lambda new: self._save_tokens(gen, new))
            except DiscordError as e:
                if e.code == "needs_auth" and pending is None:
                    pending = client
                    failure = "needs_auth"
                else:
                    client.close()
                    if failure is None:
                        failure = e.code
                continue
            if pending is not None:
                pending.close()
            self._save_tokens(gen, {"user": str(user.get("username") or "")[:64]})
            with self._lock:
                if gen != self._gen:        # a newer worker owns the connection now
                    client.close()
                    return None, None
                self._client = client
            return client, None
        if pending is not None and self._alive(gen, ev):
            with self._lock:
                if gen != self._gen:
                    pending.close()
                    return None, None
                self._client = pending
            client = self._wait_for_auth(gen, ev, pending)
            if client is not None:
                return client, None
            return None, "needs_auth"
        return None, failure

    def _wait_for_auth(self, gen, ev, client):
        """needs_auth: wait for the user's "Authorise" (or the end). Returns
        the signed in client, or None to look again."""
        self._set_state("needs_auth", "")
        while self._alive(gen, ev):
            self._wake.wait(0.25)
            self._wake.clear()
            if not self._alive(gen, ev):
                break
            try:
                client.pump(0.0)
            except DiscordError:
                client.close()
                return None
            if self._want_authorize:
                self._want_authorize = False
                self._set_state("authorizing", "")
                try:
                    code = client.authorize()
                    new = exchange_code(self._settings, code, self._http_post)
                    self._save_tokens(gen, new)
                    user = client.authenticate(new["access_token"])
                    self._save_tokens(gen, {"user": str(user.get("username") or "")[:64]})
                    return client
                except DiscordError as e:
                    log.info("Discord: authorising ended (%s)", e.code)
                    if e.code == "not_running":
                        client.close()
                        return None
                    self._set_state("needs_auth", e.code)
        client.close()
        return None

    def _serve(self, gen, ev, client):
        client.on_event = self._on_event
        client.subscribe("VOICE_SETTINGS_UPDATE")
        client.subscribe("VOICE_CHANNEL_SELECT")
        if self._ptt is not None:
            self._ptt_end(client)        # held before the connection was lost: end it now, a new press reads the real state
        v = client.voice_settings()
        with self._lock:
            self._mute, self._deaf = v["mute"], v["deaf"]
            self._channel = client.selected_channel()
            self._status, self._message = "ready", ""
        self._publish()
        while self._alive(gen, ev):
            client.pump(0.05)
            self._run_jobs(client)
            ptt = self._ptt
            if ptt is not None and time.monotonic() > ptt["deadline"]:
                log.info("Discord: push to talk was held too long, muting again")
                self._ptt_end(client)
            if self._channel_dirty:
                self._channel_dirty = False
                with self._lock:
                    self._channel = client.selected_channel()
                self._publish()

    def _on_event(self, evt, data):
        if evt == "VOICE_SETTINGS_UPDATE":
            self._apply_voice({"mute": data.get("mute") is True, "deaf": data.get("deaf") is True})
        elif evt == "VOICE_CHANNEL_SELECT":
            self._channel_dirty = True
