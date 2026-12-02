"""The "Window" key action: do something to the window in front.

A key's value is one of OPS: the next monitor, maximise / restore, snap left
or right, minimise, close, or a screenshot of a region (the desktop draws the
picker). Picked from a list in the key's form, each entry greyed with its
reason where this desktop cannot do it (windowkeys.state).

    run("snap_left")            # raises WindowKeyError("no_input_tool") etc.

The work is core/platform/window_ops.py (KWin, GNOME's shortcuts, the portal)
and window_ops_win.py (Win32). A cancelled screenshot picker is not a
failure. run() talks to the desktop, so a caller runs it on a thread of its
own; a problem raises WindowKeyError whose text is the reason code (the key
then flashes red). The type is behind the "Window keys" switch (features.py).
"""
import logging

from core.commands import CommandError
from core.platform import window_ops as _ops
from core.service import Service

log = logging.getLogger("basecamp.core.window_keys")

TYPE = "window"
OPS = _ops.WINDOW_OPS

_override = None


class WindowKeyError(Exception):
    pass


def set_ops(obj):
    """Use `obj` (anything with do(op) and state()) instead of the system's. For tests."""
    global _override
    _override = obj


def _the_ops():
    return _override if _override is not None else _ops.ops()


def label_key(op):
    """Translation key of an op's name in the key's list."""
    return "wk_op_" + op


def options(translate):
    """[{value, label}] for the key's form, in OPS order."""
    return [{"value": op, "label": translate(label_key(op))} for op in OPS]


def run(op, ops=None):
    """Do `op` to the window in front. Returns the screenshot's path, else None."""
    op = str(op or "").strip()
    if op not in OPS:
        raise WindowKeyError("unknown window operation")
    try:
        return (ops or _the_ops()).do(op)
    except _ops.WindowOpError as e:
        raise WindowKeyError(e.code)
    except WindowKeyError:
        raise
    except Exception as e:
        log.exception("window operation failed")
        raise WindowKeyError(type(e).__name__)


class WindowKeys(Service):
    """windowkeys.state: what this desktop can do, for the key's form."""
    name = "windowkeys"

    def commands(self):
        return {"state": self.cmd_state}

    def cmd_state(self):
        try:
            return _the_ops().state()
        except Exception:
            log.exception("window state failed")
            return {"backend": "other",
                    "ops": {op: "desktop_unsupported" for op in OPS}}


def install(app):
    return app.add_service(WindowKeys(app))
