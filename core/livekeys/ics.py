"""A small reader for ICS calendars (stdlib only).

Reads VEVENT and VTIMEZONE blocks: folded lines, TZID through zoneinfo,
Windows zone names (Outlook) through a table, a VTIMEZONE's standard offset
as the last resort, all-day events, RRULE (DAILY, WEEKLY, MONTHLY, YEARLY with
INTERVAL, COUNT, UNTIL, BYDAY, BYMONTHDAY, BYMONTH), EXDATE, RECURRENCE-ID
overrides and STATUS:CANCELLED. Rules with other parts give the event's first
occurrence only (logged once per parse, with the part's name, never a title).

Windows has no tz database by default: a zone that cannot be looked up is
resolved through the VTIMEZONE of the file, else the event is "floating" (the
PC's own zone). Nothing here raises for a zone that is missing.
"""
import calendar
import logging
import re
import time
import zoneinfo
from collections import namedtuple
from datetime import date, datetime, time as dtime, timedelta, timezone, tzinfo

log = logging.getLogger(__name__)

MAX_BYTES = 5 * 1024 * 1024
HORIZON_DAYS = 366
MAX_INSTANCES = 5000
MAX_EVENTS = 20000
MAX_TITLE = 120
#: Candidate dates looked at in one parse or occurrences() call, all events together.
MAX_STEPS = 400000

WINDOWS_ZONES = {
    "Dateline Standard Time": "Etc/GMT+12",
    "UTC": "UTC",
    "Hawaiian Standard Time": "Pacific/Honolulu",
    "Alaskan Standard Time": "America/Anchorage",
    "Pacific Standard Time": "America/Los_Angeles",
    "US Mountain Standard Time": "America/Phoenix",
    "Mountain Standard Time": "America/Denver",
    "Central Standard Time": "America/Chicago",
    "Central America Standard Time": "America/Guatemala",
    "Canada Central Standard Time": "America/Regina",
    "Eastern Standard Time": "America/New_York",
    "Atlantic Standard Time": "America/Halifax",
    "Newfoundland Standard Time": "America/St_Johns",
    "E. South America Standard Time": "America/Sao_Paulo",
    "Argentina Standard Time": "America/Argentina/Buenos_Aires",
    "SA Pacific Standard Time": "America/Bogota",
    "Mexico Standard Time": "America/Mexico_City",
    "GMT Standard Time": "Europe/London",
    "Greenwich Standard Time": "Atlantic/Reykjavik",
    "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Budapest",
    "Central European Standard Time": "Europe/Warsaw",
    "Romance Standard Time": "Europe/Paris",
    "E. Europe Standard Time": "Europe/Chisinau",
    "GTB Standard Time": "Europe/Bucharest",
    "FLE Standard Time": "Europe/Kiev",
    "Turkey Standard Time": "Europe/Istanbul",
    "Russian Standard Time": "Europe/Moscow",
    "Israel Standard Time": "Asia/Jerusalem",
    "Egypt Standard Time": "Africa/Cairo",
    "South Africa Standard Time": "Africa/Johannesburg",
    "W. Central Africa Standard Time": "Africa/Lagos",
    "E. Africa Standard Time": "Africa/Nairobi",
    "Arab Standard Time": "Asia/Riyadh",
    "Arabian Standard Time": "Asia/Dubai",
    "Iran Standard Time": "Asia/Tehran",
    "India Standard Time": "Asia/Kolkata",
    "Pakistan Standard Time": "Asia/Karachi",
    "Bangladesh Standard Time": "Asia/Dhaka",
    "SE Asia Standard Time": "Asia/Bangkok",
    "China Standard Time": "Asia/Shanghai",
    "Singapore Standard Time": "Asia/Singapore",
    "Taipei Standard Time": "Asia/Taipei",
    "W. Australia Standard Time": "Australia/Perth",
    "Tokyo Standard Time": "Asia/Tokyo",
    "Korea Standard Time": "Asia/Seoul",
    "AUS Eastern Standard Time": "Australia/Sydney",
    "E. Australia Standard Time": "Australia/Brisbane",
    "New Zealand Standard Time": "Pacific/Auckland",
}

Event = namedtuple("Event", "uid title start end all_day rrule exdates recurrence_id cancelled")


class IcsError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class _SystemTz(tzinfo):
    """The PC's local zone, DST-correct for any wall time (through the C library)."""

    def _fallback(self):
        try:
            return datetime.now().astimezone().utcoffset() or timedelta(0)
        except (OverflowError, OSError, ValueError):
            return timedelta(0)

    def utcoffset(self, dt):
        if dt is None:
            return None
        try:
            tt = dt.replace(tzinfo=None).timetuple()
            ts = time.mktime(tuple(tt[:8]) + (-1,))
            utc = datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)
            return dt.replace(tzinfo=None) - utc
        except (OverflowError, OSError, ValueError):
            return self._fallback()

    def fromutc(self, dt):
        try:
            ts = calendar.timegm(dt.replace(tzinfo=None).timetuple())
            off = datetime.fromtimestamp(ts).astimezone().utcoffset()
        except (OverflowError, OSError, ValueError):
            off = self._fallback()
        return dt + off

    def dst(self, dt):
        return timedelta(0)

    def tzname(self, dt):
        return "local"


SYSTEM_TZ = _SystemTz()


def unfold(text):
    lines = []
    for raw in re.split(r"\r\n|\n|\r", text):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def unescape(text):
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text):
            n = text[i + 1]
            out.append("\n" if n in "nN" else n)
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _split_unquoted(s, sep, limit=-1):
    parts, cur, quoted = [], [], False
    for ch in s:
        if ch == '"':
            quoted = not quoted
            cur.append(ch)
        elif ch == sep and not quoted and limit != 0:
            parts.append("".join(cur))
            cur = []
            limit -= 1
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return parts


def _prop(line):
    """NAME;P=V:VALUE -> (NAME, {P: V}, VALUE) or None."""
    head_value = _split_unquoted(line, ":", 1)
    if len(head_value) != 2:
        return None
    pieces = _split_unquoted(head_value[0], ";")
    params = {}
    for p in pieces[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.strip().upper()] = v.strip().strip('"')
    return pieces[0].strip().upper(), params, head_value[1]


def _lookup_zone(name, lookup):
    try:
        return lookup(name)
    except Exception:       # not found, bad key, no tz database on this system
        return None


def resolve_tz(tzid, vtimezones, lookup=zoneinfo.ZoneInfo):
    tzid = (tzid or "").strip().strip('"')
    if not tzid:
        return None
    z = _lookup_zone(tzid, lookup)
    if z is None and tzid in WINDOWS_ZONES:
        z = _lookup_zone(WINDOWS_ZONES[tzid], lookup)
    if z is None and "/" in tzid:
        # "/mozilla.org/20070129_1/Europe/Berlin" and similar prefixes
        bits = tzid.strip("/").split("/")
        for n in (2, 1):
            if len(bits) >= n:
                z = _lookup_zone("/".join(bits[-n:]), lookup)
                if z is not None:
                    break
    if z is None:
        z = (vtimezones or {}).get(tzid)
    return z


def _parse_dt(value, params, vtimezones, lookup):
    """-> (date | aware datetime, is_date)."""
    v = value.strip()
    if params.get("VALUE", "").upper() == "DATE" or (len(v) == 8 and v.isdigit()):
        return date(int(v[0:4]), int(v[4:6]), int(v[6:8])), True
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)?(Z?)", v)
    if not m:
        raise ValueError("date")
    y, mo, d, h, mi, s, z = m.groups()
    naive = datetime(int(y), int(mo), int(d), int(h), int(mi), int(s or 0))
    if z:
        return naive.replace(tzinfo=timezone.utc), False
    tz = resolve_tz(params.get("TZID"), vtimezones, lookup) or SYSTEM_TZ
    return naive.replace(tzinfo=tz), False


def _parse_duration(v):
    m = re.fullmatch(r"([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", v.strip())
    if not m:
        raise ValueError("duration")
    sign, w, d, h, mi, s = m.groups()
    td = timedelta(weeks=int(w or 0), days=int(d or 0), hours=int(h or 0), minutes=int(mi or 0), seconds=int(s or 0))
    return -td if sign == "-" else td


def _parse_vtimezone(lines):
    tzid = None
    best = None
    kind = None
    cur = {}
    for ln in lines:
        p = _prop(ln)
        if not p:
            continue
        name, _params, value = p
        if name == "TZID":
            tzid = value.strip()
        elif name == "BEGIN" and value in ("STANDARD", "DAYLIGHT"):
            kind, cur = value, {}
        elif name == "END" and value in ("STANDARD", "DAYLIGHT"):
            if "off" in cur:
                rank = (kind == "STANDARD", cur.get("start", ""))
                if best is None or rank > best[0]:
                    best = (rank, cur["off"])
            kind = None
        elif kind and name == "TZOFFSETTO":
            m = re.fullmatch(r"([+-])(\d\d)(\d\d)(\d\d)?", value.strip())
            if m:
                td = timedelta(hours=int(m.group(2)), minutes=int(m.group(3)), seconds=int(m.group(4) or 0))
                cur["off"] = -td if m.group(1) == "-" else td
        elif kind and name == "DTSTART":
            cur["start"] = value.strip()
    if tzid and best:
        return tzid, timezone(best[1])
    return None


_UNSUPPORTED_PARTS = ("BYSETPOS", "BYHOUR", "BYMINUTE", "BYSECOND", "BYWEEKNO", "BYYEARDAY")


def _parse_rrule(value):
    rule = {}
    for part in value.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            rule[k.strip().upper()] = v.strip().upper()
    return rule


def _is_supported(rule):
    if rule.get("FREQ") not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return False
    return not any(p in rule for p in _UNSUPPORTED_PARTS)


def _build_event(lines, vtimezones, lookup):
    uid = title = None
    start = end = rid = None
    all_day = False
    rrule = None
    exdates = set()
    cancelled = False
    duration = None
    for ln in lines:
        p = _prop(ln)
        if not p:
            continue
        name, params, value = p
        if name == "UID":
            uid = value.strip()
        elif name == "SUMMARY":
            title = unescape(value).strip()
        elif name == "DTSTART":
            start, all_day = _parse_dt(value, params, vtimezones, lookup)
        elif name == "DTEND":
            end, _ = _parse_dt(value, params, vtimezones, lookup)
        elif name == "DURATION":
            duration = _parse_duration(value)
        elif name == "RRULE":
            rrule = _parse_rrule(value)
        elif name == "EXDATE":
            for piece in value.split(","):
                if piece.strip():
                    try:
                        exdates.add(_parse_dt(piece, params, vtimezones, lookup)[0])
                    except ValueError:
                        pass
        elif name == "RECURRENCE-ID":
            rid, _ = _parse_dt(value, params, vtimezones, lookup)
        elif name == "STATUS":
            cancelled = value.strip().upper() == "CANCELLED"
    if start is None:
        return None
    if all_day:
        if not isinstance(end, date) or isinstance(end, datetime) or end <= start:
            end = start + (timedelta(days=duration.days) if duration and duration.days > 0 else timedelta(days=1))
    else:
        if end is None or not isinstance(end, datetime):
            end = start + duration if duration else start
        elif end < start:
            end = start
    return Event(uid or "", (title or "")[:MAX_TITLE], start, end, all_day, rrule, exdates, rid, cancelled)


def parse(data, lookup=zoneinfo.ZoneInfo):
    if isinstance(data, (bytes, bytearray)):
        if len(data) > MAX_BYTES:
            raise IcsError("too_large")
        text = bytes(data).decode("utf-8", "replace")
    else:
        text = data or ""
        if len(text) > MAX_BYTES or len(text.encode("utf-8", "replace")) > MAX_BYTES:
            raise IcsError("too_large")
    text = text.lstrip("﻿")
    if "BEGIN:VCALENDAR" not in text.upper():
        raise IcsError("not_ics")
    lines = unfold(text)
    vtimezones = {}
    blocks = []
    cur = None
    kind = None
    for ln in lines:
        up = ln.upper()
        if up.startswith("BEGIN:VEVENT") or up.startswith("BEGIN:VTIMEZONE"):
            kind = "VEVENT" if up.startswith("BEGIN:VEVENT") else "VTIMEZONE"
            cur = []
        elif up.startswith("END:VEVENT") or up.startswith("END:VTIMEZONE"):
            if cur is not None:
                if kind == "VTIMEZONE":
                    try:
                        z = _parse_vtimezone(cur)
                    except (ValueError, OverflowError):
                        z = None
                    if z:
                        vtimezones[z[0]] = z[1]
                else:
                    blocks.append(cur)
            cur = None
        elif cur is not None:
            cur.append(ln)
    events = []
    ignored = set()
    for block in blocks[:MAX_EVENTS]:
        try:
            e = _build_event(block, vtimezones, lookup)
        except (ValueError, OverflowError):
            continue
        if e is None:
            continue
        if e.rrule is not None and not _is_supported(e.rrule):
            ignored.add(e.rrule.get("FREQ", "?") if e.rrule.get("FREQ") not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY")
                        else next((p for p in _UNSUPPORTED_PARTS if p in e.rrule), "?"))
        events.append(e)
    if ignored:
        log.info("calendar: unsupported recurrence parts, first occurrence only: %s", ", ".join(sorted(ignored)))
    return events


# ---- recurrence ------------------------------------------------------------

_WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _ints(s):
    return [int(x) for x in s.split(",") if x.strip()]


def _byday(s):
    out = []
    for piece in s.split(","):
        m = re.fullmatch(r"([+-]?\d{0,2})(MO|TU|WE|TH|FR|SA|SU)", piece.strip())
        if m:
            out.append((int(m.group(1)) if m.group(1) not in ("", "+", "-") else 0, _WD[m.group(2)]))
    return out


def _nth(days, n):
    if n == 0:
        return list(days)
    if 0 < n <= len(days):
        return [days[n - 1]]
    if n < 0 and -n <= len(days):
        return [days[n]]
    return []


def _month_byday(y, m, specs):
    last = calendar.monthrange(y, m)[1]
    out = set()
    for n, wd in specs:
        days = [d for d in range(1, last + 1) if date(y, m, d).weekday() == wd]
        out.update(_nth(days, n))
    return out


def _year_byday(y, specs):
    out = set()
    for n, wd in specs:
        d = date(y, 1, 1)
        days = []
        while d.year == y:
            if d.weekday() == wd:
                days.append(d)
            d += timedelta(days=1)
        out.update(_nth(days, n))
    return out


def _candidates(d0, rule, limit, lower=None, budget=None):
    """Dates of a supported rule from d0 on, until past `limit` (a date).
    `lower`: a date before which nobody looks (no COUNT to keep): the walk
    starts close to it, by INTERVAL arithmetic. `budget` ([n], shared by all
    events of one call): every step takes one, at zero the walk ends."""
    if budget is None:
        budget = [MAX_STEPS]
    freq = rule["FREQ"]
    try:
        interval = max(1, int(rule.get("INTERVAL", "1")))
    except ValueError:
        interval = 1
    months = set(_ints(rule["BYMONTH"])) if "BYMONTH" in rule else None
    mdays = _ints(rule["BYMONTHDAY"]) if "BYMONTHDAY" in rule else None
    bydays = _byday(rule["BYDAY"]) if "BYDAY" in rule else None
    guard = 0
    if freq == "DAILY":
        d = d0
        if lower is not None and lower > d0:
            d = d0 + timedelta(days=((lower - d0).days // interval) * interval)
        while d <= limit and guard < 400000 and budget[0] > 0:
            guard += 1
            budget[0] -= 1
            ok = (months is None or d.month in months)
            if ok and mdays is not None:
                last = calendar.monthrange(d.year, d.month)[1]
                ok = d.day in mdays or (d.day - last - 1) in mdays
            if ok and bydays is not None:
                ok = any(wd == d.weekday() for _n, wd in bydays)
            if ok:
                yield d
            d += timedelta(days=interval)
    elif freq == "WEEKLY":
        wkst = _WD.get(rule.get("WKST", "MO"), 0)
        week0 = d0 - timedelta(days=(d0.weekday() - wkst) % 7)
        wds = sorted({wd for _n, wd in bydays}, key=lambda w: (w - wkst) % 7) if bydays else [d0.weekday()]
        k = 0
        if lower is not None and lower > week0:
            k = ((lower - week0).days // 7) // interval
        while week0 + timedelta(weeks=k * interval) <= limit and guard < 100000 and budget[0] > 0:
            guard += 1
            budget[0] -= 1
            ws = week0 + timedelta(weeks=k * interval)
            for wd in wds:
                d = ws + timedelta(days=(wd - wkst) % 7)
                if d >= d0 and (months is None or d.month in months):
                    yield d
            k += 1
    elif freq == "MONTHLY":
        y, m = d0.year, d0.month
        if lower is not None and lower > d0:
            idx = y * 12 + (m - 1)
            idx += (((lower.year * 12 + lower.month - 1) - idx) // interval) * interval
            y, m = idx // 12, idx % 12 + 1
        while date(y, m, 1) <= limit and guard < 100000 and budget[0] > 0:
            guard += 1
            budget[0] -= 1
            if months is None or m in months:
                last = calendar.monthrange(y, m)[1]
                days = None
                if mdays is not None:
                    days = {(x if x > 0 else last + 1 + x) for x in mdays if x != 0}
                if bydays is not None:
                    bd = _month_byday(y, m, bydays)
                    days = bd if days is None else days & bd
                if days is None:
                    days = {d0.day}
                for dd in sorted(days):
                    if 1 <= dd <= last:
                        d = date(y, m, dd)
                        if d >= d0:
                            yield d
            idx = y * 12 + (m - 1) + interval
            y, m = idx // 12, idx % 12 + 1
    else:  # YEARLY
        y = d0.year
        if lower is not None and lower.year > y:
            y += ((lower.year - y) // interval) * interval
        while date(y, 1, 1) <= limit and guard < 10000 and budget[0] > 0:
            guard += 1
            budget[0] -= 1
            found = set()
            if bydays is not None and months is None and mdays is None:
                found = _year_byday(y, bydays)
            else:
                for m in (sorted(months) if months else [d0.month]):
                    if not 1 <= m <= 12:
                        continue
                    last = calendar.monthrange(y, m)[1]
                    days = None
                    if mdays is not None:
                        days = {(x if x > 0 else last + 1 + x) for x in mdays if x != 0}
                    if bydays is not None:
                        bd = _month_byday(y, m, bydays)
                        days = bd if days is None else days & bd
                    if days is None:
                        days = {d0.day}
                    for dd in days:
                        if 1 <= dd <= last:
                            found.add(date(y, m, dd))
            for d in sorted(found):
                if d >= d0:
                    yield d
            y += interval


def _until_of(rule, zone, all_day):
    v = rule.get("UNTIL")
    if not v:
        return None
    try:
        dt, is_date = _parse_dt(v, {}, {}, lambda n: zone)
    except ValueError:
        return None
    if all_day:
        return dt.date() if isinstance(dt, datetime) else dt
    if is_date:
        return datetime.combine(dt + timedelta(days=1), dtime(0), tzinfo=zone)
    return dt


def _expand(ev, win_start, win_end, local, rids, budget=None):
    """Instances of one event overlapping [win_start, win_end)."""
    zone = ev.start.tzinfo if not ev.all_day else local
    if isinstance(zone, _SystemTz):
        zone = local
    out = []

    def make(d_or_dt):
        if ev.all_day:
            d = d_or_dt
            span = max(1, (ev.end - ev.start).days)
            s = datetime.combine(d, dtime(0), tzinfo=local)
            e = datetime.combine(d + timedelta(days=span), dtime(0), tzinfo=local)
            return s, e
        s = d_or_dt
        dur = ev.end.astimezone(timezone.utc) - ev.start.astimezone(timezone.utc)
        return s, (s.astimezone(timezone.utc) + dur).astimezone(zone)

    def add(key, s, e):
        if s in rids and not ev.recurrence_id:
            return
        if key in ev.exdates or (not ev.all_day and s in ev.exdates):
            return
        if s < win_end and (e > win_start or (e == s and s >= win_start)):
            out.append((s, e, ev))

    if ev.all_day:
        first = ev.start
    else:
        first = ev.start.replace(tzinfo=zone) if isinstance(ev.start.tzinfo, _SystemTz) else ev.start
    if ev.recurrence_id is not None or ev.rrule is None or not _is_supported(ev.rrule):
        if ev.all_day:
            s, e = make(first)
        else:
            s = first
            _s, e = make(first)
        if s < win_end and (e > win_start or (e == s and s >= win_start)):
            out.append((s, e, ev))
        return out
    rule = ev.rrule
    try:
        count = int(rule["COUNT"]) if "COUNT" in rule else None
    except ValueError:
        count = None
    until = _until_of(rule, zone, ev.all_day)
    d0 = first if ev.all_day else first.date()
    span = max(1, (ev.end - ev.start).days) if ev.all_day else max(1, (ev.end - ev.start).days + 1)
    d_lo = win_start.astimezone(zone if not ev.all_day else local).date() - timedelta(days=span + 2)
    limit = win_end.astimezone(zone if not ev.all_day else local).date() + timedelta(days=1)
    n = 0
    wall = None if ev.all_day else first.timetz().replace(tzinfo=None)
    try:
        for d in _candidates(d0, rule, limit, d_lo if count is None else None, budget):
            n += 1
            if count is not None and n > count:
                break
            if ev.all_day:
                if until is not None and d > until:
                    break
            else:
                s_try = datetime.combine(d, wall, tzinfo=zone)
                if until is not None and s_try > until:
                    break
            if d < d_lo:
                continue
            if ev.all_day:
                s, e = make(d)
                add(d, s, e)
            else:
                s = datetime.combine(d, wall, tzinfo=zone)
                _s, e = make(s)
                add(None, s, e)
            if len(out) >= MAX_INSTANCES:
                break
    except (ValueError, OverflowError):
        pass
    if ev.all_day:
        out = [(s, e, v) for s, e, v in out if s.date() not in rids]
    return out


def occurrences(events, start, end, local=None):
    local = local or SYSTEM_TZ
    rids = {}
    for e in events:
        if e.recurrence_id is not None:
            rids.setdefault(e.uid, set()).add(e.recurrence_id)
    result = []
    budget = [MAX_STEPS]
    for e in events[:MAX_EVENTS]:
        if e.cancelled:
            continue
        if budget[0] <= 0:
            break
        try:
            mine = rids.get(e.uid, set()) if e.recurrence_id is None else set()
            result.extend(_expand(e, start, end, local, mine, budget))
        except (ValueError, OverflowError):
            continue
    result.sort(key=lambda t: (t[0], t[1]))
    return result[:MAX_INSTANCES]


def next_event(events, now, local=None):
    local = local or SYSTEM_TZ
    # The nearest instances are enough: look two days ahead first and widen only
    # while nothing is found (the same answer, a fraction of the work).
    occ = []
    for days in (2, 16, 120, HORIZON_DAYS):
        occ = occurrences(events, now, now + timedelta(days=days), local=local)
        if occ:
            break
    if not occ:
        return None
    horizon = now + timedelta(hours=24)
    timed = [t for t in occ if not t[2].all_day and t[0] < horizon]
    pick = timed[0] if timed else occ[0]
    s, e, ev = pick
    return {"title": ev.title, "start": s.timestamp(), "end": e.timestamp(),
            "all_day": ev.all_day, "running": s <= now < e}
