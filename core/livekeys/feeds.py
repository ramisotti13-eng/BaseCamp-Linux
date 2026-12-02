"""Weather (Open-Meteo), calendar sources and the three key values.

Everything that touches the network goes through `fetch`, which reads with a
timeout and a size limit and reports a FeedError with a short code. Tests
replace `opener`; nothing here logs a URL, and the calendar source (a secret)
is never part of an error text or a feed id.
"""
import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from core import brand
from core.livekeys import ics

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_S = 8
MAX_JSON = 256 * 1024
MAX_QUERY = 100
LABEL_MAX = 16
SYMBOLS = ("clear", "partly", "cloudy", "fog", "drizzle", "rain", "snow", "showers", "thunder")
PLACE_LANGS = ("de", "en")


class FeedError(Exception):
    """.code: no_answer, http_<status>, too_large, bad_answer, bad_scheme, no_source, not_found"""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def search_url(query, lang):
    q = (query or "").strip()[:MAX_QUERY]
    lang = lang if lang in PLACE_LANGS else "en"
    return GEOCODE_URL + "?" + urllib.parse.urlencode(
        [("name", q), ("count", 8), ("language", lang), ("format", "json")], quote_via=urllib.parse.quote)


def forecast_url(lat, lon):
    return (FORECAST_URL + "?latitude=%.2f&longitude=%.2f" % (lat, lon)
            + "&current=temperature_2m,weather_code,is_day"
            + "&daily=temperature_2m_max,temperature_2m_min&timezone=auto&forecast_days=1")


def parse_places(obj):
    out = []
    results = obj.get("results") if isinstance(obj, dict) else None
    if not isinstance(results, list):
        return out
    for r in results:
        if not isinstance(r, dict):
            continue
        name = r.get("name")
        lat, lon = r.get("latitude"), r.get("longitude")
        if not isinstance(name, str) or not name or not _is_num(lat) or not _is_num(lon):
            continue
        admin = r.get("admin1") if isinstance(r.get("admin1"), str) else ""
        cc = r.get("country_code") if isinstance(r.get("country_code"), str) else ""
        out.append({"name": name, "admin": admin, "country": cc,
                    "lat": round(float(lat), 2), "lon": round(float(lon), 2),
                    "label": ", ".join(p for p in (name, admin, cc) if p)})
    return out


def _first(lst):
    if isinstance(lst, list) and lst and _is_num(lst[0]):
        return float(lst[0])
    return None


def parse_forecast(obj):
    cur = obj.get("current") if isinstance(obj, dict) else None
    if not isinstance(cur, dict) or obj.get("error"):
        raise FeedError("bad_answer")
    temp, code = cur.get("temperature_2m"), cur.get("weather_code")
    if not _is_num(temp) or not _is_num(code):
        raise FeedError("bad_answer")
    daily = obj.get("daily") if isinstance(obj.get("daily"), dict) else {}
    return {"temp": float(temp), "code": int(code), "day": bool(cur.get("is_day", 1)),
            "min": _first(daily.get("temperature_2m_min")), "max": _first(daily.get("temperature_2m_max"))}


def symbol(code, day):
    if code == 0:
        return "clear"
    if code in (1, 2):
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if 51 <= code <= 57:
        return "drizzle"
    if 61 <= code <= 67:
        return "rain"
    if 71 <= code <= 77:
        return "snow"
    if code in (80, 81, 82, 85, 86):
        return "showers"
    if 95 <= code <= 99:
        return "thunder"
    return "cloudy"


def fahrenheit(c):
    return c * 9 / 5 + 32


class _HttpOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect may only lead to http or https (urllib alone also follows ftp)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme.lower() not in ("http", "https"):
            raise urllib.error.HTTPError(req.full_url, code, "redirect to another scheme", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_HttpOnlyRedirect)


def opener(request, timeout):
    return _OPENER.open(request, timeout=timeout)


#: The whole download (all reads together) may take this long, however slowly it drips.
TOTAL_S = 20
CHUNK = 65536
monotonic = time.monotonic          # tests replace it


def _read_all(r, limit, total):
    """Read up to `limit` bytes in chunks, giving up when `total` seconds have passed."""
    end = monotonic() + total
    parts, got = [], 0
    while got < limit:
        chunk = r.read(min(CHUNK, limit - got))
        if not chunk:
            break
        parts.append(chunk)
        got += len(chunk)
        if monotonic() > end:
            raise FeedError("no_answer")
    return b"".join(parts)


def fetch(url, max_bytes, timeout=TIMEOUT_S, total=None):
    if not isinstance(url, str) or urllib.parse.urlsplit(url).scheme.lower() not in ("http", "https"):
        raise FeedError("bad_scheme")
    req = urllib.request.Request(url, headers={"User-Agent": brand.USER_AGENT})
    try:
        with opener(req, timeout) as r:
            status = getattr(r, "status", 200)
            if status >= 400:
                raise FeedError("http_%d" % status)
            data = _read_all(r, max_bytes + 1, TOTAL_S if total is None else total)
    except FeedError:
        raise
    except urllib.error.HTTPError as e:
        raise FeedError("http_%d" % e.code) from None
    except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError):
        raise FeedError("no_answer") from None
    if len(data) > max_bytes:
        raise FeedError("too_large")
    return data


def fetch_json(url):
    data = fetch(url, MAX_JSON)
    try:
        return json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise FeedError("bad_answer") from None


def read_source(source, max_bytes=ics.MAX_BYTES):
    s = (source or "").strip()
    if not s:
        raise FeedError("no_source")
    low = s.lower()
    if low.startswith("webcal://"):
        s = "https://" + s[len("webcal://"):]
    elif low.startswith("webcals://"):
        s = "https://" + s[len("webcals://"):]
    if s.lower().startswith(("http://", "https://")):
        return fetch(s, max_bytes)
    if os.path.isabs(s):
        try:
            with open(s, "rb") as f:
                data = f.read(max_bytes + 1)
        except OSError:
            raise FeedError("not_found") from None
        if len(data) > max_bytes:
            raise FeedError("too_large")
        return data
    raise FeedError("bad_scheme")


def find_places(query, lang):
    return parse_places(fetch_json(search_url(query, lang)))


def weather(lat, lon):
    return parse_forecast(fetch_json(forecast_url(lat, lon)))


# ---- the key values (JSON in the key's action) ------------------------------

def _load(value):
    try:
        obj = json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return {}
    return obj if isinstance(obj, dict) else {}


def _coord(x, lo, hi):
    if not _is_num(x) or not lo <= x <= hi:
        return None
    return round(float(x), 2) + 0.0


def _dump(d):
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def parse_weather(value):
    o = _load(value)
    place = o.get("place") if isinstance(o.get("place"), str) else ""
    return {"place": place[:MAX_QUERY], "lat": _coord(o.get("lat"), -90, 90), "lon": _coord(o.get("lon"), -180, 180),
            "unit": "f" if o.get("unit") == "f" else "c", "minmax": o.get("minmax") is True}


def weather_value(place, lat, lon, unit="c", minmax=False):
    return _dump({"place": place, "lat": _coord(lat, -90, 90), "lon": _coord(lon, -180, 180),
                  "unit": "f" if unit == "f" else "c", "minmax": bool(minmax)})


def parse_calendar(value):
    o = _load(value)
    return {"source": o["source"].strip() if isinstance(o.get("source"), str) else "",
            "name": o["name"][:40] if isinstance(o.get("name"), str) else ""}


def calendar_value(source, name=""):
    return _dump({"source": source or "", "name": name or ""})


def _valid_at(at):
    if not isinstance(at, str):
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return time.strptime(at, fmt)
        except ValueError:
            pass
    return None


def parse_countdown(value):
    o = _load(value)
    at = o.get("at") if _valid_at(o.get("at")) else ""
    label = o["label"][:LABEL_MAX] if isinstance(o.get("label"), str) else ""
    return {"at": at, "label": label, "sound": o.get("sound") is True}


def countdown_value(at, label="", sound=False):
    return _dump({"at": at if _valid_at(at) else "", "label": (label or "")[:LABEL_MAX], "sound": bool(sound)})


def countdown_epoch(at, mktime=time.mktime):
    t = _valid_at(at)
    if t is None:
        return None
    st = time.struct_time((t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, 0, 0, -1))
    try:
        return mktime(st)
    except (OverflowError, ValueError, OSError):
        return None


def weather_feed(opts):
    lat, lon = opts.get("lat"), opts.get("lon")
    if lat is None or lon is None:
        return None
    return "w:%.2f,%.2f" % (lat + 0.0, lon + 0.0)


def calendar_feed(opts):
    src = (opts.get("source") or "").strip()
    if not src or src == "<hidden>":
        return None
    return "c:" + hashlib.sha1(src.encode("utf-8")).hexdigest()[:16]
