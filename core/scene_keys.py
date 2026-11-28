"""The "Scene" key action: apply a scene (core/scenes/service.py).

A key's action value is one string; for the type "scene" it is JSON:

    {"scene": "a1b2c3"}

The scene is named by its id (six hex characters), so a rename does not break
the key. Nothing in the value is secret. The press does what the Scenes page's
Apply button does (the `scenes.apply` command): a device that is not there is
skipped, and a scene applied while the PC is locked waits for the unlock.

run() can block (a profile switch, OpenRGB), so a caller runs it on a thread of
its own (the key action dispatcher does; a macro step runs on the macro's
thread). A scene that no longer exists, or a service that is not there, raises
SceneKeyError with a short message; the key then does nothing and flashes red.

A macro step has no application to ask, so the scenes service is reached
through a lookup that start-up sets (set_lookup).
"""
import json

from core.commands import CommandError

TYPE = "scene"

_lookup = None


class SceneKeyError(Exception):
    pass


def set_lookup(lookup):
    """lookup() returns the scenes service, or None."""
    global _lookup
    _lookup = lookup


def build(scene):
    """The value a key stores."""
    return json.dumps({"scene": scene})


def parse(value):
    """The scene id of an action value; raises SceneKeyError."""
    if isinstance(value, dict):
        d = value
    else:
        try:
            d = json.loads(value) if isinstance(value, str) and value.strip() else None
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise SceneKeyError("the action is not set up right")
    scene = d.get("scene")
    if not isinstance(scene, str) or not scene:
        raise SceneKeyError("the action has no scene")
    return scene


def run(value):
    """Apply the scene. Returns the service's report."""
    scene = parse(value)
    svc = _lookup() if _lookup is not None else None
    if svc is None:
        raise SceneKeyError("the scenes are not available here")
    try:
        return svc.apply(scene, source="key")
    except CommandError as e:
        if getattr(e, "code", "") == "not_found":
            raise SceneKeyError("that scene no longer exists") from None
        raise SceneKeyError(str(e) or "the scene could not be applied") from None
