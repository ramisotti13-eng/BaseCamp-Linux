"""Downloads: icon packs and ready pads from the basecamp-plugins repository.

The index is packs.json in that repository (format "basecamp-packs", version 1):

    {"format": "basecamp-packs", "version": 1,
     "packs": [{"id": "media", "kind": "icons" | "pad", "name": ..., "description": ...,
                "author": ..., "version": "1.0.0", "file": "packs/media/media.zip",
                "size": 1234, "sha256": "<64 hex>", "preview": "packs/media/preview.png",
                "preview_sha256": "...", "license": "MIT", "min_app": "4.2.0",
                "count": 40,                       # icons: pictures
                "rows": 3, "cols": 4, "commands": 0}]}   # pads

Everything comes from that one repository (RAW_ROOT), over https, from one
host: RepoDownloader refuses any other URL, also on a redirect. Every file
(pack, preview) is checked against the size and sha256 of the index before it
is used; a file that differs is deleted and nothing is installed. Icon packs
are unpacked by core/mountain_assets.install_icon_pack (a member is only ever
used by its base name, nothing leaves the pack folder), pads by
VpadsService.import_pad (core/vpads/share.py checks the file strictly); a
pad's commands stay out unless the user asks for them.

The switch is "downloads" (core/features.py), off by default. The commands are
PC only (core/remote/policy.py).
"""
import base64
import hashlib
import io
import json
import logging
import os
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass

from core import mountain_assets
from core.commands import CommandError
from core.mountain_assets import AssetError, Downloader
from core.plugins import PLUGINS_INDEX_URL, version_tuple
from core.service import Service
from core.vpads import share as vpads_share

log = logging.getLogger("basecamp.core.downloads")

RAW_HOST = "raw.githubusercontent.com"
RAW_ROOT = PLUGINS_INDEX_URL.rsplit("/", 1)[0] + "/"
INDEX_URL = RAW_ROOT + "packs.json"
INDEX_CAP = 512 * 1024
PREVIEW_CAP = 512 * 1024
ICONS_CAP = mountain_assets.ICON_PACK_CAP
PAD_CAP = vpads_share.MAX_TOTAL_BYTES
INDEX_MAX_AGE_S = 600
MAX_ENTRIES = 200
MAX_PREVIEWS = 50
FORMAT = "basecamp-packs"
FORMAT_VERSION = 1

_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{1,47}$")
_VERSION = re.compile(r"^\d+(\.\d+){0,3}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_FILE_NAME = r"[A-Za-z0-9._-]{1,80}"


class RepoDownloader(Downloader):
    """A Downloader that reaches the plugins repository and nothing else."""

    def check_url(self, url):
        ok = False
        try:
            p = urllib.parse.urlsplit(url)
            root = urllib.parse.urlsplit(RAW_ROOT).path
            segments = p.path[1:].split("/") if p.path.startswith("/") else [""]
            ok = (p.scheme == "https" and p.hostname == RAW_HOST and p.netloc == RAW_HOST
                  and p.path.startswith(root) and not p.query and not p.fragment
                  and "%" not in url and "\\" not in url
                  and all(s not in ("", ".", "..") for s in segments))
        except ValueError:
            ok = False
        if not ok:
            raise AssetError("network", "only the basecamp-plugins repository may be reached: %s" % url)


@dataclass
class Entry:
    id: str
    kind: str
    name: str
    description: str = ""
    author: str = ""
    version: str = "0"
    file: str = ""
    size: int = 0
    sha256: str = ""
    preview: str = ""
    preview_sha256: str = ""
    license: str = ""
    min_app: str = ""
    count: int = 0
    rows: int = 0
    cols: int = 0
    commands: int = 0
    too_new: bool = False


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _entry(raw, app_version):
    """An Entry from a dict of the index, or None when it is not valid."""
    if not isinstance(raw, dict):
        return None
    pid, kind = raw.get("id"), raw.get("kind")
    if not isinstance(pid, str) or not _ID.match(pid) or kind not in ("icons", "pad"):
        return None
    strs = {}
    for key, lo, hi in (("name", 1, 60), ("description", 0, 300), ("author", 0, 60), ("license", 0, 40)):
        v = raw.get(key, "")
        if not isinstance(v, str) or not lo <= len(v) <= hi:
            return None
        strs[key] = v
    version = raw.get("version")
    if not isinstance(version, str) or not _VERSION.match(version):
        return None
    ext = "zip" if kind == "icons" else "bcpad"
    fname = raw.get("file")
    if not isinstance(fname, str) or not re.fullmatch(r"packs/%s/%s\.%s" % (re.escape(pid), _FILE_NAME, ext), fname):
        return None
    cap = ICONS_CAP if kind == "icons" else PAD_CAP
    size = raw.get("size")
    if not _is_int(size) or not 1 <= size <= cap:
        return None
    sha = raw.get("sha256")
    if not isinstance(sha, str) or not _SHA.match(sha):
        return None
    preview, psha = raw.get("preview", ""), raw.get("preview_sha256", "")
    if preview:
        if (not isinstance(preview, str) or not isinstance(psha, str) or not _SHA.match(psha)
                or not re.fullmatch(r"packs/%s/%s\.png" % (re.escape(pid), _FILE_NAME), preview)):
            return None
    else:
        preview, psha = "", ""
    nums = {}
    for key in ("count", "rows", "cols", "commands"):
        v = raw.get(key, 0)
        if not _is_int(v) or v < 0:
            return None
        nums[key] = v
    min_app = raw.get("min_app", "")
    if min_app and (not isinstance(min_app, str) or not _VERSION.match(min_app)):
        return None
    e = Entry(id=pid, kind=kind, version=version, file=fname, size=size, sha256=sha,
              preview=preview, preview_sha256=psha, min_app=min_app or "", **strs, **nums)
    e.too_new = bool(min_app and app_version and version_tuple(min_app) > version_tuple(app_version))
    return e


def parse_index(raw, app_version=""):
    """The entries of a packs.json (bytes). AssetError("bad_index") when it is
    not one; an entry that is not valid is dropped, the rest kept."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) > INDEX_CAP:
        raise AssetError("bad_index", "the index is not readable or too large")
    try:
        data = json.loads(bytes(raw).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise AssetError("bad_index", "the index is not JSON") from None
    if (not isinstance(data, dict) or data.get("format") != FORMAT
            or data.get("version") != FORMAT_VERSION or not isinstance(data.get("packs"), list)):
        raise AssetError("bad_index", "this is not a packs index")
    out, seen = [], set()
    for item in data["packs"][:MAX_ENTRIES]:
        e = _entry(item, app_version)
        if e is None or e.id in seen:
            continue
        seen.add(e.id)
        out.append(e)
    return out


# ── The service ──────────────────────────────────────────────────────────────

STATE_FILE = "downloads.json"
HIDDEN = ("file", "sha256", "preview_sha256")


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(256 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _command_error(e):
    return CommandError("%s: %s" % (e.code, e), code=e.code)


class DownloadsService(Service):
    """`downloader` fetches (a RepoDownloader; tests give one with a stand-in
    opener); `library_dir` is the DisplayPad's picture library; `version` the
    application's, for `min_app`; `now()` seconds."""

    name = "downloads"

    def __init__(self, app, config_dir, library_dir=None, downloader=None, version="", now=None):
        super().__init__(app)
        self.config_dir = config_dir
        self._library_dir = library_dir
        self.downloader = downloader or RepoDownloader()
        self.version = version or ""
        self._now = now or time.time
        self.jobs = mountain_assets.Jobs(self, self._status)
        self._lock = threading.Lock()
        self._cache = None              # {"at": seconds, "entries": {id: Entry}, "order": [id]}
        self._previews = {}             # id -> data URL, oldest first
        self._result = None

    # ── Plumbing ──────────────────────────────────────────────────────────

    def _lib(self):
        if self._library_dir:
            return self._library_dir
        from core.devices.displaypad import library as dplib
        return dplib.default_dir()

    def _state_path(self):
        return os.path.join(self.config_dir, STATE_FILE)

    def _load_state(self):
        try:
            with open(self._state_path(), encoding="utf-8") as f:
                data = json.load(f)
            pads = data.get("pads") if isinstance(data, dict) else None
            return {"pads": {k: v for k, v in (pads or {}).items() if isinstance(v, dict)}}
        except (OSError, ValueError):
            return {"pads": {}}

    def _save_state(self, state):
        os.makedirs(self.config_dir, exist_ok=True)
        tmp = self._state_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, self._state_path())

    def _status(self):
        return {"result": self._result}

    def _on(self):
        from core import features
        if not features.is_on("downloads", self.app):
            raise CommandError("switch on Downloads under Settings > Features first", code="off")

    def _fetch_bytes(self, url, cap, tag_ext):
        """A small file of the repository as bytes (through the cache folder)."""
        tmp = mountain_assets.temp_path(self.config_dir, "downloads", tag_ext)
        try:
            self.downloader.fetch(url, tmp, max_bytes=cap)
            with open(tmp, "rb") as f:
                return f.read(cap + 1)
        finally:
            mountain_assets._remove(tmp)

    def _index(self, refresh=False):
        """The cached index, fetched again when older than INDEX_MAX_AGE_S or
        when `refresh`. AssetError when it cannot be had."""
        with self._lock:
            c = self._cache
            if c is not None and not refresh and self._now() - c["at"] < INDEX_MAX_AGE_S:
                return c
        raw = self._fetch_bytes(INDEX_URL, INDEX_CAP, ".json")
        entries = parse_index(raw, self.version)
        c = {"at": int(self._now()), "entries": {e.id: e for e in entries}, "order": [e.id for e in entries]}
        with self._lock:
            self._cache = c
        return c

    # ── Commands ──────────────────────────────────────────────────────────

    def _installed(self, entries):
        """{id: "yes" | "update"} for what is installed now."""
        out = {}
        from core.devices.displaypad import library as dplib
        lib = self._lib()
        try:
            folders = dplib.pack_folders(lib)
        except OSError:
            folders = []
        for n in folders:
            m = dplib.read_manifest(os.path.join(lib, n))
            pid = m.get("id") if isinstance(m, dict) else None
            if isinstance(pid, str) and pid.startswith("dl:") and pid[3:] in entries:
                out[pid[3:]] = "yes" if m.get("version") == entries[pid[3:]].version else "update"
        pads = self._load_state()["pads"]
        if pads:
            vp = self.app.service("vpads")
            try:
                have = {p["id"] for p in vp.list().get("pads", [])} if vp is not None else set()
            except Exception:
                have = set()
            for pid, rec in pads.items():
                mine = rec.get("pads") or [rec.get("pad")]
                if pid in entries and any(p in have for p in mine):
                    out[pid] = "yes" if rec.get("version") == entries[pid].version else "update"
        return out

    def list(self, refresh=False):
        self._on()
        try:
            c = self._index(bool(refresh))
        except AssetError as e:
            raise _command_error(e) from None
        have = self._installed(c["entries"])
        rows = []
        for pid in c["order"]:
            e = c["entries"][pid]
            row = {k: v for k, v in vars(e).items() if k not in HIDDEN}
            row["installed"] = have.get(pid, "no")
            rows.append(row)
        return {"packs": rows, "fetched_at": c["at"]}

    def preview(self, id):
        self._on()
        with self._lock:
            hit = self._previews.get(id)
        if hit:
            return {"data": hit}
        try:
            c = self._index()
            e = c["entries"].get(id)
            if e is None or not e.preview:
                raise AssetError("not_found", "no preview for %s" % id)
            raw = self._fetch_bytes(RAW_ROOT + e.preview, PREVIEW_CAP, ".png")
            if len(raw) > PREVIEW_CAP or hashlib.sha256(raw).hexdigest() != e.preview_sha256:
                raise AssetError("changed", "the preview changed on the server, reload the list")
            from PIL import Image
            try:
                with mountain_assets.pixel_limit():
                    im = Image.open(io.BytesIO(raw))
                    im.load()
                    im = im.convert("RGBA")
            except Exception:
                raise AssetError("bad_package", "the preview cannot be read") from None
            im.thumbnail((256, 256))
            buf = io.BytesIO()
            im.save(buf, "PNG")
        except AssetError as e:
            raise _command_error(e) from None
        url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        with self._lock:
            self._previews[id] = url
            while len(self._previews) > MAX_PREVIEWS:
                self._previews.pop(next(iter(self._previews)))
        return {"data": url}

    def install(self, id, with_commands=False, wait=False):
        self._on()
        if not isinstance(id, str) or not _ID.match(id):
            raise CommandError("unknown_pack: no such pack", code="unknown_pack")
        if not isinstance(with_commands, bool):
            raise CommandError("with_commands must be true or false")

        def work(progress, cancelled):
            self._result = None
            e = self._index()["entries"].get(id)
            if e is None:
                raise AssetError("unknown_pack", "no pack %r in the index" % id)
            if e.too_new:
                raise AssetError("too_new", "%s needs BaseCamp %s or newer" % (e.name, e.min_app))
            cfg = self.config_dir
            mountain_assets.clean_cache(cfg, "downloads")
            tmp = mountain_assets.temp_path(cfg, "downloads", ".zip" if e.kind == "icons" else ".bcpad")
            try:
                def got(done, total):
                    progress("download", int(done * 100 / total) if total else None, done=done, total=total)
                try:
                    self.downloader.fetch(RAW_ROOT + e.file, tmp, max_bytes=e.size, progress=got, cancel=cancelled)
                except AssetError as err:
                    if err.code == "too_large":
                        raise AssetError("changed", "the pack changed on the server, reload the list") from None
                    raise
                progress("check", None)
                if os.path.getsize(tmp) != e.size or _sha256_file(tmp) != e.sha256:
                    raise AssetError("changed", "the pack changed on the server, reload the list")
                progress("install", 0)
                if e.kind == "icons":
                    self._install_icons(e, tmp, progress, cancelled)
                else:
                    self._install_pad(e, tmp, with_commands)
            finally:
                mountain_assets._remove(tmp)
                mountain_assets.clean_cache(cfg, "downloads")
        return self.jobs.run("install", work, wait=bool(wait))

    def _install_icons(self, e, tmp, progress, cancelled):
        from core.devices.displaypad import library as dplib
        lib = self._lib()

        def free(name):
            """May the pack go into folder `name`: it is not there, or it is this pack's own."""
            path = os.path.join(lib, name)
            if not os.path.exists(path):
                return True
            return os.path.isdir(path) and (dplib.read_manifest(path) or {}).get("id") == "dl:" + e.id
        folder = mountain_assets.safe_name(e.name, e.id)
        if not free(folder):            # never over somebody's folder
            base = mountain_assets.safe_name("%s (%s)" % (e.name, e.id), e.id)
            folder, n = base, 2
            while not free(folder):
                folder = mountain_assets.safe_name("%s %d" % (base, n), "%s-%d" % (e.id, n))
                n += 1
        entry = mountain_assets.install_icon_pack(
            tmp, lib, identity=("dl:" + e.id, folder), source="basecamp-plugins:%s@%s" % (e.id, e.version),
            progress=lambda p: progress("install", p), cancel=cancelled,
            extra={"version": e.version, "download": e.id})
        self._result = {"kind": "icons", "id": e.id, "name": entry.get("name"), "count": entry.get("count")}

    def _install_pad(self, e, tmp, with_commands):
        vp = self.app.service("vpads")
        if vp is None:
            raise AssetError("failed", "the virtual pads are not available")
        try:
            out = vp.import_pad(tmp, with_commands=bool(with_commands))
        except CommandError as err:
            raise AssetError("bad_package", str(err)) from None
        state = self._load_state()
        rec = state["pads"].get(e.id) or {}
        earlier = [p for p in (rec.get("pads") or [rec.get("pad")]) if isinstance(p, str)]
        state["pads"][e.id] = {"version": e.version, "pad": out["pad"], "pads": earlier + [out["pad"]]}
        try:
            self._save_state(state)
        except OSError as err:
            log.warning("saving %s failed: %s", STATE_FILE, err)
        self._result = {"kind": "pad", "id": e.id, "pad": out["pad"], "name": out["name"],
                        "commands": out["commands"], "stripped": out["stripped"]}

    def remove(self, id):
        self._on()
        if self.jobs.running:
            raise CommandError("busy: a %s is running" % self.jobs.kind, code="busy")
        if not isinstance(id, str) or not _ID.match(id):
            raise CommandError("unknown_pack: no such pack", code="unknown_pack")
        if id in self._load_state()["pads"]:
            return {"removed": False, "code": "pad"}        # pads are deleted on the pads screen
        removed = mountain_assets.remove_icon_pack(self._lib(), "dl:" + id)
        if removed:
            self.publish("changed", **self._status())
        return {"removed": removed}

    def commands(self):
        return {"list": self.list, "preview": self.preview, "install": self.install,
                "remove": self.remove, "job": self.jobs.state,
                "cancel": lambda: {"cancelled": self.jobs.cancel()}}
