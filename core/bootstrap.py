"""The whole core, wired the way gui.py wires it, without any interface.

gui.py builds its CoreApp step by step between the parts of its window: the
scheduler is the Tk main loop, and the DisplayPad gets its host (transport,
translation, plugin types, widget services) from its screen. An interface
that is not CustomTkinter (the web interface, a tray-only start, a test)
gets the same core from here:

    app = build_core(version="4.0")
    start_core(app)          # app.start(), a first device scan, polling
    ...
    app.stop()

What build_core() does, in gui.py's order:

  i18n, devices (the registry: presence, access, the OBS "device"), settings,
  features (the optional features' switches, core/features.py), obs, update, the device services (install_all: macros with the one key
  action dispatcher, everest_max, everest60, makalu, macropad, displaypad),
  vpads, dashboard (the tablet dashboard), remote (remote access for phones; not in gui.py),
  profiles (the device profiles, core/profiles.py; not in gui.py),
  device_images, icon_packs, images (the image editor), plugins, bugreport
  (the zip for an issue, core/bugreport.py), backup (the whole configuration
  in one zip, core/backup.py), control.

and the wiring between them:

  - the key action dispatcher runs OBS actions through the OBS service and
    plugin types through the plugin manager (gui: _obs_executor,
    _plugin_action_handler);
  - the Everest 60 and Makalu services build their controller command lines
    with core.runtime, as gui's _cmd_for_device does;
  - the registry asks the DisplayPad service whether an upload is running
    (gui: _displaypad_busy) and counts OBS as a device;
  - the DisplayPad gets the host its screen hands it under CustomTkinter:
    the transport (core protocol, or a stand-in), the i18n service's T(),
    the plugins' action type ids and their page-bound widget services. The
    action env is the service's default, the shared dispatcher, as under
    the screen;
  - the plugins are discovered and loaded when the core starts, with a
    PluginContext over a small host object instead of the window, and their
    services are started and shut down with the core.

Nothing here imports a toolkit (tools/test_core_isolation.py). gui.py keeps
its own wiring, because its tests patch names inside it; tools/test_bootstrap.py
checks this one.

Stand-ins: `presence(vid, pid)` replaces the USB presence check (with
nothing denied unless `access_denied` says so), and `transports` replaces
what talks to a device, per service:

    {"displaypad": pad with protocol.py's names,
     "everest_max": an everest_max.backend.ControllerBackend,
     "everest60": / "makalu": a core.devices.controller_backend.ControllerBackend,
     "macropad": an opener, () -> a MacroPad-like device}

`net`, `http` and `obs_client` replace the plugin index, the update check and
the OBS WebSocket. `http.open` also stands in for the downloads of Mountain's
assets (device_images.download, icon_packs.install; core/mountain_assets.py),
which otherwise go to mountain.gg, and only when a command asks. The web
interface's demo mode uses all of them.
"""
import logging
import os

from core.app import CoreApp

log = logging.getLogger("basecamp.core.bootstrap")

#: Services whose `backend` a stand-in replaces.
_BACKEND_SERVICES = ("everest_max", "everest60", "makalu")
#: (service, device id) of the services that run a controller CLI.
_COMMAND_SERVICES = (("everest60", "everest60"), ("makalu", "makalu67"))


class HeadlessHost:
    """What PluginContext reaches on the application when there is no
    window: the core, translation, and empty views of the screens. A
    plugin's panel is not built (nobody calls create_panel), a DisplayPad
    widget gets the DisplayPad service through DisplayPadView."""

    _panel_area = None
    _kb_panel_id = None

    def __init__(self, core, plugin_manager):
        self.core = core
        self._plugin_manager = plugin_manager
        self._panels = {}

    @property
    def _i18n(self):
        return self.core.service("i18n")

    def T(self, key, **kwargs):
        svc = self._i18n
        return svc.T(key, **kwargs) if svc is not None else key

    @property
    def _lang_code(self):
        svc = self._i18n
        return svc.code if svc is not None else "en"

    @property
    def _lang(self):
        svc = self._i18n
        return svc.strings if svc is not None else {}

    @property
    def _dev_present(self):
        reg = self.core.service("devices")
        return dict(reg.present) if reg is not None else {}


def _plugin_host_class():
    from core.plugins import PluginHost

    class LoadingPluginHost(PluginHost):
        """The plugin service, plus what gui.py does around it: discover and
        load the plugins when the core starts (after every device service,
        so a plugin finds them), start their services a moment later, and
        shut them down before the device services stop."""

        def __init__(self, app, manager=None, net=None, load=True, **kw):
            super().__init__(app, manager, net=net, **kw)
            self._load = load
            self._loaded = False
            self._services_timer = None
            self.host = HeadlessHost(app, self.manager)

        def start(self):
            if self._load and not self._loaded:
                self._loaded = True
                from shared.plugin_api import PluginContext
                try:
                    self.manager.discover()
                    self.manager.load_all(PluginContext(self.host, self.manager))
                except Exception:
                    log.exception("loading the plugins failed")
                self._services_timer = self.app.scheduler.call_later(
                    100, self.manager.start_services)
            super().start()

        def stop(self):
            t, self._services_timer = self._services_timer, None
            self.app.scheduler.cancel(t)
            try:
                self.manager.shutdown()
            except Exception:
                log.exception("stopping the plugins failed")
            super().stop()

    return LoadingPluginHost


def build_core(scheduler=None, *, presence=None, transports=None, version="",
               lang_dir=None, home=None, access_denied=None, describe=None,
               net=None, http=None, obs_client=None, plugins=True,
               control=True, control_path=None):
    """A CoreApp with every service and gui.py's wiring, not started.

    scheduler      the core's scheduler (default: a ThreadScheduler of its own)
    presence       (vid, pid) -> bool instead of the USB bus
    transports     stand-ins for what talks to a device (see the module doc)
    version        what `ping` and the update check say
    lang_dir       the language files (default: the shipped lang/)
    home           the user's home for the update service
    net, http      the plugin index / downloads, the update check's HTTP
                   (and, through http.open, Mountain's asset downloads)
    obs_client     the OBS WebSocket client factory
    plugins        False: no plugins are loaded (the service is still there)
    control        False: no control socket (the service is still there)
    control_path   where the control socket goes (default: shared.ipc's)
    """
    # Imported here, not at the top: shared.config creates the configuration
    # directory when it is imported, and a caller (the demo mode) has to be
    # able to point it elsewhere first.
    from shared.config import CONFIG_DIR, shipped_path
    from core import firstrun, runtime
    # Before any service reads or migrates a 3.x configuration: save it once.
    firstrun.backup_before_first_start(CONFIG_DIR)
    from core.control import ControlService
    from core.devices import install_all
    from core.devices.registry import DeviceRegistry
    from core.device_images import make_service as device_images_service
    from core.images import make_service as images_service
    from core.mountain_assets import Downloader, make_icon_pack_service
    from core.i18n import I18nService
    from core.obs import ObsService
    from core.settings import SettingsService
    from core.updates import UpdateService

    transports = dict(transports or {})
    app = CoreApp(scheduler=scheduler)

    i18n = app.add_service(I18nService(app, lang_dir or shipped_path("lang"), CONFIG_DIR))

    if presence is not None:
        # A stand-in bus has no /dev nodes to be refused.
        access_denied = access_denied or (lambda vid, pid: [])
        describe = describe or str
    registry = app.add_service(DeviceRegistry(
        app, presence=presence, access_denied=access_denied, describe=describe))

    app.add_service(SettingsService(app))
    # The optional features' switches (Settings > Features); decided once
    # from the configuration on the first run that knows them.
    from core.features import FeaturesService
    app.add_service(FeaturesService(app, CONFIG_DIR))
    obs = app.add_service(ObsService(app, client_factory=obs_client))
    registry.add_virtual("obs", obs.is_connected)
    from core.status_keys import StatusKeys
    app.add_service(StatusKeys(app))
    from core.spotify_keys import SpotifyKeys
    app.add_service(SpotifyKeys(app))
    app.add_service(UpdateService(app, version, home=home, http=http))

    install_all(app)
    # Virtual pads: their keys run the one key action dispatcher.
    from core.vpads.service import VpadsService
    app.add_service(VpadsService(app, root=os.path.join(CONFIG_DIR, "virtual_pads"), version=version))
    # Downloads: icon packs and ready pads from the plugins repository (off until switched on).
    from core.downloads import DownloadsService
    app.add_service(DownloadsService(app, CONFIG_DIR, version=version))
    from core.home_pins import HomePinsService
    app.add_service(HomePinsService(app, CONFIG_DIR))
    # The tablet dashboard: its layout, and PC info and Now Playing while one is open.
    from core.dashboard.service import DashboardService
    app.add_service(DashboardService(app, CONFIG_DIR))
    # Remote access: settings, paired phones, what they may call.
    from core.remote.service import RemoteService
    app.add_service(RemoteService(app, CONFIG_DIR))
    # After the device services: the profiles find their adapters there,
    # and stop before them (quit saves each active profile's files).
    # Game mode is added first, so it stops after the profiles (whose program
    # watcher feeds it) and puts the desktop settings back last.
    from core.game_mode import GameMode
    app.add_service(GameMode(app))
    from core.profiles import ProfileService
    app.add_service(ProfileService(app, version=version))
    # Lighting follows the session (lock, idle); stops before the devices so
    # it can put the lighting back.
    from core.platform.idle import IdleReader
    from core.session_lighting import SessionLighting
    # OpenRGB is one of its devices; it is added first so it stops after it.
    from core.openrgb.service import OpenRgbService
    app.add_service(OpenRgbService(app))
    app.add_service(SessionLighting(app, idle=IdleReader()))
    # Lighting effects (notifications blink, the music): after session
    # lighting, whose level wins, so it stops first and restores.
    from core.lighting_effects import LightingEffects
    app.add_service(LightingEffects(app))
    # Notification keys: rules that flash a key, show an icon or open a page (off until switched on).
    from core.notify_keys import NotifyKeysService
    app.add_service(NotifyKeysService(app))
    # Live values on the Everest Max's display (timer, mic mute, Spotify),
    # through Monitor Mode's numbers. Off by default; no flash writes.
    from core.everest_live import EverestLive
    app.add_service(EverestLive(app))
    # Scenes: lighting of every device (and a profile) at once, on a key, in
    # the tray or on a schedule. After session lighting, whose lock it follows.
    # The sound outputs for the "Sound output" key's form.
    from core import audio_keys
    audio_keys.install(app)
    # What the Window key can do on this desktop, for its form.
    from core import window_keys
    window_keys.install(app)
    # Weather, next calendar event and countdowns at zero (feeds fetched only while shown).
    from core.livekeys.service import install as install_livekeys
    install_livekeys(app)
    # A window or a screen region across the DisplayPad's keys (after the DisplayPad itself is added).
    from core.mirror.service import MirrorService
    app.add_service(MirrorService(app))
    # Sound keys: the sounds folder, the board of running sounds.
    from core import sound_keys
    from core.platform import virtual_mic as _vm_platform
    if _vm_platform.supported():
        from core.virtual_mic import VirtualMicService
        app.add_service(VirtualMicService(app))
    sound_keys.install(app)
    from core import scene_keys
    from core.scenes.service import ScenesService
    app.add_service(ScenesService(app))
    scene_keys.set_lookup(lambda: app.service("scenes"))
    # Bitfocus Companion: given DisplayPad pages and virtual pads as Satellite
    # surfaces. Off by default: no thread, no socket until it is turned on.
    from core.companion.service import CompanionService
    app.add_service(CompanionService(app))
    # Home Assistant through MQTT discovery: lighting, profiles and scenes as
    # entities. Off by default: no thread, no socket until it is turned on.
    from core.homeassistant import HomeAssistantService
    app.add_service(HomeAssistantService(app, version=version))
    # Discord keys (mute, deafen, push to talk) through Discord's local RPC.
    # Off by default: no thread, no socket until the feature is turned on.
    from core import discord_keys
    from core.discord import DiscordService
    app.add_service(DiscordService(app))
    discord_keys.set_lookup(lambda: app.service("discord"))
    # Steam keys: the game that runs, the installed games (Steam's own files only).
    from core import steam_keys
    steam_keys.install(app)

    # The one key action dispatcher: OBS and the plugins' types are the
    # application's (gui: _obs_executor, _plugin_action_handler).
    host_cls = _plugin_host_class()
    # Without plugins there is nothing to look for updates of either.
    plugin_host = host_cls(app, net=net, load=plugins,
                           **({} if plugins else {"first_check_ms": None}))
    pm = plugin_host.manager
    from core import profile_keys
    profile_keys.set_lookup(lambda: app.service("profiles"))
    actions = getattr(app.service("macros"), "actions", None)
    if actions is not None:
        actions.set_obs(lambda: obs.execute_action)
        actions.set_plugin_lookup(lambda type_id: pm.get_action_handler(type_id))

    # A plugin's service also runs while a virtual pad shows its key.
    vpads = app.service("vpads")
    if vpads is not None:
        pm.set_shown_types(vpads.shown_types)
        vpads.plugin_sync = pm.refresh_services

    # Stand-ins for the hardware, and the controller command lines.
    for name in _BACKEND_SERVICES:
        svc = app.service(name)
        if svc is not None and transports.get(name) is not None:
            svc.backend = transports[name]
    for name, dev_id in _COMMAND_SERVICES:
        svc = app.service(name)
        if svc is not None and transports.get(name) is None and hasattr(svc, "use_command"):
            svc.use_command(lambda *a, d=dev_id: runtime.controller_cmd(d, *a))
    macropad = app.service("macropad")
    if macropad is not None and transports.get("macropad") is not None:
        macropad.use_opener(transports["macropad"])

    # The DisplayPad's host, as its screen hands it in under CustomTkinter.
    pad = app.service("displaypad")
    if pad is not None:
        pad.attach_host(
            transport=transports.get("displaypad"),
            translate=i18n.T,
            plugin_types=lambda: pm.get_action_type_ids(),
            sync_services=lambda page: pm.sync_services_for_page(page),
            start=False)
        registry.set_busy_probe("displaypad", lambda: pad.busy)

    # Mountain's assets: the network only on a command, and never past a
    # stand-in when one was given.
    downloader = Downloader(opener=http.open) if http is not None else None
    app.add_service(device_images_service(app, downloader=downloader))
    app.add_service(make_icon_pack_service(app, downloader=downloader))
    app.add_service(images_service(app))
    from core import key_designer
    app.add_service(key_designer.make_service(app))
    app.add_service(plugin_host)
    from core.bugreport import BugReportService
    app.add_service(BugReportService(app, CONFIG_DIR, version=version))
    from core.backup import BackupService
    app.add_service(BackupService(app, CONFIG_DIR, version=version))
    # Missing outside programs and the udev rule (system.check, the start window).
    from core.system_check import SystemCheckService
    app.add_service(SystemCheckService(app, CONFIG_DIR))
    app.add_service(ControlService(
        app, version=version, path=control_path,
        command=lambda dev, *a: runtime.controller_cmd(dev, *a),
        listen=bool(control)))
    return app


def start_core(app, poll_ms=5000):
    """Start the core, scan the devices once at once and then every
    `poll_ms` (gui: _check_devices, start_polling)."""
    app.start()
    registry = app.service("devices")
    if registry is not None:
        app.scheduler.call_soon(registry.scan)
        registry.start_polling(poll_ms)
    return app
