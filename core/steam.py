"""Steam's own files: the installed games, their pictures, the game that runs.

Local files only: no Steam Web API, no account, no network. Everything is read
from the Steam folder of this PC and a game is started through the steam://
address:

- roots(): the Steam folders that exist (Linux `~/.local/share/Steam`,
  `~/.steam/steam`, the Flatpak's; Windows the registry's SteamPath).
- libraries(root): the root and the library folders its libraryfolders.vdf
  lists. A library on a drive that is not mounted has no files and is skipped
  without a word.
- games(): [{"appid", "name", "library"}] from the appmanifest_<appid>.acf of
  every library, sorted by name, without Proton, the runtimes and
  redistributables. Read at most every 30 s (a cache), unless forced.
- picture(appid, kind): the cover or the header Steam cached on disk.
- running(): the appid of the game that runs now, or None. Linux: Steam starts
  every game, native or Proton, through a `reaper ... SteamLaunch AppId=<id>`
  process that lives as long as the game. Windows: the registry value
  RunningAppID.
- launch_url(appid): steam://rungameid/<appid>.

Every reader is tolerant: a broken file or a missing folder gives less, never
an exception. `home`, `winreg` and `proc_root` are for the tests.
"""
import os
import re
import time

from core.platform import steam_reg

#: The Steam folders below the home folder, in the order they are tried.
_HOME_ROOTS = (".local/share/Steam", ".steam/steam", ".steam/root",
               ".var/app/com.valvesoftware.Steam/.local/share/Steam",
               ".var/app/com.valvesoftware.Steam/.steam/steam")

#: Entries in the library that are not games (compared on the lower case name start).
_TOOL_PREFIXES = ("steam linux runtime", "steamworks common redistributables")
#: "Proton 9.0", "Proton Experimental", "Proton Hotfix", ...: not a game that is merely called Proton...
_PROTON = re.compile(r"proton(?: \d.*| experimental| hotfix| next| easyanticheat runtime| battleye runtime)?",
                     re.I)
_TOOL_IDS = frozenset(("228980",))

CACHE_S = 30.0
_clock = time.monotonic          # a test moves it
_cache = {"key": None, "at": 0.0, "value": []}

_DIGITS = re.compile(r"[0-9]{1,12}")


def valid_appid(appid):
    return isinstance(appid, str) and bool(_DIGITS.fullmatch(appid))


# ── Valve's KeyValues text ────────────────────────────────────────────────────

_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"'}


def _tokens(text):
    """("str", s), ("open",) and ("close",) in the order of the text."""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n\ufeff":
            i += 1
        elif c == "/" and text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
        elif c == "{":
            yield ("open",)
            i += 1
        elif c == "}":
            yield ("close",)
            i += 1
        elif c == '"':
            i += 1
            buf = []
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    buf.append(_ESCAPES.get(text[i + 1], "\\" + text[i + 1]))
                    i += 2
                else:
                    buf.append(text[i])
                    i += 1
            i += 1                       # the closing quote (or the end)
            yield ("str", "".join(buf))
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n"{}':
                j += 1
            yield ("str", text[i:j])
            i = j


def vdf_parse(text):
    """The KeyValues text as nested dicts (a value is a string or a dict).
    Bad input never raises: what was read before the fault is returned."""
    root = {}
    try:
        stack = [root]
        key = None
        for tok in _tokens(text if isinstance(text, str) else ""):
            cur = stack[-1]
            if tok[0] == "str":
                if key is None:
                    key = tok[1]
                else:
                    cur[key] = tok[1]
                    key = None
            elif tok[0] == "open":
                if key is None:
                    continue             # a brace without a name: ignore it
                child = {}
                cur[key] = child
                stack.append(child)
                key = None
            else:
                key = None
                if len(stack) > 1:
                    stack.pop()
    except Exception:
        pass
    return root


def _get(d, name, default=None):
    """d[name], the name compared without regard to case (Steam is not strict)."""
    if not isinstance(d, dict):
        return default
    if name in d:
        return d[name]
    low = name.lower()
    for k, v in d.items():
        if isinstance(k, str) and k.lower() == low:
            return v
    return default


def _read_vdf(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return vdf_parse(f.read())
    except OSError:
        return {}


# ── Where Steam is ────────────────────────────────────────────────────────────

def roots(home=None, winreg=None):
    """The Steam folders that exist, the first that is there first; two
    names for one folder (the ~/.steam/steam link) count once."""
    out, seen = [], set()

    def add(path):
        if not path or not os.path.isdir(path):
            return
        real = os.path.realpath(path)
        if real not in seen:
            seen.add(real)
            out.append(path)

    reg = steam_reg.module(winreg)
    if reg is not None:
        path = steam_reg.value(reg, "SteamPath")
        add(os.path.normpath(path) if isinstance(path, str) and path else None)
        add(steam_reg.default_root())
        return out
    base = home if home is not None else os.path.expanduser("~")
    for rel in _HOME_ROOTS:
        add(os.path.join(base, *rel.split("/")))
    return out


_default_roots = roots


def libraries(root):
    """The library folders of a Steam folder: the root itself, then those of
    libraryfolders.vdf. A library whose steamapps folder is not there (a drive
    that is not mounted) is left out."""
    out, seen = [], set()

    def add(path):
        if not isinstance(path, str) or not path:
            return
        if not os.path.isdir(os.path.join(path, "steamapps")):
            return
        real = os.path.realpath(path)
        if real not in seen:
            seen.add(real)
            out.append(path)

    add(root)
    data = _read_vdf(os.path.join(root, "steamapps", "libraryfolders.vdf"))
    folders = _get(data, "libraryfolders", {})
    if isinstance(folders, dict):
        for k, entry in folders.items():
            if isinstance(entry, dict):
                add(_get(entry, "path"))
            elif isinstance(entry, str) and str(k).isdigit():
                add(entry)               # the old format: "1" "/mnt/games"
    return out


# ── The games ─────────────────────────────────────────────────────────────────

def _is_tool(appid, name):
    low = name.lower()
    return appid in _TOOL_IDS or low.startswith(_TOOL_PREFIXES) or bool(_PROTON.fullmatch(name))


def _manifest_game(path, library):
    state = _get(_read_vdf(path), "AppState", {})
    appid = str(_get(state, "appid", "") or "")
    if not valid_appid(appid):
        m = re.search(r"appmanifest_(\d+)\.acf$", path)
        appid = m.group(1) if m else ""
    name = _get(state, "name", "")
    if not valid_appid(appid) or not isinstance(name, str) or not name.strip():
        return None
    name = name.strip()
    if _is_tool(appid, name):
        return None
    return {"appid": appid, "name": name, "library": library}


def games(roots=None, force=False):
    """The installed games, sorted by name. A game being updated is a game
    (its StateFlags are not looked at). Read again after CACHE_S seconds."""
    rs = tuple(roots) if roots is not None else tuple(_default_roots())
    now = _clock()
    if (not force and _cache["key"] == rs and now - _cache["at"] < CACHE_S):
        return [dict(g) for g in _cache["value"]]
    found = {}
    for root in rs:
        for lib in libraries(root):
            apps = os.path.join(lib, "steamapps")
            try:
                names = sorted(os.listdir(apps))
            except OSError:
                continue
            for n in names:
                if n.startswith("appmanifest_") and n.endswith(".acf"):
                    g = _manifest_game(os.path.join(apps, n), lib)
                    if g is not None and g["appid"] not in found:
                        found[g["appid"]] = g
    out = sorted(found.values(), key=lambda g: (g["name"].lower(), g["appid"]))
    _cache.update(key=rs, at=now, value=out)
    return [dict(g) for g in out]


def name_of(appid, roots=None):
    """The name of an installed game, or None."""
    for g in games(roots):
        if g["appid"] == appid:
            return g["name"]
    return None


# ── The pictures ──────────────────────────────────────────────────────────────

_COVER_NAMES = ("library_600x900",)
_HEADER_NAMES = ("header", "library_header")
_EXTS = (".jpg", ".jpeg", ".png")


def _find_in(folder, names):
    """A picture named `names` in `folder` or, as newer Steam clients keep
    them, in one of its subfolders (a hash)."""
    try:
        entries = sorted(os.listdir(folder))
    except OSError:
        return None
    files = {e.lower(): e for e in entries}
    for stem in names:
        for ext in _EXTS:
            hit = files.get(stem + ext)
            if hit and os.path.isfile(os.path.join(folder, hit)):
                return os.path.join(folder, hit)
    for e in entries:
        sub = os.path.join(folder, e)
        if os.path.isdir(sub):
            for stem in names:
                for ext in _EXTS:
                    p = os.path.join(sub, stem + ext)
                    if os.path.isfile(p):
                        return p
    return None


def picture(appid, kind="cover", roots=None):
    """The path of the cover (portrait; the header when there is none) or the
    header of a game from Steam's cache, or None. `appid` must be digits:
    it becomes part of a path."""
    if not valid_appid(appid) or kind not in ("cover", "header"):
        return None
    stems = _COVER_NAMES if kind == "cover" else _HEADER_NAMES
    rs = roots if roots is not None else _default_roots()
    for root in rs:
        cache = os.path.join(root, "appcache", "librarycache")
        found = _find_in(os.path.join(cache, appid), stems)       # the new layout
        if found is None:                                          # the old one: <appid>_<name>.jpg
            for stem in stems:
                for ext in _EXTS:
                    p = os.path.join(cache, "%s_%s%s" % (appid, stem.replace("library_header", "header"), ext))
                    if os.path.isfile(p):
                        return p
        else:
            return found
    return picture(appid, "header", rs) if kind == "cover" else None


# ── The running game ──────────────────────────────────────────────────────────

_APPID_ARG = re.compile(r"AppId=([0-9]{1,12})")


def appid_of_cmdline(args):
    """The app id of a Steam start line (`reaper SteamLaunch AppId=<id> -- ...`), or None."""
    if "SteamLaunch" not in args or not args or os.path.basename(args[0]) != "reaper":
        return None
    for a in args:
        m = _APPID_ARG.fullmatch(a)
        if m and m.group(1) != "0":
            return m.group(1)
    return None


def _own_uid():
    getuid = getattr(os, "getuid", None)
    return getuid() if getuid else None


def _running_linux(proc_root, with_pid=False, uid=None):
    """(pid, appid) of the lowest reaper start line of this user, or None.
    `uid` is the owner a process must have (None: this user's)."""
    if uid is None:
        uid = _own_uid()
    best = None
    try:
        names = os.listdir(proc_root)
    except OSError:
        return None
    for d in names:
        if not (d.isascii() and d.isdigit()):
            continue
        try:
            if uid is not None and os.stat(os.path.join(proc_root, d)).st_uid != uid:
                continue
            with open(os.path.join(proc_root, d, "cmdline"), "rb") as f:
                raw = f.read(8192)
        except OSError:
            continue
        if b"SteamLaunch" not in raw:
            continue
        app = appid_of_cmdline([a.decode("utf-8", "replace") for a in raw.split(b"\0") if a])
        if app:
            pid = int(d)
            if best is None or pid < best[0]:
                best = (pid, app)
    if with_pid:
        return best
    return best[1] if best else None


def started_at(proc_root="/proc", stat_file="/proc/stat", uid=None):
    """When the running game's reaper process started, as epoch seconds, or
    None (Windows has no reaper; a missing or odd /proc). The process's
    start is field 22 of its stat file, in clock ticks since boot; boot is
    `btime` in /proc/stat."""
    if steam_reg.module() is not None:
        return None
    try:
        found = _running_linux(proc_root, with_pid=True, uid=uid)
        if not found:
            return None
        with open(os.path.join(proc_root, str(found[0]), "stat"), "rb") as f:
            raw = f.read()
        ticks = int(raw[raw.rfind(b")") + 2:].split()[19])
        btime = None
        with open(stat_file, "rb") as f:
            for line in f:
                if line.startswith(b"btime "):
                    btime = int(line.split()[1])
                    break
        if btime is None:
            return None
        return btime + ticks / float(os.sysconf("SC_CLK_TCK"))
    except (OSError, ValueError, IndexError, AttributeError):
        return None


def running(proc_root="/proc", winreg=None, uid=None):
    """The appid of the game that runs now, or None. With `winreg` (or on
    Windows) the registry says, else the processes of `proc_root`."""
    reg = steam_reg.module(winreg)
    if reg is not None:
        val = steam_reg.value(reg, "RunningAppID")
        try:
            val = int(val)
        except (TypeError, ValueError):
            return None
        return str(val) if val > 0 else None
    return _running_linux(proc_root, uid=uid)


def launch_url(appid):
    """The address that starts a game; a ValueError for anything but digits."""
    if not valid_appid(appid):
        raise ValueError("not a Steam app id")
    return "steam://rungameid/" + appid
