"""Which player Now Playing and the Spotify keys talk to on this system.

Linux: MPRIS. The Now Playing tile asks playerctl (core/dashboard/media.
MprisPlayer), the Spotify keys gdbus or playerctl (core/spotify_keys.py),
the Now Playing plugin playerctl; sessions() is None there.

Windows: the system's media session (core/platform/media_win.py), handed
out by sessions(): info(spotify=False, cover=True) -> {title, artist,
album, status, player, art_url, position, length} or None, has(spotify)
-> bool, control(action, spotify=False) -> True / False / None.
"""
from core.platform import IS_WINDOWS


def sessions():
    """The system's media sessions (Windows), or None where the callers ask
    MPRIS themselves (Linux)."""
    if IS_WINDOWS:
        from core.platform import media_win
        return media_win.SESSIONS
    return None


def player():
    """The Now Playing tile's player, with MprisPlayer's interface
    (core/dashboard/media.py): read(), cover(url), control(action)."""
    from core.dashboard import media
    source = sessions()
    return media.MprisPlayer() if source is None else media.SessionPlayer(source)
