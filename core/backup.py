"""Back up and restore the whole configuration.

Service `backup`. One zip holds:

    manifest.json   {format, version, app_version, date, files, bytes}
    config/<path>   every file of the configuration directory

`make` writes it: profiles, pads, pictures and libraries, macros, plugins
with their settings, hidden files. Left out: `logs/`, `remote_uploads/`,
`__pycache__`, symlinks, and the private kinds: `remote_devices.json`
(the paired phones and their tokens), `discord.json` (the Discord secret and tokens), `remote_pairing*` and key or
certificate files. A backup can be passed around without letting anyone
into the remote access.

`restore` replaces the configuration with a zip's:

1. the zip is checked strictly (`check_zip`), before anything is touched;
2. the services are stopped (`app.stop()`), so each one has written its
   state and nothing writes into the folder during the swap. This only
   happens when the application can restart itself (`shell.restart`);
3. the current state is saved as an automatic backup zip beside the chosen
   zip (`<name>-before-restore-<date>.zip`; beside the configuration folder
   when that is not possible). When no backup can be written, nothing else
   is done;
4. the zip is extracted into a sibling folder, the pairing files, `logs/`
   and `remote_uploads/` of the current configuration are carried over, and
   the two folders are swapped by renaming (undone when the second rename
   fails);
5. the application restarts, a moment after the reply has left.

Once the services are stopped, every failure puts the old folder back and
still restarts, so the application is never left stopped.

The check refuses (nothing is changed): a file that is not a zip, a missing,
broken, foreign or miscounted manifest, an entry that is not a plain file or
folder under `config/` (absolute path, `..`, empty or `.` part, backslash,
drive letter, NUL, symlink, special file, encrypted entry), a name that
occurs twice (also by case), more than MAX_FILES files, a file over
MAX_FILE_BYTES, more than MAX_TOTAL_BYTES in all. The bytes are counted
again while extracting, whatever a header says. Entries of the private kinds
are never extracted: a zip cannot pair a phone.

Commands (PC only, never for a phone): `backup.make {path}`,
`backup.inspect {path}`, `backup.restore {path}`.
"""
import json
import logging
import os
import re
import shutil
import stat
import threading
import time
import zipfile

from core.commands import CommandError
from core.service import Service

log = logging.getLogger("basecamp.core.backup")

FORMAT = "basecamp-backup"
FORMAT_VERSION = 1
MAX_FILES = 20000
MAX_FILE_BYTES = 256 * 1024 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
MAX_MANIFEST_BYTES = 64 * 1024
MAX_NAME = 400
RESTART_DELAY = 0.6

#: Not backed up, not restored: the log, other people's uploads, caches.
_SKIP_TOP = {"logs", "remote_uploads"}
_SKIP_ANY = {"__pycache__"}
#: The remote pairing and the Discord secrets: never in a zip, never taken from one, kept on restore.
_PRIVATE_NAMES = {"remote_devices.json", "discord.json"}
_PRIVATE_PREFIXES = ("remote_pairing",)
_PRIVATE_SUFFIXES = (".pem", ".key", ".crt", ".p12")
_DRIVE = re.compile(r"^[A-Za-z]:")


def _private_name(name):
    low = name.lower()
    return low in _PRIVATE_NAMES or low.startswith(_PRIVATE_PREFIXES) or low.endswith(_PRIVATE_SUFFIXES)


def _skipped(rel):
    """True for a relative path (forward slashes) that is left out of a
    backup and never extracted."""
    parts = rel.split("/")
    if parts[0] in _SKIP_TOP or any(p in _SKIP_ANY for p in parts):
        return True
    return _private_name(parts[-1])


def _err(message, code="bad_backup", **params):
    return CommandError(message, code=code, **params)


# ── make ──────────────────────────────────────────────────────────────────
def _collect(config_dir, exclude=None):
    """[(abs path, relative path, size)] of what a backup holds."""
    out, total = [], 0
    root = os.path.realpath(config_dir)
    for d, dirs, files in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(d, root)
        prefix = "" if rel_dir == "." else rel_dir.replace(os.sep, "/") + "/"
        dirs[:] = sorted(x for x in dirs if not _skipped(prefix + x)
                         and not os.path.islink(os.path.join(d, x)))
        for fn in sorted(files):
            path = os.path.join(d, fn)
            rel = prefix + fn
            if _skipped(rel) or os.path.islink(path) or not os.path.isfile(path):
                continue
            if exclude and os.path.realpath(path) == exclude:
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            if size > MAX_FILE_BYTES:
                raise _err("%s is too large for a backup" % rel, "too_large")
            total += size
            out.append((path, rel, size))
            if len(out) > MAX_FILES:
                raise _err("too many files for a backup (more than %d)" % MAX_FILES, "too_many")
            if total > MAX_TOTAL_BYTES:
                raise _err("too much data for a backup", "too_large")
    return out


def make_zip(config_dir, dest, version=""):
    """Write the backup zip of `config_dir` to `dest`. Returns
    {"files", "bytes", "path"}."""
    dest = os.path.abspath(dest)
    entries = _collect(config_dir, exclude=os.path.realpath(dest))
    part = dest + ".part"
    written = size = 0
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for path, rel, _s in entries:
                try:
                    z.write(path, "config/" + rel)
                except OSError as e:               # gone or unreadable meanwhile
                    log.warning("backup: %s skipped: %s", rel, e)
                    continue
                written += 1
                size += z.getinfo("config/" + rel).file_size
            manifest = {"format": FORMAT, "version": FORMAT_VERSION, "app_version": version,
                        "date": time.strftime("%Y-%m-%dT%H:%M:%S"), "files": written, "bytes": size}
            z.writestr("manifest.json", json.dumps(manifest, indent=2))
        os.replace(part, dest)
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return {"files": written, "bytes": size, "path": dest}


# ── check ─────────────────────────────────────────────────────────────────
class Report:
    """What a checked zip holds."""

    def __init__(self):
        self.manifest = {}
        self.extract = []         # [(ZipInfo, relative path)]
        self.ignored = []         # relative paths of the private kinds
        self.bytes = 0
        self.plugin_code = 0


def _clean_name(name):
    """The parts of a zip entry's name, or None when it is not a plain
    relative path."""
    if not name or len(name) > MAX_NAME or "\\" in name or "\0" in name:
        return None
    if name.startswith("/"):
        return None
    parts = name[:-1].split("/") if name.endswith("/") else name.split("/")
    for p in parts:
        if p in ("", ".", "..") or _DRIVE.match(p):
            return None
    return parts


def check_zip(path):
    """Check a backup zip strictly. Returns a Report; raises CommandError."""
    if not isinstance(path, str) or not path:
        raise _err("no file given", "no_file")
    if not os.path.isfile(path):
        raise _err("no such file: %s" % path, "no_file")
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        raise _err("not a backup file: %s" % e, "not_zip") from None
    with z:
        infos = z.infolist()
        by_name = {}
        rep = Report()
        seen = set()
        total = 0
        files = 0
        for info in infos:
            parts = _clean_name(info.filename)
            if parts is None:
                raise _err("bad name in the file: %r" % info.filename, "bad_path")
            key = "/".join(parts).lower()
            if key in seen:
                raise _err("the file holds %r twice" % info.filename, "duplicate")
            seen.add(key)
            if info.flag_bits & 0x1:
                raise _err("an entry is encrypted: %r" % info.filename, "encrypted")
            mode = (info.external_attr >> 16) & 0o177777 if info.create_system == 3 else 0
            kind = stat.S_IFMT(mode)
            if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise _err("%r is a link or a special file" % info.filename, "bad_type")
            by_name[info.filename] = (info, parts)
            if info.filename == "manifest.json":
                continue
            if parts[0] != "config":
                raise _err("%r is outside config/" % info.filename, "bad_path")
            if info.is_dir() or kind == stat.S_IFDIR:
                continue
            if len(parts) < 2:
                raise _err("bad name in the file: %r" % info.filename, "bad_path")
            files += 1
            total += info.file_size
            if files > MAX_FILES:
                raise _err("too many files in the backup (more than %d)" % MAX_FILES, "too_many")
            if info.file_size > MAX_FILE_BYTES:
                raise _err("a file in the backup is too large: %r" % info.filename, "too_large")
            if total > MAX_TOTAL_BYTES:
                raise _err("the backup holds too much data", "too_large")
            rel = "/".join(parts[1:])
            if _skipped(rel):
                rep.ignored.append(rel)
                continue
            rep.extract.append((info, rel))
            rep.bytes += info.file_size
            if rel.startswith("plugins/") and rel.lower().endswith(".py"):
                rep.plugin_code += 1
        mi = by_name.get("manifest.json")
        if mi is None:
            raise _err("the file has no manifest: it is not a backup of this application", "no_manifest")
        if mi[0].file_size > MAX_MANIFEST_BYTES:
            raise _err("the manifest is too large", "bad_manifest")
        try:
            with z.open(mi[0]) as f:
                raw = f.read(MAX_MANIFEST_BYTES + 1)
            if len(raw) > MAX_MANIFEST_BYTES:
                raise ValueError("too large")
            man = json.loads(raw.decode("utf-8"))
        except (ValueError, OSError, zipfile.BadZipFile, RuntimeError):
            raise _err("the manifest cannot be read", "bad_manifest") from None
        if not isinstance(man, dict) or man.get("format") != FORMAT:
            raise _err("not a backup of this application", "bad_manifest")
        ver = man.get("version")
        if not isinstance(ver, int) or isinstance(ver, bool) or not 1 <= ver <= FORMAT_VERSION:
            raise _err("the backup is of a newer format (%r)" % (ver,), "bad_manifest")
        if man.get("files") != files:
            raise _err("the manifest does not match the files", "bad_manifest")
        rep.manifest = man
    return rep


# ── extract ───────────────────────────────────────────────────────────────
def _copy_limited(src, dest, limit):
    """Copy a stream to `dest`, at most `limit` bytes (CommandError, and the
    file removed, when there is more). Returns the bytes copied."""
    n = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = src.read(1024 * 1024)
                if not chunk:
                    break
                n += len(chunk)
                if n > limit:
                    raise _err("a file in the backup is larger than it says", "too_large")
                out.write(chunk)
    except BaseException:
        try:
            os.remove(dest)
        except OSError:
            pass
        raise
    return n


def _extract(path, rep, stage):
    root = os.path.realpath(stage)
    total = 0
    with zipfile.ZipFile(path) as z:
        for info, rel in rep.extract:
            dest = os.path.join(root, *rel.split("/"))
            if not os.path.realpath(dest).startswith(root + os.sep):
                raise _err("bad name in the file: %r" % rel, "bad_path")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(info) as src:
                total += _copy_limited(src, dest, min(MAX_FILE_BYTES, MAX_TOTAL_BYTES - total))


def _carry_over(cfg, stage):
    """The current pairing files go into the new folder at the same place."""
    for d, dirs, files in os.walk(cfg, followlinks=False):
        rel_dir = os.path.relpath(d, cfg)
        prefix = "" if rel_dir == "." else rel_dir.replace(os.sep, "/") + "/"
        dirs[:] = [x for x in dirs if not _skipped(prefix + x)]
        for fn in files:
            if _private_name(fn) and not os.path.islink(os.path.join(d, fn)):
                dst = os.path.join(stage, *(prefix + fn).split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(os.path.join(d, fn), dst)


def _match_owner(stage, cfg):
    """Mode and owner of the old folder; as root the new files belong to the
    user the old ones did."""
    try:
        st = os.stat(cfg)
        os.chmod(stage, stat.S_IMODE(st.st_mode))
        if hasattr(os, "geteuid") and os.geteuid() == 0 and st.st_uid != 0:
            for d, dirs, files in os.walk(stage):
                for n in [d] + [os.path.join(d, f) for f in files]:
                    os.chown(n, st.st_uid, st.st_gid)
    except OSError as e:
        log.warning("restore: owner and mode not copied: %s", e)


def _rmtree(path):
    shutil.rmtree(path, ignore_errors=True)


# ── the service ───────────────────────────────────────────────────────────
class BackupService(Service):
    name = "backup"

    def __init__(self, app, config_dir, version="", quiesce=None, restart=None, defer=None):
        """`quiesce` stops the services before a restore and `restart` starts
        the application again (both default to what the application has: the
        core's stop and the command shell.restart; neither is used when
        there is no shell.restart). `defer(fn)` runs `fn` a moment later."""
        super().__init__(app)
        self.config_dir = config_dir
        self.version = version
        self._quiesce = quiesce
        self._restart = restart
        self._defer = defer or self._timer
        self._busy = threading.Lock()

    @staticmethod
    def _timer(fn):
        t = threading.Timer(RESTART_DELAY, fn)
        t.daemon = True
        t.start()

    def _restarter(self):
        if self._restart is not None:
            return self._restart
        if self.app.commands.has("shell.restart"):
            return lambda: self.app.commands.call("shell.restart")
        return None

    # ── commands ───────────────────────────────────────────────────────────
    def make(self, path):
        if not isinstance(path, str) or not path:
            raise _err("no file given", "no_file")
        try:
            return make_zip(self.config_dir, path, self.version)
        except CommandError:
            raise
        except OSError as e:
            raise _err("the backup could not be written: %s" % e, "write_failed") from None

    def inspect(self, path):
        rep = check_zip(path)
        m = rep.manifest
        return {"files": len(rep.extract), "bytes": rep.bytes, "app_version": str(m.get("app_version", "")),
                "date": str(m.get("date", "")), "plugin_code": rep.plugin_code,
                "ignored": list(rep.ignored), "auto_backup": self._auto_path(path)}

    def restore(self, path):
        if not self._busy.acquire(blocking=False):
            raise _err("a restore is running", "busy")
        try:
            return self._restore(path)
        finally:
            self._busy.release()

    def commands(self):
        return {"make": self.make, "inspect": self.inspect, "restore": self.restore}

    # ── restore ────────────────────────────────────────────────────────────
    def _auto_path(self, zip_path, fallback=False):
        cfg = os.path.realpath(self.config_dir)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        here = os.path.dirname(os.path.realpath(zip_path))
        if fallback or here == cfg or here.startswith(cfg + os.sep):
            return os.path.join(os.path.dirname(cfg), "basecamp-before-restore-%s.zip" % stamp)
        stem = os.path.splitext(os.path.basename(zip_path))[0]
        return os.path.join(here, "%s-before-restore-%s.zip" % (stem, stamp))

    def _auto_backup(self, zip_path):
        last = None
        for fallback in (False, True):
            dest = self._auto_path(zip_path, fallback)
            try:
                make_zip(self.config_dir, dest, self.version)
                return dest
            except (OSError, CommandError) as e:
                last = e
                log.warning("restore: no automatic backup at %s: %s", dest, e)
        raise _err("the current settings could not be saved first, nothing was changed: %s" % last,
                   "no_auto_backup")

    def _restore(self, path):
        rep = check_zip(path)
        restart = self._restarter()
        if restart is not None:
            quiesce = self._quiesce if self._quiesce is not None else self.app.stop
            try:
                quiesce()
            except Exception:
                log.exception("restore: stopping the services failed")
        try:
            auto = self._auto_backup(path)
            self._swap(path, rep)
        except BaseException as e:
            if restart is not None:
                self._defer(self._restart_now(restart))
            if isinstance(e, CommandError):
                raise
            if isinstance(e, Exception):
                log.exception("restore failed")
                raise _err("the restore failed, the old settings are back: %s" % e, "restore_failed") from None
            raise
        log.info("settings restored from %s (%d files), the old ones are in %s", path, len(rep.extract), auto)
        if restart is not None:
            self._defer(self._restart_now(restart))
        return {"files": len(rep.extract), "auto_backup": auto, "ignored": list(rep.ignored),
                "restarting": restart is not None}

    @staticmethod
    def _restart_now(restart):
        def run():
            try:
                restart()
            except Exception:
                log.exception("restart after the restore failed")
        return run

    def _swap(self, path, rep):
        cfg = os.path.realpath(self.config_dir)
        stage, old = cfg + ".restore-new", cfg + ".restore-old"
        _rmtree(stage)
        _rmtree(old)
        try:
            os.makedirs(stage)
            _extract(path, rep, stage)
            _carry_over(cfg, stage)
            _match_owner(stage, cfg)
            os.rename(cfg, old)
            try:
                os.rename(stage, cfg)
            except BaseException:
                os.rename(old, cfg)
                raise
        except BaseException:
            _rmtree(stage)
            raise
        for keep in sorted(_SKIP_TOP):                  # the log and the uploads stay
            src = os.path.join(old, keep)
            if os.path.exists(src):
                try:
                    if os.path.exists(os.path.join(cfg, keep)):
                        _rmtree(os.path.join(cfg, keep))
                    os.replace(src, os.path.join(cfg, keep))
                except OSError as e:
                    log.warning("restore: %s could not be kept: %s", keep, e)
        _rmtree(old)
