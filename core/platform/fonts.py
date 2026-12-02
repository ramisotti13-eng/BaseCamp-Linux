"""Where the fonts are, and which families a system has.

Used by core/devices/displaypad/images.py to draw text on key pictures.

    Linux    fc-list for the listing, plus the usual font directories
    Windows  the .ttf/.otf files of the system and the per-user font folders,
             named through Pillow
"""
import os
import shutil
import subprocess

from core.platform import IS_WINDOWS

# (regular, bold, italic, bold italic) file names of the families offered when
# the listing finds nothing better. None: the family has no such face.
_LINUX_FALLBACK = {
    "DejaVu Sans": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf",
                    "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf"),
    "DejaVu Serif": ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf",
                     "DejaVuSerif-Italic.ttf", "DejaVuSerif-BoldItalic.ttf"),
    "DejaVu Sans Mono": ("DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf",
                         "DejaVuSansMono-Oblique.ttf", "DejaVuSansMono-BoldOblique.ttf"),
    "Liberation Sans": ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf",
                        "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
    "Liberation Serif": ("LiberationSerif-Regular.ttf", "LiberationSerif-Bold.ttf",
                         "LiberationSerif-Italic.ttf", "LiberationSerif-BoldItalic.ttf"),
    "Liberation Mono": ("LiberationMono-Regular.ttf", "LiberationMono-Bold.ttf",
                        "LiberationMono-Italic.ttf", "LiberationMono-BoldItalic.ttf"),
}
_WINDOWS_FALLBACK = {
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "Verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "Tahoma": ("tahoma.ttf", "tahomabd.ttf", None, None),
    "Consolas": ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"),
    "Courier New": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "Georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
}

_PLAIN_STYLES = ("regular", "normal", "book", "roman", "bold", "italic", "oblique",
                 "bold italic", "bold oblique")
_names = {}     # (path, mtime) -> (family, style): Pillow's names for font files


def font_dirs():
    """The directories searched for font files, in search order."""
    if IS_WINDOWS:
        windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
        dirs = [os.path.join(windir, "Fonts")]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            dirs.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
        return tuple(dirs)
    return ("/usr/share/fonts", "/usr/local/share/fonts",
            os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts"))


def default_family():
    """The family used when a key's text names none."""
    return "Arial" if IS_WINDOWS else "DejaVu Sans"


def default_bold_candidates():
    """Bold font files to try when the family asked for is not found."""
    if IS_WINDOWS:
        base = font_dirs()[0]
        return tuple(os.path.join(base, n)
                     for n in ("arialbd.ttf", "segoeuib.ttf", "seguisb.ttf"))
    return ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf")


def fallback_fonts():
    """{family: (regular, bold, italic, bold italic) file names} of the
    families this system is likely to have."""
    return _WINDOWS_FALLBACK if IS_WINDOWS else _LINUX_FALLBACK


def _style_flags(style):
    low = (style or "").lower()
    bold = "bold" in low and "semi" not in low and "demi" not in low
    italic = "italic" in low or "oblique" in low
    return bold, italic


def _scan_fc_list():
    """{family: {(bold, italic): file}} from fc-list, or {} when it is not
    there or says nothing."""
    exe = shutil.which("fc-list")
    if not exe:
        return {}
    try:
        out = subprocess.run(
            [exe, "--format", "%{family[0]}\\t%{style[0]}\\t%{file}\\n"],
            capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return {}
    table = {}
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        family, style, path = (x.strip() for x in parts)
        if not family or not path.lower().endswith((".ttf", ".otf")):
            continue
        table.setdefault(family, {}).setdefault(_style_flags(style), path)
    return table


def _pillow_getname(path):
    from PIL import ImageFont
    return ImageFont.truetype(path, 10).getname()


def scan_dirs(dirs, getname=None):
    """{family: {(bold, italic): file}} from the .ttf/.otf files under `dirs`.
    `getname(path) -> (family, style)` names a file; Pillow's by default
    (cached per file and modification time)."""
    cached = getname is None
    getname = getname or _pillow_getname
    table = {}
    plain = set()   # (family, flags) already held by a face with a plain style name
    for base in dirs:
        for root, subdirs, files in os.walk(base):
            subdirs.sort()
            for name in sorted(files):
                if not name.lower().endswith((".ttf", ".otf")):
                    continue
                path = os.path.join(root, name)
                try:
                    if cached:
                        key = (path, os.path.getmtime(path))
                        if key not in _names:
                            _names[key] = getname(path)
                        family, style = _names[key]
                    else:
                        family, style = getname(path)
                except Exception:
                    continue
                if not family:
                    continue
                flags = _style_flags(style)
                is_plain = (style or "").lower() in _PLAIN_STYLES
                if (family, flags) not in plain:
                    # A plain "Regular" or "Bold" beats a "Light" or "Condensed"
                    # that sorts before it.
                    if is_plain or flags not in table.get(family, {}):
                        table.setdefault(family, {})[flags] = path
                        if is_plain:
                            plain.add((family, flags))
    return table


def scan_installed():
    """{family: {(bold, italic): file}} for the fonts the system lists."""
    if IS_WINDOWS:
        return scan_dirs(font_dirs())
    return _scan_fc_list()


def emoji_candidates():
    """Font files that claim U+1F600 (a colour emoji font among them, perhaps),
    the likely ones first. Windows: Segoe UI Emoji; elsewhere what fc-list says."""
    if IS_WINDOWS:
        return [p for p in (os.path.join(d, "seguiemj.ttf") for d in font_dirs()) if os.path.isfile(p)]
    import subprocess
    from core.platform.launcher import clean_child_env
    try:
        env = clean_child_env()
        env["LC_ALL"] = "C"
        out = subprocess.run(["fc-list", ":charset=1f600", "file"], capture_output=True,
                             text=True, timeout=8, env=env).stdout
    except (OSError, subprocess.SubprocessError):
        out = ""
    found = []
    for line in out.splitlines():
        p = line.strip()
        if p.endswith(":"):
            p = p[:-1].strip()
        if p.lower().endswith((".ttf", ".otf", ".ttc")) and p not in found:
            found.append(p)
    found.sort(key=lambda p: 0 if "emoji" in os.path.basename(p).lower() else 1)
    return found[:12]
