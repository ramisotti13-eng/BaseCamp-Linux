"""The application's own log file: CONFIG_DIR/logs/basecamp.log.

A rotating file handler on the root logger (1 MB, five old files), so that a
bug report can attach the last 5 MB. install() is safe to call twice and
never raises: no log file is no reason to stop the application.
"""
import logging
import logging.handlers
import os

LOG_NAME = "basecamp.log"
MAX_BYTES = 1024 * 1024
BACKUPS = 5
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def log_dir(config_dir):
    return os.path.join(config_dir, "logs")


def install(config_dir, level=logging.INFO):
    """Start logging to the file. Returns its path, or None when it cannot
    be made."""
    root = logging.getLogger()
    path = os.path.join(log_dir(config_dir), LOG_NAME)
    for h in root.handlers:
        if getattr(h, "_basecamp_applog", False):
            return path
    try:
        os.makedirs(log_dir(config_dir), exist_ok=True)
        h = logging.handlers.RotatingFileHandler(
            path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    except OSError:
        return None
    h.setFormatter(logging.Formatter(FORMAT))
    h._basecamp_applog = True
    root.addHandler(h)
    if root.level == logging.NOTSET or root.level > level:
        root.setLevel(level)
    return path


def _handlers():
    return [h for h in logging.getLogger().handlers if getattr(h, "_basecamp_applog", False)]


def flush():
    for h in _handlers():
        h.flush()


def uninstall():
    root = logging.getLogger()
    for h in _handlers():
        root.removeHandler(h)
        h.close()


def files(config_dir):
    """The log files that exist, oldest first (basecamp.log.5 ... basecamp.log)."""
    base = os.path.join(log_dir(config_dir), LOG_NAME)
    out = [base + "." + str(i) for i in range(BACKUPS, 0, -1)] + [base]
    return [p for p in out if os.path.isfile(p)]
