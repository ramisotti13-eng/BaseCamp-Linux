"""The tray's "Profile" submenus as plain data (no Qt), so a test can check them.

`profile_menus()` turns what `profiles.list` answers per device into one menu
model per device: a title and the entries to click, the active one checked.
`ui_web/qt_tray.py` draws the model, `ui_web/shell.py` fills it.
"""

#: Devices that have profiles, in the order of the menu.
PROFILE_DEVICES = ("everest_max", "makalu", "displaypad")

#: The device slot of devices.state that holds each profile device.
PRESENT_KEY = {"everest_max": "everest_max", "makalu": "makalu67", "displaypad": "displaypad"}

#: What the menu calls each device (product names).
DEVICE_NAMES = {"everest_max": "Everest Max", "makalu": "Makalu", "displaypad": "DisplayPad"}


def profile_menus(rows, names=None, template="{device} profile"):
    """[{"device", "title", "items": [(id, name, checked)]}] in menu order.

    rows      {device: {"profiles": [{"id", "name"}, ...], "active": id}};
              a device that is not there (not plugged in) is left out
    names     {device: shown name}; DEVICE_NAMES for a missing one
    template  the submenu's title, "{device}" is the name

    A device with fewer than two profiles has nothing to switch to and gets
    no submenu.
    """
    names = names or {}
    out = []
    for dev in PROFILE_DEVICES:
        row = (rows or {}).get(dev)
        if not isinstance(row, dict):
            continue
        profiles = [p for p in row.get("profiles") or () if isinstance(p, dict) and "id" in p]
        if len(profiles) < 2:
            continue
        name = names.get(dev) or DEVICE_NAMES[dev]
        out.append({"device": dev, "title": template.replace("{device}", name),
                    "items": [(p["id"], str(p.get("name") or p["id"]), p["id"] == row.get("active"))
                              for p in profiles]})
    return out


def scene_menu(rows, title="Scenes"):
    """The tray's "Scenes" submenu as data: {"title", "items": [(id, name)]}.

    rows   what `scenes.names` answers for "scenes": [{"id", "name"}, ...]
    None when there is no scene to apply (the menu is then left out).
    """
    items = [(r["id"], str(r.get("name") or r["id"])) for r in rows or ()
             if isinstance(r, dict) and r.get("id")]
    return {"title": title, "items": items} if items else None
