"""Holds a desktop notification inhibition until its stdin closes.

Run by core/platform/desktop_tweaks.py with the system python3 (it needs
PyGObject). org.freedesktop.Notifications.Inhibit lasts as long as the caller's
D-Bus connection, so this process just stays alive. It prints "ok <cookie>"
once the desktop accepted, or "error <text>" and exits. When the app ends (or
crashes) the pipe closes, this process ends, and the notifications come back.
"""
import sys


def main():
    try:
        import gi
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = bus.call_sync(
            "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
            "org.freedesktop.Notifications", "Inhibit",
            # The application name the desktop shows (core/brand.py NAME; this
            # file runs on its own with the system python3, without the core).
            GLib.Variant("(ssa{sv})", ("BaseCamp Linux", "Game mode", {})),
            GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 3000, None)
        cookie = reply.unpack()[0]
    except Exception as e:
        print("error %s" % str(e).replace("\n", " ")[:200], flush=True)
        return 1
    print("ok %d" % cookie, flush=True)
    try:
        sys.stdin.read()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
