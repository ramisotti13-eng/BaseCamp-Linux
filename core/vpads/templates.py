"""Ready-made virtual pads: "New pad" can start from one of these.

A template is plain data. `build(template_id, scenes)` gives the pad it
makes: {"name", "rows", "cols", "pages": {"0": {"name", "keys": {"idx": key}}}}
with the same key shape as a pad.json (image, text, text_style, action), plus
`icon` (a name in core/vpads/template_icons/, a PNG that tools/make_pad_icons.py
draws) which the service turns into a picture file of the pad. A key's index
is row * 8 + col, like in every pad.

Texts are English here. `label` and `name_label` are keys of the language
files (tpl_*); the service translates with them when it can.

The result is a normal pad: nothing in it marks it as made from a template.
"""
import json
import os

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "template_icons")
MAX_SCENES = 8
PLACEHOLDER_SCENES = ("Scene 1", "Scene 2")
#: The profile keys of the PC RGB template: names to replace with the user's own
#: profiles of OpenRGB.
RGB_PLACEHOLDERS = ("Profile 1", "Profile 2")
#: The play_uri key of the Spotify template: not a valid address, on purpose.
#: The user edits it; until then the key flashes red and says what is wrong.
SPOTIFY_PLACEHOLDER = "spotify:playlist:<id>"
HA_URL = "http://homeassistant.local:8123/api/services/%s"
HA_HEADERS = "Authorization: Bearer <token>\nContent-Type: application/json"


def _k(label, text, action_type="none", action="", icon="", **extra):
    key = {"label": label, "text": text, "icon": icon,
           "action": {"type": action_type, "action": action}}
    key["action"].update(extra)
    return key


def _keypress(label, text, combo, icon):
    return _k(label, text, "keypress", combo, icon)


def _status(kind):
    return _k("", "", "status", kind)


def _spotify(label, text, icon, **value):
    from core import spotify_keys
    return _k(label, text, "spotify", spotify_keys.build(**value), icon)


def _rgb(label, text, icon, **value):
    from core.openrgb import keys
    return _k(label, text, "openrgb", keys.build(**value), icon)


def _http(label, text, service, icon, entity="light.<entity>"):
    value = json.dumps({"method": "POST", "url": HA_URL % service,
                        "body": json.dumps({"entity_id": entity}),
                        "headers": HA_HEADERS}, ensure_ascii=False)
    return _k(label, text, "http", value, icon)


def _at(row, col):
    return row * 8 + col


# ── The templates ──────────────────────────────────────────────────

def _media(_scenes):
    keys = {
        _at(0, 0): _keypress("tpl_prev", "Previous", "media_prev", "prev"),
        _at(0, 1): _keypress("tpl_play", "Play / Pause", "media_play", "play_pause"),
        _at(0, 2): _keypress("tpl_next", "Next", "media_next", "next"),
        _at(0, 3): _keypress("tpl_mute", "Mute", "volume_mute", "mute"),
        _at(1, 0): _keypress("tpl_vol_down", "Volume -", "volume_down", "vol_down"),
        _at(1, 1): _keypress("tpl_vol_up", "Volume +", "volume_up", "vol_up"),
        _at(1, 2): _status("mic_mute"),
        _at(1, 3): _status("speaker_mute"),
    }
    return {"rows": 2, "cols": 4, "pages": [("", keys)]}


def _obs(scenes):
    names = list(scenes or [])[:MAX_SCENES] or list(PLACEHOLDER_SCENES)
    keys = {}
    for i, name in enumerate(names):
        keys[_at(i // 4, i % 4)] = _k("", name, "obs", "scene:" + name, "scene")
    keys[_at(2, 0)] = _status("obs_record")
    keys[_at(2, 1)] = _status("obs_stream")
    return {"rows": 3, "cols": 4, "pages": [("", keys)]}


def _home_assistant(_scenes):
    main = {
        _at(0, 0): _http("tpl_ha_toggle", "Light toggle", "light/toggle", "bulb"),
        _at(0, 1): _http("tpl_ha_on", "Light on", "light/turn_on", "bulb_on"),
        _at(0, 2): _http("tpl_ha_off", "Light off", "light/turn_off", "bulb_off"),
        _at(0, 3): _http("tpl_ha_scene", "Scene", "scene/turn_on", "scene", "scene.<scene>"),
        _at(1, 3): _k("tpl_more", "More", "page", "", "", target="Switches"),
    }
    more = {
        _at(0, 0): _http("tpl_ha_switch", "Switch toggle", "switch/toggle", "bulb", "switch.<entity>"),
        _at(0, 1): _http("tpl_ha_fan", "Fan toggle", "fan/toggle", "bulb", "fan.<entity>"),
        _at(0, 2): _http("tpl_ha_cover", "Cover toggle", "cover/toggle", "bulb", "cover.<entity>"),
        _at(0, 3): _http("tpl_ha_script", "Run script", "script/turn_on", "scene", "script.<script>"),
        _at(1, 3): _k("tpl_back", "Back", "page", "", "", target="Lights"),
    }
    return {"rows": 2, "cols": 4, "pages": [("tpl_page_lights|Lights", main),
                                            ("tpl_page_switches|Switches", more)]}


def _timers(_scenes):
    keys = {
        _at(0, 0): _k("", "", "timer", "300,sound"),
        _at(0, 1): _k("", "", "timer", "1500,sound"),
        _at(0, 2): _k("", "", "stopwatch", ""),
        _at(0, 3): _k("", "", "counter", "1,0"),
    }
    return {"rows": 1, "cols": 4, "pages": [("", keys)]}


def _streaming(scenes):
    scene = (list(scenes or []) or [PLACEHOLDER_SCENES[0]])[0]
    keys = {
        _at(0, 0): _status("mic_mute"),
        _at(0, 1): _status("obs_record"),
        _at(0, 2): _status("obs_stream"),
        _at(1, 0): _k("", scene, "obs", "scene:" + scene, "scene"),
        _at(1, 1): _k("", "", "timer", "600,sound"),
        _at(1, 2): _k("tpl_brb", "Be right back", "text", "Be right back", "text"),
    }
    return {"rows": 2, "cols": 4, "pages": [("", keys)]}


def _spotify_pad(_scenes):
    keys = {
        _at(0, 0): _spotify("tpl_sp_prev", "Previous", "spotify_prev", op="previous"),
        _at(0, 1): _spotify("tpl_sp_play", "Play / Pause", "spotify_play_pause", op="play_pause"),
        _at(0, 2): _spotify("tpl_sp_next", "Next", "spotify_next", op="next"),
        _at(0, 3): _spotify("", "", "", op="song_info"),
        _at(1, 0): _spotify("tpl_sp_vol_down", "Volume -", "spotify_vol_down", op="volume_down", step=5),
        _at(1, 1): _spotify("tpl_sp_vol_up", "Volume +", "spotify_vol_up", op="volume_up", step=5),
        _at(1, 2): _spotify("tpl_sp_mute", "Mute", "spotify_mute", op="volume_mute"),
        _at(1, 3): _spotify("tpl_sp_uri", "Playlist", "spotify_play_uri", op="play_uri", uri=SPOTIFY_PLACEHOLDER),
    }
    return {"rows": 2, "cols": 4, "pages": [("", keys)]}


def _pc_rgb(_scenes):
    p1, p2 = RGB_PLACEHOLDERS
    keys = {
        _at(0, 0): _rgb("tpl_rgb_p1", "Profile 1", "rgb_profile", op="load_profile", profile=p1),
        _at(0, 1): _rgb("tpl_rgb_p2", "Profile 2", "rgb_profile", op="load_profile", profile=p2),
        _at(0, 2): _rgb("tpl_rgb_off", "All off", "rgb_off", op="off", target="all"),
        _at(0, 3): _rgb("tpl_rgb_on", "All on", "rgb_on", op="on", target="all"),
        _at(1, 0): _rgb("tpl_rgb_red", "Red", "rgb_red", op="set_color", color="#ff0000", target="all"),
        _at(1, 1): _rgb("tpl_rgb_green", "Green", "rgb_green", op="set_color", color="#00ff00", target="all"),
        _at(1, 2): _rgb("tpl_rgb_blue", "Blue", "rgb_blue", op="set_color", color="#0000ff", target="all"),
        _at(1, 3): _rgb("tpl_rgb_white", "White", "rgb_white", op="set_color", color="#ffffff", target="all"),
    }
    return {"rows": 2, "cols": 4, "pages": [("", keys)]}


#: id -> (name, name label, description, description label, builder), in the order shown.
TEMPLATES = {
    "media": ("Media", "tpl_media", "Play, skip, volume and mute keys, with mic and speaker mute.",
              "tpl_media_desc", _media),
    "obs": ("OBS", "tpl_obs", "A key for each OBS scene, and record and stream status.",
            "tpl_obs_desc", _obs),
    "homeassistant": ("Home Assistant example", "tpl_ha",
                      "Keys that call Home Assistant. Fill in your address, token and entities.",
                      "tpl_ha_desc", _home_assistant),
    "timers": ("Timers", "tpl_timers", "A 5 minute timer, a 25 minute timer, a stopwatch and a counter.",
               "tpl_timers_desc", _timers),
    "streaming": ("Streaming", "tpl_streaming", "Mic mute, record and stream status, a scene, a timer and a text.",
                  "tpl_streaming_desc", _streaming),
    "spotify": ("Spotify", "tpl_spotify",
                "Play, skip, song info, volume and one playlist key for the Spotify app.",
                "tpl_spotify_desc", _spotify_pad),
    "pc_rgb": ("PC-RGB", "tpl_pc_rgb",
               "Two profile keys, all off and on, and a few colors for the PC lighting (OpenRGB).",
               "tpl_pc_rgb_desc", _pc_rgb),
}


#: Templates that are one optional feature (core/features.py): not offered
#: while it is off. In the other templates a key of a switched-off feature's
#: type is left out.
TEMPLATE_FEATURES = {"homeassistant": "net_keys", "timers": "timer_keys",
                     "spotify": "spotify", "pc_rgb": "openrgb"}


def ids():
    return list(TEMPLATES)


def info(template_id):
    """(name, name label, description, description label) of a template."""
    name, name_label, desc, desc_label, _ = TEMPLATES[template_id]
    return name, name_label, desc, desc_label


def build(template_id, scenes=None):
    """The pad a template makes: {"rows", "cols", "pages": [(name, label, keys)]}.
    KeyError for an unknown id. `scenes` are the names of OBS's scenes (the OBS
    and Streaming templates use them; placeholders when there are none)."""
    spec = TEMPLATES[template_id][4](scenes)
    pages = []
    for name, keys in spec["pages"]:
        label, _, plain = name.partition("|")
        if not plain:
            label, plain = "", name or "Main"
        pages.append((plain, label, keys))
    return {"rows": spec["rows"], "cols": spec["cols"], "pages": pages}


def icon_path(name):
    return os.path.join(ICON_DIR, name + ".png")
