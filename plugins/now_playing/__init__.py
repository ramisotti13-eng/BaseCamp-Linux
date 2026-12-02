"""Now Playing -- shows current browser media (YouTube, Spotify, etc.) via MPRIS/playerctl,
or on Windows via the system's media session (core/platform/media.sessions())."""
import subprocess
import threading
import os
import time
from collections import OrderedDict, namedtuple
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

try:
    from shared.ui_helpers import BG, BG2, BG3, FG, FG2, BLUE, GRN, RED, YLW, BORDER
except ImportError:
    BG, BG2, BG3 = "#0e0e1a", "#16162a", "#222244"
    FG, FG2 = "#e0e0e0", "#707090"
    BLUE, GRN, RED, YLW = "#0ea5e9", "#22c55e", "#dc2626", "#f5c542"
    BORDER = "#2a2a4a"


# MPRIS hands over the cover as an address, not a picture: a local file for a
# player that has one on disk, an http(s) one for a browser. It was being read
# out of playerctl and then dropped, so nothing ever showed a cover although
# the plugin's own help says it does (#99). Fetched once per address and kept,
# because the poll runs every two seconds and the picture does not change in
# between.
_ART_CACHE = OrderedDict()      # url -> _Cover, oldest first
_ART_FAILED = OrderedDict()     # url -> when the last attempt failed
_ART_CACHE_MAX = 8
_ART_FAILED_MAX = 32
_ART_RETRY_S = 30
_ART_MAX_BYTES = 4 * 1024 * 1024
_ART_MAX_PIXELS = 40_000_000    # a cover, not a decompression bomb


def _art_host_allowed(url):
    """False for an address on this machine or this network.

    mpris:artUrl is not the player's own idea: any page playing media sets it
    through the Media Session API, so it is text a web page chooses and this
    plugin would fetch on the desktop's behalf, from inside the household
    network. A cover lives on a public server; an address that resolves onto
    the loopback or a private range is asking this machine to reach something
    a web page cannot reach itself, and is refused.
    """
    import ipaddress
    import socket
    from urllib.parse import urlparse
    host = urlparse(url).hostname
    if not host:
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        try:
            addr = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if (addr.is_private or addr.is_loopback or addr.is_link_local
                or addr.is_reserved or addr.is_multicast or addr.is_unspecified):
            return False
    return bool(infos)


# The two places a cover is ever drawn: across a key, where the title is
# written over it, and beside the text on the card, where nothing is.
_KEY_TILE, _CARD_TILE = 102, 190
_Cover = namedtuple("_Cover", "key card full")
_Cover.__new__.__defaults__ = (None,)        # full: the whole cover, its own shape (pictures over keys)
_FULL_SIDE = 360


_SANDBOX_PID = [None]      # the process whose /tmp held the last cover


def _sandboxed_file(path):
    """A browser in a Flatpak (Chrome, Chromium, Firefox) writes its cover to
    its own /tmp and hands out file:///tmp/...: a path that does not exist
    outside the sandbox. The same file is reachable through
    /proc/<pid>/root of one of its processes (same user). None when there is
    none, or off Linux."""
    if not path.startswith("/tmp/") or not os.path.isdir("/proc"):
        return None
    uid = os.getuid() if hasattr(os, "getuid") else None
    pids = [_SANDBOX_PID[0]] if _SANDBOX_PID[0] else []
    try:
        pids += [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return None
    for pid in pids:
        try:
            if uid is not None and os.stat("/proc/" + pid).st_uid != uid:
                continue
            cand = "/proc/%s/root%s" % (pid, path)
            if os.path.isfile(cand):
                _SANDBOX_PID[0] = pid
                return cand
        except OSError:
            continue
    return None


def _whole_cover(art, size, whole=False):
    """The cover in `size`. Filling (the default) cuts it to that shape from
    the whole picture, centred. `whole` shrinks it to fit instead, on a
    dimmed, blurred copy of itself that fills the rest (a setting: a video's
    16:9 picture keeps its sides, but over two rows the hidden gap between
    them runs through it)."""
    from PIL import ImageFilter, ImageOps
    src = (getattr(art, "full", None) or art.card).convert("RGB")
    if not whole:
        return ImageOps.fit(src, size, Image.LANCZOS)
    back = ImageOps.fit(src, size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(max(6, min(size) // 18)))
    back = Image.blend(back, Image.new("RGB", size, (0, 0, 0)), 0.55)
    front = ImageOps.contain(src, size, Image.LANCZOS)
    back.paste(front, ((size[0] - front.size[0]) // 2, (size[1] - front.size[1]) // 2))
    return back


def _area_windows_fallback(keys):
    """ctx.displaypad_area_windows for an application that has the areas but
    not that call yet: the same from the key windows it knows."""
    try:
        from core.devices.displaypad import protocol as P
        bleed = getattr(P, "AREA_BLEED", 0)
        rect = P.keys_rect(keys, bleed) if bleed else P.keys_rect(keys)
        if rect is None:
            return None
        return [(P.KEY_PANEL_RECTS[k][0] - rect[0], P.KEY_PANEL_RECTS[k][1] - rect[1],
                 P.KEY_PANEL_RECTS[k][2], P.KEY_PANEL_RECTS[k][3]) for k in sorted(set(keys))]
    except Exception:
        return None


def _load_art(url):
    """Both covers for a track, or None if there is none to be had.

    Kept as the two finished tiles rather than the picture they came from:
    those are the only sizes anything draws, and a player advertising a
    3000x3000 cover would otherwise pin tens of megabytes per track in a
    cache that is never let go of.
    """
    if not url:
        return None
    cover = _ART_CACHE.get(url)
    if cover is not None:
        _ART_CACHE.move_to_end(url)
        return cover
    # A failure is not remembered the way a picture is. A cover behind an
    # http address can fail for a moment, and keeping that answer meant the
    # cover never appeared for that track again however long it played.
    if time.monotonic() - _ART_FAILED.get(url, -_ART_RETRY_S) < _ART_RETRY_S:
        return None
    art = None
    try:
        if url.startswith("file://"):
            from urllib.parse import urlparse
            from urllib.request import url2pathname   # file:///C:/x.png on Windows too
            path = url2pathname(urlparse(url).path)
            if not os.path.exists(path):
                path = _sandboxed_file(path) or path     # a browser in a Flatpak
            art = Image.open(path)
        elif url.startswith(("http://", "https://")) and _art_host_allowed(url):
            import io as _io
            from urllib.request import urlopen
            with urlopen(url, timeout=3) as response:
                data = response.read(_ART_MAX_BYTES + 1)
            if len(data) <= _ART_MAX_BYTES:
                art = Image.open(_io.BytesIO(data))
        if art is not None:
            w, h = art.size
            if w * h > _ART_MAX_PIXELS:
                art = None      # not a cover, whatever it is
            else:
                art = art.convert("RGB")
    except Exception:
        art = None      # no cover is an ordinary answer, not a failure
    if art is None:
        _ART_FAILED[url] = time.monotonic()
        _ART_FAILED.move_to_end(url)
        while len(_ART_FAILED) > _ART_FAILED_MAX:
            # The oldest, not all of them: clearing the lot threw away the
            # entry just written, and the next poll two seconds later tried
            # the same dead address all over again.
            _ART_FAILED.popitem(last=False)
        return None
    _ART_FAILED.pop(url, None)
    full = art.copy()
    full.thumbnail((_FULL_SIDE, _FULL_SIDE), Image.LANCZOS)
    cover = _Cover(key=_cover_tile(art, _KEY_TILE),
                   card=_cover_tile(art, _CARD_TILE, darken=0.0), full=full)
    art.close()
    _ART_CACHE[url] = cover
    while len(_ART_CACHE) > _ART_CACHE_MAX:
        # The oldest goes, not all of them: clearing the lot threw away the
        # cover of whatever was playing, which is the one wanted next.
        _ART_CACHE.popitem(last=False)
    return cover


def _cover_tile(art, size, darken=0.62):
    """The cover, filled to a square, dimmed by `darken` so text over it stays
    readable. A key has the title written across it; the card beside the text
    does not, and asks for 0."""
    w, h = art.size
    side = min(w, h)
    art = art.crop(((w - side) // 2, (h - side) // 2,
                    (w - side) // 2 + side, (h - side) // 2 + side))
    art = art.resize((size, size), Image.LANCZOS)
    if not darken:
        return art
    return Image.blend(art, Image.new("RGB", (size, size), (0, 0, 0)), darken)


def _system_env():
    """Environment for a system tool, without our bundled library paths.

    playerctl and pactl are glib / D-Bus programs. Started with the AppImage's
    LD_LIBRARY_PATH they load our bundled glib instead of the system one, and
    both of them just fail, so the plugin showed nothing at all in the AppImage
    while it worked from source (#49)."""
    try:
        from shared.macros import clean_child_env
        return clean_child_env()
    except Exception:
        return None


def _playerctl(*args):
    """Run playerctl command, return stdout or empty string."""
    try:
        r = subprocess.run(
            ["playerctl"] + list(args),
            capture_output=True, timeout=2, env=_system_env(),
            encoding="utf-8", errors="replace")
        return r.stdout.strip()
    except Exception:
        return ""


def _pactl(*args):
    """Run pactl command, return stdout or empty string."""
    try:
        r = subprocess.run(
            ["pactl"] + list(args),
            capture_output=True, timeout=2, env=_system_env(),
            encoding="utf-8", errors="replace")
        return r.stdout.strip()
    except Exception:
        return ""


def _sessions():
    """The system's media sessions where there is no MPRIS (Windows), or
    None: then playerctl is asked."""
    try:
        from core.platform import media
        return media.sessions()
    except Exception:
        return None


def _play_pause():
    src = _sessions()
    if src is None:
        _playerctl("play-pause")
        return
    try:
        src.control("play_pause")
    except Exception:
        pass


def _find_browser_sink_input():
    """Find the PulseAudio/PipeWire sink-input index for the active browser."""
    try:
        raw = _pactl("list", "sink-inputs")
        if not raw:
            return None
        current_idx = None
        for line in raw.splitlines():
            stripped = line.strip()
            # Match both English and German output
            if stripped.startswith("Sink Input #") or stripped.startswith("Ziel-Eingabe #"):
                current_idx = stripped.split("#")[-1].strip()
            if "application.name" in stripped:
                name = stripped.split("=", 1)[-1].strip().strip('"')
                name_lower = name.lower()
                if any(b in name_lower for b in ("chrom", "firefox", "spotify")):
                    return current_idx
        return None
    except Exception:
        return None


def _get_media_info():
    """Return dict with current media info from MPRIS (Windows: the media session)."""
    src = _sessions()
    if src is not None:
        info = src.info()
        if not info:
            return None
        return {"title": info.get("title", ""), "artist": info.get("artist", ""),
                "album": info.get("album", ""), "status": info.get("status", ""),
                "player": info.get("player", ""), "art_url": info.get("art_url", ""),
                "duration": int(info.get("length") or 0), "position": int(info.get("position") or 0)}
    fmt = ("{{title}}|||{{artist}}|||{{album}}|||{{status}}|||{{playerName}}|||{{mpris:artUrl}}"
           "|||{{mpris:length}}|||{{mpris:trackid}}")
    raw = _playerctl("metadata", "--format", fmt)
    if not raw or "|||" not in raw:
        return None
    parts = raw.split("|||")
    if len(parts) < 8:
        parts.extend([""] * (8 - len(parts)))
    title, artist, album, status, player, art_url, length, trackid = parts[:8]
    # Duration in seconds (mpris:length is in microseconds)
    try:
        duration_s = int(length) // 1_000_000
    except (ValueError, TypeError):
        duration_s = 0
    # Current position
    try:
        pos_raw = _playerctl("position")
        position_s = int(float(pos_raw)) if pos_raw else 0
    except (ValueError, TypeError):
        position_s = 0

    return {
        "title": title,
        "artist": artist,
        "album": album,
        "status": status,      # Playing, Paused, Stopped
        "player": player,      # chromium, firefox, spotify, etc.
        "art_url": art_url,
        "duration": duration_s,
        "position": position_s,
        "trackid": trackid.strip(),
    }


def _is_preview(held, info):
    """YouTube's hover previews: with the mouse over a video in the list,
    YouTube writes that video's title, channel and picture into the media
    session while the video playing goes on (measured with ren's Chrome: the
    track id, the length and the position, steadily counting on, stay those
    of the video playing). Such a change is not a new track. A real one
    brings another length or track id, or starts again from the beginning.
    A stream without a length (internet radio) changes its title for real
    and is never taken for a preview."""
    if not held or not info or info.get("title") == held.get("title"):
        return False
    dur = int(info.get("duration") or 0)
    if dur <= 0 or dur != int(held.get("duration") or 0):
        return False
    if (info.get("trackid") or "") != (held.get("trackid") or ""):
        return False
    pos, before = int(info.get("position") or 0), int(held.get("position") or 0)
    return before - 2 <= pos <= before + 30            # it went on, it did not start again


def _steady(held, info):
    """`info` with the title, artist, album and picture of `held` while it is
    a hover preview (see _is_preview); else `info` as it is."""
    if not _is_preview(held, info):
        return info
    out = dict(info)
    for k in ("title", "artist", "album", "art_url"):
        out[k] = held.get(k, "")
    return out


def _fmt_time(seconds):
    """Format seconds as M:SS or H:MM:SS."""
    if seconds <= 0:
        return "0:00"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


_FONT = "DejaVu Sans"   # Nimbus Sans (Helvetica alias) drops glyphs; DejaVu has full Unicode


def _player_icon(name):
    """Return a display name/emoji for the player."""
    name = (name or "").lower()
    if "chrom" in name:
        return "Chrome"
    if "firefox" in name:
        return "Firefox"
    if "spotify" in name:
        return "Spotify"
    if "vlc" in name:
        return "VLC"
    return name.capitalize() if name else "Browser"


def _two_lines(draw, text, font, width):
    """The idle text in the user's language: one line where it fits, else
    broken at its last space (German "Nichts wird abgespielt" on a key)."""
    if draw.textlength(text, font=font) <= width or " " not in text:
        return text
    head, tail = text.rsplit(" ", 1)
    return head + "\n" + tail


class Plugin:
    panel_id = "now_playing"
    panel_label = "Now Playing"

    def __init__(self, ctx):
        self.ctx = ctx
        self._stop = threading.Event()
        self._last_info = None
        self._dp_key = None        # auto-detect from DisplayPad action config
        self._dp_last_key = None   # track what's on the button to avoid re-uploads
        self._vp_last = None       # the same for virtual pad keys
        self._dp_font = None
        self._dp_font_sm = None
        # The window's page (page() / on_page(), BaseCamp 4.1.0): what the
        # poll saw last, and the volume and mute the page set.
        self._page_info = None
        self._page_vol = 100
        self._page_muted = False

        # Register as action type so users can assign play-pause to any button
        ctx.register_action_type(
            type_id="now_playing",
            label="Now Playing (Play/Pause)",
            handler=lambda val: _play_pause()
        )

        ctx.register_translations({
            "en": {
                "np_title": "NOW PLAYING",
                "np_nothing": "Nothing playing",
                "np_hint": "Play something in your browser (YouTube, Spotify, ...)",
                "np_no_playerctl": "playerctl not found -- install: sudo dnf/apt install playerctl",
                "np_play": "Play",
                "np_pause": "Pause",
                "np_mute": "Mute",
                "np_unmute": "Unmute",
                "np_volume": "Vol:",
                "np_volume_label": "Volume",
                "np_playing_in": "Playing in {player}",
                "np_paused_in": "Paused in {player}",
                "np_cover": "Cover",
                "np_area_head": "Over several DisplayPad keys",
                "np_area_hint": "Put Now Playing on a block of keys (2x2, 2x4, a row ...): the cover and the track span them. A wide block gets the cover on the left and the text on the right.",
                "np_area_cover": "Cover",
                "np_area_fill": "Fill (cut to fit)",
                "np_area_whole": "Show whole (shrunk, blurred edges)",
                "np_area_cols": "Cover columns (wide blocks)",
                "np_area_auto": "Automatic",
            },
            "de": {
                "np_title": "AKTUELLE WIEDERGABE",
                "np_nothing": "Nichts wird abgespielt",
                "np_hint": "Spiel etwas im Browser ab (YouTube, Spotify, ...)",
                "np_no_playerctl": "playerctl nicht gefunden -- installieren: sudo dnf/apt install playerctl",
                "np_play": "Play",
                "np_pause": "Pause",
                "np_mute": "Stumm",
                "np_unmute": "Laut",
                "np_volume": "Vol:",
                "np_volume_label": "Lautstärke",
                "np_playing_in": "Läuft in {player}",
                "np_paused_in": "Pausiert in {player}",
                "np_cover": "Cover",
                "np_area_head": "Über mehrere DisplayPad-Tasten",
                "np_area_hint": "Leg Now Playing auf einen Block aus Tasten (2x2, 2x4, eine Reihe ...): Cover und Titel gehen über alle. Ein breiter Block bekommt das Cover links und den Text rechts.",
                "np_area_cover": "Cover",
                "np_area_fill": "Füllen (zugeschnitten)",
                "np_area_whole": "Ganz zeigen (verkleinert, unscharfer Rand)",
                "np_area_cols": "Cover-Spalten (breite Blöcke)",
                "np_area_auto": "Automatisch",
            },
        })

    # ── Panel ─────────────────────────────────────────────────────────────────

    def create_panel(self, parent):
        self._frame = ctk.CTkFrame(parent, fg_color=BG, corner_radius=0)

        # Header
        hdr = ctk.CTkFrame(self._frame, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(14, 4))
        ctk.CTkLabel(hdr, text=self.ctx.T("np_title"),
                     font=(_FONT, 14, "bold"),
                     text_color=BLUE).pack(side="left")

        self._player_lbl = ctk.CTkLabel(
            hdr, text="", font=(_FONT, 10), text_color=FG2)
        self._player_lbl.pack(side="right")

        # Thumbnail / info card
        self._thumb_frame = ctk.CTkFrame(self._frame, fg_color=BG3,
                                          corner_radius=8, height=196)
        self._thumb_frame.pack(fill="x", padx=16, pady=(8, 4))
        self._thumb_frame.pack_propagate(False)

        # 1x1 transparent placeholder image (CTkLabel crashes with image=None)
        self._empty_img = ctk.CTkImage(
            light_image=Image.new("RGBA", (1, 1), (0, 0, 0, 0)),
            dark_image=Image.new("RGBA", (1, 1), (0, 0, 0, 0)), size=(1, 1))
        self._thumb_lbl = ctk.CTkLabel(self._thumb_frame, text="",
                                        image=self._empty_img,
                                        fg_color="transparent")
        self._thumb_lbl.pack(expand=True)
        self._thumb_photo = None  # keep reference

        # Hint shown when nothing is playing (replaces the card)
        self._hint_lbl = ctk.CTkLabel(
            self._frame, text=self.ctx.T("np_hint"),
            font=(_FONT, 11), text_color=FG2,
            wraplength=440, justify="left")
        self._hint_lbl.pack(fill="x", padx=16, pady=(2, 4))

        # Progress bar + time
        prog_row = ctk.CTkFrame(self._frame, fg_color="transparent")
        prog_row.pack(fill="x", padx=16, pady=(4, 2))

        self._pos_lbl = ctk.CTkLabel(
            prog_row, text="0:00", font=(_FONT, 10), text_color=FG2, width=50)
        self._pos_lbl.pack(side="left")

        self._progress = ctk.CTkProgressBar(
            prog_row, fg_color=BG3, progress_color=BLUE, height=6,
            corner_radius=3)
        self._progress.set(0)
        self._progress.pack(side="left", fill="x", expand=True, padx=8)

        self._dur_lbl = ctk.CTkLabel(
            prog_row, text="0:00", font=(_FONT, 10), text_color=FG2, width=50)
        self._dur_lbl.pack(side="right")

        # Control buttons
        ctrl = ctk.CTkFrame(self._frame, fg_color="transparent")
        ctrl.pack(pady=(12, 8))

        btn_style = dict(
            font=(_FONT, 12, "bold"), height=36, corner_radius=6,
            text_color=FG, hover_color="#0884be")

        self._play_btn = ctk.CTkButton(
            ctrl, text=self.ctx.T("np_pause"), fg_color=BLUE, width=140,
            command=_play_pause, **btn_style)
        self._play_btn.pack(side="left", padx=6)

        self._mute_btn = ctk.CTkButton(
            ctrl, text=self.ctx.T("np_mute"), fg_color=BG3, width=100,
            command=self._toggle_mute, **btn_style)
        self._mute_btn.pack(side="left", padx=6)
        self._muted = False

        # Volume slider
        vol_row = ctk.CTkFrame(self._frame, fg_color="transparent")
        vol_row.pack(fill="x", padx=16, pady=(4, 2))

        ctk.CTkLabel(vol_row, text=self.ctx.T("np_volume"),
                     font=(_FONT, 10), text_color=FG2, width=50
                     ).pack(side="left")

        self._vol_slider = ctk.CTkSlider(
            vol_row, from_=0, to=100, number_of_steps=20,
            fg_color=BG3, progress_color=BLUE, button_color=FG,
            height=14, width=260,
            command=self._on_volume_change)
        cur_vol = 100
        self._vol_slider.set(cur_vol)
        self._vol_slider.pack(side="left", padx=8)

        self._vol_lbl = ctk.CTkLabel(
            vol_row, text=f"{int(cur_vol)}%",
            font=(_FONT, 10), text_color=FG2, width=40)
        self._vol_lbl.pack(side="left")

        # Status line
        self._status_lbl = ctk.CTkLabel(
            self._frame, text="", font=(_FONT, 10), text_color=FG2)
        self._status_lbl.pack(fill="x", padx=16, pady=(4, 8))

        # Check if playerctl is available
        if _sessions() is None and not _playerctl("--version"):
            self._status_lbl.configure(
                text=self.ctx.T("np_no_playerctl"), text_color=RED)

        return self._frame

    # ── Page (the window, BaseCamp 4.1.0: core/plugin_pages.py) ─────────────

    def _note_page(self, info):
        """What the poll saw, for page(); the window asks again only when
        something it shows changed (the position moves every poll while a
        track plays)."""
        def shown(i):
            if not i:
                return None
            return (i.get("title"), i.get("artist"), i.get("status"), i.get("player"),
                    i.get("position"), i.get("duration"), i.get("art") is not None)
        changed = shown(info) != shown(self._page_info)
        self._page_info = info
        refresh = getattr(self.ctx, "refresh_page", None)
        if changed and refresh is not None:
            refresh("now_playing")

    def _area_page_blocks(self):
        """The settings for a picture over several keys (see _area_layout)."""
        T = self.ctx.T
        if getattr(self, "_area_prefs", None) is None:
            self._area_prefs = self._area_settings()
        fit, cols = self._area_prefs
        return [{"type": "divider"},
                {"type": "heading", "text": T("np_area_head")},
                {"type": "text", "text": T("np_area_hint"), "tone": "muted"},
                {"type": "select", "key": "area_cover", "label": T("np_area_cover"), "value": fit,
                 "options": [{"value": "fill", "label": T("np_area_fill")},
                             {"value": "whole", "label": T("np_area_whole")}]},
                {"type": "select", "key": "area_cols", "label": T("np_area_cols"), "value": str(cols),
                 "options": [{"value": "auto", "label": T("np_area_auto")},
                             {"value": "1", "label": "1"}, {"value": "2", "label": "2"},
                             {"value": "3", "label": "3"}]}]

    def page(self):
        return self._page_main() + self._area_page_blocks()

    def _page_main(self):
        T = self.ctx.T
        info = self._page_info
        if not info or not info.get("title"):
            blocks = [{"type": "status", "text": T("np_nothing"), "tone": "muted"},
                      {"type": "text", "text": T("np_hint"), "tone": "muted"}]
            if _sessions() is None and not _playerctl("--version"):
                blocks.append({"type": "text", "text": T("np_no_playerctl"), "tone": "err"})
            return blocks
        playing = info.get("status") == "Playing"
        player = _player_icon(info.get("player", ""))
        sub = " · ".join(x for x in (info.get("artist"), info.get("album")) if x)
        about = [{"type": "heading", "text": info["title"]}]
        if sub:
            about.append({"type": "text", "text": sub, "tone": "muted"})
        about.append({"type": "status", "tone": "ok" if playing else "warn",
                      "text": T("np_playing_in" if playing else "np_paused_in", player=player)})
        art = info.get("art")
        head = ({"type": "row", "blocks": [
                    {"type": "image", "image": art.card, "alt": T("np_cover"), "size": _CARD_TILE},
                    {"type": "section", "blocks": about}]}
                if art is not None else {"type": "section", "blocks": about})
        pos, dur = int(info.get("position") or 0), int(info.get("duration") or 0)
        return [
            head,
            {"type": "progress", "value": pos / dur if dur > 0 else 0,
             "text": "%s / %s" % (_fmt_time(pos), _fmt_time(dur))},
            {"type": "row", "blocks": [
                {"type": "button", "key": "play", "style": "primary",
                 "label": T("np_pause" if playing else "np_play")},
                {"type": "button", "key": "mute", "style": "danger" if self._page_muted else "",
                 "label": T("np_unmute" if self._page_muted else "np_mute")},
            ]},
            {"type": "slider", "key": "volume", "label": T("np_volume_label"),
             "value": self._page_vol, "min": 0, "max": 100, "step": 5, "unit": "%"},
        ]

    def on_page(self, key, value):
        if key == "area_cover":
            self.set_area_prefs(cover=value)
        elif key == "area_cols":
            self.set_area_prefs(cols=value)
        elif key == "play":
            _play_pause()
            info = dict(self._page_info or {})
            if info.get("status") in ("Playing", "Paused"):
                # shown at once; the next poll (2 s) has the player's word
                info["status"] = "Paused" if info["status"] == "Playing" else "Playing"
                self._page_info = info
        elif key == "mute":
            sink = _find_browser_sink_input()
            self._page_muted = not self._page_muted
            if sink:
                _pactl("set-sink-input-mute", sink, "1" if self._page_muted else "0")
        elif key == "volume":
            self._page_vol = int(value)
            sink = _find_browser_sink_input()
            if sink:
                _pactl("set-sink-input-volume", sink, "%d%%" % self._page_vol)
                if self._page_vol > 0 and self._page_muted:
                    _pactl("set-sink-input-mute", sink, "0")
            if self._page_vol > 0:
                self._page_muted = False
        return None

    # ── Service ───────────────────────────────────────────────────────────────

    def start(self):
        """Begin polling the player.

        The stop was never cleared here, so once the plugin had been stopped
        it stayed stopped for the rest of the session: the new thread found
        the event already set and returned at once, and the panel's own
        updates returned at their guard. Nothing was drawn from then on,
        which is the very symptom #99 was about. It matters more now, because
        assigning or clearing a key brings the page's services in line
        straight away rather than only on a page switch, so a stop closely
        followed by a start is an ordinary thing.

        Each thread carries its own stop, so a stopped one can never be
        revived alongside its successor.
        """
        self._stop.set()               # any predecessor ends here
        stop = threading.Event()
        self._stop = stop
        # What is on the key and in the card is forgotten too. The panel
        # restores a key's stored icon while this is stopped, so remembering
        # what was drawn before means nothing is pushed for the track that
        # is still playing and the key keeps the icon instead (#99).
        self._dp_last_key = None
        self._vp_last = None
        self._last_thumb_key = None
        self._thread = threading.Thread(target=self._poll_loop, args=(stop,),
                                        daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._marquee_stop()

    def _poll_loop(self, stop):
        while not stop.is_set():
            try:
                info = _steady(getattr(self, "_held_info", None), _get_media_info())
                self._held_info = info
                if info:
                    # Here, not in _update_ui: that runs on the interface
                    # thread and a cover behind an http address would freeze
                    # the window for as long as the fetch takes.
                    info["art"] = _load_art(info.get("art_url"))
                self.ctx.schedule(0, lambda i=info: self._update_ui(i))
                self._note_page(info)
                self._update_displaypad(info)
                self._update_vpads(info)
            except Exception:
                pass
            stop.wait(2)

    def _update_ui(self, info):
        # Panel might not be built yet (plugin enabled but tab not opened),
        # or was torn down (disable/re-enable cycle).
        if self._stop.is_set() or not hasattr(self, "_hint_lbl"):
            return
        try:
            if not self._hint_lbl.winfo_exists():
                return
        except Exception:
            return
        if info is None or not info.get("title"):
            self._hint_lbl.configure(text=self.ctx.T("np_hint"))
            self._player_lbl.configure(text="")
            self._pos_lbl.configure(text="0:00")
            self._dur_lbl.configure(text="0:00")
            self._progress.set(0)
            self._play_btn.configure(text=self.ctx.T("np_play"))
            self._status_lbl.configure(text="", text_color=FG2)
            self._update_thumb(None)
            return

        self._hint_lbl.configure(text="")
        self._update_thumb(info)
        self._player_lbl.configure(
            text=_player_icon(info["player"]))

        # Progress
        pos = info["position"]
        dur = info["duration"]
        self._pos_lbl.configure(text=_fmt_time(pos))
        self._dur_lbl.configure(text=_fmt_time(dur))
        self._progress.set(pos / dur if dur > 0 else 0)

        # Play/Pause button
        if info["status"] == "Playing":
            self._play_btn.configure(text=self.ctx.T("np_pause"))
            self._status_lbl.configure(text="", text_color=FG2)
        elif info["status"] == "Paused":
            self._play_btn.configure(text=self.ctx.T("np_play"))
            self._status_lbl.configure(text="Paused", text_color=YLW)
        else:
            self._play_btn.configure(text=self.ctx.T("np_play"))

        # Thumbnail is updated at the top of _update_ui

    def _toggle_mute(self):
        sink = _find_browser_sink_input()
        if not sink:
            return
        if self._muted:
            _pactl("set-sink-input-mute", sink, "0")
            self._vol_slider.set(self._saved_vol)
            self._vol_lbl.configure(text=f"{int(self._saved_vol)}%")
            self._mute_btn.configure(text=self.ctx.T("np_mute"), fg_color=BG3)
            self._muted = False
        else:
            self._saved_vol = self._vol_slider.get()
            _pactl("set-sink-input-mute", sink, "1")
            self._mute_btn.configure(text=self.ctx.T("np_unmute"), fg_color=RED)
            self._muted = True

    def _on_volume_change(self, val):
        vol = int(val)
        sink = _find_browser_sink_input()
        if sink:
            _pactl("set-sink-input-volume", sink, f"{vol}%")
        self._vol_lbl.configure(text=f"{vol}%")
        if vol > 0 and self._muted:
            if sink:
                _pactl("set-sink-input-mute", sink, "0")
            self._mute_btn.configure(text=self.ctx.T("np_mute"), fg_color=BG3)
            self._muted = False

    def _update_thumb(self, info):
        """Generate a visual thumbnail card with title, artist, and play status."""
        if not info or not info.get("title"):
            self._thumb_lbl.configure(image=self._empty_img, text="")
            self._thumb_photo = None
            self._last_thumb_key = None
            return

        title = info["title"]
        artist = info.get("artist", "")
        status = info.get("status", "")
        player = _player_icon(info.get("player", ""))

        # Only regenerate if content changed (not position)
        art = info.get("art")
        thumb_key = f"{title}|{artist}|{status}|{art is not None}"
        if getattr(self, "_last_thumb_key", None) == thumb_key:
            return
        self._last_thumb_key = thumb_key

        try:
            W, H = 440, _CARD_TILE
            img = Image.new("RGB", (W, H), (22, 22, 46))
            if art is not None:
                # Square cover on the right, the text keeps the room it had.
                img.paste(art.card, (W - H, 0))
            draw = ImageDraw.Draw(img)

            # Try to find a good font
            font_title = None
            font_artist = None
            for fpath in [
                "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
            ]:
                if os.path.exists(fpath):
                    font_title = ImageFont.truetype(fpath, 18)
                    font_artist = ImageFont.truetype(
                        fpath.replace("-Bold", ""), 14)
                    break
            if font_title is None:
                font_title = ImageFont.load_default()
                font_artist = font_title

            # Status indicator bar (left edge)
            bar_color = (14, 165, 233) if status == "Playing" else (245, 197, 66)
            draw.rectangle([0, 0, 4, H], fill=bar_color)

            # Title (wrapped)
            y = 16
            max_text_w = W - 40 - (H if art is not None else 0)
            words = title.split()
            lines = []
            line = ""
            for w in words:
                test = f"{line} {w}".strip()
                bbox = draw.textbbox((0, 0), test, font=font_title)
                if bbox[2] - bbox[0] > max_text_w and line:
                    lines.append(line)
                    line = w
                else:
                    line = test
            if line:
                lines.append(line)

            for i, ln in enumerate(lines[:3]):  # max 3 lines
                if i == 2 and len(lines) > 3:
                    ln = ln[:40] + "..."
                draw.text((16, y), ln, fill=(224, 224, 224), font=font_title)
                y += 26

            # Artist, kept inside the text column: with a cover on the right
            # there is less room than the card is wide.
            if artist:
                y = max(y + 4, 100)
                while (draw.textbbox((0, 0), artist, font=font_artist)[2]
                       > max_text_w and len(artist) > 5):
                    artist = artist[:-2]
                draw.text((16, y), artist, fill=(112, 112, 144),
                          font=font_artist)

            # Status text (bottom right)
            if status == "Playing":
                sym = ">> Playing"
                sym_color = (14, 165, 233)
            elif status == "Paused":
                sym = "|| Paused"
                sym_color = (245, 197, 66)
            else:
                sym = ""
                sym_color = (112, 112, 144)
            if sym:
                bbox = draw.textbbox((0, 0), sym, font=font_artist)
                sw = bbox[2] - bbox[0]
                # Right edge of the text column, which is the card's own edge
                # only when there is no cover sitting in front of it.
                right = W - (H if art is not None else 0)
                draw.text((right - sw - 16, H - 28), sym, fill=sym_color,
                          font=font_artist)

            self._thumb_photo = ctk.CTkImage(
                light_image=img, dark_image=img, size=(W, H))
            self._thumb_lbl.configure(image=self._thumb_photo, text="")
        except Exception:
            self._thumb_lbl.configure(image=self._empty_img, text="")
            self._thumb_photo = None

    # ── DisplayPad ────────────────────────────────────────────────────────────

    def _get_dp_font(self, size):
        """Get a Pillow font for DisplayPad rendering."""
        for fpath in [
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        ]:
            if os.path.exists(fpath):
                return ImageFont.truetype(fpath, size)
        return ImageFont.load_default()

    def _find_dp_key(self, page=None):
        """Which DisplayPad button carries the 'now_playing' action.

        Through the context, which answers for the page that is on the pad.
        Reading the stored actions directly meant only the main page was ever
        looked at, so a key on a sub-page was never found: nothing was drawn
        on it, and the icon it had before stayed where it was (#99). Same
        fix the other widget plugins got in #82.
        """
        try:
            for i, act in enumerate(self.ctx.get_displaypad_actions(page)):
                if act.get("type") == "now_playing":
                    return i
        except Exception:
            pass
        return None

    def _find_dp_keys(self, page=None):
        """Every DisplayPad key on the page that carries 'now_playing'."""
        try:
            return [i for i, act in enumerate(self.ctx.get_displaypad_actions(page))
                    if act.get("type") == "now_playing"]
        except Exception:
            return []

    def _area_size(self, keys):
        """The block's size when the keys are one (two or more keys in a
        rectangle) and the application can draw over several keys."""
        fn = getattr(self.ctx, "displaypad_area_size", None)
        if fn is None or len(keys) < 2:
            return None
        try:
            return fn(keys)
        except Exception:
            return None

    MARQUEE_MS = 100          # a scrolling title moves this often
    MARQUEE_STEP = 4          # by this many pixels
    MARQUEE_PAUSE_S = 1.5     # and waits this long at its start each round
    MARQUEE_GAP = 60          # between the end of the title and its next start

    def _area_settings(self):
        """How a picture over several keys is laid out (the plugin's page):
        cover "fill" or "whole", cover columns "auto" or 1 to 3."""
        try:
            cfg = self.ctx.load_plugin_config("now_playing") or {}
        except Exception:
            cfg = {}
        fit = cfg.get("area_cover") if cfg.get("area_cover") in ("fill", "whole") else "fill"
        cols = cfg.get("area_cols", "auto")
        cols = cols if cols in ("auto", 1, 2, 3, "1", "2", "3") else "auto"
        return fit, (cols if cols == "auto" else int(cols))

    def set_area_prefs(self, cover=None, cols=None):
        """Change and keep the layout settings; the block is drawn again."""
        fit, want = getattr(self, "_area_prefs", None) or self._area_settings()
        if cover in ("fill", "whole"):
            fit = cover
        if cols is not None:
            want = "auto" if str(cols) == "auto" else max(1, min(3, int(cols)))
        self._area_prefs = (fit, want)
        try:
            cfg = self.ctx.load_plugin_config("now_playing") or {}
            cfg.update(area_cover=fit, area_cols=want)
            self.ctx.save_plugin_config("now_playing", cfg)
        except Exception as e:
            print(f"[NowPlaying] could not save the layout: {e}", flush=True)
        self._dp_last_key = None
        self._marquee_stop()

    def _area_layout(self, info, size):
        """The block's background and where the title goes, kept per track,
        size and second, since a scrolling title draws it again ten times a
        second. Two layouts, by the block's shape:

            square-ish (2x2):  the cover fills it, darkened towards the
                               bottom, title and artist on it
            wide (2x3 .. 2x6, a row of 3 or more):  the cover square on the
                               left, title (big), artist, progress and time
                               on the right
        """
        w, h = size
        art = info.get("art")
        wide = w > h * 1.4
        pos, dur = int(info.get("position") or 0), int(info.get("duration") or 0)
        wins = getattr(self, "_area_wins", None)
        if getattr(self, "_area_prefs", None) is None:
            self._area_prefs = self._area_settings()     # read once; set_area_prefs changes it
        fit, want_cols = self._area_prefs
        whole = fit == "whole"
        key = (size, info.get("title"), info.get("artist"), info.get("status"),
               id(art) if art else None, pos if wide else None, tuple(wins or ()), fit, want_cols)
        cached = getattr(self, "_area_cache", None)
        if cached and cached[0] == key:
            return cached[1]
        from PIL import ImageOps
        pad = max(6, h // 24)
        if not wide:
            img = Image.new("RGB", (w, h), (22, 22, 46))
            if art is not None:
                img = _whole_cover(art, (w, h), whole)
            shade = Image.new("L", (1, h))
            for y in range(h):
                shade.putpixel((0, y), int(200 * max(0.0, (y - h * 0.45) / (h * 0.55))))
            img = Image.composite(Image.new("RGB", (w, h), (0, 0, 0)), img, shade.resize((w, h)))
            draw = ImageDraw.Draw(img)
            big, small = self._get_dp_font(max(12, h // 9)), self._get_dp_font(max(10, h // 13))
            artist = info.get("artist", "")
            y = h - pad
            if artist:
                text = artist
                while text and draw.textlength(text, font=small) > w - 2 * pad:
                    text = text[:-2] + "…" if len(text) > 2 else ""
                draw.text((pad, y), text, fill=(200, 200, 215), font=small, anchor="ls")
                y -= int(getattr(small, "size", 12) * 1.3)
            x0, x1 = pad, w - pad
        else:
            img = Image.new("RGB", (w, h), (16, 18, 30))
            # The keys' windows (ctx.displaypad_area_windows): text goes inside
            # them, never into a gap the pad's frame hides.
            cols = sorted({x for (x, _y, _w, _h) in wins}) if wins else []
            rows = sorted({y for (_x, y, _w, _h) in wins}) if wins else []
            kw = wins[0][2] if wins else h
            if cols:
                src = getattr(art, "full", None) if art is not None else None
                video = bool(src) and src.size[0] >= src.size[1] * 1.3
                if want_cols != "auto":
                    n_cov = int(want_cols)
                elif len(rows) > 1:
                    # about square for a square cover; about 16:9 for a video's
                    n_cov = 3 if video and len(cols) >= 5 else (2 if len(cols) >= 3 else 1)
                else:
                    n_cov = 2 if video and len(cols) >= 5 else 1
                n_cov = max(1, min(n_cov, len(cols) - 1))      # a column for the text stays
                text_col = cols[n_cov]
                side = text_col - (cols[1] - cols[0] - kw if len(cols) > 1 else 0)   # cover up to the gap
            else:
                side = h
                text_col = side + 2 * pad
            if art is not None:
                img.paste(_whole_cover(art, (side, h), whole), (0, 0))
            else:
                ImageDraw.Draw(img).rectangle([0, 0, side - 1, h - 1], fill=(30, 32, 56))
            draw = ImageDraw.Draw(img)
            x0 = text_col + 6
            x1 = (cols[-1] + kw - 6) if cols else w - 2 * pad
            two_rows = len(rows) > 1
            if two_rows:
                top_y, bot_y = rows[0], rows[-1]
                big = self._get_dp_font(max(14, kw // 3))
                small = self._get_dp_font(max(11, kw // 6))
                tiny = self._get_dp_font(max(10, kw // 8))
                y = top_y + kw - 14                    # the title at the bottom of the upper row
                artist_y = bot_y + 6 + getattr(small, "size", 14)
                bar_y = bot_y + kw // 2
            else:
                wy = rows[0] if rows else 0
                wh = kw if rows else h
                big = self._get_dp_font(max(12, wh // 5))
                small = self._get_dp_font(max(10, wh // 9))
                tiny = self._get_dp_font(max(9, wh // 11))
                y = wy + int(wh * 0.38)
                artist_y = wy + int(wh * 0.60)
                bar_y = wy + int(wh * 0.72)
            artist = info.get("artist", "")
            if artist:
                text = artist
                while text and draw.textlength(text, font=small) > x1 - x0:
                    text = text[:-2] + "…" if len(text) > 2 else ""
                draw.text((x0, artist_y), text, fill=(190, 190, 210), font=small, anchor="ls")
            bar_h = max(4, h // 40)
            draw.rectangle([x0, bar_y, x1, bar_y + bar_h], fill=(60, 64, 90))
            if dur > 0:
                draw.rectangle([x0, bar_y, x0 + int((x1 - x0) * min(1.0, pos / dur)), bar_y + bar_h],
                               fill=(59, 108, 255))
            draw.text((x0, bar_y + bar_h + 4), _fmt_time(pos), fill=(170, 170, 190), font=tiny, anchor="lt")
            draw.text((x1, bar_y + bar_h + 4), _fmt_time(dur), fill=(170, 170, 190), font=tiny, anchor="rt")
            if info.get("status") == "Paused":
                px = (cols[-1] + kw - 22) if cols else w - pad - 14
                py = (rows[0] + 8) if rows else pad
                draw.rectangle([px, py, px + 4, py + 14], fill=(255, 255, 255))
                draw.rectangle([px + 8, py, px + 12, py + 14], fill=(255, 255, 255))
        if not wide and info.get("status") == "Paused":
            draw.rectangle([w - pad - 14, pad, w - pad - 10, pad + 14], fill=(255, 255, 255))
            draw.rectangle([w - pad - 6, pad, w - pad - 2, pad + 14], fill=(255, 255, 255))
        title_w = draw.textlength(info["title"], font=big)
        layout = {"bg": img, "font": big, "x0": x0, "x1": x1, "y": y, "title_w": title_w,
                  "scroll": title_w > x1 - x0, "wide": wide}
        self._area_cache = (key, layout)
        return layout

    def _draw_area(self, info, size, offset=0):
        """The track over a block of keys (see _area_layout); the idle card
        without. A title too long for its place is drawn `offset` px further
        left and comes round again after a gap (a marquee)."""
        w, h = size
        if not info or not info.get("title"):
            img = Image.new("RGB", (w, h), (22, 22, 46))
            draw = ImageDraw.Draw(img)
            font = self._get_dp_font(max(12, h // 8))
            draw.multiline_text((w // 2, h // 2), _two_lines(draw, self._idle_text(), font, w - 8),
                                fill=(80, 80, 120), font=font, anchor="mm", align="center")
            return img
        lay = self._area_layout(info, size)
        img = lay["bg"].copy()
        x0, x1 = lay["x0"], lay["x1"]
        if lay["scroll"]:
            strip = Image.new("RGBA", (x1 - x0, h), (0, 0, 0, 0))
            sd = ImageDraw.Draw(strip)
            span = lay["title_w"] + self.MARQUEE_GAP
            x = -(offset % span)
            sd.text((x, lay["y"]), info["title"], fill=(255, 255, 255, 255), font=lay["font"], anchor="ls")
            sd.text((x + span, lay["y"]), info["title"], fill=(255, 255, 255, 255), font=lay["font"], anchor="ls")
            img.paste(strip, (x0, 0), strip)
        else:
            ImageDraw.Draw(img).text((x0, lay["y"]), info["title"], fill=(255, 255, 255),
                                     font=lay["font"], anchor="ls")
        return img

    def _marquee_start(self, keys, size, info):
        """Scroll the title over the block on a thread of its own, until the
        track, the keys or the plugin change (_marquee_stop)."""
        self._marquee_stop()
        token = object()
        self._marquee_token = token
        lay = self._area_layout(info, size)
        span = int(lay["title_w"] + self.MARQUEE_GAP)

        def run():
            offset = 0
            time.sleep(self.MARQUEE_PAUSE_S)
            while getattr(self, "_marquee_token", None) is token and not self._stop.is_set():
                offset += self.MARQUEE_STEP
                if offset >= span:
                    offset = 0
                now = getattr(self, "_area_info", None) or info
                if now.get("title") != info.get("title"):
                    return
                try:
                    self.ctx.push_displaypad_area(keys, self._draw_area(now, size, offset))
                except Exception:
                    return
                time.sleep(self.MARQUEE_PAUSE_S if offset == 0 else self.MARQUEE_MS / 1000.0)
        threading.Thread(target=run, daemon=True, name="np-marquee").start()

    def _marquee_stop(self):
        self._marquee_token = None
        self._marquee_track = None

    def _show_on_key(self, page, key, img):
        """File the frame under its key, then push it.

        Like every other widget: the frame goes to a file named after page
        and key, and into the panel's image maps, before the push. Pushing
        alone put the picture on the pad and nowhere else, so the editor
        showed the key empty after a restart (#99), and a page switch had
        nothing to put back on it, which with a track that does not change
        meant an empty key until the next one started.
        """
        try:
            try:
                from shared.config import FRAME_DIR      # in memory (#105)
            except ImportError:
                from shared.config import CONFIG_DIR as FRAME_DIR
            path = os.path.join(FRAME_DIR, f"dp_now_playing_p{page}_k{key}.png")
            tmp = path + ".tmp"
            img.save(tmp, "PNG")     # a reader must never catch it half written
            os.replace(tmp, path)
            dp = self.ctx.get_displaypad()
            if dp is not None and getattr(dp, "_current_page", page) == page:
                dp._images[str(key)] = path
                if hasattr(dp, "_page_images"):
                    dp._page_images.setdefault(page, {})[str(key)] = path
        except Exception as e:
            print(f"[NowPlaying] could not file the key frame: {e}", flush=True)
        if self.ctx.get_displaypad_current_page() != page:
            return                   # the pad moved on while this was drawn
        self.ctx.push_displaypad_image(key, img)

    def _idle_text(self):
        """"Nothing playing" in the user's language; English where the host
        cannot translate (an older application, a test's stand-in)."""
        try:
            text = self.ctx.T("np_nothing")
        except Exception:
            text = None
        return text if isinstance(text, str) and text and text != "np_nothing" else "Nothing playing"

    def _draw_frame(self, info):
        """The 102 x 102 picture for a key: the track (title, artist, status,
        cover), or the idle card when nothing plays. Used for the DisplayPad's
        key and for virtual pad keys."""
        if not info or not info.get("title"):
            img = Image.new("RGB", (102, 102), (22, 22, 46))
            draw = ImageDraw.Draw(img)
            font = self._get_dp_font(10)
            draw.multiline_text((51, 51), _two_lines(draw, self._idle_text(), font, 94),
                                fill=(80, 80, 120), font=font, anchor="mm", align="center")
            return img
        title = info["title"]
        status = info.get("status", "")
        artist = info.get("artist", "")
        art = info.get("art")
        S = 102
        over_art = art is not None
        img = (art.key.copy() if over_art
               else Image.new("RGB", (S, S), (16, 16, 36)))
        draw = ImageDraw.Draw(img)
        font = self._get_dp_font(11)
        font_sm = self._get_dp_font(9)

        # Status bar top
        if status == "Playing":
            draw.rectangle([0, 0, S, 3], fill=(14, 165, 233))
        elif status == "Paused":
            draw.rectangle([0, 0, S, 3], fill=(245, 197, 66))

        # Title (word-wrapped, max 4 lines)
        y = 8
        words = title.split()
        lines = []
        line = ""
        for w in words:
            test = f"{line} {w}".strip()
            bbox = draw.textbbox((0, 0), test, font=font)
            if bbox[2] - bbox[0] > S - 12 and line:
                lines.append(line)
                line = w
            else:
                line = test
        if line:
            lines.append(line)

        for ln in lines[:4]:
            draw.text((6, y), ln, fill=(224, 224, 224), font=font)
            y += 15

        # Artist (1 line, truncated)
        if artist:
            y = max(y + 2, 68)
            # Truncate if too long
            while draw.textbbox((0, 0), artist, font=font_sm)[2] > S - 12 and len(artist) > 5:
                artist = artist[:-2]
            # Lighter over a cover: the muted grey the plain background
            # was built for disappears into a busy picture.
            draw.text((6, y), artist,
                      fill=(190, 190, 210) if over_art else (100, 100, 140),
                      font=font_sm)

        # Play/Pause icon bottom
        if status == "Playing":
            # Two vertical bars (pause icon)
            draw.rectangle([40, 88, 45, 98], fill=(14, 165, 233))
            draw.rectangle([50, 88, 55, 98], fill=(14, 165, 233))
        elif status == "Paused":
            # Triangle (play icon)
            draw.polygon([(42, 88), (42, 98), (56, 93)], fill=(245, 197, 66))

        return img

    def _update_vpads(self, info):
        """Draw the same picture on every virtual pad key that shows Now
        Playing (an optional extra of the 4.0 plugin API). Runs in the poll
        thread; only redrawn when the track, its status or its cover changed."""
        get = getattr(self.ctx, "get_vpad_keys", None)
        push = getattr(self.ctx, "push_vpad_image", None)
        if get is None or push is None:
            return
        keys = get("now_playing")
        marks = {(k["pad"], k["page"], k["key"]) for k in keys}
        if not marks:
            self._vp_last = None
            return
        art = info.get("art") if info else None
        sig = ((info or {}).get("title"), (info or {}).get("status"), art is not None)
        if self._vp_last is not None and self._vp_last[0] == sig and self._vp_last[1] == marks:
            return
        self._vp_last = (sig, marks)
        img = self._draw_frame(info)
        for pad, _page, key in sorted(marks):
            push(pad, key, img)

    def _update_displaypad(self, info):
        """Render now-playing info onto a DisplayPad button (runs in poll thread)."""
        # Find which button the user assigned to now_playing, on the page
        # that is up now. Read once, so the key and the page it is on agree.
        page = self.ctx.get_displaypad_current_page()
        self._dp_key = self._find_dp_key(page)
        # Several keys of ours in a block: one picture over all of them.
        keys = self._find_dp_keys(page)
        size = self._area_size(keys)
        if size is not None:
            playing = bool(info and info.get("title"))
            self._area_info = info if playing else None
            win_fn = getattr(self.ctx, "displaypad_area_windows", None)
            try:
                self._area_wins = win_fn(keys) if win_fn else _area_windows_fallback(keys)
            except Exception:
                self._area_wins = None
            wide = size[0] > size[1] * 1.4
            area_key = ("area", tuple(keys), page, playing and info.get("title"),
                        playing and info.get("status"), playing and info.get("art") is not None,
                        playing and wide and int(info.get("position") or 0))
            if self._dp_last_key == area_key:
                return
            track = (tuple(keys), size, info.get("title") if playing else None,
                     info.get("status") if playing else None, playing and info.get("art") is not None)
            running = (getattr(self, "_marquee_token", None) is not None
                       and getattr(self, "_marquee_track", None) == track)
            if running:
                # The scrolling title draws the block ten times a second and
                # takes the newest progress from _area_info; drawing it here
                # too would set the title back to its start every 2 s.
                self._dp_last_key = area_key
                return
            try:
                if self.ctx.push_displaypad_area(keys, self._draw_area(info, size)):
                    self._dp_last_key = area_key
                    if playing and self._area_layout(info, size)["scroll"]:
                        self._marquee_start(keys, size, info)
                        self._marquee_track = track
                    else:
                        self._marquee_stop()
                    return
            except Exception as e:
                print(f"[NowPlaying] area render error: {e}", flush=True)
        self._marquee_stop()
        if self._dp_key is None:
            # No key of ours on this page: what was last drawn is not on the
            # pad any more, so a key given back to Now Playing draws again.
            self._dp_last_key = None
            return

        if not info or not info.get("title"):
            # Nothing playing -- show idle icon
            # The key index belongs in here: which key this is depends on
            # the page now, so the same track on a different key has to be
            # drawn again (#99).
            dp_key = ("idle", self._dp_key, page)
            if self._dp_last_key == dp_key:
                return
            self._dp_last_key = dp_key
            self._show_on_key(page, self._dp_key, self._draw_frame(info))
            return

        title = info["title"]
        status = info.get("status", "")
        artist = info.get("artist", "")
        pos = info.get("position", 0)
        dur = info.get("duration", 0)

        # Only re-upload when content or status changes (not every 2s for
        # position). The cover is part of that: a player can hand over the
        # track before it has the picture for it.
        art = info.get("art")
        dp_key = (title, status, art is not None, self._dp_key, page)
        if self._dp_last_key == dp_key:
            return
        self._dp_last_key = dp_key

        try:
            img = self._draw_frame(info)
            self._show_on_key(page, self._dp_key, img)
        except Exception as e:
            print(f"[NowPlaying] DisplayPad render error: {e}", flush=True)
