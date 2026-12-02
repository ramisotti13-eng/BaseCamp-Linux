"""The "HTTP request" and "MQTT publish" key actions.

A key's action value is one string; for these two types it is a JSON object:

    http  {"method": "POST", "url": "http://ha.local:8123/api/...",
           "body": "...", "headers": "Authorization: Bearer ...\\nX-A: b"}
    mqtt  {"host": "broker.local", "port": 1883, "user": "", "password": "",
           "topic": "home/light", "payload": "on", "retain": false}

run() does the work and raises NetActionError with a short plain message; it
blocks (up to 5 s), so a caller runs it on a thread of its own (the key
action dispatcher does).

Secrets: the headers of a request (they carry tokens) and the password of an
MQTT login. A phone sees them as "<hidden>" (hide_secrets) and when it sends
"<hidden>" back, the stored value is kept (keep_secrets), but only while the
secret still goes where it went (same_destination: HTTP scheme, host and
port; MQTT host, port and user). Else it becomes empty: a phone must not
send a stored token to an address of its own.
"""
import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from core import brand, key_tree, mqtt_publish

HIDDEN = "<hidden>"
NET_TYPES = ("http", "mqtt")
#: The types whose action has a secret: the network ones and a calendar key
#: (its ICS address, core/livekeys/feeds.py), which is secret for a phone
#: whatever the shell box says.
SECRET_TYPES = NET_TYPES + ("calendar",)
METHODS = ("GET", "POST", "PUT", "DELETE")
TIMEOUT = 5.0
#: What is read of a reply, to let the server finish; the rest is dropped.
_READ_BYTES = 65536
#: The field of each type that holds a secret.
SECRET_FIELD = {"http": "headers", "mqtt": "password", "calendar": "source"}


class NetActionError(Exception):
    pass


def _load(value):
    if isinstance(value, dict):
        return dict(value)
    if not isinstance(value, str) or not value.strip():
        raise NetActionError("the action is empty")
    try:
        d = json.loads(value)
    except ValueError:
        raise NetActionError("the action is not set up right") from None
    if not isinstance(d, dict):
        raise NetActionError("the action is not set up right")
    return d


def _text(d, name):
    v = d.get(name, "")
    return "" if v is None else str(v)


def parse_headers(text):
    """[(name, value)] from "Name: value" lines; blank lines are skipped."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        name, sep, val = line.partition(":")
        name, val = name.strip(), val.strip()
        if not sep or not name or any(c in name for c in " \t"):
            raise NetActionError("a header must look like Name: value")
        if any(ord(c) < 32 or ord(c) == 127 for c in name + val):
            raise NetActionError("a header has a control character")
        out.append((name, val))
    return out


def parse(type_id, value):
    """The checked, complete fields of an action value (raises NetActionError)."""
    d = _load(value)
    if type_id == "http":
        method = (_text(d, "method") or "GET").strip().upper()
        if method not in METHODS:
            raise NetActionError("the method must be GET, POST, PUT or DELETE")
        url = _text(d, "url").strip()
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise NetActionError("the address must start with http:// or https://")
        return {"method": method, "url": url, "body": _text(d, "body"),
                "headers": parse_headers(_text(d, "headers"))}
    if type_id == "mqtt":
        host = _text(d, "host").strip()
        if not host:
            raise NetActionError("no broker address")
        port = d.get("port", "")
        try:
            port = int(port) if str(port).strip() != "" else mqtt_publish.DEFAULT_PORT
        except (TypeError, ValueError):
            raise NetActionError("the port must be a number") from None
        if not 1 <= port <= 65535:
            raise NetActionError("the port must be 1 to 65535")
        topic = _text(d, "topic")
        if not topic:
            raise NetActionError("no topic")
        return {"host": host, "port": port, "user": _text(d, "user"),
                "password": _text(d, "password"), "topic": topic,
                "payload": _text(d, "payload"), "retain": bool(d.get("retain"))}
    raise NetActionError("not a network action: %s" % type_id)


def run(type_id, value, timeout=TIMEOUT):
    """Do the request or the publish. Blocks; raises NetActionError."""
    a = parse(type_id, value)
    if type_id == "http":
        return _run_http(a, timeout)
    try:
        mqtt_publish.publish(a["host"], a["port"], a["topic"], a["payload"],
                             user=a["user"], password=a["password"],
                             retain=a["retain"], timeout=timeout)
    except mqtt_publish.MqttError as e:
        raise NetActionError(str(e)) from None


def _run_http(a, timeout):
    body = a["body"].encode("utf-8") if a["body"] else None
    names = {n.lower() for n, _v in a["headers"]}
    req = urllib.request.Request(a["url"], data=body, method=a["method"])
    req.add_header("User-Agent", brand.USER_AGENT)
    if body is not None and "content-type" not in names:
        looks_json = a["body"].lstrip()[:1] in ("{", "[")
        req.add_header("Content-Type", "application/json; charset=utf-8" if looks_json
                       else "text/plain; charset=utf-8")
    for n, v in a["headers"]:
        req.add_header(n, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read(_READ_BYTES)
            return r.status
    except urllib.error.HTTPError as e:
        raise NetActionError("the server answered %d" % e.code) from None
    except urllib.error.URLError as e:
        raise NetActionError("no answer (%s)" % getattr(e, "reason", e)) from None
    except (OSError, ValueError) as e:
        # a timeout while reading, a broken connection, a bad address
        raise NetActionError("no answer (%s)" % e) from None


# ── Secrets ──────────────────────────────────────────────────────────────────

def hide_secrets(type_id, value):
    """`value` for a phone: the secret field set to "<hidden>" when it has
    something in it. A value that cannot be read is dropped (it may hold one).
    Other types come back unchanged."""
    field = SECRET_FIELD.get(type_id)
    if field is None:
        return value
    try:
        d = _load(value)
    except NetActionError:
        return ""
    if d.get(field) not in ("", None):
        d[field] = HIDDEN
    return json.dumps(d, ensure_ascii=False)


def _destination(type_id, d):
    """Where an action of `type_id` with the fields `d` sends its secret:
    ("http", scheme, host, port) or ("mqtt", host, port, user); None when
    it cannot be read."""
    if not isinstance(d, dict):
        return None
    if type_id == "calendar":
        return ("calendar",)         # the address stays with the key it was set on
    if type_id == "http":
        try:
            parts = urlsplit(_text(d, "url").strip())
            port = parts.port
        except ValueError:
            return None
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower()
        if scheme not in ("http", "https") or not host:
            return None
        if port is None:
            port = 443 if scheme == "https" else 80
        return ("http", scheme, host, port)
    if type_id == "mqtt":
        host = _text(d, "host").strip().lower()
        port = d.get("port", "")
        try:
            port = int(port) if str(port).strip() != "" else mqtt_publish.DEFAULT_PORT
        except (TypeError, ValueError):
            return None
        if not host:
            return None
        return ("mqtt", host, port, _text(d, "user"))
    return None


def same_destination(type_id, old, new):
    """True when the action fields `new` send their secret to the same place
    as `old` (dicts of an action value of `type_id`): HTTP the same scheme,
    host and port; MQTT the same host, port and user. False when either
    cannot be read. keep_secrets keeps a "<hidden>" secret only then."""
    a = _destination(type_id, old)
    return a is not None and a == _destination(type_id, new)


def _keep_one(new, old):
    t = new.get("type")
    field = SECRET_FIELD.get(t)
    if field is None or not isinstance(new.get("action"), str):
        return new
    try:
        d = _load(new["action"])
    except NetActionError:
        return new
    if d.get(field) != HIDDEN:
        return new
    kept = ""
    if isinstance(old, dict) and old.get("type") == t and isinstance(old.get("action"), str):
        try:
            stored = _load(old["action"])
        except NetActionError:
            stored = None
        if stored is not None and same_destination(t, stored, d):
            kept = stored.get(field, "")
    d[field] = kept
    return dict(new,action=json.dumps(d, ensure_ascii=False))


def _matches(new, old):
    """True when `old` is the stored counterpart of the net step `new`: the
    same type and the same destination."""
    if not isinstance(new, dict) or not isinstance(old, dict):
        return False
    t = new.get("type")
    if t not in SECRET_FIELD or old.get("type") != t:
        return False
    try:
        return same_destination(t, _load(old["action"]), _load(new["action"]))
    except (NetActionError, KeyError, TypeError):
        return False


def _aligned(news, olds):
    """The members of `olds` ordered so that each one stands at the index of
    the member of `news` it belongs to: the one at the same index when it goes
    to the same destination, else the first one that does (steps that were
    reordered), else the one at the same index."""
    olds = olds if isinstance(olds, list) else []
    out = []
    for i, n in enumerate(news):
        same = olds[i] if i < len(olds) else None
        if not _matches(n, same):
            for o in olds:
                if _matches(n, o):
                    same = o
                    break
        out.append(same)
    return out


def keep_secrets(new, old):
    """A copy of the action dict `new` (type, action, and everything nested
    in it: chain, double press, states, menu items) in which every "<hidden>"
    secret is replaced by the one in `old`, the stored action of the same key
    (the same position in a list, or the member of that list that goes to the
    same destination), when it goes to the same destination (same_destination).
    Nothing stored, or another destination: the secret becomes empty."""
    if not isinstance(new, dict):
        return new
    old = old if isinstance(old, dict) else {}
    out = dict(_keep_one(new, old))
    al = dict(old)
    for f in key_tree.LIST_FIELDS:
        if isinstance(out.get(f), list):
            src = "actions" if f == "extra" else f
            al[src] = _aligned(out[f], old.get(src))
    om = old.get("menu") if isinstance(old.get("menu"), dict) else {}
    menu = out.get("menu")
    if isinstance(menu, dict) and isinstance(menu.get("items"), list):
        al["menu"] = dict(om, items=_aligned(menu["items"], om.get("items")))
    return key_tree.map_children(out, keep_secrets, al)


def blank_calendar(action):
    """A copy of the action dict with every calendar address emptied (an
    imported pad must not bring one in), chains, menu items and set_key
    targets included."""
    return blank_secrets(action, ("calendar",))


def blank_secrets(action, types=None):
    """A copy of the action dict with every secret emptied (a shared pad
    file must not carry a token): the type's secret field, in the key's
    action and everything nested in it, and the action a set_key writes.
    `types`: only the secrets of those action types (None: all of them)."""
    if not isinstance(action, dict):
        return action

    def one(a, depth=0):
        if a.get("type") == "set_key" and isinstance(a.get("action"), str):
            # the action a set_key writes, in its JSON
            if depth >= 16:
                return dict(a, action="")       # too deep to look into: dropped
            try:
                target = json.loads(a["action"])
            except ValueError:
                return a
            if not isinstance(target, dict):
                return a
            return dict(a, action=json.dumps(one(target, depth + 1), ensure_ascii=False))
        field = SECRET_FIELD.get(a.get("type"))
        if field is None or not isinstance(a.get("action"), str) or (types is not None and a.get("type") not in types):
            return a
        try:
            d = _load(a["action"])
        except NetActionError:
            return dict(a, action="")
        d[field] = ""
        return dict(a, action=json.dumps(d, ensure_ascii=False))

    def rec(a, depth=0):
        return key_tree.map_children(one(a), lambda c, _o: rec(c, depth + 1) if depth < key_tree.MAX_DEPTH else dict(c, type="none", action=""))

    return rec(action)


# ── Macro steps ──────────────────────────────────────────────────────────────
# A macro step is {"type": "http" | "mqtt", "value": <the same JSON>, "delay",
# "wait"}: the JSON sits in "value" where a key's action has it in "action".

def _step_dict(step):
    """The step's value as a dict, or None when it is not a net step with a
    readable value."""
    if not isinstance(step, dict) or step.get("type") not in SECRET_FIELD \
            or not isinstance(step.get("value"), str):
        return None
    try:
        return _load(step["value"])
    except NetActionError:
        return None


def _without(d, field):
    return {k: v for k, v in d.items() if k != field}


#: Where a request or message goes. A stored secret is only kept for a step
#: that still goes to the same place: a phone must not be able to point a
#: stored token or password at a server of its own.
_DEST = {"http": ("url",), "mqtt": ("host", "port")}


def _same_dest(type_id, a, b):
    """The same place for a macro step: the fields of _DEST, and the
    destination keys use (same_destination: also the MQTT user)."""
    def norm(d, f):
        return str(d.get(f, "")).strip().lower()
    return (all(norm(a, f) == norm(b, f) for f in _DEST[type_id])
            and same_destination(type_id, a, b))


def keep_step_secrets(new, old):
    """A copy of the macro steps `new` (a list) in which every "<hidden>"
    secret of an http or mqtt step is replaced by the stored one in `old`
    (the macro's steps as saved), but only from a step that goes to the same
    place (the same url, or the same broker and port). An old step of the
    same type and place whose other fields are the same wins (steps may have
    been moved); else the old step at the same position when type and place
    match; else the secret becomes empty."""
    if not isinstance(new, (list, tuple)):
        return new
    olds = list(old) if isinstance(old, (list, tuple)) else []
    used = set()
    out = []
    for i, step in enumerate(new):
        d = _step_dict(step)
        field = SECRET_FIELD.get(step.get("type")) if isinstance(step, dict) else None
        if d is None or d.get(field) != HIDDEN:
            out.append(step)
            continue
        pick = None
        for j, o in enumerate(olds):
            od = _step_dict(o)
            if j not in used and od is not None and o.get("type") == step["type"] \
                    and _same_dest(step["type"], od, d) \
                    and _without(od, field) == _without(d, field):
                pick = j
                break
        if pick is None and i < len(olds) and i not in used \
                and _step_dict(olds[i]) is not None and olds[i].get("type") == step["type"] \
                and _same_dest(step["type"], _step_dict(olds[i]), d):
            pick = i
        kept = ""
        if pick is not None:
            used.add(pick)
            kept = _step_dict(olds[pick]).get(field, "")
        d[field] = kept
        out.append(dict(step, value=json.dumps(d, ensure_ascii=False)))
    return out


def blank_step_secrets(steps):
    """A copy of the macro steps with the secret of every http and mqtt step
    emptied (a shared macro file must not carry a token). A net step whose
    value cannot be read is emptied whole."""
    if not isinstance(steps, (list, tuple)):
        return steps
    out = []
    for step in steps:
        field = SECRET_FIELD.get(step.get("type")) if isinstance(step, dict) else None
        if field is None or not isinstance(step.get("value"), str):
            out.append(step)
            continue
        d = _step_dict(step)
        if d is None:
            out.append(dict(step, value=""))
            continue
        d[field] = ""
        out.append(dict(step, value=json.dumps(d, ensure_ascii=False)))
    return out
