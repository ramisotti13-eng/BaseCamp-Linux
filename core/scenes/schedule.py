"""The schedule as pure functions: when does an entry fall, and what is due.

Times are naive local datetimes. `to_local(naive UTC datetime)` turns a sun time
into one (the system's zone by default; a test passes a fixed offset).

    occurrence(entry, day, location, to_local)  -> datetime or None
    occurrences(entries, start, end, ...)       -> [(datetime, entry)] with start < t <= end
    next_runs(entries, now, ...)                -> [(datetime, entry)] the next one of each entry
    plan(entries, last, now, jumped, ...)       -> (due, missed)

plan() is the rule of the service's ticker: on a normal tick everything that
fell in (last, now] is due. At the start and after a clock jump (a wake from
suspend, a changed clock) the day is looked at again: an occurrence at most
GRACE_MINUTES old is still due; older ones today are `missed`, and the service
applies only the newest of them, and only when the person ticked "catch up".
"""
import datetime as _dt

from core.scenes import sun

GRACE_MINUTES = 5


def system_to_local(utc):
    """Naive UTC -> naive local time of this computer."""
    return utc.replace(tzinfo=_dt.timezone.utc).astimezone().replace(tzinfo=None)


def occurrence(entry, day, location=None, to_local=system_to_local):
    """The datetime an entry falls on the local date `day`, or None (not that
    weekday, disabled, no location, polar day or night)."""
    if not entry.get("enabled", True) or day.weekday() not in entry.get("days", ()):
        return None
    kind = entry.get("kind", "time")
    if kind == "time":
        h, m = entry["time"].split(":")
        return _dt.datetime(day.year, day.month, day.day, int(h), int(m))
    lat = (location or {}).get("lat")
    lon = (location or {}).get("lon")
    if lat is None or lon is None:
        return None
    rise, sets = sun.local_sun_times(day, lat, lon, to_local)
    base = rise if kind == "sunrise" else sets
    if base is None:
        return None
    return base + _dt.timedelta(minutes=int(entry.get("offset", 0)))


def occurrences(entries, start, end, location=None, to_local=system_to_local):
    """[(time, entry)] sorted, for every occurrence with start < time <= end."""
    out = []
    day = start.date() - _dt.timedelta(days=1)
    last = end.date() + _dt.timedelta(days=1)
    while day <= last:
        for e in entries:
            t = occurrence(e, day, location, to_local)
            if t is not None and start < t <= end:
                out.append((t, e))
        day += _dt.timedelta(days=1)
    out.sort(key=lambda p: p[0])
    return out


def next_runs(entries, now, location=None, to_local=system_to_local, days=8):
    """[(time, entry)] the next occurrence after `now` of each entry, sorted."""
    out = []
    for e in entries:
        for i in range(days + 1):
            day = now.date() + _dt.timedelta(days=i)
            t = occurrence(e, day, location, to_local)
            if t is not None and t > now:
                out.append((t, e))
                break
    out.sort(key=lambda p: p[0])
    return out


def plan(entries, last, now, jumped, location=None, to_local=system_to_local):
    """(due, missed): lists of (time, entry).

    last    the time of the previous look, None at the start
    jumped  True at the start and after a clock jump
    """
    if not jumped and last is not None:
        return occurrences(entries, last, now, location, to_local), []
    midnight = _dt.datetime(now.year, now.month, now.day) - _dt.timedelta(seconds=1)
    today = occurrences(entries, midnight, now, location, to_local)
    grace = _dt.timedelta(minutes=GRACE_MINUTES)
    due = [p for p in today if now - p[0] <= grace]
    missed = [p for p in today if now - p[0] > grace]
    return due, missed
