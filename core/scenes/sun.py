"""Sunrise and sunset from a latitude and a longitude (the NOAA solar formulas).

No network, no dependency. Accurate to about a minute between 60 degrees north
and south; the official zenith of 90.833 degrees counts the sun's size and the
air's refraction.

    sun_times(date, lat, lon) -> (sunrise, sunset)     UTC datetimes (naive)
    local_sun_times(date, lat, lon, to_local)           naive local datetimes

A day without a sunrise or sunset (polar day or night) gives None for it.
"""
import datetime as _dt
import math

ZENITH = 90.833


def _julian_day(d):
    """Julian day number at 0:00 UTC of a date."""
    return d.toordinal() + 1721424.5


def _solar(jd):
    """(equation of time in minutes, declination in radians) for a Julian day."""
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = math.radians(m)
    c = (math.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t))
         + math.sin(2 * mr) * (0.019993 - 0.000101 * t)
         + math.sin(3 * mr) * 0.000289)
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    lam = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    seconds = 21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))
    eps0 = 23.0 + (26.0 + seconds / 60.0) / 60.0
    eps = eps0 + 0.00256 * math.cos(math.radians(omega))
    decl = math.asin(math.sin(math.radians(eps)) * math.sin(math.radians(lam)))
    y = math.tan(math.radians(eps) / 2.0) ** 2
    l0r = math.radians(l0)
    eqtime = 4.0 * math.degrees(
        y * math.sin(2 * l0r) - 2 * e * math.sin(mr)
        + 4 * e * y * math.sin(mr) * math.cos(2 * l0r)
        - 0.5 * y * y * math.sin(4 * l0r) - 1.25 * e * e * math.sin(2 * mr))
    return eqtime, decl


def _event_minutes(jd, lat, lon, rising):
    """Minutes after 0:00 UTC of the Julian day `jd` (which carries the time
    of day), or None when the sun does not cross the horizon."""
    eqtime, decl = _solar(jd)
    phi = math.radians(lat)
    cos_ha = (math.cos(math.radians(ZENITH)) / (math.cos(phi) * math.cos(decl))
              - math.tan(phi) * math.tan(decl))
    if cos_ha > 1.0 or cos_ha < -1.0:
        return None
    ha = math.degrees(math.acos(cos_ha))
    if not rising:
        ha = -ha
    return 720.0 - 4.0 * (lon + ha) - eqtime


def _event(d, lat, lon, rising):
    jd0 = _julian_day(d)
    first = _event_minutes(jd0 + 0.5, lat, lon, rising)
    if first is None:
        return None
    # A second pass with the time found: the sun moves a little in a day.
    second = _event_minutes(jd0 + first / 1440.0, lat, lon, rising)
    minutes = second if second is not None else first
    return (_dt.datetime(d.year, d.month, d.day) + _dt.timedelta(minutes=minutes))


def sun_times(d, lat, lon):
    """(sunrise, sunset) as naive UTC datetimes for the UTC date `d`. East
    longitudes are positive. Either may be None (polar day or night)."""
    return _event(d, lat, lon, True), _event(d, lat, lon, False)


def local_sun_times(d, lat, lon, to_local):
    """(sunrise, sunset) as naive local datetimes on the local date `d`.

    `to_local(naive UTC datetime)` gives the naive local one. The UTC day is
    tried a day either side, because far from Greenwich the local day is not
    the UTC day.
    """
    out = [None, None]
    for shift in (-1, 0, 1):
        day = d + _dt.timedelta(days=shift)
        pair = sun_times(day, lat, lon)
        for i, utc in enumerate(pair):
            if utc is None or out[i] is not None:
                continue
            local = to_local(utc)
            if local.date() == d:
                out[i] = local
    return out[0], out[1]
