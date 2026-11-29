#!/usr/bin/env python3
"""BaseCamp Linux - multi-device hub GUI.

The entry point of every start (the AppImage imports it through
appentry.py). Since 4.0 run() opens the web interface (ui_web/). The
CustomTkinter interface is the classic one: --classic, or what starts when
the web window cannot open here (ui_web/launch.py). Its code is in
gui_classic.py and runs in this module's namespace, loaded only when it is
needed (_load_classic()), so the web start does not import Tk, CustomTkinter
and the classic panels. Every classic name is still gui.<name>.
"""
import sys

# --demo is the web interface on stand-in devices with a throw-away
# configuration (ui_web/demo.py). The configuration directory is fixed when
# shared.config is imported, a few lines down, and this file is the only
# entry the AppImage has, so the switch has to happen before that import.
if "--demo" in sys.argv[1:] and "--classic" not in sys.argv[1:]:
    from ui_web import demo as _demo
    _demo.prepare()

import subprocess
import os
import json

from core import runtime as _runtime
_HERE   = _runtime.HERE
# Process layout lives in core/runtime.py; these names stay because tests and
# the rest of this file use them (tests patch gui._FROZEN).
_FROZEN = _runtime.FROZEN
_interpreter = _runtime.interpreter
_BIN = _runtime.BIN
_RES = _runtime.RES
PYTHON = _runtime.PYTHON
TRAY_HELPER = (os.path.join(_BIN, "basecamp-tray") if _FROZEN
               else os.path.join(_HERE, "tray_helper.py"))

STYLES = {"Analog": "analog", "Digital": "digital"}

# ── Shared modules ─────────────────────────────────────────────────────────────

# Before anything goes online. The AppImage's OpenSSL looks for certificates
# where the machine it was built on keeps them; on Arch, Debian and openSUSE
# that is nowhere, and the update check and the plugin list failed without a
# word. See shared/tls.py.
from shared.tls import ensure_ca_bundle
ensure_ca_bundle()

from shared.config import (
    _real_home, CONFIG_DIR,
    STYLE_FILE, BUTTON_FILE, OBS_FILE, OBS_BACKUP_FILE, MAIN_MODE_FILE,
    AUTOSTART_FILE, SPLASH_FILE, ZONE_FILE, RGB_FILE, PRESET_FILE,
    ICON_LAST_FILE, ICON_LIBRARY_DIR, MAIN_LIBRARY_DIR,
    RGB_PRESETS_FILE,
    load_config, save_config,
    load_style, save_style,
    load_buttons, save_buttons,
    load_obs_config, save_obs_config,
    load_autostart_enabled, save_autostart_enabled,
    load_splash_enabled, save_splash_enabled,
    load_window_geometry, save_window_geometry,
    load_zone_config, save_zone_config, load_zone_colors, save_zone_colors,
    load_rgb_settings, save_rgb_settings,
    load_rgb_config, save_rgb_config,
    _load_per_key, _save_per_key,
    _load_presets, _save_presets,
    _load_icon_last, _save_icon_last,
    _save_to_library, _save_to_main_library,
    _compute_lib_hash, _compute_main_lib_hash,
    _list_library, _list_main_library,
    OBS_INTERNAL_ORDER,
    shipped_path,
    _toolkit_notice_seen, _mark_toolkit_notice_seen,
)
# not os.path.join(_RES, ...): _RES is the frozen bundle, and the language
# files travel with the source overlay. See shipped_path().
LANG_DIR = shipped_path("lang")
from core import i18n as _i18n
from core.platform import usb as _usb

# ── Keep backward-compatible module-level names used by existing code ──────────

# These were previously defined at module level in gui.py; keep them so that
# any code that imports gui directly still works.
_AUTOSTART_FILE = AUTOSTART_FILE


def _cmd(*args):
    """Build subprocess command for Everest Max controller."""
    return _runtime.controller_cmd("everest_max", *args, frozen=_FROZEN)


def load_lang(code):
    return _i18n.load(LANG_DIR, code)


def default_lang(available):
    """See core.i18n.default_for_env."""
    return _i18n.default_for_env(available)


def available_langs():
    return _i18n.available(LANG_DIR)


# USB presence detection helpers. The logic lives in core/platform/usb.py; these
# stay as module-level names because tests patch them, and each looks the
# others up here at call time so a patch of one is seen by the rest.

def _device_nodes(vid, pid):
    return _usb.device_nodes(vid, pid)


def _device_access_denied(vid, pid):
    return _usb.access_denied(vid, pid, nodes=_device_nodes)


def _describe_node(path):
    return _usb.describe_node(path)


def _check_usb_presence(vid, pid):
    return _usb.usb_present(vid, pid)


def _make_device_registry(core):
    """The DeviceRegistry, with presence and access checks that look up this
    module's functions when called (tests patch them)."""
    from core.devices.registry import DeviceRegistry
    return core.add_service(DeviceRegistry(
        core,
        presence=lambda vid, pid: _check_usb_presence(vid, pid),
        access_denied=lambda vid, pid: _device_access_denied(vid, pid),
        describe=lambda path: _describe_node(path)))


# ── Version ────────────────────────────────────────────────────────────────────

APP_VERSION = "4.0.1"

#: Why the web interface could not start, when run() started this one in its
#: place (None otherwise). The window says so once per version.
_WEB_FALLBACK = None


# ── The classic interface, loaded when needed ─────────────────────────────────

_CLASSIC_LOADED = False


def _load_classic():
    """Run gui_classic.py's code in this module's namespace, once.

    Not an import: the classic code was part of this file, tests and the
    panels look its names up as gui.<name>, and tests patch names here
    (_FROZEN, _WEB_FALLBACK, _check_usb_presence) that it must see. The code
    object comes from the import system, so a source overlay's
    gui_classic.py wins over the bundled one, as for every other module."""
    global _CLASSIC_LOADED
    if _CLASSIC_LOADED:
        return
    import importlib.util
    spec = importlib.util.find_spec("gui_classic")
    if spec is None or spec.loader is None:
        raise ImportError("gui_classic.py not found: the classic interface cannot start")
    code = spec.loader.get_code(spec.name)
    exec(code, globals())
    _CLASSIC_LOADED = True


def __getattr__(name):
    """A classic name (App, show_splash, SettingsPanel, ctk, ...) loads the
    classic interface the first time it is asked for."""
    if name.startswith("__") or _CLASSIC_LOADED:
        raise AttributeError("module %r has no attribute %r" % (__name__, name))
    _load_classic()
    try:
        return globals()[name]
    except KeyError:
        raise AttributeError("module %r has no attribute %r" % (__name__, name)) from None


def _install_desktop_entry():
    """Install .desktop file and icon to ~/.local/share/ for app menu integration."""
    import shutil
    app_dir       = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    appimage_path = os.environ.get("APPIMAGE", os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))

    icon_src = os.path.join(app_dir, "_internal", "resources", "app_icon_256.png")
    if not os.path.exists(icon_src):
        icon_src = os.path.join(app_dir, "resources", "app_icon_256.png")
    icon_dst = os.path.join(_real_home, ".local", "share", "icons", "hicolor",
                             "256x256", "apps", "basecamp-linux.png")
    os.makedirs(os.path.dirname(icon_dst), exist_ok=True)
    shutil.copy2(icon_src, icon_dst)

    desktop_dir  = os.path.join(_real_home, ".local", "share", "applications")
    os.makedirs(desktop_dir, exist_ok=True)
    desktop_path = os.path.join(desktop_dir, "basecamp-linux.desktop")
    with open(desktop_path, "w") as f:
        f.write(f"""[Desktop Entry]
Name=BaseCamp Linux
Comment=Unofficial Linux companion app for the Mountain Everest Max keyboard
Exec="{appimage_path}"
Icon=basecamp-linux
Type=Application
Categories=Utility;
""")
    os.chmod(desktop_path, 0o755)
    print(f"Installed: {desktop_path}")
    print(f"Installed: {icon_dst}")

    # Update the autostart .desktop if it exists (the AppImage may have moved).
    # It starts the web interface (the plain start, which falls back to the
    # classic one where the web window cannot open), unless --classic is given
    # here or the entry already started the classic one.
    if os.path.exists(AUTOSTART_FILE):
        try:
            with open(AUTOSTART_FILE) as f:
                was_classic = "--classic" in f.read()
        except OSError:
            was_classic = False
        ui = "classic" if (was_classic or "--classic" in sys.argv) else "web"
        save_autostart_enabled(True, ui=ui)
        print(f"Updated:   {AUTOSTART_FILE} ({ui} interface)")

    # Refresh desktop cache so the launcher picks up the new .desktop immediately.
    # A glib tool, so it gets the sanitised environment like every other system
    # program we start. With our library paths it loads the bundled glib (#49).
    try:
        from shared.macros import clean_child_env
        subprocess.run(["update-desktop-database", desktop_dir],
                       env=clean_child_env(),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        pass

    print("Done. BaseCamp Linux should now appear in your app menu.")


def wants_classic(args, chosen):
    """Start the classic interface? --classic on the command line, or the
    classic one chosen in the settings unless --web or --demo (the new
    interface's demo mode) asks for the new one."""
    if "--classic" in args:
        return True
    return chosen == "classic" and "--web" not in args and "--demo" not in args


def run():
    """Real entry point - kept as a function so the AppImage's tiny
    appentry.py shim can call it after wiring up the source-overlay path.
    Running `python gui.py` directly still works because of __main__ below."""
    if "--install" in sys.argv:
        _install_desktop_entry()
        sys.exit(0)
    # CLI client for the control interface (issue #20): forward a JSON command
    # to the already-running GUI and print its reply. Lets scripts drive the app
    # without a separate binary, e.g.:
    #   basecamp --ctl '{"cmd":"rgb","device":"everest60","args":["side-static","255","0","0"]}'
    #   basecamp --ctl '{"cmd":"page","page":"displaypad"}'      # GUI tab
    #   basecamp --ctl '{"cmd":"dp_page","page":"Editor"}'       # DisplayPad key page
    if "--ctl" in sys.argv:
        i = sys.argv.index("--ctl")
        payload = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
        from shared.ipc import send_command
        try:
            obj = json.loads(payload) if payload else {"cmd": "ping"}
        except ValueError as e:
            print(json.dumps({"ok": False, "error": f"invalid JSON: {e}"}))
            sys.exit(2)
        # An upload to an Everest Max key takes up to a minute, and a command
        # for the Everest Max waits for Monitor Mode to let go of it first.
        cmd = str(obj.get("cmd", "")).lower() if isinstance(obj, dict) else ""
        wait = 200 if cmd in ("image", "run") else 40
        reply = send_command(obj, timeout=wait)
        print(json.dumps(reply))
        sys.exit(0 if reply.get("ok") else 1)
    # The web interface (ui_web/) is the default since 4.0: the same core in a
    # pywebview window. It checks for a running instance itself. When it
    # cannot open here (no pywebview, or no web view for it) this file's
    # classic interface starts instead, with one line on the console and a
    # hint in its window. That is the case of an AppImage from before 4.0 that
    # the in-app update gave this source: the update brings Python files, not
    # pywebview. --classic skips the question; --web insists on the web
    # interface and says why it cannot start rather than falling back.
    global _WEB_FALLBACK
    import shared.config as _config
    # The interface chosen in the settings (shared/config.py INTERFACE_FILE);
    # --classic and --web on the command line come first, and --demo is the
    # new interface's.
    if wants_classic(sys.argv[1:], _config.load_interface()):
        if "--demo" in sys.argv:
            print("[BaseCamp] --demo is the new interface's; the classic one has "
                  "no demo mode.", file=sys.stderr, flush=True)
            sys.exit(2)
        if "--classic" in sys.argv:
            # Asked for on the command line, so the autostart entry this
            # interface writes starts it too (a choice in the settings needs
            # no flag: the plain entry follows it).
            _config.AUTOSTART_UI = "classic"
    else:
        strict = "--web" in sys.argv
        try:
            from ui_web import launch
            backend, why = launch.ready()
        except Exception as e:       # a source tree without a working ui_web/
            launch = None
            backend, why = None, "ui_web does not load: %s: %s" % (type(e).__name__, e)
        if backend or strict:
            from ui_web.app import main as web_main
            sys.exit(web_main([a for a in sys.argv[1:] if a != "--web"]))
        print(launch.fallback_line(why) if launch else
              "[BaseCamp] The new interface cannot start (%s); starting the classic one." % why,
              file=sys.stderr, flush=True)
        if "--demo" in sys.argv:
            print("[BaseCamp] --demo is the new interface's; the classic one has "
                  "no demo mode.", file=sys.stderr, flush=True)
            sys.exit(2)
        _WEB_FALLBACK = why
    _load_classic()
    psutil.cpu_percent()
    start_minimized = "--minimized" in sys.argv
    # One instance per session. A second one used to start fully and then fight
    # the first for the keyboard and the pad over USB: both got "Resource busy"
    # or lost the interface outright, and the DisplayPad sat on "Connecting to
    # DisplayPad" forever. Nothing about the launcher tells you the application
    # is already running minimised to the tray, so starting it twice is easy to
    # do by accident. Hand over to the one that is running and leave.
    try:
        from shared.ipc import send_command as _send
        # Ping decides, not "show": an instance from before this version does
        # not know that command and would answer "unknown cmd", which would
        # start a second one against a running application.
        running = _send({"cmd": "ping"}, timeout=1.5).get("ok", False)
        if running and not start_minimized:
            _send({"cmd": "show"}, timeout=1.5)   # best effort, older ones ignore it
    except Exception:
        running = False
    if running:
        if not start_minimized:
            print("[BaseCamp] already running, brought the existing window "
                  "to the front", flush=True)
        sys.exit(0)
    if not start_minimized and load_splash_enabled():
        show_splash()
    app = App()
    if start_minimized:
        app._was_withdrawn = True
        app.withdraw()
    app.mainloop()


if __name__ == "__main__":
    run()
