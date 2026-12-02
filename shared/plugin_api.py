"""PluginContext — stable API surface for BaseCamp Linux plugins.

Since 4.0 the context reaches the devices through the core's services
(core/devices/*), not through the screens: a picture for a DisplayPad key
goes to the DisplayPad service, one for an Everest Max D-key to the Everest
Max service (whether or not its screen was ever opened), the page the pad is
on is the service's, and schedule() runs on the core's scheduler, which under
the CustomTkinter interface is its main loop. get_displaypad() and
get_keyboard_panel() still hand out the screens when the interface has them,
since plugins write into the DisplayPad screen's _images and _page_images.
"""
import os
import json

from shared.config import CONFIG_DIR


class DisplayPadView:
    """The DisplayPad as get_displaypad() hands it out when no interface has
    a DisplayPad screen: the members plugins use on the screen (the image
    maps they write into, the page on the pad, push_plugin_image), over the
    DisplayPad service."""

    def __init__(self, service):
        self._svc = service

    @property
    def _images(self):
        return self._svc.model.images

    @property
    def _page_images(self):
        return self._svc.model.page_images

    @property
    def _current_page(self):
        return self._svc.model.current_page

    def push_plugin_image(self, key_index, pil_image):
        self._svc.push_plugin_image(key_index, pil_image)


API_FORMS = 1     # register_action_type(form=, legacy=) is known


class PluginContext:
    """Passed to every plugin on instantiation. Wraps app internals."""

    api_forms = API_FORMS     # a plugin asks getattr(ctx, "api_forms", 0)

    def __init__(self, app, plugin_manager):
        self._app = app
        self._pm = plugin_manager

    # ── The core ──────────────────────────────────────────────────────────────

    def _core(self):
        return getattr(self._app, "core", None)

    def _service(self, name):
        core = self._core()
        return core.service(name) if core is not None else None

    def _present(self, device_id):
        """Is the device plugged in: the core's device registry, else what
        the application kept itself."""
        registry = self._service("devices")
        if registry is not None:
            return bool(registry.present.get(device_id))
        return bool(getattr(self._app, "_dev_present", {}).get(device_id))

    # ── i18n ──────────────────────────────────────────────────────────────────

    def T(self, key, **kwargs):
        """Translate a key using the app's current language."""
        return self._app.T(key, **kwargs)

    def register_translations(self, lang_dict):
        """Merge plugin translations into the app's language dict.
        lang_dict: {"en": {"my_key": "Label"}, "de": {"my_key": "Bezeichnung"}}
        """
        svc = getattr(getattr(self._app, "core", None), "service",
                      lambda n: None)("i18n")
        if svc is not None:
            # remembered and merged again after every language switch
            svc.register_plugin_translations(lang_dict)
            return
        code = self._app._lang_code
        if code in lang_dict:
            self._app._lang.update(lang_dict[code])

    # ── Config ────────────────────────────────────────────────────────────────

    @property
    def config_dir(self):
        """Base config directory (~/.config/mountain-time-sync/)."""
        return CONFIG_DIR

    def load_plugin_config(self, plugin_id):
        """Load JSON config from plugins/<id>/config.json. Returns dict or {}."""
        path = os.path.join(CONFIG_DIR, "plugins", plugin_id, "config.json")
        try:
            with open(path) as f:
                return json.load(f)
        except Exception:
            return {}

    def save_plugin_config(self, plugin_id, data):
        """Save JSON config to plugins/<id>/config.json."""
        pdir = os.path.join(CONFIG_DIR, "plugins", plugin_id)
        os.makedirs(pdir, exist_ok=True)
        with open(os.path.join(pdir, "config.json"), "w") as f:
            json.dump(data, f, indent=2)

    # ── GUI ───────────────────────────────────────────────────────────────────

    @property
    def panel_area(self):
        """The CTkFrame that holds all panels."""
        return self._app._panel_area

    def register_panel(self, plugin_id, label, panel_instance):
        """Register a plugin panel in the app's panel dict."""
        self._app._panels[plugin_id] = panel_instance

    def schedule(self, ms, callback):
        """Run `callback` once, `ms` milliseconds from now, on the interface's
        thread (the core's scheduler; under the CustomTkinter interface its
        main loop). Safe to call from any thread, also before the main loop
        runs. Returns a handle."""
        core = self._core()
        if core is None:
            return self._app.after(ms, callback)
        return core.scheduler.call_later(ms, callback)

    def schedule_repeat(self, ms, callback):
        """Repeating timer on the interface's thread. Returns cancel function
        (which also stops it from inside the callback)."""
        core = self._core()
        if core is None:
            cancel_id = [None]

            def _tk_loop():
                callback()
                cancel_id[0] = self._app.after(ms, _tk_loop)

            cancel_id[0] = self._app.after(ms, _tk_loop)
            return lambda: self._app.after_cancel(cancel_id[0])
        sched = core.scheduler
        state = {"handle": None, "cancelled": False}

        def _loop():
            if state["cancelled"]:
                return
            callback()
            if not state["cancelled"]:
                state["handle"] = sched.call_later(ms, _loop)

        def cancel():
            state["cancelled"] = True
            sched.cancel(state["handle"])

        state["handle"] = sched.call_later(ms, _loop)
        return cancel

    def refresh_page(self, plugin_id):
        """Your plugin's page in the window should be asked again: call it
        when something on it changed on your side (a value, a status, a new
        picture). Cheap; the window asks page() at most a few times a second
        and only while the page is open. Does nothing in the classic
        interface, which shows create_panel() instead (docs/PLUGINS.md,
        "Plugin pages")."""
        svc = self._service("plugins")
        if svc is not None and hasattr(svc, "refresh_page"):
            svc.refresh_page(plugin_id)

    # ── Device access ─────────────────────────────────────────────────────────

    def get_displaypad(self):
        """The DisplayPad screen (DisplayPadPanel) when the interface has one,
        else a DisplayPadView over the DisplayPad service, else None."""
        panel = getattr(self._app, "_displaypad_panel", None)
        if panel is not None:
            return panel
        svc = self._service("displaypad")
        return DisplayPadView(svc) if svc is not None else None

    def get_keyboard_panel(self):
        """Return the active keyboard panel instance (None without an
        interface, or before the keyboard's screen was opened)."""
        panels = getattr(self._app, "_panels", None) or {}
        return panels.get(getattr(self._app, "_kb_panel_id", None))

    def push_displaypad_image(self, key_index, pil_image):
        """Upload a PIL Image to a DisplayPad button (0-11). Thread-safe.
        The image will be resized to 102x102 and converted to BGR automatically.
        """
        svc = self._service("displaypad")
        if svc is not None:
            svc.push_plugin_image(key_index, pil_image)
            return
        dp = self.get_displaypad()
        if dp and hasattr(dp, "push_plugin_image"):
            dp.push_plugin_image(key_index, pil_image)

    def displaypad_area_size(self, keys):
        """(width, height) of the panel over a block of DisplayPad keys (a
        whole rectangle of the 6 x 2 grid, two keys or more, the gaps between
        them included), or None when the keys are not a block. Draw a picture
        of this size for push_displaypad_area (BaseCamp 4.1.0)."""
        from core.devices.displaypad import protocol
        rect = protocol.keys_rect(keys, protocol.AREA_BLEED)
        if rect is None or len(set(keys)) < 2:
            return None
        return (rect[2] - rect[0] + 1, rect[3] - rect[1] + 1)

    def displaypad_area_windows(self, keys):
        """Where the keys' windows are inside the picture for
        push_displaypad_area: [(x, y, w, h)], row by row, or None. Put text
        inside them; the gaps between keys are hidden (BaseCamp 4.1.0)."""
        from core.devices.displaypad import protocol
        if len(set(keys)) < 2:
            return None
        return protocol.area_windows(keys, protocol.AREA_BLEED)

    def push_displaypad_area(self, keys, pil_image):
        """One picture over a block of keys of the page on the pad, the gaps
        between them included: a cover over four keys, a clock over a row.
        Thread-safe, any size (cut to the block). True when it was taken;
        False for keys that are not a block, a pad turned by 90 or 270
        degrees, or no DisplayPad service. Keys under it keep their own
        pictures in the editor; on the pad the area covers them until the
        page changes or clear_displaypad_area (BaseCamp 4.1.0)."""
        svc = self._service("displaypad")
        if svc is None or not hasattr(svc, "push_area"):
            return False
        return bool(svc.push_area(list(keys), pil_image))

    def clear_displaypad_area(self, keys):
        """The block's keys show their own pictures again."""
        svc = self._service("displaypad")
        if svc is not None and hasattr(svc, "clear_area"):
            svc.clear_area(list(keys))

    def push_keyboard_dbutton_image(self, button, pil_image):
        """Put a picture on one of the Everest Max's D1-D4 keys (button 0-3).
        Thread-safe, returns at once: True if the picture was taken, False
        when there is no Everest Max or the button is not 0-3.

        Not for animation. The keys keep their pictures in the keyboard's
        flash: each new picture is an erase and a rewrite, takes 45 to 60
        seconds, and pauses Monitor Mode while it runs. A picture the key
        already shows is not written again, and only the latest picture per
        key is written, so push when the content changes (a new track), not
        on a timer.

        Works whether or not the Everest Max's screen was ever opened.
        """
        svc = self._service("everest_max")
        if svc is not None:
            if not self._present("everest_max"):
                return False
            return svc.push_dbutton_image(button, pil_image)
        panel = getattr(self._app, "_everest_panel", None)
        present = getattr(self._app, "_dev_present", {}).get("everest_max")
        if panel is None or not present or not hasattr(panel, "push_dbutton_image"):
            return False
        return panel.push_dbutton_image(button, pil_image)

    def get_displaypad_current_page(self):
        """Return the DisplayPad's currently active page number (0 = main
        page), or 0 if the DisplayPad isn't connected. Use this instead of
        assuming page 0 so widgets/actions assigned on a sub-page are found.
        """
        svc = self._service("displaypad")
        if svc is not None:
            return svc.model.current_page
        dp = self.get_displaypad()
        return getattr(dp, "_current_page", 0) if dp else 0

    def get_displaypad_actions(self, page=None):
        """Return the 12 button actions for a DisplayPad page. Defaults to
        whichever page is currently on screen, so a plugin's "which button
        am I assigned to" lookup works on sub-pages too, not just the main
        page.
        """
        from shared.config import _load_displaypad_actions
        if page is None:
            page = self.get_displaypad_current_page()
        return _load_displaypad_actions(page)

    # ── Virtual pads (optional; the DisplayPad calls above are unchanged) ────

    def get_vpad_keys(self, type_id):
        """The keys of virtual pads that show your action type now, as
        [{"pad": pad_id, "page": n, "key": k, "action": value}]; `action` is
        the key's value, as "action" in get_displaypad_actions() (from 4.0
        beta 4; older versions leave it out). Only the page a pad shows
        counts; empty when there are none (or no virtual pads)."""
        svc = self._service("vpads")
        if svc is None:
            return []
        try:
            return svc.vpad_keys(type_id)
        except Exception:
            return []

    def push_vpad_image(self, pad, key, pil_image):
        """Put a picture on a virtual pad's key (see get_vpad_keys). Thread-safe.
        Any size; shown scaled in the tile. At most 5 pictures a second per key
        reach the tile (the newest wins). True when the key is on the pad's
        shown page and carries a plugin's action type, else False."""
        svc = self._service("vpads")
        if svc is None:
            return False
        try:
            return bool(svc.push_frame(pad, key, pil_image))
        except Exception:
            return False

    # ── Action registration ───────────────────────────────────────────────────

    def register_action_type(self, type_id, label, handler, value_options=None,
                            form=None, legacy=False):
        """Register a new button action type.
        type_id: internal name (e.g. "led_notify")
        label:   display name (e.g. "LED Notification")
        handler: callable(action_value) — called in a daemon thread on button press
        value_options: optional callable() returning a list of suggested values
                       (strings, or (display_label, value) tuples). When provided,
                       the button-action editor renders an editable dropdown
                       prefilled with those values instead of a plain text entry.
                       Called each time the editor opens so it can reflect
                       live system state (e.g. mounted filesystems).
        form:    optional callable() returning a value-form spec (see
                 core/plugin_forms.py and docs/PLUGINS.md): linked dropdowns, a
                 slider, a colour field. The key's value becomes the JSON the
                 form builds. Answer from memory, never from the network.
        legacy:  True hides the type from the action menu except on a key that
                 already has it (the handler keeps running).
        A handler may raise core.plugins.KeyActionError(reason) or return a
        short string to say the key failed (the key flashes red).
        """
        self._pm._action_types[type_id] = {
            "label": label,
            "handler": handler,
            "owner": getattr(self._pm, "_loading_pid", None),
            "value_options": value_options,
            "form": form,
            "legacy": bool(legacy),
        }
