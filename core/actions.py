"""What a key does when it is pressed: the one dispatcher for key actions.

A key on the MacroPad, the DisplayPad or the Everest Max is bound to an
action, a (type, value) pair such as ("shell", "discord") or
("macro", "3f2a9c1e"). Each device had its own copy of the code that runs
one, and the copies had drifted; this is the one they share:

    actions = app.service("macros").actions          # an ActionDispatcher
    actions.run("shell", "discord", owner="macropad")

`owner` says whose key it was ("macropad", "displaypad", "everest_max"). A
toggle macro is stopped by the next press of the same owner, and handlers an
owner registers for its own types (the DisplayPad's page switch, the Everest
daemon's page and set_key over the control socket) are only asked for its
keys.

What run() does, in the order it is checked (pinned by tools/test_actions.py):

 1. A handler the owner registered for this type gets the value, on the
    caller's thread.
 1b. A type of a switched-off feature (core/features.py): nothing ("off").
 2. obs with a value: "scene:<name>", "record" or "stream" go to the OBS
    executor, on the caller's thread (it starts its own); nothing when OBS
    is not available.
 3. macro with a value: the macro service's toggle(): start it, or stop the
    toggle run this owner started.
 4. keypress and text with a value: on a daemon thread each, since the input
    tools take a moment and the caller is usually the interface thread.
 5. A plugin action type: its handler on a daemon thread, with the value as
    it is (also an empty one).
 6. none, or an empty value: nothing.
 4b. http and mqtt with a value: core/net_actions.py on a daemon thread; a
    failure goes to the caller's on_error (the key flashes red).
 4c. profile with a value: core/profile_keys.py on a daemon thread (a switch
    can take seconds); a profile that is gone goes to on_error the same way.
 4d. spotify with a value: core/spotify_keys.py on a daemon thread (it runs
    gdbus, pactl or xdg-open, each with a timeout); a problem goes to on_error.
 4f. scene with a value: core/scene_keys.py on a daemon thread (a profile switch or
    OpenRGB may be part of it); a scene that is gone goes to on_error.
 4g. audio_output with a value: core/audio_keys.py on a daemon thread (pactl);
    an output that is not there goes to on_error.
 4h. media with a value: core/media_keys.py on a daemon thread (playerctl,
    pactl); a problem goes to on_error.
 4h2. window with a value: core/window_keys.py on a daemon thread (KWin over D-Bus,
    gsettings and the input tools, Win32, the portal); a refusal goes to on_error and a
    cancelled screenshot picker is no failure.
 4i. sound with a value: core/sound_keys.py on a daemon thread (it starts a
    player process); a missing file or no player goes to on_error.
 4j. sound_stop (any value, empty = all): core/sound_keys.py on a daemon thread.
 4e. openrgb with a value: core/openrgb/keys.py on a daemon thread (it talks to
    OpenRGB's SDK server, 2 s timeouts); a problem goes to on_error.
 7. shell and app run as a shell command, url and folder are opened, on the
    caller's thread (they only start a process); a failure is swallowed.
 8. Any other type: nothing. A key still bound to a plugin that has been
    removed must not have its stored value run as a shell command.

Nothing here imports an interface. The two things only the application
knows, OBS and the plugins, are handed in as lookups:

    actions.set_obs(lambda: obs_screen.execute_action)   # or None
    actions.set_plugin_lookup(plugin_manager.get_action_handler)

and the desktop is reached through an ActionEnv, which a test, the Everest
daemon (which starts programs with its own sudo environment) or a Windows
port can replace.
"""
import logging
import threading

log = logging.getLogger("basecamp.core.actions")

#: Types the dispatcher knows itself, in no particular order.
BUILTIN_TYPES = ("none", "obs", "macro", "keypress", "text",
                 "shell", "app", "url", "folder", "http", "mqtt", "profile", "spotify", "openrgb", "scene",
                 "audio_output", "media", "window", "sound", "sound_stop", "discord", "steam")
#: The built-in types that start a program.
LAUNCH_TYPES = ("shell", "app", "url", "folder")
#: The types that talk to the network (core/net_actions.py).
NET_TYPES = ("http", "mqtt")

_OWNER_NAMES = {"macropad": "MacroPad", "displaypad": "DisplayPad",
                "everest_max": "Everest Max"}


class ActionEnv:
    """How the dispatcher reaches the desktop.

    This default goes through the 3.x names in shared.macros, looked up on
    every call: the key dispatchers always called them there, and the tests
    (and anything else that wants to see what a key would do) replace them
    there. Those names are thin faces over core/platform, so the work is
    done in the core either way.
    """

    @staticmethod
    def _m():
        import shared.macros
        return shared.macros

    def keypress(self, combo):
        self._m().simulate_keypress(combo)

    def text(self, text):
        self._m().simulate_text(text)

    def run_shell(self, command):
        self._m()._run_shell(command)

    def open_target(self, target):
        self._m()._run_xdg_open(target)


def _spawn_daemon(fn, *args):
    t = threading.Thread(target=fn, args=args, daemon=True)
    t.start()
    return t


class ActionDispatcher:
    def __init__(self, macros=None, env=None, obs=None, plugin_handler=None,
                 spawn=None):
        """
        macros          has toggle(macro_id, owner) -> str (MacroService or a
                        core.macros.service.MacroRunner); default: a runner
                        of its own on macros.json
        env             an ActionEnv
        obs             () -> callable(kind, *args) or None
        plugin_handler  (type_id) -> callable(value) or None
        spawn           (fn, *args) -> starts fn on a daemon thread
        """
        self._macros = macros
        self.env = env or ActionEnv()
        self._obs = obs
        self._plugin_handler = plugin_handler
        self._spawn = spawn or _spawn_daemon
        self._lock = threading.Lock()
        self._owner_types = {}       # (owner, type_id) -> handler(value)
        self._tool_check = None      # (type_id, value) -> None (core/system_check.py)

    # ── Wiring ───────────────────────────────────────────────────────────────

    @property
    def macros(self):
        if self._macros is None:
            from core.macros.service import MacroRunner
            self._macros = MacroRunner()
        return self._macros

    def set_obs(self, lookup):
        """lookup() returns the OBS executor, fn("scene", name) / fn("record")
        / fn("stream"), or None while OBS is not available."""
        self._obs = lookup

    def set_tool_check(self, fn):
        """fn(type_id, value) is told of every action before it runs, so a
        missing outside program (xdotool, xdg-open) can be said once. It
        must be quick; whatever it raises is ignored."""
        self._tool_check = fn

    def set_plugin_lookup(self, lookup):
        """lookup(type_id) returns a plugin's handler(value), or None."""
        self._plugin_handler = lookup

    @property
    def has_obs(self):
        return self._obs is not None

    @property
    def has_plugin_lookup(self):
        return self._plugin_handler is not None

    def register(self, type_id, handler, owner=None):
        """Let `owner` handle its own action type (page, back, set_key...):
        handler(value) is called on the caller's thread, before anything else
        is looked at."""
        with self._lock:
            self._owner_types[(owner, type_id)] = handler

    def unregister(self, type_id, owner=None):
        with self._lock:
            self._owner_types.pop((owner, type_id), None)

    def plugin_handler(self, type_id):
        lookup = self._plugin_handler
        if lookup is None:
            return None
        try:
            return lookup(type_id)
        except Exception:
            log.exception("plugin lookup for %r failed", type_id)
            return None

    # ── Running ──────────────────────────────────────────────────────────────

    def run(self, type_id, value, *, owner=None, on_error=None):
        """Run one action. Returns what happened, as a short code:

        handled, off, obs, obs_unavailable, macro_started, macro_stopped,
        macro_missing, keypress, text, net, profile, spotify, discord, openrgb, scene, plugin, none, launched, unknown

        `on_error(message)` is called, on the thread that ran it, when an
        http or mqtt action fails (an error status, no answer, a refusal).
        """
        with self._lock:
            own = self._owner_types.get((owner, type_id))
        if own is not None:
            own(value)
            return "handled"
        # A type of a feature that is switched off (core/features.py): kept,
        # never run; the interface is told once.
        from core import features
        if not features.type_allowed(type_id):
            return "off"
        check = self._tool_check
        if check is not None:
            try:
                check(type_id, value)
            except Exception:
                log.exception("the tool check of %r failed", type_id)
        if type_id == "obs" and value:
            return self._run_obs(value)
        if type_id == "macro" and value:
            return "macro_" + self.macros.toggle(value, owner)
        if type_id == "keypress" and value:
            self._spawn(self.env.keypress, value)
            return "keypress"
        if type_id == "text" and value:
            self._spawn(self.env.text, value)
            return "text"
        if type_id in NET_TYPES and value:
            self._spawn(self._run_net, type_id, value, on_error)
            return "net"
        if type_id == "profile" and value:
            self._spawn(self._run_profile, value, on_error)
            return "profile"
        if type_id == "spotify" and value:
            self._spawn(self._run_spotify, value, on_error)
            return "spotify"
        if type_id == "discord" and value:
            self._spawn(self._run_discord, value, on_error)
            return "discord"
        if type_id == "steam" and value:
            self._spawn(self._run_steam, value, on_error)
            return "steam"
        if type_id == "openrgb" and value:
            self._spawn(self._run_openrgb, value, on_error)
            return "openrgb"
        if type_id == "scene" and value:
            self._spawn(self._run_scene, value, on_error)
            return "scene"
        if type_id == "audio_output" and value:
            self._spawn(self._run_audio, value, on_error)
            return "audio_output"
        if type_id == "media" and value:
            self._spawn(self._run_media, value, on_error)
            return "media"
        if type_id == "window" and value:
            self._spawn(self._run_window, value, on_error)
            return "window"
        if type_id == "sound" and value:
            self._spawn(self._run_sound, value, on_error)
            return "sound"
        if type_id == "sound_stop":
            self._spawn(self._run_sound_stop, value, on_error)
            return "sound_stop"
        handler = self.plugin_handler(type_id)
        if handler:
            self._spawn(self._run_plugin, handler, type_id, value, on_error)
            return "plugin"
        if type_id == "none" or not value:
            return "none"
        if type_id not in LAUNCH_TYPES:
            print("[%s] key action type %r is not installed, doing nothing"
                  % (_OWNER_NAMES.get(owner, owner or "Key"), type_id), flush=True)
            return "unknown"
        try:
            if type_id in ("url", "folder"):
                self.env.open_target(value)
            else:
                self.env.run_shell(value)
        except Exception:
            pass
        return "launched"

    def _run_plugin(self, handler, type_id, value, on_error):
        """A plugin's key handler, on a thread of its own. It says the key
        failed by raising core.plugins.KeyActionError(reason) or by returning a
        short string; both go to on_error (the key flashes red). Any other
        exception is a plugin bug: logged, and reported the same way."""
        from core.plugins import KeyActionError
        message = None
        try:
            result = handler(value)
            if isinstance(result, str) and result.strip():
                message = result.strip()[:200]
        except KeyActionError as e:
            message = str(e)[:200] or "failed"
        except Exception as e:
            log.exception("plugin action %s crashed", type_id)
            message = (str(e) or type(e).__name__)[:200]
        if message is None:
            return
        log.warning("plugin action %s failed: %s", type_id, message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("the %s error callback failed", type_id)

    def _run_net(self, type_id, value, on_error):
        """An HTTP request or MQTT publish, on a thread of its own (5 s at
        most). The log says what failed, never what was sent."""
        from core import net_actions
        try:
            net_actions.run(type_id, value)
            return
        except net_actions.NetActionError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("%s action crashed", type_id)
            message = str(e)
        log.warning("%s action failed: %s", type_id, message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("the %s error callback failed", type_id)

    def _run_profile(self, value, on_error):
        """A "Switch profile" key, on a thread of its own. A profile that no
        longer exists does nothing and is reported."""
        from core import profile_keys
        try:
            profile_keys.run(value)
            return
        except profile_keys.ProfileKeyError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("profile action crashed")
            message = str(e)
        log.warning("profile action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("the profile error callback failed")

    def _run_audio(self, value, on_error):
        """A "Sound output" key (core/audio_keys.py), on a thread of its own:
        pactl takes a moment. An output that is not there is reported."""
        from core import audio_keys
        try:
            audio_keys.run(value)
            return
        except audio_keys.AudioKeyError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("sound output action crashed")
            message = str(e)
        log.warning("sound output action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("on_error of the sound output action failed")

    def _run_window(self, value, on_error):
        """A "Window" key (core/window_keys.py), on a thread of its own."""
        from core import window_keys
        try:
            window_keys.run(value)
            return
        except window_keys.WindowKeyError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("window action crashed")
            message = str(e)
        log.warning("window action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("on_error of the window action failed")

    def _run_media(self, value, on_error):
        """A "Media" key (core/media_keys.py), on a thread of its own."""
        from core import media_keys
        try:
            media_keys.run(value)
            return
        except media_keys.MediaKeyError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("media action crashed")
            message = str(e)
        log.warning("media action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("on_error of the media action failed")

    def _run_sound(self, value, on_error):
        """A "Sound" key (core/sound_keys.py), on a thread of its own. A sound
        that is gone, or no player, is reported (the key flashes)."""
        from core import sound_files, sound_keys
        from core.platform import sound_play
        try:
            sound_keys.run(value, on_error)
            return
        except (sound_keys.SoundKeyError, sound_play.SoundPlayError, sound_files.SoundFileError) as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("sound action crashed")
            message = str(e)
        log.warning("sound action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("on_error of the sound action failed")

    def _run_sound_stop(self, value, on_error):
        """A "Stop sounds" key (core/sound_keys.py), on a thread of its own."""
        from core import sound_keys
        try:
            sound_keys.run_stop(value)
            return
        except sound_keys.SoundKeyError as e:
            message = str(e)
        except Exception as e:
            log.exception("sound stop action crashed")
            message = str(e)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("on_error of the sound stop action failed")

    def _run_scene(self, value, on_error):
        """A "Scene" key, on a thread of its own. A scene that no longer
        exists does nothing and is reported."""
        from core import scene_keys
        try:
            scene_keys.run(value)
            return
        except scene_keys.SceneKeyError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("scene action crashed")
            message = str(e)
        log.warning("scene action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("the scene error callback failed")

    def _run_spotify(self, value, on_error):
        """A Spotify key, on a thread of its own. A problem (Spotify closed,
        no stream, a bad address) does nothing and is reported."""
        from core import spotify_keys
        try:
            spotify_keys.run(value)
            return
        except spotify_keys.SpotifyError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("spotify action crashed")
            message = str(e)
        log.warning("spotify action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("the spotify error callback failed")

    def _run_discord(self, value, on_error):
        """A Discord key, on a thread of its own. Discord closed, not
        authorised or refusing does nothing and is reported."""
        from core import discord_keys
        try:
            discord_keys.run(value)
            return
        except discord_keys.DiscordKeyError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("discord action crashed")
            message = str(e)
        log.warning("discord action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("the discord error callback failed")

    def _run_steam(self, value, on_error):
        """A Steam key, on a thread of its own: a launch key opens the
        steam:// address, a "now" key does nothing."""
        from core import steam_keys
        try:
            steam_keys.run(value)
            return
        except steam_keys.SteamKeyError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("steam action crashed")
            message = str(e)
        log.warning("steam action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("the steam error callback failed")

    def _run_openrgb(self, value, on_error):
        """An OpenRGB key, on a thread of its own. A problem (OpenRGB not
        running, a device that is gone) does nothing and is reported."""
        from core.openrgb import keys
        from core.openrgb.client import OpenRgbError
        try:
            keys.run(value)
            return
        except OpenRgbError as e:
            message = str(e)
        except Exception as e:             # a bug must not stay silent
            log.exception("openrgb action crashed")
            message = str(e)
        log.warning("openrgb action failed: %s", message)
        if on_error is not None:
            try:
                on_error(message)
            except Exception:
                log.exception("the openrgb error callback failed")

    def _run_obs(self, value):
        lookup = self._obs
        execute = lookup() if lookup is not None else None
        if execute is None:
            return "obs_unavailable"
        if value.startswith("scene:"):
            execute("scene", value[6:])
        elif value in ("record", "stream"):
            execute(value)
        return "obs"
