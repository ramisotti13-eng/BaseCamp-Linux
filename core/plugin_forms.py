"""A plugin's value form for its key action: a small declarative spec (fields,
options with "only when" rules) that the key form draws and turns into a JSON
value. A plugin returns it from the `form=` callback of register_action_type;
this module cuts it to safe limits. Nothing in here ever raises, and nothing a
plugin returns reaches the page as markup (the page draws text nodes only).
"""
import re

MAX_FIELDS = 12
MAX_OPTIONS = 1000       # per field (a bridge with 15 rooms and 20 scenes each has 300 scenes)
MAX_TOTAL_OPTIONS = 4000  # over all fields: the size limit of a form
MAX_RULE_VALUES = 20000   # values in all when / show_when rules together
MAX_TEXT = 200
FIELD_KINDS = ("select", "range", "color", "text")
TONES = ("", "warn", "err")

_ID = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _text(v, limit=MAX_TEXT):
    return v[:limit] if isinstance(v, str) else (str(v)[:limit] if v is not None else "")


def _int(v, default):
    try:
        if isinstance(v, bool):
            return default
        return int(v)
    except (TypeError, ValueError):
        return default


def _rule(rule, known, budget):
    """{field_id: [str]} for earlier, known field ids only, else None."""
    if not isinstance(rule, dict):
        return None
    out = {}
    for fid, vals in rule.items():
        if not isinstance(fid, str) or fid not in known:
            continue
        if isinstance(vals, (list, tuple)):
            keep = list(vals)[:min(MAX_OPTIONS, max(0, budget[0]))]
            budget[0] -= len(keep)
            out[fid] = [_text(x) for x in keep]
    return out or None


def _options(raw, known, budget):
    out, seen = [], set()
    if not isinstance(raw, (list, tuple)):
        return out
    for o in raw:
        if len(out) >= MAX_OPTIONS:
            break
        if not isinstance(o, dict) or "value" not in o:
            continue
        value = _text(o.get("value"))
        if value in seen:
            continue
        seen.add(value)
        opt = {"value": value, "label": _text(o.get("label", value))}
        if o.get("group"):
            opt["group"] = _text(o.get("group"))
        when = _rule(o.get("when"), known, budget)
        if when:
            opt["when"] = when
        out.append(opt)
    return out


def _field(raw, known, budget):
    if not isinstance(raw, dict):
        return None
    fid = raw.get("id")
    kind = raw.get("kind")
    if not isinstance(fid, str) or not _ID.match(fid) or fid in known:
        return None
    if kind not in FIELD_KINDS:
        return None
    f = {"id": fid, "kind": kind, "label": _text(raw.get("label", ""))}
    if raw.get("required"):
        f["required"] = True
    show = _rule(raw.get("show_when"), known, budget)
    if show:
        f["show_when"] = show
    if kind == "select":
        f["options"] = _options(raw.get("options"), known, budget)
        if raw.get("default") is not None:
            f["default"] = _text(raw.get("default"))
    elif kind == "range":
        lo, hi = _int(raw.get("min"), 0), _int(raw.get("max"), 100)
        if lo >= hi:
            return None
        step = max(1, _int(raw.get("step"), 1))
        d = _int(raw.get("default"), lo)
        f.update(min=lo, max=hi, step=step, default=max(lo, min(hi, d)))
    elif kind == "color":
        d = raw.get("default")
        f["default"] = d.upper() if isinstance(d, str) and _COLOR.match(d) else "#FFFFFF"
    else:
        f["default"] = _text(raw.get("default", ""))
    return f


def sanitize(spec):
    """The spec cut to the limits, or None when it is no usable form."""
    try:
        if not isinstance(spec, dict) or not isinstance(spec.get("fields"), (list, tuple)):
            return None
        fields, known, total, budget = [], set(), 0, [MAX_RULE_VALUES]
        for raw in spec["fields"]:
            if len(fields) >= MAX_FIELDS or total >= MAX_TOTAL_OPTIONS:
                break
            f = _field(raw, known, budget)
            if f is None:
                continue
            if "options" in f:
                f["options"] = f["options"][:max(0, MAX_TOTAL_OPTIONS - total)]
                total += len(f["options"])
            fields.append(f)
            known.add(f["id"])
        if not fields:
            return None
        tone = spec.get("tone")
        return {"v": 1, "fields": fields, "notice": _text(spec.get("notice", "")),
                "tone": tone if tone in TONES else ""}
    except Exception:
        return None
