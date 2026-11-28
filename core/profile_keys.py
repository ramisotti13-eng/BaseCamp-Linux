"""The "Switch profile" key action.

A key's action value is one string; for the type "profile" it is a JSON object:

    {"device": "displaypad", "profile": "3fa9c1"}      one profile, by id
    {"device": "makalu",     "profile": "@next"}       the next one in list order
    {"device": "everest_max", "profile": "@previous"}  the one before

The device is one of core.profiles.DEVICES. Profile ids are six hex
characters, so they never look like the two words. Nothing in the value is
secret. The press switches the way the profiles page does
(profiles.activate); "@next" and "@previous" cycle through the device's list
in the order profiles.list gives, and wrap around.

run() blocks (a switch can take seconds), so a caller runs it on a thread of
its own (the key action dispatcher does; a macro step runs on the macro's
thread). A profile that no longer exists, a device without profiles or a
service that is not there raise ProfileKeyError with a short message; the
key then does nothing and flashes red.

A macro step has no application to ask, so the profiles service is reached
through a lookup that start-up sets (set_lookup).
"""
import json

from core.commands import CommandError
from core.profiles import DEVICES

TYPE = "profile"
NEXT = "@next"
PREVIOUS = "@previous"
CYCLE = (NEXT, PREVIOUS)

_lookup = None


class ProfileKeyError(Exception):
    pass


def set_lookup(lookup):
    """lookup() returns the profiles service, or None."""
    global _lookup
    _lookup = lookup


def _service():
    svc = _lookup() if _lookup is not None else None
    if svc is None:
        raise ProfileKeyError("the profiles are not available here")
    return svc


def build(device, profile):
    """The value a key stores."""
    return json.dumps({"device": device, "profile": profile})


def parse(value):
    """(device, profile) of an action value; raises ProfileKeyError."""
    if isinstance(value, dict):
        d = value
    else:
        try:
            d = json.loads(value) if isinstance(value, str) and value.strip() else None
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise ProfileKeyError("the action is not set up right")
    device, profile = d.get("device"), d.get("profile")
    if device not in DEVICES:
        raise ProfileKeyError("the action has no device")
    if not isinstance(profile, str) or not profile:
        raise ProfileKeyError("the action has no profile")
    return device, profile


def target_id(rows, active, profile):
    """The id to switch to, from profiles.list's rows, the active id and a
    stored `profile` (an id, "@next" or "@previous"). None when there is
    nowhere to go (a cycle over an empty list); ProfileKeyError when a fixed
    profile is gone."""
    ids = [r["id"] for r in rows]
    if profile in CYCLE:
        if not ids:
            return None
        if active not in ids:
            return ids[0] if profile == NEXT else ids[-1]
        step = 1 if profile == NEXT else -1
        return ids[(ids.index(active) + step) % len(ids)]
    if profile not in ids:
        raise ProfileKeyError("that profile no longer exists")
    return profile


def run(value):
    """Switch as the value says. Returns the id switched to (None when
    there was nothing to switch to)."""
    device, profile = parse(value)
    svc = _service()
    try:
        listing = svc.list(device)
        pid = target_id(listing["profiles"], listing.get("active"), profile)
        if pid is None:
            return None
        svc.activate(device, id=pid)
    except CommandError as e:
        raise ProfileKeyError(_short(e)) from None
    return pid


def _short(e):
    code = getattr(e, "code", "")
    if code == "not_found":
        return "that profile no longer exists"
    if code in ("no_adapter", "unknown_device"):
        return "that device has no profiles"
    if code == "busy":
        return "the profiles are busy"
    return str(e) or "the profile could not be switched"
