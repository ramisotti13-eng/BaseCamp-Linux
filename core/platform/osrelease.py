"""Reading /etc/os-release: which distribution family this machine is.

parse_os_release() and family_of() were in core/system_check.py, which
keeps the names; core/platform/install.py (the AppImage variant an update
downloads) reads os-release the same way now. Values in os-release may be
quoted, single-quoted or bare, and ID_LIKE is usually a quoted list
("ubuntu debian"); shlex reads all of them.
"""
import re
import shlex

FAMILY_IDS = {
    "fedora": ("fedora", "rhel", "centos", "nobara", "ultramarine", "bazzite", "almalinux",
               "rocky", "aurora", "bluefin"),
    "debian": ("debian", "ubuntu", "linuxmint", "pop", "elementary", "zorin", "neon", "kali",
               "raspbian", "pureos", "deepin", "mx"),
    "arch": ("arch", "archarm", "manjaro", "endeavouros", "cachyos", "garuda", "steamos",
             "artix", "arcolinux"),
    "opensuse": ("suse", "sles", "sled"),
}


def parse_os_release(text):
    """KEY -> value of an os-release file. Values may be in double or single
    quotes or bare; comments and broken lines are skipped."""
    out = {}
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, raw = line.split("=", 1)
        key = key.strip()
        if not re.fullmatch(r"[A-Z0-9_]+", key):
            continue
        raw = raw.strip()
        try:
            parts = shlex.split(raw, posix=True)
            value = " ".join(parts)
        except ValueError:
            value = raw.strip("\"'")
        out[key] = value
    return out


def family_of(osr):
    """"fedora", "debian", "arch", "opensuse" or None. ID first, then every
    word of ID_LIKE (which is a quoted list on most systems)."""
    words = [str(osr.get("ID", "")).lower()] + str(osr.get("ID_LIKE", "")).lower().split()
    for w in words:
        if not w:
            continue
        if w.startswith("opensuse"):
            return "opensuse"
        for fam, ids in FAMILY_IDS.items():
            if w in ids:
                return fam
    return None
