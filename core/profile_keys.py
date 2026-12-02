"""The "Switch profile" key action.

A key's action value is one string; for the type "profile" it is a JSON object:

    {"device": "displaypad", "profile": "3fa9c1"}      one profile, by id
    {"device": "makalu",     "profile": "@next"}       the next one in list order
    {"device": "everest_max", "profile": "@previous"}  the one before
    {"device": "displaypad", "profile": "3fa9c1", "page": "Editor"}
                                                       and then that page (#125)

"page" is optional and only for the DisplayPad: a page's name (or id) in the
profile switched to, shown on the pad once the new pages are loaded (with its
box, as for any key somebody pressed). A page that is not there raises
ProfileKeyError (the key flashes red) after the profile did switch. The same
profile as the active one only switches the page.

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
import threading
import time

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


#: How long a switch to a page waits for the DisplayPad to load the new profile.
PAGE_WAIT_S = 10.0
#: How long a page that is not there yet is asked for again.
PAGE_RETRY_S = 4.0


def build(device, profile, page=None):
    """The value a key stores."""
    d = {"device": device, "profile": profile}
    if isinstance(page, str) and page.strip():
        d["page"] = page.strip()
    return json.dumps(d)


def parse(value):
    """(device, profile) of an action value; raises ProfileKeyError."""
    return parse_all(value)[:2]


def parse_all(value):
    """(device, profile, page) of an action value, page "" when there is
    none; raises ProfileKeyError."""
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
    page = d.get("page")
    page = page.strip() if isinstance(page, str) else ""
    return device, profile, page if device == "displaypad" else ""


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
    device, profile, page = parse_all(value)
    svc = _service()
    loaded = threading.Event()
    off = None
    try:
        listing = svc.list(device)
        pid = target_id(listing["profiles"], listing.get("active"), profile)
        if pid is None:
            return None
        switching = listing.get("active") != pid
        bus = getattr(getattr(svc, "app", None), "bus", None)
        if page and switching and bus is not None:
            # The DisplayPad loads the new pages a moment after the switch
            # (it waits for an upload): say so when it has.
            off = bus.subscribe("displaypad.pages_changed",
                                lambda _t, p: loaded.set() if p.get("origin") == "profile" else None)
        svc.activate(device, id=pid)
        if page:
            if off is not None:
                loaded.wait(PAGE_WAIT_S)
            _show_page(svc, page)
    except CommandError as e:
        raise ProfileKeyError(_short(e)) from None
    finally:
        if off is not None:
            off()
    return pid


def _show_page(svc, page):
    """Put `page` (a name or an id) of the DisplayPad on the pad."""
    app = getattr(svc, "app", None)
    if app is None:
        return
    # The pages are loaded on the pad's own thread: a page that is not there
    # yet is asked for again for a few seconds before it counts as missing.
    end = time.monotonic() + PAGE_RETRY_S
    while True:
        try:
            app.call("displaypad.switch_page", page=page)
            return
        except CommandError:
            if time.monotonic() >= end:
                raise ProfileKeyError("the page %s is not in that profile" % page) from None
            time.sleep(0.2)


def _short(e):
    code = getattr(e, "code", "")
    if code == "not_found":
        return "that profile no longer exists"
    if code in ("no_adapter", "unknown_device"):
        return "that device has no profiles"
    if code == "busy":
        return "the profiles are busy"
    return str(e) or "the profile could not be switched"
