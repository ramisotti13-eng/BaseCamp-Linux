"""One progress ring per key, whoever asks for it.

Two things put a ring on a key: a running step list (source "steps", with
pauses) and a playing sound (source "sound"). The pad drawing (DisplayPad)
and the pad views (virtual pads, DisplayPad editor, pad windows, phone) show
ONE ring, so this board keeps what each source wants and says what shows.

Rule: while a sound plays on a key, its progress is the ring; the step
list's ring is back when the sound ends (if the list still runs). A sound
with no known length shows the whole ring (fraction None).

The event both services publish (displaypad.key_progress, vpads.key_progress):
    {page, idx | key, fraction, active, source}
`active` False = no ring on the key any more (fraction None, source = the
one that ended last); `source` = whose progress the ring shows.
Not thread safe: used from the scheduler thread only.
"""

SOURCES = ("sound", "steps")      # in the order of precedence


class RingBoard:
    def __init__(self):
        self._want = {}           # key -> {source: fraction | None}

    def effective(self, key):
        """(source, fraction) of the ring that shows on `key`, or None."""
        want = self._want.get(key)
        if want:
            for src in SOURCES:
                if src in want:
                    return (src, want[src])
        return None

    def update(self, key, source, active, fraction=None):
        """A source starts, moves or ends its ring. Returns (before, after),
        the effective ring (see effective) before and after the change; equal
        when the change is hidden behind the other source."""
        before = self.effective(key)
        if active:
            if source not in SOURCES:
                raise ValueError("unknown ring source %r" % (source,))
            if fraction is not None:
                try:
                    fraction = max(0.0, min(1.0, float(fraction)))
                except (TypeError, ValueError):
                    fraction = 0.0
            self._want.setdefault(key, {})[source] = fraction
        else:
            want = self._want.get(key)
            if want:
                want.pop(source, None)
                if not want:
                    del self._want[key]
        return before, self.effective(key)

    def keys_of(self, source):
        """The keys `source` wants a ring on."""
        return [k for k, w in self._want.items() if source in w]

    def drop_source(self, source):
        """Forget every ring of `source` without telling (a page went up whole)."""
        for k in self.keys_of(source):
            self.update(k, source, False)

    def clear(self):
        self._want.clear()

    def __bool__(self):
        return bool(self._want)


def event_payload(ring, last_source):
    """The payload fields of the effective `ring` (None: it ended; then
    `last_source` is the source that ended it)."""
    if ring is None:
        return {"fraction": None, "active": False, "source": last_source}
    return {"fraction": ring[1], "active": True, "source": ring[0]}
