"""The "Discord" key action: mute, deafen, push to talk, join and leave.

A key's action value is one string; for the type "discord" it is JSON:

    {"op": "mute"}            toggles the microphone mute
    {"op": "deafen"}          toggles deafen
    {"op": "ptt"}             push to talk: the press unmutes
    {"op": "ptt_end"}         the release of a push to talk key: mutes again
    {"op": "join", "channel_id": "123456789012345678", "name": "General"}
    {"op": "leave"}

`name` is only shown by the editor. The value holds no secret: the Discord
application's id, secret and the tokens are in CONFIG_DIR/discord.json
(core/discord.py) and never on a key.

Push to talk is the op `ptt` as the key's own action with `ptt_end` as its
release action (the editor stores both). The release runs when the key goes up
and, should that never arrive (a page switch while held), through
ActionRunner.cancel_holds(); DiscordService mutes again by itself after
PTT_MAX_MS and when the application quits.

mute, ptt and deafen keys show the state on the key: state_kind() names the
status kind (core/status_keys.py) their key is drawn as.

run() can block (Discord answers within CALL_TIMEOUT_S), so a caller runs it on
a thread of its own (the key action dispatcher does). A Discord that is not
there or refuses raises DiscordKeyError; the key then flashes red.
"""
import json
import re

TYPE = "discord"
OPS = ("mute", "deafen", "ptt", "ptt_end", "join", "leave")
#: Ops a held key starts: the form stores their release (ptt_end).
HOLD_OPS = ("ptt",)
STATE_KIND = {"mute": "discord_mute", "ptt": "discord_mute", "deafen": "discord_deaf"}

_CHANNEL = re.compile(r"^\d{17,20}$")

_lookup = None


class DiscordKeyError(Exception):
    pass


def set_lookup(lookup):
    """lookup() returns the Discord service, or None."""
    global _lookup
    _lookup = lookup


def build(op, **fields):
    """The value a key stores."""
    d = {"op": op}
    for k in ("channel_id", "name"):
        if fields.get(k):
            d[k] = fields[k]
    return json.dumps(d, separators=(",", ":"), ensure_ascii=False)


def parse(value):
    """{"op", "channel_id"?, "name"?} of an action value; raises DiscordKeyError."""
    if isinstance(value, dict):
        d = value
    else:
        try:
            d = json.loads(value) if isinstance(value, str) and value.strip() else None
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise DiscordKeyError("the action is not set up right")
    op = d.get("op")
    if op not in OPS:
        raise DiscordKeyError("the action has no known operation")
    out = {"op": op}
    if op == "join":
        cid = d.get("channel_id")
        if not isinstance(cid, str) or not _CHANNEL.match(cid):
            raise DiscordKeyError("the key has no voice channel")
        out["channel_id"] = cid
        name = d.get("name")
        if isinstance(name, str) and name:
            out["name"] = name[:100]
    return out


def state_kind(value):
    """The status kind of a key that shows Discord's state, else None."""
    try:
        return STATE_KIND.get(parse(value)["op"])
    except DiscordKeyError:
        return None


def run(value):
    """Do what the key says."""
    spec = parse(value)
    svc = _lookup() if _lookup is not None else None
    if svc is None:
        raise DiscordKeyError("Discord keys are not available here")
    try:
        svc.run(spec["op"], spec.get("channel_id", ""))
    except Exception as e:
        code = getattr(e, "code", "")
        raise DiscordKeyError(str(code or e) or "Discord did not do it") from None
