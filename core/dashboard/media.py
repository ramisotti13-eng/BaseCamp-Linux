"""What the Now Playing tile shows and presses: the player through MPRIS.

The Now Playing plugin (plugins/now_playing) is a panel of the desktop
interface and publishes nothing the core could pass on, so this asks
`playerctl` itself, the way the plugin does (same format string, same
environment for the tool). The cover (MPRIS gives an address) is taken
carefully, since a web page chooses that text:

- file://: only a regular image file under the user's home, /tmp or
  /run/user/<uid>, symlinks resolved first, at most 4 MB;
- http(s)://: the name is looked up once, every answer must be public, and the
  connection goes to that address (no second lookup to rebind); redirects are
  followed at most three times, each checked the same way;
- at most 40 million pixels, checked before decoding.

The picture is decoded and drawn again as a small JPEG data URL (one per
track, kept until the next): a phone gets re-encoded bytes only, never a path.

`MprisPlayer.read()` blocks for up to two seconds: the service calls it off
the scheduler thread.

Where the system has media sessions instead of MPRIS (Windows), the player is
a SessionPlayer: the same interface on core/platform/media.sessions(), whose
cover is a file in the runtime folder handed over as a file:// address (that
folder is one of the places a local cover may come from).
core/platform/media.player() chooses.
"""
import base64
import http.client
import io
import ipaddress
import logging
import os
import socket
import ssl
import stat
import subprocess
import tempfile
import time
from urllib.parse import urljoin, urlparse
from urllib.request import url2pathname

from core import brand

log = logging.getLogger("basecamp.core.dashboard")

ACTIONS = {"play_pause": "play-pause", "next": "next", "previous": "previous"}
FORMAT = "{{title}}|||{{artist}}|||{{status}}|||{{playerName}}|||{{mpris:artUrl}}"
COVER_SIDE = 160
MAX_COVER_BYTES = 4 * 1024 * 1024
MAX_COVER_PIXELS = 40_000_000
MAX_REDIRECTS = 3
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
RETRY_S = 30
MAX_TEXT = 200


def _public(ip):
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved
                or addr.is_multicast or addr.is_unspecified)


def resolve_public(host, port):
    """The address to connect to for `host`: it is looked up once and every
    answer must be public (not this machine, not this network); the first
    one is returned, or None. The connection goes to this address, so a
    second lookup cannot hand out another one (DNS rebinding)."""
    if not host:
        return None
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return None
    ips = [info[4][0] for info in infos]
    if not ips or not all(_public(ip) for ip in ips):
        return None
    return ips[0]


def host_allowed(url):
    """False for an address on this machine or this network."""
    u = urlparse(url)
    return resolve_public(u.hostname, u.port or (443 if u.scheme == "https" else 80)) is not None


def open_pinned(scheme, host, port, ip, timeout):
    """An HTTP(S) connection that goes to `ip` while the request carries
    `host` (Host header, and the name the certificate is checked against)."""
    if scheme == "https":
        conn = http.client.HTTPSConnection(host, port, timeout=timeout,
                                           context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)

    def connect():
        sock = socket.create_connection((ip, port), timeout)
        if scheme == "https":
            sock = conn._context.wrap_socket(sock, server_hostname=host)
        conn.sock = sock
    conn.connect = connect
    return conn


def fetch(url, max_bytes=MAX_COVER_BYTES, resolve=resolve_public, opener=open_pinned,
          timeout=3, max_redirects=MAX_REDIRECTS):
    """The body of `url` (at most `max_bytes`), or None. Every address, also
    one a redirect names, is looked up once, must be public and is the one
    connected to; at most `max_redirects` redirects are followed."""
    for _ in range(max_redirects + 1):
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            return None
        port = u.port or (443 if u.scheme == "https" else 80)
        ip = resolve(u.hostname, port)
        if ip is None:
            return None
        conn = opener(u.scheme, u.hostname, port, ip, timeout)
        try:
            conn.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""),
                         headers={"User-Agent": brand.USER_AGENT})
            resp = conn.getresponse()
            if resp.status in (301, 302, 303, 307, 308):
                nxt = resp.getheader("Location")
                if not nxt:
                    return None
                url = urljoin(url, nxt)
                continue
            if resp.status != 200:
                return None
            data = resp.read(max_bytes + 1)
            return data if len(data) <= max_bytes else None
        except Exception:
            return None
        finally:
            try:
                conn.close()
            except Exception:
                pass
    return None


def cover_roots():
    """The folders a local cover may come from: the user's home (the cache
    too), /tmp, the temp folder, /run/user/<uid> and the runtime folder
    (paths.runtime_dir(), where the Windows media session's covers go)."""
    roots = [os.path.expanduser("~"), "/tmp", tempfile.gettempdir()]
    if hasattr(os, "getuid"):
        roots.append("/run/user/%d" % os.getuid())
    try:
        from core.platform import paths
        run = paths.runtime_dir()
    except Exception:
        run = None
    if run:
        roots.append(run)
    return roots


def local_cover_ok(path, roots=None):
    """May the file at `path` be read as a cover? A regular file (symlinks
    followed first, then judged) under one of cover_roots(), with an image
    extension, at most MAX_COVER_BYTES."""
    try:
        real = os.path.realpath(path)
        if os.path.splitext(real)[1].lower() not in IMAGE_EXT:
            return False
        if not stat.S_ISREG(os.stat(real).st_mode) or os.path.getsize(real) > MAX_COVER_BYTES:
            return False
    except (OSError, ValueError):
        return False
    if roots is None:
        roots = cover_roots()
    for root in roots:
        root = os.path.realpath(root)
        if real == root or real.startswith(root.rstrip(os.sep) + os.sep):
            return True
    return False


def _env():
    try:
        from core.platform.launcher import clean_child_env
        return clean_child_env()
    except Exception:
        return None


def _playerctl(*args):
    try:
        r = subprocess.run(["playerctl"] + list(args), capture_output=True, timeout=2,
                           env=_env(), encoding="utf-8", errors="replace")
        return r.stdout.strip()
    except Exception:
        return ""


def parse(raw):
    """The playerctl line as {title, artist, status, player, art_url}, or None."""
    if not raw or "|||" not in raw:
        return None
    parts = raw.split("|||")
    parts.extend([""] * (5 - len(parts)))
    title, artist, status, player, art = parts[:5]
    return {"title": title[:MAX_TEXT], "artist": artist[:MAX_TEXT], "status": status,
            "player": player, "art_url": art}


def load_cover(url, fetcher=None, roots=None):
    """The cover as a JPEG data URL of at most COVER_SIDE pixels, or "".
    Only this comes out: the picture is decoded and drawn again, so a phone
    never gets the original bytes, and never a path."""
    if not url:
        return ""
    from PIL import Image, ImageOps
    try:
        if url.startswith("file://"):
            path = url2pathname(urlparse(url).path)     # file:///C:/x.png on Windows too
            if not local_cover_ok(path, roots):
                return ""
            img = Image.open(os.path.realpath(path))
        elif url.startswith(("http://", "https://")):
            data = (fetcher or fetch)(url)
            if data is None:
                return ""
            img = Image.open(io.BytesIO(data))
        else:
            return ""
        w, h = img.size                  # known before the picture is decoded
        if w * h > MAX_COVER_PIXELS:
            return ""
        img = ImageOps.fit(img.convert("RGB"), (COVER_SIDE, COVER_SIDE))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=80)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")
    except Exception:
        return ""           # no cover is an ordinary answer


class MprisPlayer:
    def __init__(self, run=_playerctl, clock=time.monotonic):
        self._run = run
        self._clock = clock
        self._cover = ("", "")          # url, data URL
        self._failed = {}               # url -> when it failed

    def read(self):
        """{title, artist, status, player, cover}, or None when no player is up."""
        info = parse(self._run("metadata", "--format", FORMAT))
        if info is None:
            return None
        url = info.pop("art_url")
        info["cover"] = self._cover_for(url)
        return info

    def cover(self, url):
        """The cover of an address as a data URL, kept until the next one (a
        failed address is not tried again for RETRY_S seconds)."""
        return self._cover_for(url)

    def _cover_for(self, url):
        if not url:
            return ""
        if self._cover[0] == url:
            return self._cover[1]
        if self._clock() - self._failed.get(url, -RETRY_S) < RETRY_S:
            return ""
        data = load_cover(url)
        if data:
            self._cover = (url, data)
            self._failed.pop(url, None)
        else:
            self._failed[url] = self._clock()
            if len(self._failed) > 32:
                self._failed.pop(next(iter(self._failed)))
        return data

    def control(self, action):
        self._run(ACTIONS[action])


class SessionPlayer(MprisPlayer):
    """MprisPlayer's interface on the system's media sessions
    (core/platform/media.sessions(), Windows): `source.info()` gives
    {title, artist, status, player, art_url, ...} or None,
    `source.control(action)` presses a button."""

    def __init__(self, source, clock=time.monotonic):
        super().__init__(run=lambda *a: "", clock=clock)
        self._source = source

    def read(self):
        info = self._source.info()
        if not info:
            return None
        return {"title": str(info.get("title") or "")[:MAX_TEXT],
                "artist": str(info.get("artist") or "")[:MAX_TEXT],
                "status": str(info.get("status") or ""), "player": str(info.get("player") or ""),
                "cover": self._cover_for(str(info.get("art_url") or ""))}

    def control(self, action):
        ACTIONS[action]                  # an unknown one is a KeyError, as with MPRIS
        try:
            self._source.control(action)
        except Exception as e:
            log.info("the player did not take %s: %s", action, e)
