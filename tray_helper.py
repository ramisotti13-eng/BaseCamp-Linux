#!/usr/bin/env python3
"""Tray icon helper -- runs as real user, talks to the main GUI process.

Open and Quit reach the application, and the helper learns that the
application has ended, through core/platform/trayctl.py: SIGUSR1/SIGUSR2 and
os.kill(pid, 0) on Linux, named events and a process handle on Windows (where
os.kill(pid, 0) would terminate the application). The helper ends with the
application, also while icon.run() is running: watch_parent stops the icon.

Resilient against the X11 systray manager going away (desktop panel restart,
notification area recreated, idle reaping). pystray's Xorg backend raises
``AssertionError`` from ``_assert_docked`` / ``_on_destroy_notify`` when the
systray host window is destroyed; left unhandled that kills the tray icon for
good (GitHub issue #21). We supervise ``icon.run()`` and simply re-dock.

pystray also has a quieter version of the same ending (issue #100). It catches
that ``AssertionError`` itself, logs "Failed to dock icon" with the traceback,
and notes in a comment that it must "retry later" -- but there is no later:
nothing in the Xorg backend ever tries to dock again, and ``run()`` neither
returns nor raises, so the supervision below has nothing to react to. The icon
is simply gone. ``_watch_docked`` is what notices that and ends the run so a
fresh icon can be built.

The logic lives in main() so a thin frozen entry (tray_entry.py) can import it,
which lets the source overlay replace this file for live updates (issue #20
follow-up). Run directly (`python tray_helper.py <pid> [lang.json]`) still works.
"""
import sys, os, json, threading, time, logging
import pystray
from PIL import Image

from core import brand
from core.platform import trayctl


class _UndockedReport(logging.Filter):
    """Leave out pystray's report of the one state this helper handles.

    While the notification area is away (a screen saver on GNOME takes it
    with it), every handler pystray runs finds the icon undocked and logs
    "Failed to dock icon" with a full traceback, three of them for one
    screen saver (#110). Nothing is wrong that is not being dealt with:
    watch_docked notices the same thing and says so in one line, and docks
    again when the area is back. Only that report goes, with that cause; a
    dock failure of any other kind, and anything else pystray says, is
    still printed.
    """

    def filter(self, record):
        exc = record.exc_info[1] if record.exc_info else None
        return not (record.getMessage() == "Failed to dock icon"
                    and isinstance(exc, AssertionError))


logging.getLogger("pystray._base").addFilter(_UndockedReport())

# How often to ask whether the icon is still docked. It takes two answers in
# a row for the icon to be rebuilt, so the notification area may be gone for
# up to twice this without anything happening. See watch_docked.
_DOCK_POLL_S = 3.0

# How long the parent watcher waits on the application per look. On Windows
# the wait returns the moment the application ends; on Linux it is polled.
_PARENT_POLL_S = 1.0


def _res_dir():
    """Directory holding bundled resources (icons). Resolves to the PyInstaller
    bundle when frozen — NOT to a source overlay, which has no resources/."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def watch_docked_applies(icon):
    """True if this icon can lose its notification area without saying so.

    Only the Xorg backend docks into a systray host window; the AppIndicator
    and Windows backends have no such window and no such failure.
    """
    return hasattr(type(icon), "_systray_manager") or hasattr(icon, "_systray_manager")


def watch_docked(icon, should_run, poll=_DOCK_POLL_S, sleep=time.sleep):
    """End this icon's run once it has quietly lost the notification area.

    pystray holds the systray host's window while the icon is docked and
    clears it when that window is destroyed. If it cannot find a new host it
    logs "Failed to dock icon", notes in a comment that it must retry later,
    and then never does: `run()` neither returns nor raises, so there is no
    icon and nothing to react to (issue #100). Stopping the run is what lets
    the supervisor build a fresh one.

    Waiting until it has been docked once keeps this from firing on a desktop
    that simply has no notification area yet at login, which is the state the
    icon starts in.
    """
    docked, gone = False, 0
    while should_run():
        sleep(poll)
        if getattr(icon, "_systray_manager", None) is not None:
            docked, gone = True, 0
            continue
        if not docked:
            # Never docked. That is the ordinary state at login, and also the
            # state a rebuilt icon lands in when the panel has not come back
            # yet: pystray logs "Failed to dock icon" and never looks again,
            # so the icon that was built to replace a lost one is lost too.
            # A host that has since appeared is the signal to try once more.
            try:
                if icon._get_systray_manager() is not None:
                    print("[Tray] a notification area appeared, docking into it",
                          file=sys.stderr, flush=True)
                    icon.stop()
                    return True
            except Exception:
                pass
            continue
        # Two in a row, not one. pystray clears the host window first and
        # only then looks for a new one, so a single look can land inside
        # its own recovery and tear down an icon that was about to be fine.
        gone += 1
        if gone < 2:
            continue
        print("[Tray] the notification area went away, docking again",
              file=sys.stderr, flush=True)
        try:
            icon.stop()
        except Exception:
            pass
        return True
    return False


def watch_parent(icon, watch, done, poll=_PARENT_POLL_S):
    """Stop `icon` once the application it belongs to has ended.

    icon.run() blocks for as long as the icon is up, so the supervision loop
    in main() only notices a vanished application between two runs, which
    can be never: the icon stayed in the notification area after the
    application was gone. `watch` is a trayctl.process_watch of the
    application, `done` is set when this icon's run is over. The stop is
    repeated until then, since a stop that lands before run() has started
    its loop can be lost. True if the application ended.
    """
    ended = False
    while not done.is_set():
        if not ended:
            if not watch.wait(poll):
                continue
            ended = True
            print("[Tray] the application has ended; removing the icon",
                  file=sys.stderr, flush=True)
        try:
            icon.stop()
        except Exception:
            pass
        done.wait(poll)
    return ended


def main():
    main_pid = int(sys.argv[1])
    watch = trayctl.process_watch(main_pid)

    # Optional 3rd argument: path to lang JSON file
    open_label, quit_label = "Open", "Quit"
    pages_label = "DisplayPad page"
    if len(sys.argv) >= 3:
        lang_file = sys.argv[2]
        lang_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lang")
        if not os.path.abspath(lang_file).startswith(lang_dir):
            lang_file = None
        try:
            with open(lang_file, encoding="utf-8") as f:
                lang = json.load(f)
            open_label = lang.get("tray_open", open_label)
            quit_label = lang.get("tray_quit", quit_label)
            pages_label = lang.get("tray_pages", pages_label)
        except Exception:
            pass

    state = {"run": True}  # cleared on explicit Quit so we don't re-dock after

    def _ctl(payload):
        """One line of JSON to the running app over its control socket.

        The tray is a separate process, so it talks to the app through the
        same public interface a user script would. Silent on failure: the tray
        must never raise, and a missing socket only means the app is not
        listening yet.
        """
        try:
            from shared.ipc import send_command
            return send_command(payload, timeout=2)
        except Exception:
            return {}

    def dp_pages():
        """(id, name) of every DisplayPad page, empty when unavailable."""
        state = _ctl({"cmd": "list"}).get("displaypad") or {}
        pages = state.get("pages") or {}
        try:
            return sorted((int(k), v) for k, v in pages.items())
        except (TypeError, ValueError):
            return []

    def switch_to(name):
        """Handler that puts the pad on `name`, one per page.

        The page belongs in a closure, not in a third parameter with a default:
        pystray counts a handler's parameters, defaults included, and refuses
        anything above two. It raised while the icon was being docked, so from
        3.0.0 until this fix a tray with a page submenu, which is every tray
        that can reach the application, showed no icon at all.
        """
        def _switch(_icon, _item):
            _ctl({"cmd": "dp_page", "page": name})
        return _switch

    def on_open(icon, item):
        trayctl.request_open(main_pid)

    def on_quit(icon, item):
        state["run"] = False
        trayctl.request_quit(main_pid)
        icon.stop()

    def on_stop():
        """The application asks the helper to go (Windows: its stop event;
        on Linux SIGTERM ends the helper by itself)."""
        state["run"] = False
        icon = state.get("icon")
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass

    trayctl.on_stop_request(on_stop)

    def main_alive():
        """True while the GUI process we belong to is still running."""
        return watch.alive()

    def build_icon():
        img = Image.open(os.path.join(_res_dir(), "resources", "app_icon_32.png"))
        # The page list is read when the menu is built, not when the tray
        # starts: pages are created and renamed while the app runs.
        def page_menu():
            # Guarded: pystray builds this while it is docking the icon, and an
            # exception in here took the whole tray icon down without a word.
            try:
                for _pid, name in dp_pages():
                    yield pystray.MenuItem(name, switch_to(name))
            except Exception as e:
                print(f"[Tray] page menu: {type(e).__name__}: {e}", file=sys.stderr)

        items = [pystray.MenuItem(open_label, on_open, default=True)]
        if dp_pages():
            items.append(pystray.MenuItem(pages_label, pystray.Menu(page_menu)))
        items.append(pystray.MenuItem(quit_label, on_quit))
        menu = pystray.Menu(*items)
        return pystray.Icon("MountainEvMax", img, brand.NAME, menu)

    # Supervise the tray. If the systray manager disappears, pystray raises out
    # of run() (or run() returns); rebuild and re-dock as long as the GUI is
    # alive and the user hasn't quit. Back off when no systray host is present so
    # we don't busy-loop, but reset once an icon has stayed docked for a while.
    backoff = 1.0
    while state["run"] and main_alive():
        started = time.monotonic()
        # One watcher per icon, ended with it. Without this, a session with no
        # notification area at all keeps every watcher it ever started: they
        # are waiting for an icon to be docked that never will be, and this
        # loop builds a fresh one every backoff.
        done = threading.Event()
        try:
            icon = build_icon()
            state["icon"] = icon
            threading.Thread(target=watch_parent, args=(icon, watch, done),
                             name="tray-parent", daemon=True).start()
            if watch_docked_applies(icon):
                threading.Thread(
                    target=watch_docked,
                    # `done` bound here and not looked up later: it is
                    # rebound at the top of every turn of this loop, and a
                    # lambda that reads the name would ask the next run's
                    # event whether this run is over, which it never is.
                    args=(icon, lambda d=done: (not d.is_set()
                                                and state["run"] and main_alive())),
                    daemon=True).start()
            icon.run()
        except Exception as e:
            print(f"[Tray] {type(e).__name__}: {e} — re-docking", file=sys.stderr)
        finally:
            done.set()
            state["icon"] = None
        if not state["run"] or not main_alive():
            break
        if time.monotonic() - started > 5.0:
            backoff = 1.0
        time.sleep(backoff)
        backoff = min(backoff * 2, 30.0)


if __name__ == "__main__":
    main()
