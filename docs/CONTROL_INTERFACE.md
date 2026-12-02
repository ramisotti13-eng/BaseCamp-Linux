# Control Interface & Action Chains

This covers driving BaseCamp from outside the GUI, chaining several actions onto
one key, switching pages and redefining keys (GitHub issues **#16**, **#17**,
**#18**, **#20** and **#63**).

## Callable interface (#20)

While the GUI is running it hosts a small **Unix-domain socket** server. Any
program can connect and send one line of JSON to drive the keyboard or the
DisplayPad, e.g. turn the board red when an appointment approaches, push an icon
to a DisplayPad key when an email arrives, or flip the pad to a page of snippets
when your editor starts.

- **Socket path:** `$XDG_RUNTIME_DIR/basecamp-control.sock`
  (falls back to `/tmp/basecamp-control-<uid>.sock`).
- **Protocol:** one JSON object per line in, one JSON reply line out
  (`{"ok": true, ...}` or `{"ok": false, "error": "..."}`).
- The GUI does not have to be visible. Minimized to tray works the same.

### From the command line

```sh
# Health check
basecamp --ctl '{"cmd":"ping"}'

# Set the Everest 60 side ring to red
basecamp --ctl '{"cmd":"rgb","device":"everest60","args":["side-static","255","0","0"]}'

# Switch the GUI to the DisplayPad tab
basecamp --ctl '{"cmd":"page","page":"displaypad"}'

# Switch the DisplayPad itself to one of your key pages
basecamp --ctl '{"cmd":"dp_page","page":"Editor"}'

# Push an image to Everest Max macro key D3 (button index 2)
basecamp --ctl '{"cmd":"image","device":"everest_max","button":2,"path":"/home/me/icon.png"}'

# Redefine Everest Max key D1 to launch a terminal
basecamp --ctl '{"cmd":"set_key","button":0,"type":"shell","action":"kitty"}'

# Discover tabs, connected devices, DisplayPad pages and the page it is on
basecamp --ctl '{"cmd":"list"}'
```

(`basecamp` = the AppImage / installed launcher. With a source checkout use
`python gui.py --ctl '<json>'`.) The reply is printed to stdout and the exit
code is 0 on `"ok": true`, 1 otherwise, so shell scripts can just test `$?`.

### From any language

Connect to the socket, send a JSON line, read a JSON line. Python:

```python
from shared.ipc import send_command
send_command({"cmd": "rgb", "device": "everest60",
              "args": ["side-static", "0", "255", "0"]})
```

### Commands

| cmd       | fields                                              | effect |
|-----------|-----------------------------------------------------|--------|
| `ping`    | none                                                | health / version |
| `show`    | none                                                | bring the window to the front, also out of the tray |
| `quit`    | none                                                | quit the application, as its Quit entry does (new in 4.0) |
| `list`    | none                                                | GUI tabs, active tab, device presence, DisplayPad pages + current page |
| `page`    | `page`                                              | switch GUI tab (`everest_max`, `everest60`, `makalu67`, `displaypad`, `obs`, `macros`, `plugins`, `settings`, plugin ids) |
| `dp_page` | `page`, `hints` (default `true`)                    | switch the DisplayPad's active key page, by name, by id, or `"prev"`; `"hints": false` keeps the page's box down |
| `rgb`     | `device`, `args[]`                                  | run the device's `rgb …` verb |
| `run`     | `device`, `args[]`                                  | run any device-controller verb (e.g. `["upload","2","/p.png"]`) |
| `image`   | `device`, `button`, `path`                          | upload an image to a key |
| `set_key` | `button` (0-3), `type`, `action`                    | redefine an Everest Max macro key |
| `<service>.<command>` | the command's own fields                | any command of the application's core, see below (new in 4.0) |

`page` and `dp_page` are different things: `page` decides which panel the GUI
shows, `dp_page` decides which twelve keys the physical pad shows.

`device` defaults to the keyboard the application shows (the Everest 60 when
one is plugged in, else the Everest Max). An id other than `everest60` and
`makalu67` means the Everest Max, as it always has.

Fields a 3.x command does not use are ignored, and the command name is not case
sensitive. An unknown command replies `{"ok": false, "error": "unknown cmd 'x'"}`,
a line that is not JSON `{"ok": false, "error": "bad request: …"}`.

### The Everest Max and Monitor Mode

Monitor Mode holds the Everest Max's USB interface for as long as it runs, and
the keyboard takes one claim at a time. Since 4.0, `rgb`, `run` and `image` for
the Everest Max go through the application's Everest Max service: Monitor Mode
is paused, the command runs with the keyboard to itself, and Monitor Mode comes
back afterwards if it was on. Commands queue behind whatever the keyboard is
doing (an upload from the screen, a plugin's D-key picture) instead of failing
with "Failed to claim interface", which is what they did while Monitor Mode ran.

- The reply comes when the command has run, so it can take longer than it did:
  the wait for Monitor Mode to let go, plus the command.
- An upload (`image`, or `run` with `upload` / `upload-main`) rewrites flash and
  takes 45 to 60 seconds. It is given 180 seconds; the old limit of 30 killed it
  half way. Before it claims the keyboard it waits the same moment the upload
  from the screen waits (2.5 s right after Monitor Mode let go, else 0.5 s).
- `basecamp --ctl` waits up to 200 seconds for `image` and `run`, 40 for the
  others. A script of your own should allow for that as well
  (`send_command(obj, timeout=200)`).
- The Everest 60 and the Makalu have no Monitor Mode; their commands run as
  before.

### Service commands (4.0)

Everything the application's core can do is a command named
`<service>.<command>`, the same ones the interface itself uses, and the socket
takes them too. A few:

| cmd | fields | reply |
|-----|--------|-------|
| `devices.state` | none | `present`, `denied` (nodes the udev rule does not open), `keyboard_id` |
| `displaypad.status` | none | `present`, `ready`, `busy`, `page`, `prev_page`, `settings` |
| `displaypad.list_pages` | none | `pages: [{id, name}]`, `current` |
| `displaypad.switch_page` | `page`, `hints` | like `dp_page`, but waits until the switch has been made |
| `displaypad.press_key` | `key` (0-11) | runs what the key on the page on the pad does |
| `displaypad.keys` | `page` (optional) | `page`, `keys: [{idx, image, shown, action, state, states, running, text, hint}]` (`shown`: the picture on the pad, the picture of the state the key is in; `state`: the state it is in; `states`: how many states it has, 0 for none; `running`: a step list of the key runs now) |
| `displaypad.set_action` | `key`, `type`, `action`, `page`, `target`, `double`, `extra`, `hint`, `hold`, `release`, `repeat`, `toggle`, `states`, `run`, `menu` | one key's action (and its hint for the page box). `extra` is the step list after the key's own action, `run` its options and `states` the states of the key, see "Step lists and states" below. `toggle` {type, action, image?} is the 4.1.2 form of two states (`false` removes it): it is read as `states [{}, {...}]` and saved as `states`. Refused with a `code`: `bad_step`, `too_many_steps`, `bad_delay`, `page_not_last`, `bad_states`, `bad_state_type`, `states_with_live` |
| `displaypad.set_state` | `key`, `state` (a number or `"next"`), `page` (optional) | `page`, `key`, `state`, `count`: puts a key with states in that state (its picture follows). Refused with a `code`: `no_states`, `bad_state` |
| `displaypad.close_menu` | none | `closed`: closes the open pop-up menu (reason `key`) |
| `displaypad.menu_templates` | none | `templates: [{id, label, available, menu}]` (ids `pc_info`, `media`, `outputs`, `obs`): menus the editor starts from; a template without anything to offer (no sound outputs, OBS not connected) is `available: false` |
| `displaypad.set_image` | `key` (or `idx`), `path` (none: take the picture away), `page` | `page`, `key`, `image`: a key's picture from a file, any page |
| `displaypad.action_types` | none | `types: [{id, label_key, label, kind, options, ...}]`, `secondary`, `double`: what a key can do, for an editor |
| `bugreport.preview` | none | `files: [{name, size, kind, note}]`, `total`: what a bug report zip holds (report.txt, logs, cleaned settings) |
| `bugreport.save` | `path` | `files`, `bytes`, `path`: writes the zip; private values are "<hidden>" (remote tokens and devices, shell/app/text actions, macro texts, URLs, headers, passwords), home is `~`, user and host name replaced |
| `bugreport.send_options` | none | `mail` (only when `core/report_contact.REPORT_EMAIL` is set), `address`, `issue_url`, `folder`. PC only |
| `bugreport.send_mail` | none | `via` ("xdg-email" or "mailto"), `path`, `folder`, `address`: saves the zip in `CONFIG_DIR/reports/` and opens the mail program with `xdg-email --subject S --body B --attach ZIP ADDRESS`; when that fails a `mailto:` link and the folder are opened (`attach_by_hand`). Nothing is sent by the app. PC only |
| `bugreport.send_github` | none | `url`, `path`, `folder`: saves the zip, opens issue #115 and the folder. PC only |
| `makalu.max_probe` | `wait` | `started`: reads the Makalu Max out (read only, about 30 s, #115) on a thread; the service lets go of the mouse first and takes it back afterwards. Events `makalu.max_probe {state: running\|done\|error, stage, pct, name, code, message}`. Refused: `not_max`, `busy`. PC only |
| `makalu.max_probe_state` | none | `available` (a Makalu Max is connected), `hidden`, `running`, `state`, `stage`, `pct`, `last: {name, path, size, created}`. PC only |
| `makalu.max_probe_preview` | none | `name` ("makalu-max-probe.txt"), `file`, `text`: the newest read-out as the bug report holds it. PC only |
| `makalu.max_probe_hide` | `hidden` | the state: hides (or shows) the box on the Makalu page. PC only |
| `backup.make` | `path` | `files`, `bytes`, `path`: writes one zip of the whole configuration folder (manifest.json and config/...: profiles, pads, pictures, macros, plugins; not logs/, remote_uploads/, the remote pairing files or symlinks). PC only |
| `backup.inspect` | `path` | `files`, `bytes`, `app_version`, `date`, `plugin_code`, `ignored`, `auto_backup`: checks a backup zip strictly and says what a restore would do; changes nothing. PC only |
| `backup.restore` | `path` | `files`, `auto_backup`, `ignored`, `restarting`: checks the zip, stops the services (when the app can restart itself), saves the current state as `<name>-before-restore-<date>.zip` beside the zip, replaces the configuration, keeps the remote pairing, logs and uploads, restarts the application a moment after the reply. Refused (nothing changed): absolute or `..` paths, symlinks, duplicates, size or count over the limits (20000 files, 256 MB a file, 2 GB in all), no or wrong manifest. PC only |
| `i18n.strings` | `code` (optional) | `code`, `strings`: the language's texts, plugins' included |
| `control.ping` | none | like `ping` |
| `everest_max.status` | none | Monitor Mode, clock, main display mode, D-keys, lighting |
| `everest_max.start_monitor` / `stop_monitor` | none | Monitor Mode on or off |
| `everest_max.keybindings` | none | `keys: {<key number>: {function, value, mods?, fkey?, in_keyboard?}}`, `dkeys`, `listener: {state, needed}`, `free_fkeys` |
| `everest_max.set_keybinding` | `key` (the key's SDK number, e.g. 126 Pause), `function`, `value`, `mods` | binds a key like the key binding screen (`function` "default" sets it back); written to the keyboard at once (job `keymap`); refuses a 13th key for the app with `code: no_free_fkey` |
| `everest_max.key_functions` | none | the functions and their choices |
| `everest_max.set_dkey_text` | `button` (0-3), `text` ({text, pos, font, size_pt, bold, italic, underline, color} or null) | text over D1-D4's picture, written with it |
| `profiles.list` | `device` (`everest_max`, `makalu`, `displaypad`) | `profiles: [{id, name, picture_url, program, program_mode, game_mode}]` (`program_mode`: `run` while the program runs, `focus` while its window has the focus), `active`, `limit` |
| `profiles.activate` | `device`, `id` or `name` | switches like the Profile page (`profiles.activated` event); the device follows, the Everest Max's pictures in the background |
| `profiles.create` / `duplicate` / `rename` / `delete` / `reset` | `device`, `id`, `name` | the Profile page's actions |
| `profiles.set_program` / `set_picture` | `device`, `id`, `path` (none: remove); `set_program` also `mode` (`run` or `focus`; left as it is when not given; code `bad_mode`) | program trigger and its mode (`{id, program, program_mode}`), and picture. A `focus` rule is followed only while the feature `profile_focus` is on (core/platform/focus_watch.py); a change of the focus counts after 400 ms |
| `profiles.set_game_mode` | `device`, `id`, `options` `{lock_super, dnd, scene}` (all off: remove) | game mode extras of a profile (`game_mode.*` below) |
| `profiles.export` / `import` | `device`, `id`, `path` | a `.bcprofile` file; `import` also takes a 3.x profile folder. From a phone both need the shell box (a profile holds commands, headers, passwords and its program as they are) |
| `macros.names` | none | `names: {id: name}` |
| `macros.toggle` | `macro_id` | start a macro, or stop a toggle run |
| `obs.execute` | `type` (`scene`, `record`, `stream`), `scene` | an OBS action |
| `obs.connect` | `host`, `port`, `password` (each optional) | connects with them over the saved settings. Without `password` the saved one is used only when host and port stay the same; for another OBS it is empty (type it again) |
| `macros.export_file` | `macro_id`, `path` | writes one macro as JSON (its steps as they are). From a phone only with the shell box |

Virtual pads and remote access (4.0):

| cmd | fields | reply |
|-----|--------|-------|
| `vpads.list` | none | `pads: [{id, name, rows, cols, pages, ...}]` (without the keys) |
| `vpads.templates` | none | `templates: [{id, name, description, rows, cols, pages, keys}]`, the ready-made pads (media, obs, homeassistant, timers, streaming); `keys` is the first page as a preview, pictures as data URLs, texts in the PC's language |
| `vpads.create` | `name`, `rows` (1-6, default 3), `cols` (1-8, default 4), `template` (optional, an id from `vpads.templates`) | `pad`. With a template the grid comes from it, and an empty `name` gives the template's name. An unknown id is an error |
| `vpads.rename` / `delete` | `pad`, `name` | a pad's name; or remove it |
| `vpads.reorder` | `ids` | `ids`: the pads in the order given (kept in `order.json` next to the pad folders; unknown or doubled ids are dropped, pads left out follow in their old order). `vpads.list` returns that order; event `vpads.changed {pad: "", what: "list"}` |
| `vpads.set_grid` | `pad`, `rows`, `cols` | the grid size |
| `vpads.keys` | `pad`, `page` (optional, default the current one) | the pad with that page's keys (a key with states also has `state`, `states` (the count) and `shown`, the picture of its state) |
| `vpads.set_key` | `pad`, `key`, `page`, `image`, `text`, `text_style`, `action` | sets what is given of one key (`action` is an object with a `type`, as `displaypad.set_action`; `text_style` keeps only `font` (a known family), `pos`, `color` (white, black or #rrggbb), `size_pt` (6 to 18), `bold`, `italic`, `underline`). `action` may carry `actions` (the step list), `run` and `states`, see "Step lists and states"; the pictures of states are copied into the pad's folder; refused with the codes of `displaypad.set_action` |
| `vpads.set_state` | `pad`, `key`, `state` (a number or `"next"`), `page` (optional) | `pad`, `key`, `state`, `count`; refused with `no_states` or `bad_state` |
| `vpads.clear_key` | `pad`, `key`, `page` | empties a key |
| `vpads.press` | `pad`, `key` | runs the key's action (chains and double press as on the DisplayPad) |
| `vpads.switch_page` | `pad`, `page` | makes a page the current one |
| `vpads.create_page` / `rename_page` / `delete_page` | `pad`, `page`, `name` | the page actions |
| `vpads.export_pad` | `pad`, `path`, `with_commands` (boolean, default true) | `path`, `pictures`, `skipped`, `commands`, `stripped`: writes the pad as a `.bcpad` zip (manifest.json, pad.json, pictures/, a status key's on/off pictures included); a picture that is gone or unusable is left out (`skipped`). With `with_commands` false the keys with a command become none (`stripped` says how many). HTTP and MQTT secrets are never written (also not in a set_key action). class `pads`: on a phone the path is a download slot, and without the shell box the server sets `with_commands` false (a phone asking for true is refused) |
| `vpads.import_inspect` | `path` | `name`, `rows`, `cols`, `pages`, `keys`, `pictures`, `commands`, `app_version`: checks a `.bcpad` strictly and says what it holds; writes nothing. `commands` is the number of keys that carry a shell, app or plugin command (also in a chain, a double press or a set_key action) |
| `vpads.import_pad` | `path`, `with_commands` (boolean, default false) | `pad`, `name`, `commands`, `stripped`: imports as a new pad (new id, name made unique: "Name (2)"). Without `with_commands` those keys keep picture and text and their action becomes none. Refused (nothing written): absolute or `..` paths, backslashes, symlinks, duplicates, unknown files, over 300 entries, 200 pictures, 8 MB a picture, 64 MB in all, a picture Pillow cannot open or over 4096 x 4096 (GIF over 300 frames), a pad.json the model refuses (grid over 6 x 8, over 64 pages, key outside 0..47, wrong types), a key picture outside the file. A status key's on/off picture outside the file is dropped (the key stays). Pictures are re-encoded (GIF stays GIF). A phone without the shell box may not send `with_commands` other than false (`policy.check_import_commands`) |
| `remote.settings` | none | `enabled`, `port`, `allow_shell`, `allow_locked`, `allow_menu`, `lock_watching`, `server_error` |
| `remote.set_settings` | `enabled`, `port`, `allow_shell`, `allow_locked`, `allow_menu` (each optional) | changes what is given; the server follows |
| `remote.pair` | none | a one-time code (valid 2 minutes) and the addresses a phone opens with it |
| `remote.devices` | none | `devices`: the paired phones |
| `remote.rename_device` / `remove_device` | `id`, `name` | rename a phone; or unpair it (it goes back to the pairing page) |

Phones (the remote server, `ui_web/remote_server.py`, on the LAN while
remote access is on) never use this socket. They call the same commands over
HTTP, but only those `core/remote/policy.py` allows: every command is in one
class, `pads` (every paired phone: the DisplayPad, the virtual pads and what
their screens need), `menu` (only with `allow_menu`, the box "Phones may use
the whole menu") or `pc_only` (updates, the plugin installer, `remote.*` but
`remote.whoami`, the factory reset, the interface switch, backups, the window
and the 3.x names above); a command in no class is `pc_only`. A file a phone
names must be its own upload or download slot (or, for a picture, one of the
DisplayPad library or a key). While the PC is locked a phone's changes are
refused (`allow_locked` lets them through). Without `allow_shell` a phone
cannot export a macro or a profile, and a virtual pad comes without its
commands. The server serves 32 connections at once, at most 8 from one
address; until a connection has shown a paired cookie its request line and
headers must be in within 10 s. The routes:

| route | what |
|-------|------|
| `GET /`, `/pair` | the pressing page (`remote.html`) |
| `GET /app` | the whole interface (`index.html`) for a paired phone; else a redirect to `/` |
| `POST /api/call` | `{"cmd", "params"}`, checked as above; `remote.whoami` answers `{device, rights: "pads" \| "menu", allow_shell}` |
| `GET /api/events` | server-sent events: with `pads` the `displaypad.*`, `vpads.*`, `devices.*`, `i18n.*`, `icon_packs.*` topics, with `menu` every topic but `remote.*` |
| `GET /api/image?path=&size=` | a picture the phone may see |
| `POST /api/upload?kind=&name=` | the file as `application/octet-stream`, at most 20 MB; `kind` is `image` or `gif` (any phone), `profile`, `pad` or `json` (with `menu`); pictures are re-encoded (a GIF at most 300 frames and 120 M pixels in all); answers `{path}`, the phone's own file (kept 24 hours, 200 MB per phone) |
| `POST /api/save` | `{name}` -> `{path, url}`: a path an export may write, and its one-time link |
| `GET /api/download/<token>` | that file, once, to the same phone, within 2 minutes |

Network actions (4.0). Two key action types, `http` and `mqtt`, work on
DisplayPad keys and virtual pad keys, also in an "also on press" chain and as
a double press. The key's `action` is a JSON text:

- `http`: `{"method": "GET|POST|PUT|DELETE", "url": "http(s)://...", "body": "", "headers": "Name: value\nName2: value"}`.
  Timeout 5 s, on a thread of its own. A JSON body (it starts with `{` or `[`)
  gets `Content-Type: application/json` unless the headers set one. An error
  status (400 and up) or no answer is a failure.
- `mqtt`: `{"host": "", "port": 1883, "user": "", "password": "", "topic": "", "payload": "", "retain": false}`.
  MQTT 3.1.1, QoS 0, no TLS, 5 s. A refused login or no answer is a failure.

A failure flashes the key red: the DisplayPad shows a red tile for 0.7 s and
publishes `displaypad.key_error {idx}`; a virtual pad publishes
`vpads.key_error {pad, key}` (the tile flashes in the web interface).
These types are not shell types: a phone may set them. The headers and the
password are secret: a phone gets them as `"<hidden>"` unless the shell box
is ticked, and a phone that sends `"<hidden>"` back keeps the stored value
while the destination stays (HTTP: scheme, host and port; MQTT: host, port
and user); for another address the secret becomes empty (a new real value
replaces it). A shared `.bcpad` carries neither.

Macro steps (4.0). The macro step types `http` and `mqtt` (in
`macros.step_types`) take the same JSON in the step's `value`:
`{"type": "http", "value": "{\"method\": \"POST\", \"url\": \"...\"}", "delay": 0, "wait": false}`.
`wait` (only for these two types, default false) makes the step wait for the
answer, at most 5 s; without it the macro goes on at once. A failure is only
logged. Secrets work as for keys: `macros.list`, `macros.get` and the create
and update replies show headers and the MQTT password as `"<hidden>"` to a
phone unless the shell box is ticked; `"<hidden>"` sent back in
`macros.create` or `macros.update` keeps the stored secret. `macros.export_file`
writes them empty.

Switch profile (4.0). The key action type `profile` (also a macro step type,
and in `displaypad.action_types`) has the value
`{"device": "displaypad", "profile": "3fa9c1"}`. `device` is `everest_max`,
`makalu` or `displaypad`; `profile` is a profile id from `profiles.list`, or
`"@next"` / `"@previous"` (the next or previous one in that list, wrapping
round). A press does what `profiles.activate` does, on a thread of its own. A
profile that no longer exists, or a device without profiles, does nothing: the
key flashes red (`displaypad.key_error`, `vpads.key_error`); in a macro the
failure is printed and the macro goes on. A macro step waits for the switch to
finish. It is not a shell type, so a phone may set it; the value holds no
secret. Reading the choices needs `profiles.list`, which a phone with only pad
rights cannot call (its editor then offers next, previous and the stored profile).

They reply `{"ok": true, ...}` with what the command returns, or
`{"ok": false, "error": "..."}` when the command refuses (an unknown key, a page
that does not exist) or is given a field it does not take. They are not part of
the 3.x interface and may still change during 4.x; the 3.x commands above stay
as they are.

`show`, `page` and `quit` ask the interface: the core publishes `ui.show`,
`ui.page` and `ui.quit`, and the window does it. A core running without an
interface has no screens, so `list` names none and `page` knows none.

`show` is what the application sends to itself: starting it while it is already
running hands over to the instance that is there and exits, rather than running
a second one that would fight it for the USB devices. It is a normal command,
so a script or a shortcut can raise the window the same way.

### Switching DisplayPad pages from a script (#63)

`dp_page` takes the page **name** you gave the page in the app, the same name
buttons, chain steps and timeouts point at:

```sh
basecamp --ctl '{"cmd":"dp_page","page":"Editor"}'
{"ok": true, "page": 2, "name": "Editor", "changed": true}
```

- `"prev"` goes back to the page you came from, exactly like the `Previous page`
  timeout target.
- A raw page id (`{"cmd":"dp_page","page":2}`) also works. A page name always
  wins, over the `"prev"` keyword as well as over an id, so a page you named
  "prev" or "3" stays reachable.
- A switch from a script is somebody switching pages, so the page's box with
  its note and key hints comes up, as it does for a page key on the pad.
  `"hints": false` switches without it.
- `changed: false` means the pad was already on that page and nothing was done.
  Re-sending the same page is not an error, so a script that fires on every
  window focus does not have to track state.
- An unknown name is rejected and the reply lists the names that do exist:
  `{"ok": false, "error": "dp_page: no page named 'Edtior'", "pages": ["Main", "Editor", "OBS"]}`
- The switch is queued onto the GUI thread and, like a page action on a key,
  waits for a running upload or GIF animation to finish first. `ok` means
  accepted, not "already on screen". Discover the outcome with `list` if you
  need it.

Wrap an application so the pad follows it:

```sh
#!/bin/sh
# ~/bin/code-with-pad
basecamp --ctl '{"cmd":"dp_page","page":"Editor"}'
code --wait "$@"
basecamp --ctl '{"cmd":"dp_page","page":"prev"}'
```

To find the page names a script can use:

```sh
basecamp --ctl '{"cmd":"list"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["displaypad"])'
{'pages': {'0': 'Main', '1': 'Media', '2': 'Editor'}, 'current': 0}
```

## Action chains, multiple actions per key (#17)

A key can run several actions in sequence. Each button's stored action dict may
carry an `actions` list of extra `{ "type": ..., "action": ... }` steps that run
in order right after the primary action, e.g. launch a command **and** switch to
a page:

```json
{
  "type": "shell", "action": "obs --startrecording",
  "actions": [ { "type": "page", "action": "displaypad" } ]
}
```

This is honoured by both dispatchers, the in-process DisplayPad handler and the
Everest Max action daemon. Since 4.2 the chain is a step list: each step may
wait first, see "Step lists and states" below.

## Step lists and states

**Steps with pauses.** A key runs its own action (step 0, no pause), then the
steps of its `actions` list in order. A step is `{type, action, target?, delay_ms?}`;
`delay_ms` (0 to 60000, stored only when above 0) is the pause before that step.
The pauses run on the core scheduler, so nothing blocks. At most 19 steps follow
the key's own action (20 in all); steps of type `none` are dropped; a `page`
step may only be the last one (a command that breaks one of these is refused, a
file from before 4.2 may hold anything and runs as written). A key without any
pause runs all its steps at once, as it always did.

`run` holds the options, stored only when not the default: `again` is `"ignore"`
(default, a press while the list runs does nothing) or `"restart"` (the running
list stops and starts again); `on_error` is `"go_on"` (default) or `"stop"` (a
step that fails stops the rest; the key flashes red either way). A page switch,
editing or clearing the key stops its running list.

```json
{
  "type": "shell", "action": "obs-cli scene Starting",
  "actions": [
    {"type": "obs", "action": "scene:Live", "delay_ms": 2000},
    {"type": "keypress", "action": "ctrl+m", "delay_ms": 500},
    {"type": "page", "action": "Stream", "target": "Stream"}
  ],
  "run": {"again": "restart", "on_error": "stop"}
}
```

**States.** A key with `states` (2 to 8, all of them in the list) has several
states. `states[0]` holds only `{"name"?}`: state 0 is the key's own `type`,
`action`, `actions` and picture. `states[n]` (n of 1 and more) is `{type, action,
actions?, target?, image?, name?}` and `image` is shown while the key is in that
state (the key's own picture when it has none). `state` is the one the key is in
(stored only when not 0). A press runs the steps of that state and moves on to
the next, after the last back to 0. A live type (`clock pc_info timer stopwatch
counter status`) and `popup` may not be a state or have states; a key with
states has no `double`, `hold`, `release` or `repeat`. An old `toggle` key
(4.1.2) is read as two states and written as `states` and `state` only when its
key is saved. The `set_state` action type (value JSON `{"page"?, "key"?, "state":
N | "next"}`; page and key default to the current page and the pressed key)
puts another key in a state, for scripts and other keys.

Virtual pads use the same shapes (`vpads.set_key`'s `action`, `vpads.set_state`) and publish
`vpads.key_state {pad, page, key, state, count}` and `vpads.key_progress {pad, page, key, fraction, active, source}`.
`macropad.set_action` takes `steps` (the list after the key's own action, `null` keeps the
stored one) and `run`; the MacroPad has no states.

Events: `displaypad.key_state {page, idx, state, count}` when a key with states
moved; `displaypad.key_progress {page, idx, fraction, active, source}`: the one
progress ring of a key, for a running step list (`source` "steps") and for a
playing sound (`source` "sound") alike. `active` false = no ring (`fraction`
null); `fraction` 0.0 to 1.0, or null with `active` true for a sound of unknown
length (the whole ring). While a sound plays on a key its ring wins over the
step list's; the list's ring is back when the sound ends. The pad draws the ring
on the key; the views draw it themselves from the event.

## Pop-up menu keys

A key of type `popup` (in the editor: "Menu") opens up to 11 items on the keys around it, on
the same page. Its `menu` object:

```json
{"type": "popup", "action": "",
 "menu": {"items": [{"type": "pc_info", "action": "cpu"}, {"type": "url", "action": "https://example.org", "text": "Docs", "image": "/path/d.png"}],
          "place": "nearest", "close_on_choice": true, "timeout_s": 8}}
```

- `items`: 0 to 11, each `{type, action, actions?, target?, image?, text?, slot?}`; any type but
  `popup` (a menu cannot open a menu). `text` at most 40 characters, drawn at the bottom of the
  tile. `slot` (a key index: DisplayPad 0 to 11, virtual pad `row * 8 + col`) only with `place` `fixed`.
- `place`: `nearest` (the default: the items fill the keys around the menu key, nearest first:
  the key below or above, then left and right, then the corners, then further away) or `fixed`
  (an item with a `slot` takes that key, the rest fill what is left nearest first). Items that
  do not fit are not shown.
- `close_on_choice` (default true) and `timeout_s` (0 to 60, default 8, 0 = never; every press
  inside the menu starts it again).
- A `popup` key has no `double`, `hold`, `release`, `repeat` or `states`.
- Refused with a `code`: `nested_menu`, `too_many_items`, `bad_timeout`, `bad_slot`, `bad_text`,
  `bad_menu` and the step codes of an item's `actions`.

While a menu is open the pad shows only its tiles: the menu key as an X, the items, every other
key dark. A press on a key goes to the menu, never to the page below it, from the pad and from
a phone alike: an item runs (and closes the menu, unless it draws itself, like a clock, a
counter or PC info, or `close_on_choice` is off), the menu key closes it, a dark key does
nothing. The menu also closes on a page switch, when the page is edited, and when the pad goes
dark, locks, is given to Companion or disconnects; a page is then not painted over by it.
Items that draw themselves keep their own state (a counter item counts apart from a counter
key of the page).

Events: `displaypad.menu {page, key, open, reason?, slots?}` and `vpads.menu {pad, page, key,
open, reason?, slots?}`. `slots` (on open) maps key index to item index; `reason` (on close) is
one of `key choice timeout page edited lock dark given gone stop`. `displaypad.keys` and
`vpads.keys` carry a `menu: {key, slots: {"<idx>": {item, type, text, shown|image, live?}}}`
while a menu is open on that page.

## Redefine-key action (#18)

A **`set_key`** action type changes another key on press (modal / layered
layouts).

- **Everest Max** (`action` is JSON): `{"button":1,"type":"shell","action":"firefox"}`,
  sent to the GUI over the control socket.
- **DisplayPad** (`action` is JSON): `{"page":0,"key":3,"type":"url","action":"https://…"}`,
  where `page`/`key` default to the current page and the pressed key.

## Actions on plugin / monitor keys, and page hops (#16)

- Plugin-registered action types run on the DisplayPad and the MacroPad, so a
  key showing a plugin or monitor widget can also carry a press action. The
  Everest Max's keys are read by Monitor Mode, a process of its own in which no
  plugin runs: a D-key bound to a plugin's type does nothing.
- A key bound to a type nobody provides any more (its plugin was removed) does
  nothing, on every device. Before 4.0 the DisplayPad and the Everest Max ran
  its stored value as a shell command, a value written for the plugin.
- The **`page`** action type lets any key jump to another tab/page (e.g. a
  System-Monitor key that opens a details page).
- **F1-F12 on the Everest 60:** not implemented. The 60 has no app-assignable
  keys; remapping its real keys to function keys requires the keyboard's
  firmware remap protocol, which isn't reverse-engineered yet (a USB capture of
  Windows BaseCamp doing the remap would be needed, same approach as the side
  LEDs).

## Testing checklist (needs hardware / running GUI)

- [x] `basecamp --ctl '{"cmd":"ping"}'` returns `{"ok": true, ...}` while the GUI runs.
- [x] `dp_page` switches the pad between named pages and re-uploads all twelve
      key images, including the plugin services bound to the target page.
- [ ] `rgb` / `image` / `page` / `set_key` over the socket take effect.
- [ ] An Everest Max key with `type:"page"` switches tabs; `type:"set_key"` redefines another key.
- [ ] A DisplayPad key with an `actions` chain runs every step in order.
- [ ] Existing single-action keys still behave exactly as before (backward compatibility).

## Timer, stopwatch and counter keys

Three more live key types beside `clock` and `pc_info`, for DisplayPad keys
and virtual pad keys (`core/timer_keys.py`). The key's `type` and `action`:

- `timer`: `action` is `"<seconds>[,sound]"`, 1 to 86400 (24 h). A press
  starts, pauses and resumes. At zero the key flashes for 10 seconds
  and, with `sound`, plays a short beep on the PC (`pw-play`, else `paplay`;
  silent when neither exists). A press then clears it.
- `stopwatch`: `action` is empty. A press starts and pauses.
- `counter`: `action` is `"<step>,<start>"` (defaults `1,0`). A press adds the
  step.

A second press of the same key within the double-click window (0.6 s) resets
the key (the timer's full length, 0:00, the start value). The first press acts
at once. A key with a double-press action of its own keeps that rule instead.
State is in memory: it survives a page switch, not a restart; a key whose
type or value is edited starts over.

Events. DisplayPad keys are drawn as pictures (`displaypad.key_frame {idx}`).
For virtual pads the core publishes `vpads.key_live {pad, key, text, state}`
(`state` is `idle`, `running`, `paused` or `done`). It goes out only for keys
on the pad's current page, on a press, a page switch or an edit, and while a
timer or stopwatch runs at most once a second per key (a press is sent at
once). `vpads.keys` adds `live: {text, state}` to such keys. Phones get the
event through the `vpads.` prefix; no new command exists.

## Status keys

A key type `status` for DisplayPad keys and virtual pad keys
(`core/status_keys.py`). `action` is a kind, or a JSON object
`{"kind", "on", "off"}` where `on` and `off` are optional picture paths (on a
virtual pad they are copied into the pad's folder, like a key picture).

Kinds: `mic_mute`, `speaker_mute` (the default microphone and speaker:
`wpctl`, else `pactl`), `caps_lock`, `num_lock` (the LED files
`/sys/class/leds/*::capslock` and `*::numlock`; a press sends the key through
the key action path), `obs_record`, `obs_stream` (the OBS connection; a press
uses the OBS commands). A press toggles.

State: `on` (muted, recording, streaming, lock active), `off` or
`unavailable` (no tool, no LED file, OBS not connected; logged once, not an
error). The core reads the state once a second, and only while a key of that
kind is on a shown page (the DisplayPad's current page, a virtual pad's
current page). OBS is read every second tick. Nothing runs when nothing is
shown.

Events. `statuskeys.changed {kind, state}` when a state changes (internal;
the interfaces below are what clients use). For virtual pads
`vpads.key_live {pad, key, text, state, kind, image}`: `text` is the label
(MIC, SPK, CAPS, NUM, REC, LIVE), `state` is `on`, `off` or `unavailable`,
`image` is the user's picture for the state or empty. `vpads.keys` adds the
same under `live`. A DisplayPad key is drawn as a picture
(`displaypad.key_frame {idx}`). No new command: a press is `vpads.press` or
the pad key.

Clock and PC info keys (C4). `vpads.key_live` also carries these two kinds:
`{pad, key, text, state, kind: "clock", sub, style}` (`text` the time, `sub`
the date, `style` `digital` or `analog`; an analog clock sends 24h numbers
for the hands) and `{pad, key, text, state, kind: "pc_info", sub, pct}`
(`text` like `42%` or `1.2 MB/s`, `sub` CPU, RAM, DISK, NET or GPU, `pct` 0 to
100 or null, `state` `unavailable` when the value cannot be read). Options are
the DisplayPad's (`clock`: `digital|analog,12h|24h,seconds`; `pc_info`: `cpu`,
`ram`, `disk`, `net`, `gpu`). Sent only for the current page, once per change
(a clock each minute, each second with seconds; PC info at most once a
second). One shared sampler reads the numbers once a second, only while such a
key is shown anywhere.

Plugin keys (D2). A virtual pad's key can have a plugin's action type (the
list is `displaypad.action_types`, the same as the DisplayPad's). A press is
`vpads.press` and runs the plugin's handler with the key's value. A plugin's
service runs while the real DisplayPad's current page or the current page of
any virtual pad has one of its keys. A picture a plugin draws for a key comes
as `vpads.key_live {pad, key, text: "", state: "", kind: "frame", frame}`
where `frame` is a `data:image/png;base64,...` URL of 102 x 102 pixels. It is
sent only for a key of the pad's current page, at most 5 a second per key (the
newest wins), and again when the page comes back. `vpads.keys` adds the same
under `live`. For phones the plugin types stay shell types (policy).

Animated GIF. `GET /api/image?path=&size=&animated=1` (devserver and phone
server, same rights) answers `{url: "data:image/gif;base64,..."}` for a GIF of
2 to 300 frames (frames scaled to `size`, durations and loop kept), else the
PNG as before. With `raw=1` the body is the GIF (`image/gif`).

## Tablet dashboard (`dashboard.*`)

A page of tiles for a tablet beside the monitor: `/dashboard` of the remote
server (paired phones and tablets) and the Dashboard button of the virtual
pads screen on the PC. The layout is `CONFIG_DIR/dashboard.json`:
`{"version": 1, "tiles": [{"id", "kind", "size", ...}]}`, an ordered list
(at most 24 tiles, unique ids of 1 to 32 letters, digits, `-` or `_`). Kinds:
`clock` (`hours` 12 or 24, `seconds` true or false), `pc_info`, `now_playing`
and `pad` (`pad`: a virtual pad's id). Sizes: `1x1`, `2x1`, `2x2`. Nothing in it
is a path or a command line.

| Command | Parameters | Answer |
|---|---|---|
| `dashboard.get` | none | `layout`, `plugin` (the Now Playing plugin is installed and on) |
| `dashboard.set` | `layout` | validated strictly (an error says why), saved, `layout`; announces `dashboard.changed` |
| `dashboard.open` | `client` (1 to 64 letters, digits, `-`, `_`) | `sample`, `media`, `plugin`, `open`: a dashboard is open; call it again at least every 15 s |
| `dashboard.close` | `client` | closes it |
| `dashboard.snapshot` | none | the latest `sample`, `media`, `plugin`, `open` |
| `dashboard.media_control` | `action`: `play_pause`, `next`, `previous` | needs the plugin; play/pause calls the plugin's own action, the others `playerctl` |

Who is watching: `open` gives a lease of 20 seconds (the same call is the
heartbeat), `close` ends it, and a page that went to sleep just runs out.
While no lease lives nothing is read or scheduled. While one does, once a
second the core publishes, only for what the layout shows:

- `dashboard.sample {cpu, cpu_temp, gpu, gpu_temp, ram, ram_used, ram_total}`
  (percent, degrees C, GB; `null` for what the PC cannot tell), only with a PC
  info tile;
- `dashboard.media {title, artist, status, player, cover}` when it changes
  (asked every second tick), only with a Now Playing tile and the plugin.
  `cover` is a small JPEG as a data URL, drawn again from the player's cover
  (a local image file under the home folder, /tmp or /run/user, or an http(s)
  picture from a public address: looked up once and connected to by that
  address, at most 3 redirects, each checked; never a path a phone could name);
- `dashboard.changed {}` after a save.

Rights: all six commands are class `pads` (the layout holds no secrets, so
editing needs no more than viewing); while the PC is locked `get`, `open`,
`close` and `snapshot` answer, `set` and `media_control` are refused. Phones
with `pads` hear the topic prefix `dashboard.`.

## Lighting follows the session (`session_lighting.*`)

Dims or switches off the lighting while the PC is locked or idle, and puts it
back exactly as it was. Off by default. Settings are stored in
`session_lighting.json`:

```json
{"enabled": false,
 "lock": {"mode": "dim", "percent": 20},
 "idle": {"mode": "dim", "minutes": 10, "percent": 20},
 "devices": {"everest_max": true, "everest60": true, "makalu": true,
             "macropad": true, "displaypad": true}}
```

`mode` is `nothing`, `dim` (to `percent` of the brightness the person set) or
`off`. `minutes` 0 means never. When both the lock and the idle time apply, the
darker one wins.

| Command | Parameters | Answer |
|---|---|---|
| `session_lighting.get` | none | `settings`, `status` (also asks once which idle source works) |
| `session_lighting.set` | any of `enabled`, `lock`, `idle`, `devices` (objects are merged into the stored ones) | `settings`, `status` |
| `session_lighting.status` | none | `status`: `enabled`, `level` (null, a percent or 0), `locked`, `idle`, `lock_watching`, `idle_available` (null until asked), `idle_source` (`mutter`, `saver`, `logind` or null), `devices` (`{state: normal, dimmed or skipped, reason}`) |

Events: `session_lighting.changed {settings}` and `session_lighting.state
{status}`. All three commands are class `menu`.

Sources. The lock is the session watcher of `core/platform/session.py` (logind
`LockedHint`, `Lock`/`Unlock`, the screen saver's `ActiveChanged`). The idle
time (`core/platform/idle.py`, `gdbus call`, tried in this order): GNOME
Mutter `org.gnome.Mutter.IdleMonitor.GetIdletime`, `org.freedesktop.ScreenSaver.
GetSessionIdleTime`, logind `IdleHint` and `IdleSinceHint`. logind is last
because the desktop sets its hint at its own idle delay, not at yours. When no
source answers, `idle_available` is false and idle dimming does nothing.

What is sent. Each device service has `session_dim(percent)` and
`session_restore()`. Dimming sends the saved lighting at a lower brightness
with the live command of the app's brightness slider; nothing is saved to the
config or to the device's memory. Restoring sends the saved lighting again,
unless the person changed the lighting in between (then their values stay).

| Device | Dimmed through | Left alone |
|---|---|---|
| Everest Max | `rgb` effect with a scaled brightness; Custom through a plain per-key write | effect Off; Custom with key effects (the keyboard saves those to its flash) |
| Everest 60 | `rgb` with a scaled brightness; Custom through `per-key-rgb` | effect Off, effects without brightness |
| Makalu | `rgb code` / `rgb custom`, brightness in the mouse's 25 % steps | lighting Off |
| MacroPad | effect or key colours job with a scaled brightness (never `save`) | |
| DisplayPad | the backlight only; the stored brightness is untouched | |

## Lighting effects (`lighting_effects.*`)

Notifications make the lighting blink, and the lighting follows the music.
Both off by default. Settings in `lighting_effects.json`:

```json
{"notify": {"enabled": false, "dnd": true,
            "quiet": {"enabled": false, "from": "22:00", "to": "07:00"},
            "rules": [{"app": "Thunderbird", "color": "#ff8800", "pattern": "blink2",
                       "urgency": "any",
                       "devices": {"everest_max": true, "everest60": true, "macropad": true,
                                   "displaypad": false, "openrgb": false}}]},
 "music": {"enabled": false, "mode": "brightness", "sensitivity": 50,
           "color_quiet": "#0030ff", "color_loud": "#ff0040",
           "devices": {"macropad": true, "displaypad": true, "openrgb": false}}}
```

`app` is the name the notification reports (`*` any app); `pattern` is
`blink2` (two short blinks) or `pulse3` (fades in and out for 3 s); `urgency`
is `any` or `critical`. `mode` is `brightness` (the device's own lighting
pulses) or `color` (from `color_quiet` to `color_loud`).

| Command | Parameters | Answer |
|---|---|---|
| `lighting_effects.get` | none | `settings`, `status`, `devices` (per device: `notify`, `music`, `color`, `reason`) |
| `lighting_effects.set` | `notify`, `music` (objects merged into the stored ones; `rules` is replaced as a whole) | `settings`, `status` |
| `lighting_effects.status` | none | `status`: `notify {enabled, watcher, seen, active, dnd}`, `music {enabled, state, tool}`, `locked`, `session`, `devices` |
| `lighting_effects.test` | `rule` (its number) or `color`, `pattern`, `devices` | `ok`; refused with code `locked` while the PC is locked or dimmed |

`watcher` is `off`, `connecting`, `watching`, `refused` or `unavailable`;
music `state` is `off`, `silent`, `playing`, `paused` (locked or dimmed),
`no_tool` (neither `parec` nor `pw-record`) or `failed`. `seen` are the app
names seen since the start (only the names). Events:
`lighting_effects.changed {settings}`, `lighting_effects.state {status}`. All
four commands are class `menu`.

Who has the lighting: session lighting (locked, or dimmed for idleness), then
a notification blink on its rule's devices, then the music, then the device's
own lighting, which is restored once with the live call to what is saved at
that moment (a scene applied meanwhile comes back). A newer notification
replaces a running blink; nothing stacks.

Only live writes; nothing is saved to the config or to a device:

| Device | Live write | Notifications | Music |
|---|---|---|---|
| Everest Max | `rgb static` and the saved lighting (`rgb`, plain `per-key-rgb`), one controller run each, at least 1 s apart | yes | no (a process per frame) |
| Everest 60 | `rgb static` and the saved lighting (`rgb`, `per-key-rgb`), 0.6 s apart | yes | no (a process per frame) |
| MacroPad | static effect job, newest frame wins, 10 per second; never `save` | yes | yes |
| DisplayPad | the backlight only (`12 03`), 10 per second; a colour is a dark blink | yes | brightness only |
| OpenRGB | `UpdateLEDs`, `SetCustomMode`, `UpdateMode`, never `SaveMode`; 25 per second | yes (off by default) | yes (off by default) |
| Makalu | none: its lighting command always saves to the mouse | no | no |

Notifications are read by `core/platform/notifications.py`: a monitor
connection to the session bus (`BecomeMonitor`) for `Notify` calls. Only the
app name and the urgency hint are read; summary and body are skipped by their
length, never decoded, logged or kept. A second mode (`details=True`) is used
only by the notification keys (`core/notify_keys.py`) while their switch is on:
mode `icon` (a rule shows the app's icon) reads the icon name and the `desktop-entry`
hint and still skips summary and body by length; mode `text` (a rule has a text
condition) decodes summary and body (at most 1000 characters
each, cut before decoding), matched in memory and dropped;
the image hints are never read. Do not disturb: KDE's `Inhibited`
property, else GNOME's `show-banners`. The sound level comes from `parec` (or
`pw-record`) of the default sink's monitor, 8 kHz mono, RMS per 50 ms; after
8 s of silence the devices are restored.

## Notification keys (`notify_keys.*`)

Off by default (Features switch `notify_keys`, "later" on Windows). All class menu; `get` and `status` are reads.
`notify_keys.json`: `{"dnd": true, "rules": [RULE]}`, at most 20 rules. RULE: `id` (6 hex, made when missing),
`name` (40), `enabled`, `app` (100; "" or "*" is any app), `text` (100, "" = none; a case-insensitive substring of
summary and body), `effect` (`flash`, `icon`, `page`), `target`, `color` (`#rrggbb`), `picture` (a file, "" = the
app's icon), `seconds` (1..60), `back_s` (0..600). TARGET: `{"device": "displaypad", "page": name or "", "key": 0..11}`
or `{"device": "vpad", "pad": "p<8 hex>", "page": int or null, "key": int}`; a `page` effect needs a page.

| Command | Parameters | Reply |
|---|---|---|
| `notify_keys.get` | none | `settings` (rules with `problem` `page_missing` / `pad_missing` when the target is gone), `status` |
| `notify_keys.set` | `rules`, `dnd` (each optional) | as `get`; refused with code `bad_rule`, `bad_target`, `bad_color`, `bad_effect`, `too_many_rules` |
| `notify_keys.status` | none | `watcher` (off, connecting, watching, refused, unavailable, unsupported), `seen` (app names), `fired` (last 10: rule id and time) |
| `notify_keys.test` | `rule` (index) | `ok`; code `locked` while the PC is locked |

Events: `notify_keys.changed {settings}`, `notify_keys.state {status}`; the pads publish `displaypad.key_flash {page, idx,
color | image, ms}` and `vpads.key_flash {pad, key, color | image, ms}` (`image` a PNG data URL of the 102x102 tile).
A phone must name a rule picture it may see (`image_ok`). Privacy: the notification text is matched in memory and dropped;
it is never logged, stored, published or sent to a phone. Every matching rule fires at most once per 2 s, at most 5
effects a second in all; a newer effect on a key replaces the running one; notifications of our own app (any of the
brand names, "basecamp") never match. The watcher decodes summary and body only while an enabled rule has a text
condition; an icon rule alone reads just the icon name and desktop entry. The app's icon is a theme icon NAME looked up as PNG; paths, URIs
and the `image-data` hint are never read; without a PNG a letter tile is drawn.

## Downloads (`downloads.*`)

Off by default (Features switch `downloads`). All PC only (a phone is refused). The index is `packs.json` in the plugins
repository (`https://raw.githubusercontent.com/ramisotti13-eng/basecamp-plugins/main/packs.json`):

```json
{"format": "basecamp-packs", "version": 1,
 "packs": [{"id": "media", "kind": "icons", "name": "Media icons", "description": "...", "author": "...",
            "version": "1.0.0", "file": "packs/media/media.zip", "size": 1234, "sha256": "<64 hex>",
            "preview": "packs/media/preview.png", "preview_sha256": "<64 hex>", "license": "MIT",
            "min_app": "4.2.0", "count": 40}]}
```

`kind` is `icons` (a zip of pictures, `count` pictures) or `pad` (a `.bcpad`, with `rows`, `cols` and `commands`). `id` is
`[a-z0-9][a-z0-9_-]{1,47}`; `file` is `packs/<id>/<name>.zip` or `.bcpad`, `preview` `packs/<id>/<name>.png`; sizes are
capped (icons 64 MB, pads 64 MB, index and preview 512 kB), at most 200 entries; an entry that is not valid is dropped.
The tool `tools/build_packs_index.py --repo <checkout> [--check]` writes it.

Only the repository's raw host and path are ever reached (also on a redirect); every file is checked against the size
and sha256 of the index. Icon packs are unpacked by base file name only, as library packs with the id `dl:<id>` and a
manifest carrying `version` and `download`; a folder of that name that is not ours is never replaced (the pack goes
into `<name> (<id>)`). A pad becomes a new virtual pad, without its commands unless `with_commands`.

| Command | Parameters | Reply |
|---|---|---|
| `downloads.list` | `refresh` (bool) | `packs` (rows: the entry without `file`, `sha256`, `preview_sha256`, plus `installed`: `no`, `yes`, `update`, and `too_new`), `fetched_at`; blocking, the index is cached for 10 minutes |
| `downloads.preview` | `id` | `data`: a PNG data URL (at most 256 px), checked against `preview_sha256` |
| `downloads.install` | `id`, `with_commands` (bool), `wait` (bool) | a job (`started`), or with `wait` the result `{result}` (pad: `pad`, `name`, `commands`, `stripped`) |
| `downloads.remove` | `id` | `removed`; a pad is deleted on the pads screen (`removed: false`, `code: "pad"`) |
| `downloads.job` / `downloads.cancel` | none | job state / `cancelled` |

Events: `downloads.progress {stage: download | check | install, pct}`, `downloads.changed {result}`,
`downloads.error {code, message}`. Error codes: `network`, `not_found`, `changed` (the file or the index differs from
what the list showed: reload the list; the file is deleted, nothing installed), `too_large`, `bad_package`, `no_images`,
`no_space`, `busy`, `cancelled`, `unknown_pack`, `too_new`, `bad_index`, `off`, `failed`.

## Game mode (`game_mode.*`)

Off by default. `game_mode.json`: `{"enabled": false}`. The options are per profile (`profiles.set_game_mode`). All class menu.

| Command | Parameters | Reply |
|---|---|---|
| `game_mode.get` | none | `settings`, `status` (`enabled`, `active`, `games`, `results` per item: on, unsupported, failed), `capabilities` (`desktop` kde, gnome or other; `super_lock`, `dnd`: bool) |
| `game_mode.set` | `enabled` bool | `settings`, `status` |
| `game_mode.status` | none | `status` |

Events: `game_mode.state {active, games, results}`, `game_mode.changed {settings}`.

## Discord (`discord.*`)

Off by default (feature `discord`, Settings > Features). Keys that mute, deafen,
push to talk, join and leave a voice channel in the Discord app on this PC,
through Discord's local RPC (a Unix socket on Linux, a named pipe on Windows).
The user registers a Discord application once (the settings page has the
guide); its client id and secret and the tokens live only in
`CONFIG_DIR/discord.json` (mode 0600), never in a reply, event, backup, bug
report or on a phone.

The key action type is `discord` (`core/discord_keys.py`); `action` is JSON:

| Value | Meaning |
|---|---|
| `{"op": "mute"}` | toggle the microphone mute |
| `{"op": "deafen"}` | toggle deafen |
| `{"op": "ptt"}` | push to talk: the press unmutes; its `release` action is `{"type": "discord", "action": "{\"op\":\"ptt_end\"}"}`, which mutes again (the editor stores both). On a phone (a tap) the two run at once, so it does nothing useful there |
| `{"op": "join", "channel_id": "<17 to 20 digits>", "name": "General"}` | join a voice channel (`name` is only shown) |
| `{"op": "leave"}` | leave the voice channel |

Lost releases: `ActionRunner.cancel_holds()` runs a held key's release on a page
switch; `DiscordService` mutes again after `PTT_MAX_MS` (120 s) without a
`ptt_end`; quitting while a push to talk is held mutes first. `ptt_end` restores
the mute state it found when the push to talk began.

A `mute`, `ptt` or `deafen` key shows the state as a status key of the kinds
`discord_mute` and `discord_deaf` (red while muted; grey while Discord is not
there). They are fed by `discord.changed`, never polled.

| Command | Class | Reply |
|---|---|---|
| `discord.config` | PC only | `{client_id, secret_set, authorized, user, redirect_uri}` |
| `discord.set_config {client_id?, client_secret?}` | PC only | the same; `"<hidden>"` or no secret keeps it; a new client id forgets the authorisation |
| `discord.authorize` | PC only | `{started: true}` (only while the state is `needs_auth`; the result arrives as `discord.changed`) |
| `discord.logout` | PC only | `state`; forgets tokens and user |
| `discord.state` | pads, a read | `{status, message, mute, deaf, channel}` |
| `discord.channels` | pads, a read | `{guilds: [{id, name, channels: [{id, name}]}]}` (voice channels only) |

`status`: `off` (feature off), `no_app` (no client id and secret), `searching`
(Discord not found, retrying after 1, 2, 4 ... 30 s), `needs_auth`,
`authorizing`, `ready`, `error` (`message` `bad_client_id`). Event
`discord.changed {status, message, mute, deaf, channel}` (no user name, no
secret).

Where Discord is looked for, `N` = 0 to 9 each: `$XDG_RUNTIME_DIR/discord-ipc-N`,
`$XDG_RUNTIME_DIR/app/com.discordapp.Discord/discord-ipc-N` (Flatpak),
`$XDG_RUNTIME_DIR/app/*/discord-ipc-N` (other Flatpaks, e.g. Vesktop),
`$XDG_RUNTIME_DIR/snap.discord/discord-ipc-N`, then `$TMPDIR`, `$TMP`,
`$TEMP` and `/tmp`; Windows: `\\.\pipe\discord-ipc-N`. The first Discord that
accepts the saved authorisation wins; one logged in as another account is
closed and the next tried. The only network call is the OAuth token exchange
(`https://discord.com/api/oauth2/token`, redirect URI `http://localhost`).

## Steam (`steam.*`)

Off by default (feature `steam`, Settings > Features). Local Steam files only
(`core/steam.py`): no Web API, no account, nothing online. The key action type
is `steam` (`core/steam_keys.py`); `action` is JSON:

| Value | Meaning |
|---|---|
| `{"op": "launch", "app": "<appid>"}` | starts the game (`steam://rungameid/<appid>` through the desktop's opener); `app` is digits only |
| `{"op": "now"}` | a live key: the cover of the running game and its play time (`h:mm`, under an hour `n min`); nothing running: a card "No game". A press does nothing |

A profile's program may be `steam:<appid>`: the profile switches while that
game runs (a `reaper ... SteamLaunch AppId=<id>` process of this user on Linux,
`RunningAppID` in the registry on Windows). `profiles.set_program` refuses a
`steam:` value that is not digits.

| Command | Class | Reply |
|---|---|---|
| `steam.games {force?}` | pads, a read | `{steam, games: [{appid, name, picture}]}`; `steam` is false when no Steam folder exists; sorted by name, tools (Proton, runtimes) left out |
| `steam.picture {appid, kind}` | pads | `{path}`; `kind` is `cover` or `header`; the picture is copied into the DisplayPad library as `steam_<appid>_<kind>.png` (204 x 204), only Steam's cache is read |
| `steam.state` | pads, a read | `{on, appid, name, since, installed}` |

Event `steamkeys.changed {appid, name, since}` (`since`: epoch seconds of the
game's start, from the reaper process's start time; where there is none, the
time it was first seen). The service looks every 3 s, and only while a "now"
key is shown.

## Home page cards (`home.*`)

DisplayPad pages and virtual pads can be pinned to the home page, on the PC and
on the phone, as live cards. The pin is a flag on the thing itself: `"home":
true` in the page's record and in the virtual pad's `pad.json`. Deleting the
page or pad deletes the pin, a page that later gets the same id starts
unpinned, and an imported `.bcpad` is never pinned (an export carries no pin).
Only the order is a file of its own, `home_pins.json`
(`{"version": 1, "order": ["dp:3", "vp:p1a2b3c4d"]}`, at most 64 entries). No
Features switch. At most 12 cards; one more is refused with code
`too_many_pins`.

| Command | Class | Reply |
|---|---|---|
| `displaypad.set_home {page, on}` | pads | `{page, home}`; `no_page` for a page that does not exist |
| `vpads.set_home {pad, on}` | pads | `{pad, home}` |
| `home.pins` | pads, a read | `{pins: [...]}`: a page `{id: "dp:3", kind: "dp", page, name, rows: 2, cols: 6, on_pad, present, given}`, a pad `{id: "vp:p1a2b3c4d", kind: "vp", pad, name, rows, cols, given}`; ordered by the order file, the rest after it (pages by id, pads by name) |
| `home.set_order {order}` | pads | the same as `home.pins`; unknown and doubled ids are dropped |

`displaypad.list_pages` rows and `vpads.list` rows carry `home`. Event
`home.changed {}` whenever a pin or the order changed (a phone hears it).
`on_pad` says the page is the one on the pad; a click on a key of its card
presses it (`displaypad.press_key {key, remote: true}`), a card of another page
offers "Show on the pad" (`displaypad.switch_page`) and presses nothing.
