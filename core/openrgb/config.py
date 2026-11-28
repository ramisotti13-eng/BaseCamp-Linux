"""Where OpenRGB's SDK server is: CONFIG_DIR/openrgb.json {"host", "port"}."""
import json
import os

from core.openrgb.client import DEFAULT_HOST, DEFAULT_PORT

DEFAULTS = {"host": DEFAULT_HOST, "port": DEFAULT_PORT}
FILE = "openrgb.json"


def normalize(data):
    """A complete, valid settings dict from whatever was stored or sent."""
    data = data if isinstance(data, dict) else {}
    host = str(data.get("host") or "").strip()
    if not host or len(host) > 253 or any(c.isspace() or ord(c) < 32 for c in host):
        host = DEFAULTS["host"]
    try:
        port = int(str(data.get("port", "")).strip())
    except (TypeError, ValueError):
        port = DEFAULTS["port"]
    if not 1 <= port <= 65535:
        port = DEFAULTS["port"]
    return {"host": host, "port": port}


def path(config_dir=None):
    if config_dir is None:
        from shared.config import CONFIG_DIR
        config_dir = CONFIG_DIR
    return os.path.join(config_dir, FILE)


def load(config_dir=None):
    try:
        with open(path(config_dir), encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(data, config_dir=None):
    p = path(config_dir)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(normalize(data), f, indent=2)
    os.replace(tmp, p)
