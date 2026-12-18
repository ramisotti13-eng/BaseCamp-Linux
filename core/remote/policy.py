"""What a paired phone may do: three classes of commands, paths, the shell
and lock boxes.

The HTTP server asks `check_call()` (through RemoteService.check) before
every command a phone sends and passes every reply and event payload through
`redact()` before it leaves the PC.

- Every core command is named in exactly one class of COMMAND_CLASSES:
  "pads" (every paired phone: the DisplayPad, the virtual pads and what
  their screens need), "menu" (only while the box "Phones may use the whole
  menu" is ticked) and "pc_only" (never from a phone). A command named in
  no class is pc_only (fail closed); tools/test_remote_classes.py walks
  every registered command and fails on one without a class.
- Events: `topic_allowed()`: pads get PADS_TOPICS, menu every topic but
  `remote.*` and `system.*` (installing programs stays on the PC).
- Paths: every parameter that names a file the core reads or writes is in
  PATH_PARAMS with what it may be: "upload" (a file this phone uploaded),
  "picture" (`image_ok`: the DisplayPad library, the virtual pads'
  pictures, the pictures keys carry now) or "save" (a download slot this
  phone was given). Anything else is refused.
- Commands (SHELL_TYPES: "shell" and "app", both run through bash -c, and
  every plugin action type: any type outside the built-in ACTION_TYPES
  plus "back" and "none", since a plugin may run what its value says, as
  Pipe Text runs "<pipe>;<shell command>"): while the box "Phones may set
  shell commands" is off, a phone cannot set one: in a key's type, its
  "also on press" chain, its double press or a `set_key` action that would
  write one (its JSON, read recursively), a MacroPad key, an Everest Max
  D-key, dock button or key binding, a macro step, a macros file it
  imports, a profile it imports (which may carry any key action) or a
  profile's program trigger. It never sees one's value (a command line may
  hold a password): every action dict of such a type that has an "action"
  or "value" comes back with them "" and redacted True (a shell or app dict
  is marked even without them), and so do an Everest Max binding of a
  command function (its "value") and a profile's "program".
- HTTP and MQTT actions ("http", "mqtt") are not shell types: a phone may
  set them. Their secrets are hidden the same way while the shell box is off:
  the headers of a request and the password of an MQTT login come back as
  "<hidden>" (core/net_actions.hide_secrets), also inside a set_key action
  and in the "value" of a macro step of these types. A phone that sends
  "<hidden>" back keeps the stored secret only while it goes to the same
  place (net_actions.keep_secrets and same_destination, applied where a key
  is saved; keep_step_secrets where a macro is saved); for another address
  it becomes empty.
- Exports while the shell box is off (check_export, export_params): a
  macro (macros.export_file) or a profile (profiles.export) is refused, they
  hold command lines and secrets as they are; a virtual pad
  (vpads.export_pad) is written without its commands (RemoteService.prepare
  forces with_commands false, a phone asking for true is refused). The
  secrets of HTTP and MQTT keys are never in a pad file.
- While the session is locked, everything but READS is refused ("locked")
  unless the box "Phones may press keys while the PC is locked" is ticked:
  presses and changes alike.
- Switched-off features (core/features.py, Settings > Features): a command
  of such a feature (its prefixes) is refused, and so is setting a key, a
  macro or a step of one of its types. Which features are on is the PC's
  (features.set is pc_only); a phone may read it (features.get).
"""
import json
import os

from core import features as _features
from core import key_tree
from core.devices.displaypad.actions import ACTION_TYPES
from core.net_actions import HIDDEN as _HIDDEN, NET_TYPES, hide_secrets

# ── The three classes ─────────────────────────────────────────────────────────


def _names(prefix, names):
    return [prefix + n for n in names.split()]


PADS = frozenset(
    _names("displaypad.", "action_types clear_fullscreen clear_key create_page delete_page "
           "fonts keys library list_pages page_references power press_key "
           "preview_lock_screen rename_page set_action set_auto_off set_brightness "
           "set_debounce set_fullscreen set_image set_key_text set_lock_screen set_screensaver "
           "set_min_frame_ms set_page_timeout set_rotation set_startup_picture set_state "
           "startup_logo status swap_keys switch_page close_menu menu_templates")
    + ["displaypad.set_home", "vpads.set_home", "home.set_order"]
    + _names("vpads.", "list templates create rename reorder delete set_grid keys set_key set_state clear_key press "
             "switch_page create_page rename_page delete_page export_pad import_inspect "
             "import_pad")
    # macros.names, not macros.list: full macros carry their steps' command
    # lines (under "value").
    + ["macros.names", "obs.scenes", "obs.state", "remote.whoami"]
    # The editor of an OpenRGB key lists the server's profiles, devices, zones and
    # modes: read only, from the saved host and port (a phone cannot point it elsewhere).
    + ["openrgb.inventory"]
    # Which pages and pads Companion has (the pad screens show it).
    + ["companion.given"]
    # profiles.names, not profiles.list: the list carries picture paths and
    # program names. The names are for the "Switch profile" key.
    + ["profiles.names"]
    # Scenes: pressing one is a pad's job; the names are for the key's menu and
    # the quick page. Editing scenes and the schedule is the menu class.
    + ["scenes.names", "scenes.apply"]
    # The sound outputs a "Sound output" key can choose (their names only).
    + ["audiokeys.outputs"]
    # What the Window key can do on this PC (the form greys the rest).
    + ["windowkeys.state"]
    # The pinned cards of the home page: which pages and pads, and their order.
    + ["home.pins"]
    # Whether the mic is muted, the voice channels a Discord key can join
    # (no secret in either).
    + ["discord.state", "discord.channels"]
    # Steam keys: the installed games, a cover copied into the library, the running game.
    + ["steam.games", "steam.picture", "steam.state"]
    # Weather and calendar keys: the place search, the feeds' state, a refresh.
    # Never a calendar address: events and states carry feed ids only.
    + _names("livekeys.", "find_place state refresh")
    # The tablet dashboard (B8): its layout holds no secrets.
    + _names("dashboard.", "get set open close snapshot media_control")
    # What the interface's frame and the pad pictures need.
    + _names("i18n.", "strings languages")
    + ["devices.state", "device_images.status"]
    + _names("icon_packs.", "status install remove cancel job")
    + _names("images.", "prepare preview info delete targets")
    # The key designer: draw a picture from a symbol, colours and text.
    + _names("designer.", "info render create load icons ideas")
    + _names("settings.", "saved_colors set_saved_colors")
    # Which optional features are on (no secrets): the screens follow it.
    + ["features.get"]
    # Sound keys: the phone picks sounds the PC already has, previews them and
    # stops them; it never names a file or imports one.
    + _names("sounds.", "list preview stop_all state"))

MENU = frozenset(
    _names("displaypad.", "clear_page upload")
    + ["sounds.delete"]
    + _names("device_images.", "cancel download find import import_file job remove "
             "set_hint_hidden")
    + ["devices.scan", "i18n.set_language"]
    + _names("everest60.", "apply_lighting apply_per_key apply_saved delete_preset detect "
             "effects keyboard_layout layout lighting per_key presets save_effect save_preset "
             "set_keyboard_layout set_side_ring side_ring status")
    + _names("everest_max.", "apply_per_key apply_rgb board_settings delete_preset "
             "dock_settings effects "
             "get_buttons get_dock_buttons job key_functions keybindings keyboard_layout "
             "layout meters modules per_key pictures presets preview_per_key reset_buttons_flash "
             "replay_effect reset_dial rgb_settings set_board_settings set_button set_clock_format "
             "set_dkey_text set_dock_button set_dock_settings set_keybinding "
             "set_keyboard_layout set_main_mode set_modules_setting set_replay_effect set_style "
             "save_preset start_monitor status stop_monitor sync_time toggle_monitor "
             "upload_dbutton "
             "upload_main_image versions")
    + _names("macropad.", "actions apply_key_colors apply_lighting lighting press "
             "save_to_device set_action set_key_color status update_lighting")
    + _names("macros.", "create delete delete_recording duplicate export_file "
             "find_assignments get import_file key_choices key_from_dom list recordings "
             "run running step_types stop toggle tools update")
    + _names("makalu.", "assignments confirm_remap custom_leds delete_preset detect dpi "
             "effects lighting load_preset presets read_dpi remap remap_catalog "
             "reset_remap reset_settings revert_remap save_preset sensor "
             "set_angle_snapping set_custom_leds set_debounce set_dpi set_lift_off "
             "set_lighting set_polling_rate status")
    + _names("obs.", "config connect disconnect execute")
    + _names("openrgb.", "get set test")
    + _names("plugins.", "list status")
    # A plugin's own page (core/plugin_pages.py): what the PC shows under Settings > Plugins.
    + _names("plugins.", "page page_event")
    + _names("profiles.", "activate create delete duplicate export import list rename "
             "reset set_game_mode set_picture set_program")
    + _names("settings.", "get interface set_animations set_autostart set_splash")
    + _names("game_mode.", "get set status")
    + _names("session_lighting.", "get set status")
    + _names("lighting_effects.", "get set sources status test")
    + _names("notify_keys.", "get set status test")
    + _names("everest_live.", "get set status")
    + _names("scenes.", "capture create delete duplicate list rename save set_schedule")
    + _names("bugreport.", "preview save")
    # Giving a DisplayPad page or a virtual pad to Bitfocus Companion.
    + ["companion.give"]
    # Whether Home Assistant is connected (no host, user or password in it).
    + ["homeassistant.state"])

PC_ONLY = frozenset(
    ["sounds.import_file"]
    + _names("update.", "check download history restart seen status whats_new")
    # Installing, removing, enabling, disabling and updating plugins.
    + _names("plugins.", "check disable enable fetch_index install reload uninstall "
             "update_all updates")
    # A phone must not widen its own rights or pair others.
    + _names("remote.", "devices pair remove_device rename_device set_settings settings")
    + ["everest_max.factory_reset", "everest_max.run"]
    # The whole configuration's backup and restore (B2).
    + _names("backup.", "make inspect restore")
    # The classic interface switch and the whole configuration's backups.
    + _names("settings.", "set_interface export_backup import_backup save_profile "
             "load_profile delete_profile profiles")
    # The PC window's size: nothing a phone has.
    + ["settings.set_remember_window"]
    # Installing programs and the udev rule: a phone must never install software
    # (nor stop or start Mountain's service on Windows).
    + _names("system.", "check install install_udev_rule setup_daemon dismiss reset_dismissed "
             "mountain_stop mountain_restore")
    # The Makalu Max read-out talks to the mouse; sending opens the PC's mail
    # program or browser.
    + _names("makalu.", "max_probe max_probe_state max_probe_preview max_probe_hide")
    + _names("bugreport.", "send_options send_mail send_github")
    # Where Companion is and whether BaseCamp talks to it: the PC's settings.
    + _names("companion.", "config set_config state test")
    # The broker, the MQTT login and the test connection: the PC's settings.
    + _names("homeassistant.", "config set_config test")
    # The application's id and secret, the authorisation: the PC's settings.
    + _names("discord.", "config set_config authorize logout")
    # The window, the tray, quitting, pad windows.
    + _names("shell.", "state restart open_pad_window pad_windows")
    # Installing packs from the network is the PC's, like installing plugins.
    + _names("downloads.", "list preview install remove job cancel")
    # Switching optional features on and off (Settings > Features).
    + ["features.set"]
    # Which microphone goes into the virtual microphone: the PC's sound system, never a phone's.
    + _names("virtual_mic.", "sources set_source")
    # The window shown on the pad: the desktop's picker appears on the PC.
    + _names("mirror.", "state sources start stop set_region preview")
    # The control socket's names (3.x and its ping).
    + ["control.ping", "ping", "list", "show", "quit", "page", "rgb", "run", "set_key",
       "image", "modules", "dp_page"])

COMMAND_CLASSES = {"pads": PADS, "menu": MENU, "pc_only": PC_ONLY}

#: Step 1's name for what every paired phone may call.
REMOTE_COMMANDS = PADS

RIGHTS = ("pads", "menu")

#: The commands that only read: answered while the PC is locked.
READS = frozenset(
    _names("displaypad.", "action_types fonts keys library list_pages menu_templates "
           "page_references power status")
    + _names("vpads.", "list templates keys")
    + ["home.pins"]
    + _names("dashboard.", "get open close snapshot")
    + ["macros.names", "obs.scenes", "obs.state", "obs.config", "remote.whoami",
       "companion.given",
       "i18n.strings", "i18n.languages", "devices.state", "settings.saved_colors",
       "settings.get", "settings.interface", "plugins.list", "plugins.status",
       "profiles.list", "profiles.names", "openrgb.get", "openrgb.inventory",
       "scenes.names", "scenes.list", "homeassistant.state", "features.get",
       "notify_keys.get", "notify_keys.status",
       "discord.state", "discord.channels", "steam.games", "steam.state",
       "audiokeys.outputs", "windowkeys.state", "sounds.list", "sounds.state", "livekeys.state"]
    + _names("device_images.", "status find job")
    + _names("icon_packs.", "status job")
    + _names("images.", "preview info targets")
    + _names("designer.", "info load icons ideas render")
    + _names("everest60.", "detect effects keyboard_layout layout lighting per_key "
             "presets side_ring status")
    + _names("everest_max.", "board_settings dock_settings effects get_buttons "
             "get_dock_buttons job key_functions keybindings keyboard_layout layout "
             "meters modules per_key pictures presets replay_effect rgb_settings status versions")
    + _names("macropad.", "actions lighting status")
    + _names("macros.", "find_assignments get key_choices key_from_dom list recordings "
             "running step_types tools")
    + _names("makalu.", "assignments custom_leds detect dpi effects lighting presets "
             "read_dpi remap_catalog sensor status"))

#: Topics every paired phone hears; with the whole menu every topic but remote.* and system.*.
PADS_TOPICS = ("displaypad.", "vpads.", "devices.", "i18n.", "icon_packs.", "dashboard.",
               "features.", "sounds.", "home.")
#: Step 1's name.
REMOTE_TOPIC_PREFIXES = PADS_TOPICS

#: Parameters that name a file the core reads or writes, and what each may be.
_PIC = ("picture", "upload")
PATH_PARAMS = {
    "displaypad.set_image": {"path": _PIC},
    "displaypad.set_action": {"icon": _PIC},          # a page key's own picture
    "displaypad.set_fullscreen": {"path": _PIC},
    "displaypad.set_startup_picture": {"path": _PIC},
    "displaypad.set_lock_screen": {"picture": _PIC},
    "displaypad.set_screensaver": {"picture": _PIC},
    "displaypad.preview_lock_screen": {"picture": _PIC},
    "vpads.set_key": {"image": _PIC},
    "images.prepare": {"path": _PIC},
    "images.preview": {"path": _PIC},
    "images.info": {"path": _PIC},
    "images.delete": {"path": ("picture",)},
    "designer.load": {"path": ("picture",)},
    "icon_packs.install": {"path": ("upload",)},
    "device_images.import": {"path": ("upload",)},
    "device_images.import_file": {"path": ("upload",)},
    "everest_max.upload_main_image": {"path": _PIC},
    "everest_max.upload_dbutton": {"path": _PIC},
    "profiles.set_picture": {"path": _PIC},
    "profiles.export": {"path": ("save",)},
    "profiles.import": {"path": ("upload",)},
    "macros.export_file": {"path": ("save",)},
    "macros.import_file": {"path": ("upload",)},
    "vpads.export_pad": {"path": ("save",)},
    "vpads.import_inspect": {"path": ("upload",)},
    "vpads.import_pad": {"path": ("upload",)},
    "bugreport.save": {"path": ("save",)},
}
#: Pictures the DisplayPad keeps by their path: an upload given there is
#: copied to its library first (RemoteService.prepare).
ADOPT_PARAMS = {
    "displaypad.set_image": "path",
    "displaypad.set_action": "icon",
    "displaypad.set_fullscreen": "path",
    "displaypad.set_startup_picture": "path",
    "displaypad.set_lock_screen": "picture",
    "displaypad.set_screensaver": "picture",
}
#: Parameters whose name sounds like a file but that are not one the core
#: reads or writes from a phone's word (tools/test_remote_classes.py).
NOT_PATHS = {
    "profiles.set_program": ("path",),          # a program name to watch for: the shell box
    "macros.delete_recording": ("file",),       # a recording's base name in its own folder
    "sounds.delete": ("file",),                 # a plain name in the sounds folder, checked by its pattern
    "sounds.preview": ("file",),
    "everest_live.set": ("sources",),           # the timer, mic and Spotify switches, no file
}
#: icon_packs.install(pack) takes a path where no pack id fits: checked on
#: its own (_pack_ok).

# ── Command types ─────────────────────────────────────────────────────────────

#: Action types that run a command line the phone typed: "app" too, which
#: the key action dispatcher runs through bash -c like "shell".
SHELL_TYPES = ("shell", "app")
#: The built-in action types that run no command line: everything else (a
#: plugin's type) is taken to be able to (Ruling 16).
SAFE_TYPES = frozenset(t for t in list(ACTION_TYPES) + ["back", "none"]
                       if t not in SHELL_TYPES)
#: Macro step types that run no command line (core/macros/model.py): every
#: other step type is taken to be able to.
MACRO_SAFE_STEPS = frozenset(("key_down", "key_up", "key_tap", "delay", "text",
                              "mouse_click", "mouse_move", "mouse_path", "mouse_scroll",
                              "url", "folder", "http", "mqtt", "profile", "spotify", "openrgb", "scene",
                              "audio_output", "media", "window", "sound", "sound_stop"))
#: Everest Max binding functions that run no command line
#: (core/devices/everest_max/keybindings.py: "app", "shell" and plugin types
#: are commands; "os" runs only fixed ones).
KB_SAFE_FUNCTIONS = frozenset(("default", "disable", "os", "url", "folder", "macro",
                               "media", "shortcut", "hotkey", "mouse", "profile", "obs",
                               "keypress", "text"))
#: Commands whose action may carry a shell command.
_SETS_ACTION = ("displaypad.set_action", "vpads.set_key")
#: Commands that set one action of a type (parameter of the type, of the text).
_SETS_TYPE = {"macropad.set_action": ("type_id", "value"),
              "everest_max.set_button": ("type", "action"),
              "everest_max.set_dock_button": ("type", "action")}
#: The code of a refusal for a field only the PC may set (a calendar address).
PC_ONLY_FIELD = "pc_only_field"
#: Deeper than this an action is taken to hold a shell command.
_MAX_DEPTH = 16
#: The largest macros file read to look for commands.
MAX_MACRO_FILE = 8 * 1024 * 1024


def command_class(cmd):
    """"pads", "menu" or "pc_only" (also for a name in no class)."""
    for name, members in COMMAND_CLASSES.items():
        if cmd in members:
            return name
    return "pc_only"


def allowed(cmd, rights):
    """May a phone with `rights` ("pads" or "menu") call `cmd` at all?"""
    c = command_class(cmd)
    if c == "pads":
        return rights in RIGHTS
    if c == "menu":
        return rights == "menu"
    return False


def topic_allowed(topic, rights):
    topic = str(topic or "")
    if rights == "menu":
        return not topic.startswith(("remote.", "system."))
    return rights == "pads" and topic.startswith(PADS_TOPICS)


def _set_key_target(value):
    """The action a set_key action's JSON writes, as a dict, or None."""
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        return None
    try:
        d = json.loads(value)
    except (ValueError, TypeError):
        return None
    return d if isinstance(d, dict) else None


def command_type(t):
    """True for an action type that may run a command: shell, app, any
    type that is not a string, and every plugin type. No type (None or
    "") runs nothing."""
    if t is None or t == "":
        return False
    if not isinstance(t, str):
        return True
    return t not in SAFE_TYPES


def macro_step_command(t):
    """True for a macro step type that may run a command (shell, or a type
    that is not a macro step type)."""
    return not (isinstance(t, str) and t in MACRO_SAFE_STEPS)


def kb_command(fn):
    """True for an Everest Max binding function that may run a command."""
    if fn is None or fn == "":
        return False
    return not (isinstance(fn, str) and fn in KB_SAFE_FUNCTIONS)


def status_pictures(action, _depth=0):
    """The picture paths of every status key (type "status", value JSON with
    "on" and "off") in `action`: its chain, its double press and the action
    a set_key writes included. A phone may only name pictures it may see."""
    out = []
    if _depth > _MAX_DEPTH:
        return out
    if isinstance(action, (list, tuple)):
        for a in action:
            out += status_pictures(a, _depth + 1)
        return out
    if not isinstance(action, dict):
        return out
    t = action.get("type")
    if t == "status":
        text = action.get("action") or action.get("value") or ""
        if isinstance(text, str) and text.strip().startswith("{"):
            try:
                d = json.loads(text)
            except ValueError:
                d = None
            if isinstance(d, dict):
                for side in ("on", "off"):
                    v = d.get(side)
                    if v not in (None, ""):
                        out.append(v)
    for child in key_tree.children(action):
        out += status_pictures(child, _depth + 1)
    if t == "set_key":
        target = _set_key_target(action.get("action"))
        if target is not None:
            out += status_pictures(target, _depth + 1)
    return out


#: Where a status key's own pictures may come from on a phone: a virtual pad
#: copies them into its folder (an upload is fine), the DisplayPad keeps the
#: path (an upload would be gone after a day).
_STATUS_PIC_KINDS = {"vpads.set_key": _PIC, "displaypad.set_action": ("picture",)}
#: A status picture inside the action a set_key writes is used only when the
#: key is pressed, maybe much later: it must be a picture a phone may name,
#: never an upload (another phone could see it, or it is gone by then).
_SET_KEY_STATUS_PIC_KINDS = ("picture",)


def set_key_status_pictures(action, _depth=0):
    """The status pictures in the actions that the set_key actions in
    `action` write (its chain and double press included, set_key in set_key
    too): what check_call holds to _SET_KEY_STATUS_PIC_KINDS. A tree deeper
    than _MAX_DEPTH gives a path no check passes."""
    out = []
    if _depth > _MAX_DEPTH:
        return ["\0too deep"]
    if isinstance(action, (list, tuple)):
        for a in action:
            out += set_key_status_pictures(a, _depth + 1)
        return out
    if not isinstance(action, dict):
        return out
    for child in key_tree.children(action):
        out += set_key_status_pictures(child, _depth + 1)
    if action.get("type") == "set_key":
        target = _set_key_target(action.get("action"))
        if target is not None:
            out += status_pictures(target, _depth + 1)
            out += set_key_status_pictures(target, _depth + 1)
    return out


def has_shell(action, _depth=0):
    """True when `action` (an action dict, or a list of them) would set or
    run a command anywhere (see command_type): its type, its `actions`
    (or `extra`) chain, its `double` press, its `hold` and `release`
    actions, a toggle key's second action, or the action a `set_key`
    writes."""
    if _depth > _MAX_DEPTH:
        return True
    if isinstance(action, (list, tuple)):
        return any(has_shell(a, _depth + 1) for a in action)
    if not isinstance(action, dict):
        return False
    t = action.get("type")
    if command_type(t):
        return True
    for child in key_tree.children(action):
        if has_shell(child, _depth + 1):
            return True
    if t == "set_key":
        target = _set_key_target(action.get("action"))
        if target is not None and has_shell(target, _depth + 1):
            return True
    return False


def macro_has_shell(macro):
    """True when a macro (a dict with "actions", the steps) has a step that
    may run a command, or is not shaped like one."""
    if macro is None:
        return False
    if not isinstance(macro, dict):
        return True
    steps = macro.get("actions")
    if steps is None:
        return False
    if not isinstance(steps, (list, tuple)):
        return True
    return any(not isinstance(s, dict) or macro_step_command(s.get("type")) for s in steps)


def macro_file_has_shell(path):
    """True when the macros file at `path` has a step that may run a
    command, or cannot be read (fail closed)."""
    try:
        if os.path.getsize(path) > MAX_MACRO_FILE:
            return True
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return True
    return imported_macro_has_shell(data)


def imported_macro_has_shell(data):
    """True when what MacroService.import_file would add from `data` (the
    parsed file) may run a command. The importer adds the top-level object
    itself when model.is_importable says it is one exported macro, and reads
    nothing else of the file; any other shape is True (fail closed)."""
    from core.macros.model import is_importable
    if not is_importable(data):
        return True
    return macro_has_shell(data)


#: The fields that hold an action's command line: "action" in a key's
#: action, "value" in a macro step.
_TEXT_FIELDS = ("action", "value")


def redact(obj, allow_shell):
    """A deep copy of `obj` (dicts and lists copied, tuples become lists)
    in which, unless `allow_shell` is set, no command's text is left: every
    dict of a shell type (and every set_key that would write one) has its
    "action" and "value" (those it has) set to "" and redacted True, and so
    has every dict of another command type (a plugin's) that has an
    "action" or "value" (others, which are not actions, are left alone). A
    macro step (a "value" and no "action") of a type that runs nothing keeps
    its value. An Everest Max binding of a command function has its "value"
    hidden the same way, and a non-empty "program" (a profile's trigger)
    becomes "" with program_redacted True."""
    return _copy(obj, not allow_shell)


def _hide_dict(obj):
    t = obj.get("type")
    if t in SHELL_TYPES or (t == "set_key" and has_shell(obj)):
        return True
    if "action" not in obj and "value" in obj and "type" in obj:
        return macro_step_command(t)                    # a macro step
    return command_type(t) and any(f in obj for f in _TEXT_FIELDS)


def _hide_net(d, _depth=0):
    """In the action dict `d` (a copy): the secret of an http or mqtt
    action (headers, password) set to "<hidden>", also inside the JSON of a
    set_key action. The rest of its value stays: a phone shows the address.
    A macro step (a "value" and no "action") of these types has its value
    treated the same way."""
    t = d.get("type")
    if t in NET_TYPES and "action" not in d and isinstance(d.get("value"), str):
        d["value"] = hide_secrets(t, d["value"])
        return
    if _depth > _MAX_DEPTH or not isinstance(d.get("action"), str):
        return
    if t in NET_TYPES:
        d["action"] = hide_secrets(t, d["action"])
    elif t == "set_key":
        target = _set_key_target(d["action"])
        if target is not None:
            _hide_net(target, _depth + 1)
            d["action"] = json.dumps(target)


def _hide_calendar(d, _depth=0):
    """In the action dict `d` (a copy): a calendar key's address set to
    "<hidden>", also inside the JSON of a set_key action. Whatever the shell
    box says: the address is a secret (core/livekeys/feeds.py)."""
    t = d.get("type")
    if _depth > _MAX_DEPTH or not isinstance(d.get("action"), str):
        return
    if t == "calendar":
        d["action"] = hide_secrets("calendar", d["action"])
    elif t == "set_key":
        target = _set_key_target(d["action"])
        if target is not None:
            _hide_calendar(target, _depth + 1)
            d["action"] = json.dumps(target)


def calendar_source_sent(action, _depth=0):
    """True when a calendar action anywhere in `action` (its chain, double
    press, states, menu items, the target of a set_key) has an address other
    than "" and "<hidden>": a phone may keep or clear the address of a key,
    never set one. Too deep to look into counts as sent."""
    if _depth > _MAX_DEPTH:
        return True
    if isinstance(action, (list, tuple)):
        return any(calendar_source_sent(a, _depth + 1) for a in action)
    if not isinstance(action, dict):
        return False
    t, value = action.get("type"), action.get("action")
    if t == "calendar":
        if isinstance(value, dict):
            src = value.get("source")
        else:
            try:
                d = json.loads(value) if isinstance(value, str) and value.strip() else {}
            except ValueError:
                return True                  # unreadable: it may hold one
            src = d.get("source") if isinstance(d, dict) else None
            if not isinstance(d, dict):
                return True
        if src not in ("", None, _HIDDEN):
            return True
    elif t == "set_key":
        target = _set_key_target(value)
        if target is not None and calendar_source_sent(target, _depth + 1):
            return True
    return any(calendar_source_sent(v, _depth + 1) for v in action.values()
               if isinstance(v, (dict, list, tuple)))


def _copy(obj, hide):
    if isinstance(obj, dict):
        out = {k: _copy(v, hide) for k, v in obj.items()}
        if obj.get("type") in ("calendar", "set_key"):
            _hide_calendar(out)
        if not hide:
            return out
        t = obj.get("type")
        if t in NET_TYPES or t == "set_key":
            _hide_net(out)
        if _hide_dict(obj):
            for field in _TEXT_FIELDS:
                if field in out:
                    out[field] = ""
            out["redacted"] = True
        elif "function" in obj and "value" in obj and kb_command(obj.get("function")):
            out["value"] = ""
            out["redacted"] = True
        prog = obj.get("program")
        if isinstance(prog, str) and prog:
            out["program"] = ""
            out["program_redacted"] = True
        return out
    if isinstance(obj, (list, tuple)):
        return [_copy(v, hide) for v in obj]
    return obj


def _action_of(cmd, params):
    """The action a set command would store, in the stored shape."""
    if cmd == "displaypad.set_action":
        return {"type": params.get("type", "none"), "action": params.get("action", ""),
                "actions": params.get("extra"), "double": params.get("double"),
                "hold": params.get("hold"), "release": params.get("release"),
                "toggle": params.get("toggle"), "states": params.get("states"),
                "menu": params.get("menu")}
    return params.get("action")


#: Commands that bring in a pad with its key actions (a .bcpad).
_IMPORTS_PADS = ("vpads.import_pad",)


def check_import_commands(cmd, params, allow_shell):
    """Why a phone may not import a shared pad with its commands, or None.
    Without the shell box a phone may only import without commands: the
    parameter `with_commands` must then be the boolean false (or absent);
    anything else, a string or number included, is refused."""
    if cmd in _IMPORTS_PADS and not allow_shell:
        if (params or {}).get("with_commands", False) is not False:
            return "a pad with shell commands cannot be imported from a phone"
    return None


#: Exports that hand over what they hold as it is (a macro's shell steps, a
#: profile's commands, headers, passwords and program): a phone needs the
#: shell box.
_EXPORTS_NEED_SHELL = ("macros.export_file", "profiles.export")
#: Exports that can leave the commands out, and the parameter that says so:
#: without the shell box a phone gets them without (export_params).
_EXPORTS_WITHOUT_COMMANDS = {"vpads.export_pad": "with_commands"}


def check_export(cmd, params, allow_shell):
    """Why a phone may not export with `params`, or None. Without the shell
    box: no macro or profile export, and a pad only without its commands
    (`with_commands` absent or the boolean false)."""
    if allow_shell:
        return None
    if cmd in _EXPORTS_NEED_SHELL:
        return "this export needs the shell box (it holds command lines and secrets)"
    name = _EXPORTS_WITHOUT_COMMANDS.get(cmd)
    if name and (params or {}).get(name, False) is not False:
        return "a pad with shell commands cannot be exported to a phone"
    return None


def export_params(cmd, params, allow_shell):
    """`params` of an export as a phone may run it: without the shell box a
    pad export is forced to leave the commands out."""
    name = _EXPORTS_WITHOUT_COMMANDS.get(cmd)
    if name and not allow_shell:
        return dict(params, **{name: False})
    return params


def _sets_shell(cmd, params):
    """Would `cmd` set (or import) a command? (The shell box decides.)"""
    if cmd in _SETS_ACTION:
        return has_shell(_action_of(cmd, params))
    if cmd == "macropad.set_action" and has_shell(params.get("steps")):
        return True             # a step list may hold a command too
    if cmd in _SETS_TYPE:
        tname, aname = _SETS_TYPE[cmd]
        t = params.get(tname)
        if t is None:
            # Only the text changes: the stored type may be a command.
            return params.get(aname) is not None
        return command_type(t)
    if cmd == "everest_max.set_keybinding":
        return kb_command(params.get("function"))
    if cmd in ("macros.create", "macros.update"):
        return macro_has_shell(params.get("fields"))
    if cmd == "macros.import_file":
        path = params.get("path")
        return isinstance(path, str) and bool(path) and macro_file_has_shell(path)
    if cmd == "profiles.import":
        return True             # a profile may carry any key action
    if cmd == "profiles.set_program":
        return params.get("path") not in (None, "")
    return False


def _path_ok(value, kinds, image_ok, path_ok):
    if not isinstance(value, str) or "\0" in value:
        return False
    for kind in kinds:
        try:
            if kind == "picture" and image_ok is not None and image_ok(value):
                return True
            if kind in ("upload", "save") and path_ok is not None and path_ok(kind, value):
                return True
        except Exception:
            return False
    return False


#: Commands that store key actions or macro steps, and where their types are.
_SETS_TYPES = {"displaypad.set_action": lambda p: _action_of("displaypad.set_action", p),
               "vpads.set_key": lambda p: p.get("action"),
               "macros.create": lambda p: p.get("fields"),
               "macros.update": lambda p: p.get("fields")}


def check_feature(cmd, params, feature_on):
    """Why a phone may not call `cmd` while a feature is switched off, or
    None. `feature_on(id)` says whether a feature is on."""
    if feature_on is None:
        return None
    fid = _features.feature_of_command(cmd)
    if fid and not feature_on(fid):
        return "%s is switched off on the PC (Settings > Features)" % _features.name_of(fid)
    get = _SETS_TYPES.get(cmd)
    if get is not None:
        for t in sorted(_features.types_in(get(params))):
            fid = _features.feature_of_type(t)
            if fid and not feature_on(fid):
                return "%s is switched off on the PC (Settings > Features)" % _features.name_of(fid)
    return None


def check_call(cmd, params, *, allow_shell, allow_locked, locked, image_ok,
               rights="pads", path_ok=None, feature_on=None):
    """Why a phone with `rights` may not call `cmd` with `params`, or None
    when it may. `image_ok(path)`: a picture a phone may name;
    `path_ok(kind, path)`: an upload ("upload") or a download slot ("save")
    of this phone; `feature_on(id)`: whether an optional feature is on."""
    if not allowed(cmd, rights):
        if command_class(cmd) == "pc_only":
            return "not allowed from a phone (only at the PC): %s" % cmd
        return "not allowed from a phone without the whole menu: %s" % cmd
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return "the parameters must be an object"
    refused = check_feature(cmd, params, feature_on)
    if refused:
        return refused
    refused = (check_import_commands(cmd, params, allow_shell)
               or check_export(cmd, params, allow_shell))
    if refused:
        return refused
    if locked and not allow_locked and cmd not in READS:
        return "locked"
    for name, kinds in PATH_PARAMS.get(cmd, {}).items():
        value = params.get(name)
        if value is None or value == "":
            continue
        if not _path_ok(value, kinds, image_ok, path_ok):
            if kinds == ("save",):
                return "that file cannot be written from a phone"
            if "picture" in kinds:
                return "that picture cannot be used from a phone"
            return "that file cannot be used from a phone"
    if cmd == "displaypad.set_action":
        # The pictures of a key's states (a toggle's second one included):
        # kept by their path, like a status key's, so a picture a phone may
        # name and never an upload.
        for pic in key_tree.pictures(_action_of(cmd, params)):
            if not _path_ok(pic, ("picture",), image_ok, path_ok):
                return "that picture cannot be used from a phone"
    if cmd == "notify_keys.set" and isinstance(params.get("rules"), list):
        # A rule's picture is a file the PC opens: a picture a phone may name.
        for rule in params["rules"]:
            pic = rule.get("picture") if isinstance(rule, dict) else None
            if pic not in (None, "") and not _path_ok(pic, ("picture",), image_ok, path_ok):
                return "that picture cannot be used from a phone"
    if cmd == "vpads.set_key":
        # The pictures of a key's states (and menu items): by path, a picture
        # a phone may name or one it uploaded.
        for pic in key_tree.pictures(_action_of(cmd, params)):
            if not _path_ok(pic, _PIC, image_ok, path_ok):
                return "that picture cannot be used from a phone"
    if cmd in _STATUS_PIC_KINDS:
        for value in status_pictures(_action_of(cmd, params)):
            if not _path_ok(value, _STATUS_PIC_KINDS[cmd], image_ok, path_ok):
                return "that picture cannot be used from a phone"
        for value in set_key_status_pictures(_action_of(cmd, params)):
            if not _path_ok(value, _SET_KEY_STATUS_PIC_KINDS, image_ok, path_ok):
                return "that picture cannot be used from a phone"
    if cmd == "icon_packs.install" and not _pack_ok(params.get("pack", "mountain"), path_ok):
        return "that file cannot be used from a phone"
    if cmd in _SETS_ACTION and calendar_source_sent(_action_of(cmd, params)):
        return PC_ONLY_FIELD + ": the calendar address can only be set at the PC"
    if not allow_shell and _sets_shell(cmd, params):
        return "shell commands cannot be set from a phone"
    return None


def _pack_ok(pack, path_ok):
    """icon_packs.install's `pack` is a pack id or (when no id fits) a zip
    file's path: from a phone only a known id or its own upload."""
    from core.mountain_assets import PACKS
    if isinstance(pack, str) and (pack in PACKS or pack == "basecamp"):
        return True
    return _path_ok(pack, ("upload",), None, path_ok)
