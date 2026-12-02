"""What a countdown does at zero: the steps of its "also on press" chain.

The chain keeps its rules (secrets, the shell box, the phone's rights): these
are the steps as stored. Steps of the types in `skip` (a page, back, set_key,
a state, a menu, the live types) need the pad's own runner and are left out.
Each step starts through `run(type, value)` (the shared dispatcher, which
spawns its own thread), after its own pause (`delay_ms`) when it has one.
"""
from core import key_steps


def steps_of(action, skip):
    """The runnable steps of a countdown key's action dict."""
    steps = key_steps.clean_steps((action or {}).get("actions"), strict=False)
    return [s for s in steps if s["type"] not in skip]


def run_steps(scheduler, steps, run, i=0):
    """Start steps[i], then the next after its pause; on the scheduler."""
    if i >= len(steps):
        return
    step = steps[i]

    def go():
        try:
            run(step["type"], step.get("action", ""))
        except Exception:
            pass
        run_steps(scheduler, steps, run, i + 1)

    wait = key_steps.delay_of(steps[i])
    if wait > 0:
        scheduler.call_later(wait, go)
    else:
        go()
