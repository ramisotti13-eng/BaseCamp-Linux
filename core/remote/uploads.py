"""Files a paired phone sends, and files it gets back as downloads.

    <root>/<device id>/in/<random>/<name>     an upload of that phone
    <root>/<device id>/out/<random>/<name>    a download slot (an export)

The root is `CONFIG_DIR/remote_uploads`. A phone names only its own files:
`owns()` and `save_ok()` answer for one device, after resolving `..` and
symlinks, so another phone's files and anything else on the PC stay out of
reach.

Kinds (UPLOAD_KINDS): "image" (opened by Pillow and saved again as PNG, the
first frame), "gif" (opened by Pillow and saved again as GIF frame by frame,
at most MAX_FRAMES frames and MAX_GIF_PIXELS width x height x frames, with
their durations and loop), "json" (must parse), "profile" and "pad" (zip
files, checked by the importer they go to).
At most MAX_BYTES each. Pictures of more than MAX_PIXELS are refused.

Uploads are kept KEEP_S (24 hours), at most DEVICE_BYTES (200 MB) per
device, the oldest removed first (cleanup(), run on every upload and by the
server now and then). Something that keeps a picture copies it first (the
server adopts a picture for the DisplayPad into its library).

Downloads: new_download(device, name) gives a path for the export to write
and a token; take_download(device, token) answers the path once, within
DOWNLOAD_S (2 minutes), to the same device only.
"""
import io
import json
import os
import re
import secrets
import shutil
import threading
import time
import zipfile

UPLOAD_KINDS = ("image", "gif", "profile", "pad", "json")
#: The kinds a phone without the whole menu may upload.
PAD_KINDS = ("image", "gif")
EXTENSIONS = {"image": ".png", "gif": ".gif", "profile": ".bcprofile", "pad": ".bcpad",
              "json": ".json"}
MAX_BYTES = 20 * 1024 * 1024
MAX_FRAMES = 300
MAX_PIXELS = 40 * 1000 * 1000
#: Width x height x frames of a GIF, the same bound as ui_web/bridge.py and
#: core/vpads/share.py.
MAX_GIF_PIXELS = 120 * 1000 * 1000
KEEP_S = 24 * 3600
DEVICE_BYTES = 200 * 1024 * 1024
DOWNLOAD_S = 120
_DEVICE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_NAME_BAD = re.compile(r"[^A-Za-z0-9 ._()+-]")
MAX_NAME = 80


class UploadError(Exception):
    """`code`: bad_kind, too_large, bad_file, too_many_frames, no_room."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def clean_file_name(name, ext=None, default="upload"):
    """A safe base name: letters, digits, space and ._()+- only, no dot in
    front, at most MAX_NAME characters; `ext` replaces the extension."""
    base = os.path.basename(str(name or "").replace("\\", "/"))
    base = _NAME_BAD.sub("_", base).strip(" .")
    stem, old = os.path.splitext(base)
    if ext is None:
        ext = old if re.match(r"^\.[A-Za-z0-9]{1,10}$", old or "") else ""
    stem = stem.strip(" .")[:MAX_NAME - len(ext)] or default
    return stem + ext


def _image_png(data):
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        if im.width * im.height > MAX_PIXELS:
            raise UploadError("too_large", "the picture has too many pixels")
        im.seek(0)
        im = im.convert("RGBA")
        out = io.BytesIO()
        im.save(out, "PNG")
    except UploadError:
        raise
    except Exception as e:
        raise UploadError("bad_file", "not a picture: %s" % type(e).__name__) from None
    return out.getvalue()


def _gif(data):
    from PIL import Image, ImageSequence
    try:
        im = Image.open(io.BytesIO(data))
        if im.width * im.height > MAX_PIXELS:
            raise UploadError("too_large", "the picture has too many pixels")
        n = int(getattr(im, "n_frames", 1) or 1)
        if n > MAX_FRAMES:
            raise UploadError("too_many_frames", "more than %d frames" % MAX_FRAMES)
        # Every frame is decoded at the GIF's full size: a tiny file with a
        # large screen and many frames would fill the memory.
        if im.width * im.height * n > MAX_GIF_PIXELS:
            raise UploadError("too_large", "the GIF is too large (size times frames)")
        loop = im.info.get("loop", 0)
        frames, durations = [], []
        for frame in ImageSequence.Iterator(im):
            frames.append(frame.convert("RGBA"))
            durations.append(int(frame.info.get("duration", im.info.get("duration", 100)) or 100))
            if len(frames) > MAX_FRAMES:
                raise UploadError("too_many_frames", "more than %d frames" % MAX_FRAMES)
        out = io.BytesIO()
        first, rest = frames[0], frames[1:]
        if rest:
            first.save(out, "GIF", save_all=True, append_images=rest, duration=durations,
                       loop=loop, disposal=2)
        else:
            first.save(out, "GIF")
    except UploadError:
        raise
    except Exception as e:
        raise UploadError("bad_file", "not a GIF: %s" % type(e).__name__) from None
    return out.getvalue()


def _check(kind, data):
    """The bytes to store for `kind`, or UploadError."""
    if kind == "image":
        return _image_png(data)
    if kind == "gif":
        return _gif(data)
    if kind == "json":
        try:
            json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise UploadError("bad_file", "not a JSON file") from None
        return data
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise UploadError("bad_file", "not a %s file" % EXTENSIONS[kind])
    return data


def _size(folder):
    total = 0
    for dirpath, _dirs, files in os.walk(folder):
        for f in files:
            try:
                total += os.lstat(os.path.join(dirpath, f)).st_size
            except OSError:
                pass
    return total


class Uploads:
    def __init__(self, root, now=time.time):
        self.root = root
        self._now = now
        self._lock = threading.Lock()
        self._slots = {}            # token -> (device, real path, created)

    # ── Places ───────────────────────────────────────────────────────────────
    def device_dir(self, device):
        if not isinstance(device, str) or not _DEVICE_RE.match(device):
            raise UploadError("bad_kind", "no such device")
        return os.path.join(self.root, device)

    @staticmethod
    def _under(path, folder):
        if not isinstance(path, str) or not path or "\0" in path:
            return False
        real = os.path.realpath(path)
        folder = os.path.realpath(folder)
        return real.startswith(folder + os.sep) and os.path.isfile(real)

    def owns(self, device, path):
        """Is `path` a file `device` uploaded (and still there)?"""
        try:
            return self._under(path, os.path.join(self.device_dir(device), "in"))
        except UploadError:
            return False

    # ── Uploads ──────────────────────────────────────────────────────────────
    def save(self, device, kind, data, name=None):
        """Store what `device` sent; returns its path. Raises UploadError."""
        if kind not in UPLOAD_KINDS:
            raise UploadError("bad_kind", "unknown kind: %s" % (kind,))
        if not isinstance(data, (bytes, bytearray)) or not data:
            raise UploadError("bad_file", "an empty file")
        if len(data) > MAX_BYTES:
            raise UploadError("too_large", "the file is larger than %d MB" % (MAX_BYTES >> 20))
        dev_dir = self.device_dir(device)
        body = _check(kind, bytes(data))
        fname = clean_file_name(name, EXTENSIONS[kind])
        with self._lock:
            self._cleanup_device(dev_dir, room=len(body))
            folder = os.path.join(dev_dir, "in", secrets.token_hex(8))
            os.makedirs(folder, mode=0o700, exist_ok=True)
            path = os.path.join(folder, fname)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(body)
        return path

    # ── Downloads ────────────────────────────────────────────────────────────
    def new_download(self, device, name):
        """A path for an export to write and the token that fetches it."""
        dev_dir = self.device_dir(device)
        fname = clean_file_name(name, None, default="download")
        with self._lock:
            self._drop_expired()
            folder = os.path.join(dev_dir, "out", secrets.token_hex(8))
            os.makedirs(folder, mode=0o700, exist_ok=True)
            path = os.path.join(folder, fname)
            token = secrets.token_urlsafe(18)
            self._slots[token] = (device, os.path.realpath(path), self._now())
        return {"path": path, "token": token}

    def save_ok(self, device, path):
        """Is `path` a download slot of `device` that has not expired?"""
        if not isinstance(path, str) or not path or "\0" in path:
            return False
        real = os.path.realpath(path)
        now = self._now()
        with self._lock:
            return any(d == device and p == real and now - t <= DOWNLOAD_S
                       for d, p, t in self._slots.values())

    def take_download(self, device, token):
        """The file of download `token` for `device`, once; None when there
        is no such token, it is another device's, it has expired or nothing
        was written."""
        with self._lock:
            slot = self._slots.get(token) if isinstance(token, str) else None
            if slot is None or slot[0] != device:
                return None
            if self._now() - slot[2] > DOWNLOAD_S:
                self._slots.pop(token, None)
                self._remove_slot(slot[1])
                return None
            if not os.path.isfile(slot[1]):
                return None
            self._slots.pop(token, None)
            return slot[1]

    def discard(self, path):
        """Remove a download's file and its folder (after it was sent)."""
        self._remove_slot(os.path.realpath(path))

    def _remove_slot(self, real):
        folder = os.path.dirname(real)
        if os.path.basename(os.path.dirname(folder)) == "out":
            shutil.rmtree(folder, ignore_errors=True)

    def _drop_expired(self):
        now = self._now()
        for token, slot in list(self._slots.items()):
            if now - slot[2] > DOWNLOAD_S:
                self._slots.pop(token, None)
                self._remove_slot(slot[1])

    # ── Keeping it small ─────────────────────────────────────────────────────
    def cleanup(self):
        """Remove uploads older than KEEP_S, then the oldest above
        DEVICE_BYTES per device, and expired download slots."""
        with self._lock:
            self._drop_expired()
            try:
                names = os.listdir(self.root)
            except OSError:
                return
            for name in names:
                if _DEVICE_RE.match(name):
                    self._cleanup_device(os.path.join(self.root, name))

    def _cleanup_device(self, dev_dir, room=0):
        """With the lock held."""
        now = self._now()
        entries = []
        for sub in ("in", "out"):
            base = os.path.join(dev_dir, sub)
            try:
                names = os.listdir(base)
            except OSError:
                continue
            for n in names:
                p = os.path.join(base, n)
                try:
                    mtime = os.lstat(p).st_mtime
                except OSError:
                    continue
                if sub == "out" and any(os.path.dirname(s[1]) == os.path.realpath(p)
                                        for s in self._slots.values()):
                    continue            # a download still waiting
                if now - mtime > KEEP_S:
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    entries.append((mtime, p, _size(p)))
        total = sum(e[2] for e in entries) + room
        for _mtime, p, size in sorted(entries):
            if total <= DEVICE_BYTES:
                break
            shutil.rmtree(p, ignore_errors=True)
            total -= size
        if total > DEVICE_BYTES:
            raise UploadError("no_room", "no room for the file")

    def forget(self, device):
        """Remove everything of a device (it was removed)."""
        try:
            dev_dir = self.device_dir(device)
        except UploadError:
            return
        with self._lock:
            for token, slot in list(self._slots.items()):
                if slot[0] == device:
                    self._slots.pop(token, None)
            shutil.rmtree(dev_dir, ignore_errors=True)


def adopt_picture(path, dest_dir):
    """A copy of an uploaded picture in `dest_dir` (the DisplayPad library),
    under a name not taken yet. Returns the copy's path."""
    os.makedirs(dest_dir, exist_ok=True)
    base = "phone-" + clean_file_name(os.path.basename(path))
    stem, ext = os.path.splitext(base)
    dest = os.path.join(dest_dir, base)
    n = 1
    while os.path.exists(dest):
        dest = os.path.join(dest_dir, "%s-%d%s" % (stem, n, ext))
        n += 1
    shutil.copyfile(path, dest)
    return dest
