"""Share a virtual pad as a `.bcpad` file.

A .bcpad is a zip:

    manifest.json        {format, format_version, app_version, name}
    pad.json             the pad (no id); a key's picture is "pictures/<name>"
    pictures/<name>      its pictures
    sounds/<name>        the sound files its sound keys play (format 2)

`write_bcpad` writes one, `read_bcpad` checks one strictly and returns what
it holds without touching any pad folder.

The check refuses the whole file for: not a zip, an encrypted entry, a name
that is not a plain relative path (absolute, `..`, backslash, drive letter,
NUL, empty part), a symlink or special file, a name that occurs twice (also by
case), any file besides manifest.json, pad.json and pictures/<flat name>,
too many entries, a file over its size limit, more than MAX_TOTAL_BYTES in
all (counted while reading, whatever a header says), a missing or foreign
manifest or one of a newer format, a pad.json the vpads model refuses
(grid, pages, keys), a key picture that is not "pictures/<a name in the
file>", a picture Pillow cannot open or that is over the limits (4096 x 4096,
GIF frames), a picture no key uses. A status key's "on" and "off" pictures
(in its JSON value) must be "pictures/<a name in the file>" too; any other
path is dropped (it would name a file on this PC). An export packs them like
a key's picture (map_status_pictures).

Sounds (format 2, core/sound_files.py): `sounds/<a sound file name>` only, each
sniffed to be what its extension says (bad_sound), at most MAX_SOUNDS files of
at most 20 MB, MAX_SOUND_TOTAL_BYTES together (a budget of their own); a sound
no key uses is refused. A sound key that names anything but "sounds/<a name in
the file>" loses the name (it would name a file on this PC). A file without
sounds is written as format 1, so an older application still reads it.

Every picture is re-encoded: PNG, JPEG, BMP and WEBP become PNG (the first
frame of an animated WEBP), a GIF stays a GIF, frame by frame.

Keys that run a command (core.remote.policy.has_shell: shell and app actions,
plugin actions, also in an "also on press" chain, a double press or a
set_key action) are counted; `strip_commands` makes their action none and
keeps picture and text. The secrets of HTTP and MQTT keys (headers,
password) are left out of an exported file; the rest of those keys stays.
"""
import io
import json
import os
import re
import stat
import zipfile

from core import key_tree, sound_files
from core.backup import _clean_name
from core.commands import CommandError
from core.net_actions import blank_calendar, blank_secrets
from core.remote.policy import has_shell
from core.vpads.model import MAX_NAME, NO_ACTION, validate_pad_json

FORMAT = "basecamp-pad"
FORMAT_VERSION = 2
MAX_ENTRIES = 300
MAX_PICTURES = 200
MAX_PICTURE_BYTES = 8 * 1024 * 1024
MAX_JSON_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_SIDE = 4096
MAX_FRAMES = 300
MAX_GIF_PIXELS = 120 * 1000 * 1000      # width x height x frames
PICTURE_FORMATS = ("PNG", "JPEG", "GIF", "WEBP", "BMP")
PICTURE_DIR = "pictures/"
SOUND_DIR = "sounds/"
MAX_SOUNDS = 50
MAX_SOUND_TOTAL_BYTES = 128 * 1024 * 1024
_PIC_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


def _err(message, code="bad_pad_file"):
    return CommandError(message, code=code)


# ── pictures ──────────────────────────────────────────────────────────────
def reencode_picture(data):
    """Check picture bytes with Pillow and re-encode them. Returns
    (bytes, extension), ".gif" for a GIF, else ".png"; CommandError when
    Pillow cannot open it or it is over the limits."""
    try:
        from PIL import Image, ImageSequence
    except ImportError:
        raise _err("Pillow is needed to check pictures", "no_pillow") from None
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in PICTURE_FORMATS:
                raise _err("a picture is not a PNG, JPEG, GIF, WEBP or BMP", "bad_picture")
            w, h = im.size
            if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE):
                raise _err("a picture is larger than %d x %d" % (MAX_SIDE, MAX_SIDE), "bad_picture")
            frames_n = int(getattr(im, "n_frames", 1) or 1)
            out = io.BytesIO()
            if im.format == "GIF" and frames_n > 1:
                if frames_n > MAX_FRAMES:
                    raise _err("a GIF has more than %d frames" % MAX_FRAMES, "bad_picture")
                if w * h * frames_n > MAX_GIF_PIXELS:
                    raise _err("a GIF is too large", "bad_picture")
                frames, durations = [], []
                for fr in ImageSequence.Iterator(im):
                    durations.append(int(fr.info.get("duration", 100) or 100))
                    frames.append(fr.convert("RGBA"))
                frames[0].save(out, "GIF", save_all=True, append_images=frames[1:],
                               duration=durations, loop=int(im.info.get("loop", 0) or 0),
                               disposal=2)
                return out.getvalue(), ".gif"
            im.seek(0)
            if im.format == "GIF":
                im.convert("RGBA").save(out, "GIF")
                return out.getvalue(), ".gif"
            im.convert("RGBA").save(out, "PNG")
            return out.getvalue(), ".png"
    except CommandError:
        raise
    except Exception:
        raise _err("a picture in the file cannot be opened", "bad_picture") from None


# ── write ─────────────────────────────────────────────────────────────────
def count_commands(pad_json):
    """How many keys of a pad.json dict (as validate_pad_json returns it, or
    Pad.to_json) carry a command."""
    n = 0
    for pg in pad_json.get("pages", {}).values():
        for key in pg.get("keys", {}).values():
            if isinstance(key, dict) and has_shell(key.get("action")):
                n += 1
    return n


def write_bcpad(pad_json, path, version="", sounds_folder=None):
    """Write a .bcpad of `pad_json` (a Pad.to_json() dict). A key's picture
    is read from its path and stored as pictures/img<n><ext>; a picture that
    is gone is left out. CommandError when the pad could not be imported
    again (a picture that fails the import's checks, too many pictures).
    A sound key's file is read from `sounds_folder` (default: the sounds
    folder) and stored as sounds/<name>; one that is gone is left out
    (skipped_sounds)."""
    data = json.loads(json.dumps(pad_json))
    data.pop("id", None)
    data.pop("home", None)          # a pin is this PC's; a shared pad is never pinned
    names = {}                      # source path -> name in the zip
    blobs = []                      # [(name, bytes)]
    skipped = [0]
    sounds = {}                     # name -> bytes
    sound_gone = set()

    def pack_sound(name):
        """"sounds/<name>" of a sound key's file, or "" when it is gone."""
        if name in sounds:
            return SOUND_DIR + name
        if name in sound_gone:
            return ""
        try:
            with open(sound_files.path_of(name, sounds_folder), "rb") as f:
                raw = f.read(sound_files.MAX_BYTES + 1)
            kind = sound_files.sniff(raw[:96])
            if len(raw) > sound_files.MAX_BYTES or not sound_files.same_kind(
                    kind, os.path.splitext(name)[1]):
                raise sound_files.SoundFileError("bad_format")
        except (OSError, sound_files.SoundFileError):
            sound_gone.add(name)
            return ""
        if len(sounds) >= MAX_SOUNDS:
            raise _err("the pad has more than %d sounds" % MAX_SOUNDS, "too_many")
        sounds[name] = raw
        if sum(len(b) for b in sounds.values()) > MAX_SOUND_TOTAL_BYTES:
            raise _err("the sounds are too large to share", "too_large")
        return SOUND_DIR + name

    def pack(src):
        """"pictures/<name>" of the picture at `src` in the zip, or ""."""
        if not src or not isinstance(src, str):
            return ""
        if src not in names:
            names[src] = None
            try:
                with open(src, "rb") as f:
                    raw = f.read(MAX_PICTURE_BYTES + 1)
                if len(raw) > MAX_PICTURE_BYTES:
                    raise _err("a picture is too large", "too_large")
                packed, ext = reencode_picture(raw)     # the import's own check
            except (OSError, CommandError):
                skipped[0] += 1                         # gone or not usable: left out
            else:
                if len(blobs) >= MAX_PICTURES:
                    raise _err("the pad has more than %d pictures" % MAX_PICTURES, "too_many")
                names[src] = "img%d%s" % (len(blobs) + 1, ext)
                blobs.append((names[src], packed))
        return PICTURE_DIR + names[src] if names[src] else ""

    for pg in data.get("pages", {}).values():
        for key in pg.get("keys", {}).values():
            if not isinstance(key, dict):
                continue
            if isinstance(key.get("action"), dict):
                key["action"] = blank_secrets(key["action"])    # no token in a shared file
                # a status key's own pictures travel in the file too
                key["action"] = map_action_pictures(key["action"], pack)
                key["action"] = sound_files.map_sound_files(key["action"], pack_sound)
            key["image"] = pack(key.get("image"))
    skipped = skipped[0]
    if sum(len(b) for _n, b in blobs) > MAX_TOTAL_BYTES:
        raise _err("the pictures are too large to share", "too_large")
    manifest = {"format": FORMAT, "format_version": FORMAT_VERSION if sounds else 1,
                "app_version": str(version or ""), "name": str(data.get("name", ""))}
    dest = os.path.abspath(path)
    part = dest + ".part"
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, indent=2))
            z.writestr("pad.json", json.dumps(data, indent=2, ensure_ascii=False))
            for name, raw in blobs:
                z.writestr(PICTURE_DIR + name, raw)
            for name, raw in sorted(sounds.items()):
                z.writestr(SOUND_DIR + name, raw)
        os.replace(part, dest)
    except OSError as e:
        try:
            os.remove(part)
        except OSError:
            pass
        raise _err("the file could not be written: %s" % e, "write_failed") from None
    return {"path": dest, "pictures": len(blobs), "skipped": skipped,
            "commands": count_commands(data), "sounds": len(sounds),
            "skipped_sounds": len(sound_gone)}


# ── read ──────────────────────────────────────────────────────────────────
class Shared:
    """What a checked .bcpad holds."""

    def __init__(self):
        self.manifest = {}
        self.pad = {}           # validate_pad_json's copy; a key's image is a name in `pictures` or ""
        self.pictures = {}      # name -> (re-encoded bytes)
        self.sounds = {}        # "sounds/<name>" -> bytes (a key's file is that zip name)
        self.commands = 0


def _read_limited(z, info, limit, budget):
    """The bytes of an entry, at most `limit` (and `budget` in all); counted
    while reading."""
    with z.open(info) as f:
        raw = f.read(min(limit, budget) + 1)
    if len(raw) > limit:
        raise _err("a file in the pad file is too large: %r" % info.filename, "too_large")
    if len(raw) > budget:
        raise _err("the pad file holds too much data", "too_large")
    return raw


def read_bcpad(path):
    """Check a .bcpad strictly and return a Shared; CommandError otherwise."""
    if not isinstance(path, str) or not path:
        raise _err("no file given", "no_file")
    if not os.path.isfile(path):
        raise _err("no such file: %s" % path, "no_file")
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        raise _err("not a pad file: %s" % e, "not_zip") from None
    with z:
        infos = z.infolist()
        if len(infos) > MAX_ENTRIES:
            raise _err("too many entries in the pad file", "too_many")
        seen, files = set(), {}
        declared = 0
        declared_sounds = 0
        for info in infos:
            parts = _clean_name(info.filename)
            if parts is None:
                raise _err("bad name in the file: %r" % info.filename, "bad_path")
            low = "/".join(parts).lower()
            if low in seen:
                raise _err("the file holds %r twice" % info.filename, "duplicate")
            seen.add(low)
            if info.flag_bits & 0x1:
                raise _err("an entry is encrypted: %r" % info.filename, "encrypted")
            mode = (info.external_attr >> 16) & 0o177777 if info.create_system == 3 else 0
            kind = stat.S_IFMT(mode)
            if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise _err("%r is a link or a special file" % info.filename, "bad_type")
            if info.is_dir() or kind == stat.S_IFDIR:
                if parts not in (["pictures"], ["sounds"]):
                    raise _err("%r is not part of a pad file" % info.filename, "bad_path")
                continue
            name = "/".join(parts)
            if name in ("manifest.json", "pad.json"):
                limit = MAX_JSON_BYTES
            elif len(parts) == 2 and parts[0] == "pictures" and _PIC_NAME.fullmatch(parts[1]):
                limit = MAX_PICTURE_BYTES
            elif len(parts) == 2 and parts[0] == "sounds" and sound_files.NAME_RE.fullmatch(parts[1]):
                limit = sound_files.MAX_BYTES
            else:
                raise _err("%r is not part of a pad file" % info.filename, "bad_path")
            if info.file_size > limit:
                raise _err("a file in the pad file is too large: %r" % info.filename, "too_large")
            if name.startswith(SOUND_DIR):
                declared_sounds += info.file_size
                if declared_sounds > MAX_SOUND_TOTAL_BYTES:
                    raise _err("the pad file holds too many sounds", "too_large")
            else:
                declared += info.file_size
                if declared > MAX_TOTAL_BYTES:
                    raise _err("the pad file holds too much data", "too_large")
            files[name] = (info, limit)
        if sum(1 for n in files if n.startswith(PICTURE_DIR)) > MAX_PICTURES:
            raise _err("more than %d pictures in the pad file" % MAX_PICTURES, "too_many")
        if sum(1 for n in files if n.startswith(SOUND_DIR)) > MAX_SOUNDS:
            raise _err("more than %d sounds in the pad file" % MAX_SOUNDS, "too_many")
        for need in ("manifest.json", "pad.json"):
            if need not in files:
                raise _err("the file has no %s: it is not a pad file of this application" % need, "no_manifest")
        budget = MAX_TOTAL_BYTES
        out = Shared()
        raw = _read_limited(z, files["manifest.json"][0], MAX_JSON_BYTES, budget)
        budget -= len(raw)
        try:
            man = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise _err("the manifest cannot be read", "bad_manifest") from None
        if not isinstance(man, dict) or man.get("format") != FORMAT:
            raise _err("not a pad file of this application", "bad_manifest")
        ver = man.get("format_version")
        if not isinstance(ver, int) or isinstance(ver, bool) or not 1 <= ver <= FORMAT_VERSION:
            raise _err("the pad file is of a newer format (%r)" % (ver,), "bad_manifest")
        out.manifest = man
        raw = _read_limited(z, files["pad.json"][0], MAX_JSON_BYTES, budget)
        budget -= len(raw)
        try:
            pad = validate_pad_json(json.loads(raw.decode("utf-8")))
        except ValueError as e:
            raise _err("the pad is not valid: %s" % e, "bad_pad") from None
        used = set()
        for pg in pad["pages"].values():
            for key in pg["keys"].values():
                img = key["image"]
                if not img:
                    continue
                if not img.startswith(PICTURE_DIR) or img not in files:
                    raise _err("a key's picture is not in the file: %r" % img[:60], "bad_pad")
                used.add(img)

        def status_ref(v):
            # a status key's picture: a file in the zip, or dropped
            if v.startswith(PICTURE_DIR) and v in files:
                used.add(v)
                return v
            return ""
        for pg in pad["pages"].values():
            for key in pg["keys"].values():
                key["action"] = map_action_pictures(key["action"], status_ref)
        used_sounds = set()

        def sound_ref(v):
            # a sound key's file: a sound in the zip, or dropped
            if v.startswith(SOUND_DIR) and v in files:
                used_sounds.add(v)
                return v
            return ""
        for pg in pad["pages"].values():
            for key in pg["keys"].values():
                key["action"] = sound_files.map_sound_files(key["action"], sound_ref)
        sound_budget = MAX_SOUND_TOTAL_BYTES
        for name in sorted(files):
            if not name.startswith(SOUND_DIR):
                continue
            if name not in used_sounds:
                raise _err("a sound is used by no key: %r" % name, "bad_pad")
            data = _read_limited(z, files[name][0], sound_files.MAX_BYTES, sound_budget)
            sound_budget -= len(data)
            if not sound_files.same_kind(sound_files.sniff(data[:96]), os.path.splitext(name)[1]):
                raise _err("a sound is not what its name says: %r" % name, "bad_sound")
            out.sounds[name] = data
        for name in sorted(files):
            if not name.startswith(PICTURE_DIR):
                continue
            if name not in used:
                raise _err("a picture is used by no key: %r" % name, "bad_pad")
            data = _read_limited(z, files[name][0], MAX_PICTURE_BYTES, budget)
            budget -= len(data)
            new, ext = reencode_picture(data)
            out.pictures[name[len(PICTURE_DIR):]] = (new, ext)
    # Names after re-encoding: img1.jpg -> img1.png. Point the keys there.
    renamed = {}
    final = {}
    for name, (data, ext) in out.pictures.items():
        new_name = os.path.splitext(name)[0] + ext
        renamed[PICTURE_DIR + name] = new_name
        final[new_name] = data
    out.pictures = final
    for pg in pad["pages"].values():
        for key in pg["keys"].values():
            if key["image"]:
                key["image"] = renamed[key["image"]]
            key["action"] = map_action_pictures(key["action"], lambda v: renamed.get(v, ""))
    out.pad = pad
    out.commands = count_commands(pad)
    return out


#: Deeper than this an action is dropped by map_status_pictures.
_MAX_DEPTH = 16


def _map_status_text(text, fn):
    """A status action's value with its "on" and "off" paths through fn."""
    if not isinstance(text, str) or not text.strip().startswith("{"):
        return text
    try:
        d = json.loads(text)
    except ValueError:
        return text
    if not isinstance(d, dict):
        return text
    for side in ("on", "off"):
        if side in d:
            v = d[side]
            d[side] = (fn(v) or "") if isinstance(v, str) and v else ""
    return json.dumps(d, separators=(",", ":"))


def map_status_pictures(action, fn, _depth=0):
    """A copy of the action dict `action` in which every status key picture
    (the "on" and "off" of a status action's JSON value, also in its chain,
    its double press and the action a set_key writes) is fn(path): the new
    path, or "" to drop it. Too deep: the action becomes none."""
    if not isinstance(action, dict):
        return action
    if _depth > _MAX_DEPTH:
        return dict(NO_ACTION)
    out = dict(action)
    t = out.get("type")
    if t == "status" and isinstance(out.get("action"), str):
        out["action"] = _map_status_text(out["action"], fn)
    out = key_tree.map_children(out, lambda c, _o: map_status_pictures(c, fn, _depth + 1))
    if t == "set_key" and isinstance(out.get("action"), str):
        try:
            target = json.loads(out["action"])
        except ValueError:
            target = None
        if isinstance(target, dict):
            out["action"] = json.dumps(map_status_pictures(target, fn, _depth + 1))
    return out


def map_action_pictures(action, fn):
    """map_status_pictures, and the pictures of states (and menu items) too:
    every one of them is fn(path)."""
    return key_tree.map_pictures(map_status_pictures(action, fn), fn)


def strip_commands(pad):
    """Make the action of every key that carries a command none (picture and
    text stay), in place on a validate_pad_json dict. Returns how many."""
    n = 0
    for pg in pad["pages"].values():
        for key in pg["keys"].values():
            if has_shell(key.get("action")):
                key["action"] = dict(NO_ACTION)
                n += 1
    return n


def blank_calendars(pad):
    """Empty every calendar address of an imported pad (in place), whatever the
    commands switch says: the address is a secret of the PC it was made on, and
    a phone must not be able to bring one in."""
    for pg in pad["pages"].values():
        for key in pg["keys"].values():
            if isinstance(key.get("action"), dict):
                key["action"] = blank_calendar(key["action"])


def unique_name(name, taken):
    """`name`, or "name (2)", "name (3)" ... not in `taken` (compared without
    case), cut to MAX_NAME characters."""
    low = {str(x).lower() for x in taken}
    base = str(name).strip()[:MAX_NAME] or "Pad"
    if base.lower() not in low:
        return base
    n = 2
    while True:
        suffix = " (%d)" % n
        cand = base[:MAX_NAME - len(suffix)].rstrip() + suffix
        if cand.lower() not in low:
            return cand
        n += 1
