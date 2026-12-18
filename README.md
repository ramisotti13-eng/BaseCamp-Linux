<p align="center">
  <img src="docs/gitlogo.png" alt="BaseCamp Linux" width="480"/>
</p>

# BaseCamp Linux

**Unofficial Linux companion app for Mountain peripherals.**

Mountain Base Camp is only available on Windows. This project brings device control for the **Everest Max keyboard**, **Everest 60 keyboard**, **Makalu 67 mouse**, **DisplayPad** and **MacroPad** to Linux: display control, RGB lighting, key actions, monitor metrics, DPI, button remapping, pages, scenes, profiles and OBS integration. The **Makalu Max** mouse is detected; its settings are being worked on.

![Python](https://img.shields.io/badge/Python-3.10+-blue) ![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows-black) ![License](https://img.shields.io/badge/License-GPL%20v3%20%2B%20Non--Commercial-red)

<p align="center">
  <a href="https://ko-fi.com/D1D61WIJRD"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Support me on Ko-fi" /></a>
</p>

<p align="center">
  <img src="docs/4.0/home.png" alt="BaseCamp Linux 4.0: the home page with every device" width="900"/>
</p>

**New in 4.2:** Steam and Discord keys, menus on the pad, steps with pauses and keys with states, a key designer, sound keys, weather and calendar keys, notifications on the pad, pads on the home page and more. See [What's new in 4.2](#whats-new-in-42).

**Since 4.0.1: a Windows version.** The same app also runs on Windows 10 and 11, as a replacement for Mountain's Base Camp there; on Windows it is called **Alpenglow**. See [Windows](#windows).

All screenshots in this README come from the demo mode (`--demo`): made-up devices and a throw-away configuration.

---

## What's new in 4.2

<p align="center">
  <img src="docs/4.2/steam-keys.png" alt="DisplayPad keys new in 4.2: weather, the next appointment, the Steam game that is running with its play time, a Steam launch key with the game's cover" width="900"/>
</p>

- **Steam keys.** Start a game picked by name, with its cover as the key's picture; a key that shows the game you play and for how long; a profile that switches while a game runs. Steam's own files on this PC, nothing goes online. See [Steam](#steam).
- **Discord keys.** Mute, deafen, push to talk, join or leave a voice channel, the microphone's state on the key. See [Discord](#discord).
- **Menus on the pad.** A key opens up to 11 items on the keys around it, for example your media keys or OBS scenes. See [Steps, states and menus](#steps-states-and-menus).
- **Steps with pauses and keys with several states.** A key runs a list of steps one after the other, or moves through 2 to 8 states, each with its own action and picture.
- **Key designer.** Draw a key picture from about 5500 symbols, an emoji, a background and a text. See [Key designer](#key-designer).
- **Sound keys.** Play a sound from a key, also into a microphone for Discord, games or OBS (on Windows through the free VB-Audio Virtual Cable). See [Sound keys](#sound-keys).
- **Weather, calendar and countdown keys.** See [Weather, calendar and countdown](#weather-calendar-and-countdown).
- **Notifications on the pad.** A desktop notification makes a key flash, shows the app's icon or opens a page.
- **Window keys** (next monitor, maximise, snap, screenshot) and **a window on the DisplayPad**.
- **Pads on the home page.** Pin DisplayPad pages and virtual pads to the home page as live cards. See [Pads on the home page](#pads-on-the-home-page).
- **Philips Hue from a list.** With the Hue plugin 1.5.0 a key picks a light, a room or a scene and toggles, dims or colours it, nothing typed. See [Plugins](#plugins).
- **Profiles that follow the focused window**, your own order of virtual pads, and a **Downloads** page for icon packs and ready pads.

Everything new, and the fixes, is listed in the [changelog](CHANGELOG.md).

---

## What's new in 4.1

- **Media keys from a list.** A key type "Media": play / pause, next, previous, louder, quieter, mute. It talks to the player that is playing (a video in the browser, Spotify, any MPRIS player), Wayland included. Louder and quieter repeat while the key is held. See [Key actions](#key-actions).
- **Hold, let go, repeat.** A DisplayPad key can do something else when held, something when let go (push to talk), and repeat while held. See [Hold, let go, repeat](#hold-let-go-repeat).
- **Now Playing across a block of keys.** Cover and track over 2x2, 2x4, a row or the whole pad, the gaps between the keys included. See [Now Playing over several keys](#now-playing-over-several-keys).
- **Copy, paste and swap keys.** Copy a key to another one (or to a virtual pad), drag a key onto another to swap them.
- **DisplayPad screensaver** and **smoother fullscreen GIFs**. See [Settings tab](#settings-tab).
- **Sound output key** (Linux): switch the sound to the headset, the speakers or the next output.
- **Plugin pages.** A plugin can show a page of its own in the window, without the classic interface. See [Plugins](#plugins).

Everything new is listed in the [changelog](CHANGELOG.md).

---

## What's new in 4.0

- **A new interface.** It follows the layout of Mountain's Base Camp: a top bar with your devices, a rail of pages per device, an inspector on the right. The interface of 3.x is still there as `--classic`.
- **Features page.** Everything optional has one switch and is off until you turn it on. See [Features page](#features-page).
- **Phone and tablet.** Press your pads from a phone, open the whole menu on it, or put a dashboard on a tablet. Home network only. See [Phone and remote access](#phone-and-remote-access).
- **Virtual pads.** A DisplayPad without the DisplayPad: pads of your own with pages, templates, live keys and pad windows.
- **Scenes and a schedule.** The lighting of all devices at once, on a key, in the tray or at a set time or at sunset.
- **Integrations.** Home Assistant (MQTT), Bitfocus Companion, OpenRGB and Spotify keys.
- **Lighting extras.** Notifications that blink the lighting, lighting that follows the music, dimming while the PC is locked, a game mode per profile.
- **Everest Max.** Every key can be bound, per-key colours with effects, colour presets, the music on the keys, the Display Dial page, live values on the dial.
- **Profiles** on the Everest Max, the Makalu and the DisplayPad, switched by program if you like.
- **Tools.** Search (Ctrl+K), quick access, a system check, backup and restore, a bug report with one button.

---

## Contents

- [Device compatibility](#device-compatibility)
- [Installation](#installation) (Linux and [Windows](#windows))
- [First start and the classic interface](#first-start-and-the-classic-interface)
- [DisplayPad](#displaypad)
- [Keyboard: Everest Max](#keyboard-everest-max)
- [Keyboard: Everest 60](#keyboard-everest-60)
- [Mouse: Makalu 67 / Makalu Max](#mouse-makalu-67--makalu-max)
- [MacroPad](#macropad)
- [Features page](#features-page)
- [Phone and remote access](#phone-and-remote-access)
- [Scenes and schedule](#scenes-and-schedule)
- [Home Assistant](#home-assistant)
- [OpenRGB](#openrgb)
- [Bitfocus Companion](#bitfocus-companion)
- [Discord](#discord)
- [Steam](#steam)
- [Pads on the home page](#pads-on-the-home-page)
- [Spotify keys](#spotify-keys)
- [Lighting effects](#lighting-effects)
- [Session lighting](#session-lighting)
- [Game mode](#game-mode)
- [Quick access, search and dashboard](#quick-access-search-and-dashboard)
- [Macros](#macros)
- [OBS Studio](#obs-studio)
- [Plugins](#plugins)
- [Control interface and action chains](#control-interface-and-action-chains)
- [Settings, backup and updates](#settings-backup-and-updates)
- [System check](#system-check)
- [Bug report](#bug-report)
- [Troubleshooting](#troubleshooting)
- [Translations](#translations)
- [Support](#support)
- [License](#license)

---

## Device compatibility

| Device | VID | PID | Status |
|--------|-----|-----|--------|
| Mountain Everest Max (keyboard) | `0x3282` | `0x0001` | Fully supported |
| Mountain Everest 60 ANSI (keyboard) | `0x3282` | `0x0005` | RGB supported |
| Mountain Everest 60 ISO (keyboard) | `0x3282` | `0x0006` | RGB supported |
| Mountain Makalu 67 (mouse) | `0x3282` | `0x0003` | Fully supported |
| Mountain Makalu Max (mouse) | `0x3282` | `0x0002` | Detected, settings not yet ([#115](../../issues/115)). A read-out button in the app helps: see [Makalu Max](#makalu-max) |
| Mountain DisplayPad | `0x3282` | `0x0009` | Fully supported |
| Mountain MacroPad | `0x3282` | `0x0008` | Fully supported |

---

## Installation

**The short way (most people):**

1. Download `BaseCamp-Linux-<version>-x86_64.AppImage` from the **[latest release](../../releases/latest)** (one file for every distribution).
2. Open a terminal in your download folder and start it:
   ```bash
   chmod +x BaseCamp-Linux-*-x86_64.AppImage
   ./BaseCamp-Linux-*-x86_64.AppImage
   ```
3. On the first start (with a Mountain device plugged in) a window **"Something is missing"** asks to install the device rule. Press **Install** and type your password. Then unplug and replug your Mountain devices.
4. Optional: `./BaseCamp-Linux-*-x86_64.AppImage --install` puts BaseCamp Linux into your app menu.

That's it. On Arch you can take the [AUR package](#arch--cachyos--manjaro-aur) instead. Coming from 3.x? The app updates itself to 4.0, see the box below.


### AppImage (Debian, Ubuntu, Mint, Fedora, Nobara, Arch and others)

One self-contained AppImage, no Python installation required. It lives on the
**[latest release](../../releases/latest)** as
`BaseCamp-Linux-<version>-x86_64.AppImage`. It is built on Debian 12, the
oldest system it supports, and runs on newer Debian-, Fedora- and Arch-based
systems the same way: it brings Python, the web view and every library it needs,
and takes only the graphics driver from your system.

Then let the app bring itself up to date. It asks GitHub on startup and offers
the newest version in a popup; small fixes come as a patch of a few hundred KB
that installs in a couple of seconds. See [Settings, backup and updates](#settings-backup-and-updates).

```bash
chmod +x BaseCamp-Linux-*-x86_64.AppImage
./BaseCamp-Linux-*-x86_64.AppImage
```

To add BaseCamp Linux to your app menu, run it once with `--install`:

```bash
./BaseCamp-Linux-*-x86_64.AppImage --install
```

This installs the icon and desktop entry to `~/.local/share/`. After that you can launch it directly from your application launcher.

USB permissions still need to be set up once (see below). The [system check](#system-check) can do this for you: it offers to install the device rule at the first start.

From 4.0 on the AppImage opens the new interface, which is drawn by a web view
it carries (Qt WebEngine), so it looks and behaves the same on every
distribution. That makes it about 380 MB. The interface of 3.x is still there:
start the AppImage with `--classic`. If the new interface cannot start on your
machine, the classic one starts by itself and says why. See [First start and the classic interface](#first-start-and-the-classic-interface).

> **Coming from 3.x:** the in-app update brings 4.0 as the whole AppImage,
> which replaces the old one in place, so the new interface comes with it. 3.2.5
> and newer save your settings to a ZIP first, and 4.0 saves them once more
> before its first start (`mountain-time-sync-backup-before-4.0.zip` beside the
> settings folder). Your settings stay where they are.

> **MacroPad owners with an older installation:** the pad arrived in 3.1.1, so a
> `99-mountain.rules` written before that has no line for product id `0x0008`.
> Without it the pad enumerates normally and the application still cannot reach
> it. Let the system check update the rule (Settings > System > Update), or
> run the [three lines by hand](#by-hand-every-distribution), then unplug and replug it.

> If you get a FUSE error on startup, add `--appimage-extract-and-run`:
> ```bash
> ./BaseCamp-Linux-*-x86_64.AppImage --appimage-extract-and-run
> ```

---

### Windows

The Windows version (Windows 10 and 11, 64 bit) is the same app, called **Alpenglow** there.

1. Download `Alpenglow-<version>-setup.exe` from the newest release on the **[releases page](../../releases)** that has it (a fix for Windows only comes as a release of its own) and start it. It installs for your user only, no administrator rights needed.
2. Windows SmartScreen may say "Windows protected your PC", because the setup is not signed. Click **More info**, then **Run anyway**.
3. Mountain's own Base Camp must not run at the same time (both would drive the devices). Alpenglow shows it under **Settings > System**: **Stop Mountain's Base Camp** stops its service and sets it to manual start (Windows asks for administrator rights once); **Give Mountain's Base Camp back** undoes that.

No driver is needed: the devices use the drivers Windows has. The window needs the Microsoft Edge WebView2 runtime, which Windows 10 and 11 already have. Updates come from the app itself, as on Linux. The settings are in `%APPDATA%\mountain-time-sync`. There is also a portable zip (`Alpenglow-<version>-portable.zip`): unpack it anywhere and start `Alpenglow.exe`; it only tells you about a new version.

### Build the AppImage yourself

The AppImage can be built from the source in a container with Docker or
Podman, on Arch as on Debian or Ubuntu: see [docs/BUILDING.md](docs/BUILDING.md).

### Arch / CachyOS / Manjaro: AUR

```bash
paru -S basecamp-linux
```

The udev rule is installed automatically. Just unplug and replug the keyboard after installation. Updates come through the app itself, see [Settings, backup and updates](#settings-backup-and-updates).

The package installs the AppImage (started as `basecamp-linux`), so it brings
its own Python and the new interface's web view. Besides FUSE it only needs the
graphics libraries every Arch desktop has (`libglvnd`, `mesa`). `basecamp-linux
--classic` starts the interface of 3.x.

---

### From source

First install the web view for your distribution (the table below), then:

```bash
git clone https://github.com/ramisotti13-eng/BaseCamp-Linux.git
cd BaseCamp-Linux
python3 -m venv --system-site-packages ~/.venv
. ~/.venv/bin/activate
pip install customtkinter pillow psutil obsws-python pystray hid pyusb pywebview
python3 gui.py
```

Ubuntu, Debian and Fedora refuse `pip install` outside a virtual environment
("externally-managed-environment"), hence the venv. `--system-site-packages`
lets it see the distribution's pywebview and `gi`; a pywebview that is already
there is kept. Later starts need the `activate` line again, or run
`~/.venv/bin/python gui.py`.

The new interface (4.0) runs in a [pywebview](https://pywebview.flowrl.com/)
window, and pywebview draws with a web view your distribution provides.
WebKit2GTK is the one to take; install it with its Python bindings:

| Distribution | Packages |
|---|---|
| Arch, CachyOS, Manjaro | `sudo pacman -S python-pywebview python-gobject webkit2gtk-4.1` |
| Debian 13, Ubuntu 24.04 and newer | `sudo apt install python3-webview python3-gi gir1.2-webkit2-4.1` |
| Debian 12 | `sudo apt install python3-gi gir1.2-webkit2-4.1`, and pywebview from pip (Debian 12's `python3-webview` is 3.3, too old) |
| Fedora, Nobara | `sudo dnf install python3-gobject webkit2gtk4.1`, and pywebview from pip (Fedora has no package for it) |

pywebview 5.0 or newer is needed. If you run BaseCamp from a virtual
environment, create it with `--system-site-packages` (for one you already have:
set `include-system-site-packages = true` in its `pyvenv.cfg`). Without that it
sees neither the packages above nor the distribution's `gi` module, which
pywebview needs even when you install it with pip into the environment. A
virtual environment can also carry a web view of its own, the one the AppImage
uses, with nothing from the distribution: `pip install pywebview qtpy PySide6`
(about 650 MB).

Qt WebEngine from the distribution works as well instead of WebKit2GTK: `pyside6 python-qtpy` on Arch, `python3-pyqt6.qtwebengine
python3-qtpy` on Debian and Ubuntu. pywebview tries GTK first, and Qt first in
a KDE session; `PYWEBVIEW_GUI=qt` or `=gtk` decides.

Without pywebview or a web view, `python3 gui.py` starts the classic interface
and says once what is missing; `python3 gui.py --classic` starts it directly.
With WebKit2GTK the terminal shows `ERROR: invalid option:
JSC_SIGNAL_FOR_GC=30` a few times at start. That is WebKit commenting on the
setting that keeps it off the signal the tray icon's Open uses; it takes the
setting all the same.

Two packages are optional and only unlock extras: `tkinterdnd2` for dragging image files onto button tiles, and `python-xlib` as a fallback for reading the cursor position on X11 when `xdotool` is not installed. Both soft-fail, the app starts fine without them.

> **About `hid`:** two unrelated PyPI packages install a module of that name, `hid` and `hidapi`, and they have different APIs. Either works; distribution packages such as `python3-hid` or `python-hidapi` are usually the second one. The app handles both (`shared/hid_compat.py`), so install whichever your system offers.

> **About CustomTkinter 6:** `pip install customtkinter` installs version 6 now. The app works with 5.2 and with 6.0 from 3.2.2 on. Older versions print `AttributeError: 'InlineDropdown' object has no attribute 'is_open'` under 6.0 whenever the pointer enters a dropdown (#116): update with `git pull`, or keep 5.2 with `pip install "customtkinter<6"`. The AppImage carries its own copy and is not affected. From 3.2.2 on the app checks this itself at start: if a later CustomTkinter asks for something it does not know yet, the dropdowns fall back to CustomTkinter's own menus and a window says once what to do.

> **GPU monitoring** requires `nvidia-smi` (NVIDIA only).

---

### USB permissions (required once, AppImage + source installs)

All Mountain devices need USB access, given by one udev rule that covers every supported device. The app's [system check](#system-check) offers to install the rule for you (Settings > System, one password prompt); the commands below do the same by hand. The Everest Max key binding also reads the keyboard's input device, which the rule covers.

If the rule is missing or has not been applied, the device still enumerates and still shows up in the app, but nothing you do reaches it. The app says so instead of leaving you guessing: the device reads **no access** beside its name and the screen names the `/dev` entries it was refused, so you do not have to go looking for the cause yourself.

| Device | PID |
|--------|-----|
| Everest Max | `0x0001` |
| Makalu Max | `0x0002` |
| Makalu 67 | `0x0003` |
| Everest 60 ANSI | `0x0005` |
| Everest 60 ISO | `0x0006` |
| MacroPad | `0x0008` |
| DisplayPad | `0x0009` |

#### By hand (every distribution)

The release carries the rule as `99-mountain.rules`. These three lines download it, put it in place and apply it (they work in bash, zsh and fish):

```bash
curl -LO https://github.com/ramisotti13-eng/BaseCamp-Linux/releases/latest/download/99-mountain.rules
sudo install -m 644 99-mountain.rules /etc/udev/rules.d/99-mountain.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

> Unplug and replug all devices. No group changes and no logout needed: the rule gives the logged-in user access (`uaccess`).

The rule covers every device in the table above, plus the input device of the Everest Max that its key binding listens to. An older rule (written by hand from an earlier version of this README, or before 3.1.1) may lack the MacroPad or that input line; the system check says so ("installed but outdated") and **Update** replaces it.

---

## First start and the classic interface

```bash
python3 gui.py          # from source; the AppImage and the AUR package start the same way
```

The app opens the new interface and starts Monitor Mode by itself when an Everest Max is plugged in. It hides in the system tray when its window is closed, and quits when there is no tray.

On the first start the **system check** looks for the device rule and for the programs your keys need. If something is missing it shows one window with what is missing and an Install button where the app can do it. See [System check](#system-check). If you have used 3.x, the app saves your 3.x settings once to a ZIP beside the settings folder (`mountain-time-sync-backup-before-4.0.zip`) and takes your 3.x profiles over.

Every device has its own entry in the top bar. The home page shows the devices that are plugged in. Settings is the gear at the right of the top bar. If you have no DisplayPad, the home page offers to build a virtual pad.

### The classic interface

The interface of 3.x (CustomTkinter) is still there. Start it with `--classic`, or press **Classic interface** in Settings > General. It reads and writes the same configuration, so you can go back and forth. It is also the fallback when the new interface cannot start (no web view).

### Command line flags

The same flags work for the AppImage and the AUR package (`basecamp-linux`).

| Flag | Effect |
|------|--------|
| `--classic` | The interface of 3.x (CustomTkinter), with its splash screen |
| `--minimized` | Start straight to the tray, no window (what the autostart entry uses) |
| `--no-tray` | New interface: no tray icon; closing the window quits |
| `--web` | The new interface only: if it cannot start, say why and stop instead of starting the classic one |
| `--demo` | New interface: made-up devices and a throw-away configuration, nothing reaches your devices or your settings |
| `--debug` | New interface: with the web inspector |
| `--install` | Install the icon and desktop entry to `~/.local/share/`, then exit (AppImage) |
| `--ctl '<json>'` | Send one command to the running instance, print the JSON reply and exit 0 on success, 1 on failure |

When the new interface cannot start (no pywebview, or no web view for it), the classic one starts instead. The terminal gets one line saying why, and the window says it once per version.

---

## DisplayPad

The DisplayPad has twelve keys with a display each. It is one display of 800 x 240 pixels with the keys as windows on it. Its page has four tabs on the left: **Profile**, **Key binding**, **Settings** and **Virtual pads**.

<p align="center">
  <img src="docs/4.0/displaypad-keys.png" alt="DisplayPad: key binding with pages and the inspector" width="900"/>
</p>

### Pages and keys

- **Pages.** The list on the left holds your pages. "New page" adds one, the pencil renames it, the bin deletes it (the app warns first and lists every key that still points at the page). There is no page limit and no fixed layout: build a carousel, or a hub with a back key on every page.
- **Any key can go to any page.** A "Back" key is just a page action that points at the page you came from.
- **Per-page timeout.** A page can return to another page after some seconds, or after the last key press on it.
- **Page box.** Give a page a note and each key a short hint. When you switch to that page from a key, the tray or a script, a small box shows them. It never takes the focus, so it does not interrupt your typing.
- **Click a key** in the picture to edit it in the inspector below: action, second action, double-click action, picture, text over the picture, hint. Right-click a key to clear it. Changes save when you press **Apply**.
- **Copy, paste, swap.** **Copy** in the inspector takes a key's action, picture and text; **Paste** puts them on another key, also on another page or a virtual pad. Drag a key onto another in the picture and the two change places.
- **Pictures and GIFs.** A key takes a picture or an animated GIF from a file or from the library. One editor crops, rotates and flips a picture or every frame of a GIF. **Fullscreen** puts one picture or GIF over all twelve keys and the gaps between them; the keys keep their actions. A fullscreen GIF plays at its own speed and only what changes between frames is sent, so it runs smoothly where little moves.
- **Text, clock, PC info.** A key can carry text over its picture, show a clock, or show CPU, RAM, disk, GPU or network load. See also [Live keys](#virtual-pads-and-live-keys).

### Key actions

Shell command, URL, folder, program, page, OBS (scene, record, stream), macro, keypress, text, and "redefine key" (one key rewrites another key's action). Each key has three slots: the action, an optional second action that runs with it, and an optional double-click action.

**Media** controls what is playing, picked from a list: play / pause, next track, previous track, louder, quieter, mute. Play / pause and the track keys go straight to the player (a video in the browser, Spotify, any MPRIS player), so they also work on Wayland, where a simulated media key often reaches nobody. Louder and quieter change the current output in 5 % steps and repeat while the key is held. **Sound output** switches where the sound goes: to one output, or on to the next of several (headset, speakers, HDMI); what is playing moves along. Both also work on the MacroPad and on virtual pads.

With the optional features on, there are more types: HTTP request, MQTT message, timer, stopwatch, counter, status (mic, speaker, Caps Lock, Num Lock, OBS), switch profile, Spotify, OpenRGB and scene. Installed plugins add their own types, below a separator in the list.

Keypress and Text work on X11 and Wayland (the app uses `xdotool` or `ydotool`). Shell and program actions start in their own systemd scope with a clean environment, as if you had started the program from your launcher.

### Steps, states and menus

**Steps with pauses.** Under its action a key has a list of further steps, each with a pause before it (up to 60 s, up to 20 steps with the key's own). A press runs them in order and a ring runs round the key while the list waits. Two options: a new press either does nothing while the list runs or starts it again, and a failing step either lets the rest go on or stops it. A page switch, editing the key or clearing the page stops a running list.

**Keys with several states.** A key can have 2 to 8 states (it replaces "Two states"). Each state has its own action, steps and picture, a press runs the state the key is in and moves on to the next, and the state is kept across restarts. The action "Set a key's state" puts another key in a state (or its next one). Keys saved with two states by 4.1.2 work as before.

<p align="center">
  <img src="docs/4.2/displaypad-menu.png" alt="A menu key opened on the DisplayPad: the media keys around it, the menu key as an X" width="900"/>
</p>

**Menu keys.** A key of the type "Menu" opens up to 11 items on the keys around it: the nearest keys first, or on keys you choose. The menu key turns into an X, the other keys go dark, and a press goes to the menu, from the pad and from the phone alike. An item runs and closes the menu (unless it draws itself, like a clock or a counter, or you switch that off); the menu closes by itself after a time (8 s, you set it), on a page switch and when the page is edited. "Start from" fills a menu with PC info, media keys, your sound outputs or your OBS scenes. Menu keys work on the DisplayPad, on virtual pads, in pad windows and on the phone.

<p align="center">
  <img src="docs/4.2/notification-keys.png" alt="Settings > Notification keys: a rule that makes key 1 flash orange for Signal" width="900"/>
</p>

**Notification keys.** Under Settings > Features you can switch on "Notification keys". A rule names an app (or any app) and, if you like, a word the notification must contain; it then makes a key of the DisplayPad or a virtual pad flash in a colour, show the app's icon for a few seconds, or open a page (and go back after a time you set). The text of a notification is checked on your PC the moment it arrives and forgotten at once; it is never stored, logged or sent to a phone, and a phone never sees it. A rule fires at most once every 2 seconds, at most 5 effects a second, and notifications of BaseCamp Linux itself are ignored; "Do not disturb" can keep the keys quiet. Linux only for now; Windows cannot read other programs' notifications yet.

**Window keys.** Under Settings > Features you can switch on "Window keys". A key of the type "Window" acts on the window in front: next monitor, maximise or restore, snap left or right, minimise, close, or a screenshot of a region (the desktop draws the picker; the file goes to Pictures/Screenshots). On KDE it works through KWin; on GNOME it presses the shortcut you have set for the action (ydotool is needed on Wayland, xdotool on X11), and an action without a shortcut is greyed with the reason; other desktops can only close (Alt+F4); on Windows it uses the system, per monitor DPI aware, so a laptop at 150 % beside a 100 % monitor lands right. A phone may set and press the key.

**A window on the pad.** Under Settings > Features you can switch on "Window on the DisplayPad"; its card is then in the DisplayPad's settings. It shows one window or a screen region across the keys, up to 10 frames a second. The pad limits this: the panel is 800 x 240 and only the 12 key windows (102 x 102 each) are visible, about two thirds of the pixels, so text across keys is cut by the frame; a whole panel write takes about 190 ms, so only the rectangles that changed are sent. On Linux the desktop's portal shows its own picker (nothing is shared without you choosing) and GStreamer with its PipeWire plugin must be installed (the card names the packages for Fedora, Debian, Arch and openSUSE); a region is picked by dragging a box on a preview, kept 10:3 if you like. On Windows you pick a window from a list or a region of a monitor. The keys keep their actions. It stops when the window closes, the desktop ends the sharing, the pad is unplugged or you stop it. Only at the PC, not from a phone.

**Downloads.** Under Settings > Features you can switch on "Downloads"; a page under Settings then lists icon packs and ready pads from the [BaseCamp plugins repository](https://github.com/ramisotti13-eng/basecamp-plugins). An icon pack lands in the DisplayPad's picture library, a pad becomes a new virtual pad. A pad's commands are left out unless you tick "with its commands" (the page tells you how many keys run commands). The app only ever talks to that one repository and checks every file against the size and checksum of its index before using it; nothing is installed when a file differs. Only at the PC, not from a phone.

**PC info** can also show the CPU temperature, where the computer has a sensor for it.

### Key designer

<p align="center">
  <img src="docs/4.2/key-designer.png" alt="The key designer: a microphone symbol with the text MIC" width="900"/>
</p>

"Design a picture" in the key editor (DisplayPad and virtual pads, also on the phone) and in the image editor draws a key picture for you: a symbol from about 5500 [Tabler Icons](https://tabler.io/icons) (search by name, or start from Ideas), or an emoji where the system can draw colour emoji, on one colour or a gradient, with a text at the top or the bottom and a square or rounded shape. The picture is saved in your pictures together with its design, so "Edit design" opens it again later.

### Sound keys

<p align="center">
  <img src="docs/4.2/sound-key.png" alt="A DisplayPad key that plays a sound" width="900"/>
</p>

A key of the type **Sound** plays a sound file (WAV, OGG, Opus, FLAC, MP3; on Windows WAV and MP3; up to 20 MB) at the volume you set. On a press it plays again, stops on the second press, or starts from the beginning. A ring runs round the key while it plays, and a **Stop sounds** key stops one sound or all of them. Sound keys work on the DisplayPad, virtual pads and the phone; new files are added on the PC.

**Into the microphone.** On Linux, switch on "Sound keys into the microphone" under Settings > Features: a microphone called "BaseCamp Linux Microphone" then carries your own microphone and the sounds. Under Settings > General > Sound keys you choose which microphone that is (for example your headset instead of the system default). The choice is remembered by the microphone's name: a headset that was unplugged is taken again at the next start, or at once when you pick it again there. Pick it once in Discord, the game or OBS, and tick "Also into the microphone" on the keys that should go there.

**Into the microphone on Windows.** Alpenglow has no microphone of its own there; the sounds go into the free [VB-Audio Virtual Cable](https://vb-audio.com/Cable/), which Alpenglow does not install:

1. Install the VB-Audio Virtual Cable. Windows then has a playback device "CABLE Input" and a recording device "CABLE Output". Alpenglow finds the cable by itself.
2. Tick "Also into the microphone" on the keys that should go there. Only WAV files go into the cable, and the key's volume does not apply there (set the level on "CABLE Input" in the Windows sound settings).
3. In Discord, OBS or the game, pick **CABLE Output** as the microphone.
4. So that your own voice goes along too: Control Panel > Sound > Recording, select your microphone > Properties > Listen, tick **Listen to this device** and pick **CABLE Input** under "Playback through this device". Without this step the others hear only the sounds.

### Weather, calendar and countdown

Switch on "Weather and calendar keys" under Settings > Features (they reach the internet), and "Timer keys" for the countdown.

- **Weather:** search a place, and the key shows the temperature and the sky from [Open-Meteo](https://open-meteo.com) every 30 minutes, in °C or °F, with the lowest and highest of the day if you like. Only the place's coordinates are sent. The symbol moves like in a weather app (turning rays, drifting clouds, falling rain and snow, a flashing bolt, twinkling stars at night); **Settings > General > Animations on keys** switches that off.
- **Next appointment:** the next event of a calendar, from an ICS address or file, every 10 minutes. For Google Calendar use "Secret address in iCal format" from the calendar's settings. The address stays on this PC and is only set on the PC.
- **Countdown:** counts down to a date and time and can run steps and a sound at zero, also when its page is not shown.

### Hold, let go, repeat

<p align="center">
  <img src="docs/4.0/displaypad-key-triggers.png" alt="A DisplayPad key: play / pause on a press, next track when held" width="900"/>
</p>

Below its "On press" action, a DisplayPad key has three more rows:

- **When held:** another action when the key is held down for a while (you set how long). A short press still runs the key's action. Example: play / pause on a press, next track when held.
- **On release:** an action when the key is released. Example for push to talk: unmute the microphone on the press, mute it again when let go.
- **Repeat while held:** the key's action again and again while it is held, every so many milliseconds. Louder and quieter do that by themselves.

### Now Playing over several keys

<p align="center">
  <img src="docs/4.0/displaypad-now-playing.png" alt="Now Playing over eight keys (cover left, title, artist and progress right) and over a 2x2 block" width="760"/>
</p>

Give every key of a rectangle the key type **Now Playing (Play/Pause)** (DisplayPad > Key binding, one key after the other, all on the same page) and the cover and the track span all of them, the gaps between the keys included. If the keys do not form a full rectangle, only the first of them shows Now Playing; a press on any of them plays or pauses. The shape decides the layout: a 2x2 block shows the cover with the title over it; a wide block (2x3 to 2x6, or a row of three or more) has the cover on the left and the title, artist, a progress bar and the time on the right, each inside the key windows. A long title scrolls. Under Settings > Plugins > Now Playing you choose whether the cover is cut to fill its place or shown whole, and how many columns it takes. The picture above was drawn by the plugin with a made-up cover; the frame between the keys is darker, as on the pad.

### Settings tab

<p align="center">
  <img src="docs/4.0/displaypad-settings.png" alt="DisplayPad settings" width="900"/>
</p>

- Brightness, rotation (0, 90, 180, 270 degrees, for any mounting), key debounce and the minimum time per GIF frame.
- **Energy saving:** turn the keys off after some time without a key press.
- **Screensaver:** after some minutes without a key press the pad shows a picture or a GIF over the whole panel. The next press brings the keys back and does nothing else.
- **Lock screen and sleep:** while the PC is locked or asleep the pad can show a clock, your own picture or the BaseCamp logo, or turn off.
- **Start-up picture:** the picture the pad shows when it is plugged in. Choose your own or the BaseCamp Linux logo.

### Profile tab

Profiles are in software. Each one keeps the pages, keys and pictures of the pad. A profile can switch on by itself while a program runs, or while its window has the focus, see [Profiles that follow the focused window](#profiles-that-follow-the-focused-window). Game mode options are set here too, see [Game mode](#game-mode). Old 3.x profiles are taken over once. A profile exports to a `.bcprofile` file.

### Virtual pads and live keys

<p align="center">
  <img src="docs/4.0/virtual-pads.png" alt="Virtual pads: a Streaming pad made from a template" width="900"/>
</p>

A virtual pad is a DisplayPad in software. It has a grid of up to 6 x 8 keys, pages, and per key a picture, text and the same actions as the DisplayPad. You press it with the mouse, on a [phone](#phone-and-remote-access) or in a window.

- **Order.** In the list of pads every pad has Move up and Move down buttons, and on the PC you can drag a pad onto another one. The order is saved. The home page card shows the first three pads in this order (a pad pinned to the home page has its own card instead), and the phone lists the pads the same way.
- **Templates.** "New pad" offers Empty or a ready-made pad: Media, OBS, a Home Assistant example, Timers, Streaming, Spotify and PC-RGB.
- **Open as window.** A pad can sit in a window of its own, always on top if you pin it. The window does not take the keyboard focus, so a key that types text reaches the program you were in, a game for example. Windows come back at the next start.
- **Share.** Export a pad as a `.bcpad` file and import one as a new pad. Keys that run commands are counted in the import dialog, and "Import without commands" is the default.
- **Live keys.** Clock (digital or analog), PC info, timer, stopwatch and counter keys, status keys and GIFs show live on the DisplayPad, on virtual pads, in pad windows and on the phone.
- **Change a key quickly.** A click presses a key. A **right click** (on a phone: press and hold) opens that key's editor straight away and switches editing on, without pressing the key. If another key has changes you have not applied yet, the app asks first. On a phone with only the pad page, a long press opens the whole menu at this pad and key.

<p align="center">
  <img src="docs/4.0/virtual-pads-live-keys.png" alt="A virtual pad with clock and PC info keys" width="900"/>
</p>

---

## Keyboard: Everest Max

> **Everest Core owners:** the Core is the same keyboard as the Max without the numpad and the media dock, and it reports the same USB id, so the application currently shows those controls to everybody. `tools/everest_probe.py` reports what your keyboard says is attached. It reads only and needs no Python packages; please attach the file it writes to an issue and the screen can be taught to hide what is not there.

The keyboard is drawn from its layout data (ten layouts, detected from your desktop) with the numpad and the media dock when they are attached. Its page has tabs for **Profile**, **RGB**, **Key binding**, **Macro**, **Display Dial** and **Settings**.

### RGB lighting

<p align="center">
  <img src="docs/4.0/everest-max-rgb.png" alt="Everest Max: RGB effects" width="900"/>
</p>

Effects: Static, Colour wave, Tornado, Breathing, Reactive, Matrix, Yeti, Custom and Off, with speed, brightness, colours and direction. The picture shows the effect live. Settings save by themselves. Only Custom is saved in the keyboard; it forgets an effect when it loses power, so the last effect is sent again when the app starts and whenever the keyboard is plugged in (Settings > Lighting at start, on by default).

**Custom (per-key colours)** works like Individuell in Base Camp. The panel is a brush with an effect, colours, speed and direction. Click a key to paint it, drag a frame to paint every key in it, Ctrl-click to add to the selection. Single keys can run an effect of their own while the rest stay static. Changes are shown on the keyboard about 300 ms after the last one and saved into it after ten seconds without a change (or when you leave the page). The ring around the keyboard can be painted too, but not while the brush is an effect.

**Presets.** The row above the keyboard picks a colour preset: Synthwave, Ocean, Ember, Forest, Arctic, Galaxy, Shoreline, Gaming, Vim, Spectrum, Diagonal, Halo and Split come with the app. A preset paints every key and the ring at once (all keys static) and is saved into the keyboard right away. **Save as preset** keeps the picture you painted under a name of your own, **Delete** removes one of your own. Presets you saved in 3.x are in the list too. If the page is open on the PC and on a phone, a preset or a stroke on one shows on the other about a second later.

<p align="center">
  <img src="docs/4.0/everest-max-presets.png" alt="Everest Max: Custom with the preset row (Synthwave)" width="900"/>
</p>

**Light effects** in the rail of the keyboard (when [Lighting effects](#lighting-effects) is switched on) has the same settings as Settings > Light effects, plus what only the Everest Max can do: a music effect on the keys and the ring as a level meter.

### Key binding

<p align="center">
  <img src="docs/4.0/everest-max-keys.png" alt="Everest Max: key binding" width="900"/>
</p>

Click a key in the picture and give it a function. Every key of the main board, the numpad, D1 to D4 and the dock buttons can be bound. The list on the left shows the keys you changed.

- **Keyboard functions:** media keys, mouse buttons, a disabled key, another key, a key combination, profile switch. The keyboard does these itself, without the app.
- **Macro:** a macro of keys, text and delays that the keyboard can play is written into the keyboard and runs without the app.
- **Everything else** (program, folder, URL, OBS, plugin actions, other macros) makes the key send a spare function key that the app listens for on the keyboard. On Linux these are F14 to F19 and F24, because the desktop uses F13 and F20 to F23. The listener needs the input line of the udev rule (see [USB permissions](#usb-permissions-required-once-appimage--source-installs)); the screen says when it is missing.
- **D1 to D4** take a picture (from a file, the library or a plugin) and optional text over it. A new picture takes 45 to 60 seconds to write and Monitor Mode pauses meanwhile. A picture the key already shows is not written again.
- Turning the dial cannot be bound, as in Base Camp.

### Display Dial

<p align="center">
  <img src="docs/4.0/everest-max-display.png" alt="Everest Max: Display Dial, Monitor Mode and live values" width="900"/>
</p>

- **Display Dial:** which menus the dial shows, clock type (digital or analog, 12h or 24h), screensaver and turn-off times, the screensaver content and the menu colour. The picture of the dial follows your changes.
- **Monitor Mode:** shows CPU, GPU, RAM, disk, network and volume on the dial and runs the D-key actions. It starts by itself when the keyboard is plugged in. A job such as an upload pauses it and gives it back.
- **Live values** (a feature, see [Features page](#features-page)): our own values on the dial while Monitor Mode runs: the percent left of a running timer, the mic mute state, the progress of a Spotify track. These never write to the keyboard's flash.

### Macro, profiles and settings

- **Macro** holds the macro library inside the keyboard's frame.
- **Profile:** up to five software profiles with their own lighting, bindings, D-key pictures and dial settings. The keyboard's own profile slots are never used.
- **Settings:** firmware versions (read only, the app does not flash), time sync, game mode keys of the keyboard, indicator LEDs, lighting at start, keyboard layout, numpad and dock modules, factory reset (it asks first).

---

## Keyboard: Everest 60

<p align="center">
  <img src="docs/4.0/everest-60-rgb.png" alt="Everest 60: RGB effects" width="900"/>
</p>

The app detects whether the Everest 60 is ANSI or ISO and draws the matching keyboard.

- **RGB:** Static, Breathing, Colour wave, Tornado, Reactive, Matrix, Yeti, Custom and Off, with speed, brightness, one or two colours and direction.
- **Side LEDs:** the ring around the keyboard has its own colour and brightness.
- **Custom:** a per-key editor with the same controls as on the Everest Max. The preset row above the keyboard has six presets for the Everest 60, and your own (also those saved in 3.x). A preset only changes the picture on the page; **Apply** sends it to the keyboard.
- **Settings:** model and layout, the keyboard layout used for the pictures, and **Apply saved lighting**. The saved lighting is sent again whenever the keyboard is plugged in.

---

## Mouse: Makalu 67 / Makalu Max

<p align="center">
  <img src="docs/4.0/makalu-buttons.png" alt="Makalu 67: button assignment" width="900"/>
</p>

Settings save to the mouse and stay after a reboot. Tabs: **Profile**, **Button assignment**, **RGB**, **Macro** and **Settings**.

- **Button assignment:** click a button on the mouse or in the list. Remap any of the six buttons in four categories: Mouse, DPI, Scroll and **DPI Sniper** (hold the button to drop to a lower DPI; the mouse firmware does it, no software has to run). Changing the left button asks for a confirmation and reverts by itself if you do not confirm. Buttons you changed show in orange.
- **RGB:** Static, Rainbow, Breathing, Responsive, Custom (per LED), Yeti and Off.
- **Settings:** polling rate (125 to 1000 Hz), button response time, angle snapping, lift-off distance, and five DPI levels (50 to 19000). Pressing the DPI button on the mouse shows in the app.

<p align="center">
  <img src="docs/4.0/makalu-lighting.png" alt="Makalu 67: RGB lighting" width="440"/>
  <img src="docs/4.0/makalu-settings.png" alt="Makalu 67: polling rate and DPI levels" width="440"/>
</p>

### Makalu Max

The Makalu Max (PID `0x0002`) is detected and gets its own button layout, but every setting comes back as "Failed" ([#115](../../issues/115)). Base Camp for Windows drives the Max through a different library with a different protocol, which BaseCamp Linux does not speak yet.

The app helps to change that. On the Makalu page, and in the [bug report](#bug-report), there is a **Read out the mouse** button. It reads the mouse's settings memory and descriptors in about 30 seconds and writes nothing to the mouse. The result is saved with private parts removed and goes into the bug report. You can then send it by e-mail or attach it to #115. Without the app, `tools/makalu_max_probe.py` does the same as a single file (no install needed).

---

## MacroPad

<p align="center">
  <img src="docs/4.0/macropad-keys.png" alt="MacroPad: key binding" width="900"/>
</p>

The **MacroPad** (PID `0x0008`) is the DisplayPad's chassis with plain keycaps: twelve mechanical keys, M1 to M6 on the top row and M7 to M12 below, per-key RGB, no displays. It appears as soon as it is plugged in. There is no image upload and no page system. For button images, GIFs, fullscreen or pages see the [DisplayPad](#displaypad).

### Key binding

Click a key, pick what it does and press Apply. The action types are the DisplayPad's, minus the ones that need a screen: shell, URL, folder, program, OBS, macro, keypress, text and the types of the optional features. Plugin types show in the same menu. Bindings are stored in `~/.config/mountain-time-sync/macropad_actions.json` and read by the app, not written to the pad, so they work while BaseCamp Linux runs.

### RGB

<p align="center">
  <img src="docs/4.0/macropad-rgb.png" alt="MacroPad: RGB lighting" width="900"/>
</p>

- Effects: Static, Breathing, Wave, Tornado, Matrix, Yeti, Reactive A, B and C, Custom and Off.
- Brightness, speed where the effect has one, direction for Wave and Tornado, one or two colours.
- **Custom** lights every key in its own colour.
- **Save to pad** writes the current lighting into the pad's flash, so it survives a replug without the app.

### If the pad does something this page does not describe

Everything the lighting screen sends was measured on real hardware: the key report, all eleven effects, both direction mappings, the speed translation and the per-key colour path. Two owners ran the probe on their pads and wrote up what they saw in [issue #85](https://github.com/ramisotti13-eng/BaseCamp-Linux/issues/85). Thank you @FrankieDedo and @Thargorrr.

If your pad behaves in a way this page does not cover, run the probe and attach the file it writes:

```bash
curl -O https://raw.githubusercontent.com/ramisotti13-eng/BaseCamp-Linux/main/tools/macropad_probe.py
python3 macropad_probe.py
```

It reads and does not write: no flash, no key bindings, no firmware. On Linux it talks to `/dev/hidraw` itself and needs no Python packages; if it reports that it has no permission, run it once with `sudo`. The lighting test is opt-in with `--lighting` and is gone when you unplug the pad.

---

## Features page

<p align="center">
  <img src="docs/4.0/features.png" alt="Settings > Features: one switch per optional feature" width="900"/>
</p>

Everything optional has one switch on **Settings > Features**. On a new install every switch is off, except the system check. A feature that is off does nothing, and its page and key types are hidden. Keys you already made stay and wait. A switch acts at once, no restart. A feature that you already use is switched on by itself the first time 4.0 starts.

| Group | Features |
|-------|----------|
| Integrations | Spotify, Discord, Steam, OpenRGB, Companion, Home Assistant |
| Lighting | Session lighting, Light effects, Scenes |
| Extra keys | HTTP and MQTT keys, Timer keys, Weather and calendar keys, Window keys, Notification keys, Status keys, Profile keys, Sound keys into the microphone |
| Other | Game mode, Everest Max live values, Profiles follow the focused window, Downloads, Dashboard, Window on the DisplayPad, Remote access, System check |

A feature with settings has a **Settings** link beside its switch. The screenshot shows a mix of on and off switches.

**Inside the devices.** Light effects, Session lighting and Companion also show up in the rail of each device they work with, as soon as they are switched on (Everest Max > Light effects, Makalu > Session lighting, DisplayPad > Companion, and so on). There you see only what concerns that device; settings with the device's name in them change only that device, everything else is shared with Settings. Rules are added and deleted under Settings (the link "All devices"). On a phone only Light effects is there; the other two stay on the PC.

---

## Phone and remote access

<p align="center">
  <img src="docs/4.0/phone-pad.png" alt="A virtual pad on a phone" width="260"/>
  &nbsp;
  <img src="docs/4.0/phone-quick-access.png" alt="Quick access on a phone" width="260"/>
</p>

Phones and tablets in your home network can press your pads and, if you allow it, use the whole menu. Switch it on under **Settings > Remote access** (feature "Remote access"). The server listens on port 8780. Only the home network is allowed: connections from outside are turned away. The connection is plain HTTP, so use it in a network you trust.

<p align="center">
  <img src="docs/4.0/remote-access.png" alt="Settings > Remote access" width="900"/>
</p>

- **Pairing.** Press **Pair a device**. The app shows a QR code and an 8-character code, valid for 2 minutes. Scan the QR code with the phone's camera, or open the address and type the code. A paired phone stays paired for a year after its last visit, until you remove it under "Paired devices".
- **Pads.** A phone shows the real DisplayPad with its live key pictures and your virtual pads, and you press keys and switch pages.
- **The whole menu.** With the box "Phones may use the whole menu" (off by default) the phone opens the application's own interface in a layout for narrow screens: devices, profiles, macros, OBS and settings. Updates, the plugin installer, remote access itself, the factory reset and backups stay on the PC.
- **Shell commands.** With the box "Phones may set shell commands" off, a phone can set no shell, program or plugin actions. A paired phone may still set keypress and text actions, and those can type on the PC. Pair only your own devices.
- **Locked PC.** While the PC is locked, a phone's key presses and changes are refused, unless you tick "Phones may press keys while the PC is locked".
- **Home screen.** Both pages can go on the home screen. On an iPhone the icon has its own cookies, so pair once more from it.
- If the phone cannot open the page, allow the port (TCP) in the PC's firewall.

---

## Scenes and schedule

<p align="center">
  <img src="docs/4.0/scenes.png" alt="Settings > Scenes with a schedule" width="900"/>
</p>

A scene sets the lighting of several devices at once. **Settings > Scenes** (feature "Scenes"):

1. Press **New scene** and name it.
2. For each device pick what the scene does: leave it as it is, or set a lighting. **Capture current** stores the lighting every connected device has now. Single key colours and the PC lighting through OpenRGB cannot be read back, so set those by hand.
3. **Apply now** tries it.

Scenes can be started from a key (action type "Scene", also a macro step), from the tray menu and from the quick access page.

The **schedule** applies a scene at a time, or at sunrise or sunset with an offset in minutes, on the days you choose. Sunrise and sunset need your latitude and longitude, which stay on the PC. The schedule runs while BaseCamp Linux runs. "Catch up at start" applies the latest missed entry when the app starts or the PC wakes.

---

## Home Assistant

<p align="center">
  <img src="docs/4.0/home-assistant.png" alt="Settings > Home Assistant" width="900"/>
</p>

BaseCamp shows up in Home Assistant by itself through MQTT discovery. In Home Assistant you need an MQTT broker (the Mosquitto add-on is the usual one) and the MQTT integration. In BaseCamp open **Settings > Home Assistant**, enter the broker's address, port (1883, or 8883 with TLS), user name and password, press **Test connection**, tick **Connect to Home Assistant** and save.

Home Assistant then lists a device "BaseCamp Linux" and one device per Mountain device with:

- a light per keyboard, mouse and MacroPad (on/off, brightness, colour, effect) and the DisplayPad's backlight brightness,
- a "Profile" select for the Everest Max, Makalu and DisplayPad,
- a scene per BaseCamp scene,
- "PC locked" and "Connected" sensors.

Home Assistant can only change the lighting, the active profile and start scenes. It cannot run commands, macros or keys, and it cannot change BaseCamp's settings. Per-key colours are never written from it. The password stays on the PC.

---

## OpenRGB

BaseCamp can control the other RGB lighting of your PC through [OpenRGB](https://openrgb.org). Switch on the feature "OpenRGB". In OpenRGB open the SDK Server tab and click Start Server (or start OpenRGB with `--server`). The host and port (default `127.0.0.1:6742`) are under Settings > General > PC lighting (OpenRGB), with a **Test connection** button.

With it on you get key and macro step types for OpenRGB, a PC lighting entry in scenes, the "PC-RGB" pad template, and an option in session lighting to dim the PC lighting too. Untick the Mountain devices (keyboard, mouse, DisplayPad) in OpenRGB, so that the two programs do not fight over them.

---

## Bitfocus Companion

<p align="center">
  <img src="docs/4.0/companion.png" alt="Settings > Companion" width="900"/>
</p>

A DisplayPad page or a virtual pad can be a surface in [Bitfocus Companion](https://bitfocus.io/companion), through Companion's Satellite API (on by default, port 16622). Switch on the feature "Companion", set the host and port under **Settings > Companion**, and press **Test connection**. Then give a page to Companion with the box "This page belongs to Companion" under Key binding, or a virtual pad with the same box under Virtual pads. Companion draws the keys and runs the buttons.

Companion's buttons cannot switch BaseCamp pages. Hold key 1 for 2 seconds to leave a Companion page (the option is on by default).

---

## Discord

<p align="center">
  <img src="docs/4.2/discord.png" alt="Settings > Discord: the guide with the portal link and Copy buttons" width="900"/>
</p>

Keys that mute the microphone, deafen, push to talk, and join or leave a voice channel in the Discord app on this PC. The state shows on the key (red while muted). Turn it on under Settings, Features, then follow the steps on Settings, Discord: Discord only lets an application you registered yourself use these controls, so you create one in the Discord developer portal once (a name, the Client ID, a Client Secret, the redirect `http://localhost`), paste the two values and press Authorise. The secret and the authorisation stay on this PC. For push to talk, hold the key on the pad. Works with the Discord app, Flatpak, Vesktop and Canary on Linux, and with Discord on Windows.

## Steam

<p align="center">
  <img src="docs/4.2/steam-profile.png" alt="A profile page: choose the Steam game the profile switches for" width="900"/>
</p>

Keys for your Steam games, from the files Steam keeps on this PC (nothing goes online, no account, no Web API). Turn it on under Settings, Features. The key type "Steam" starts a game you pick by name, and "Use the cover" (or just applying a key without a picture) puts the game's cover on the key. A second kind of key shows the game that is running now, with its cover and how long it has been running. On a profile page, "Steam game..." next to Browse makes the profile switch while that game runs. It finds Steam in `~/.local/share/Steam`, the Flatpak folder and on Windows through the registry, reads every library folder (a library on an unplugged drive is simply left out), and works for Proton games as well.

## Pads on the home page

<p align="center">
  <img src="docs/4.2/home-pins.png" alt="The home page with a DisplayPad page and a virtual pad pinned as live cards" width="900"/>
</p>

Pin a DisplayPad page (DisplayPad, Key binding, the house button of a page) or a virtual pad (the house button of a pad) and it shows on the home page as a live card, on the PC and on the phone's menu. Click a key on a card to press it; a page that is not on the pad first offers "Show on the pad". Drag the cards (or Alt and the arrow keys) to put them in the order you want.

## Spotify keys

<p align="center">
  <img src="docs/4.0/displaypad-spotify-key.png" alt="A DisplayPad key with the Spotify action" width="900"/>
</p>

Switch on the feature "Spotify" and pick the action type **Spotify** for a key or a macro step. Actions: play/pause, previous and next song, play a song, album, playlist or artist from its address, show the current song (title, artist, cover), and Spotify's own volume (up, down, mute, set). It needs no Spotify account. It talks to the Spotify app on your PC through MPRIS, and uses `pactl` for the volume. The volume keys change only Spotify's own volume, not the system volume. A red flash on the key means that Spotify is closed, plays nothing, or the address is wrong.

---

## Lighting effects

<p align="center">
  <img src="docs/4.0/light-effects.png" alt="Settings > Light effects: a notification rule" width="900"/>
</p>

Switch on the feature "Light effects" and open **Settings > Light effects**.

- **Notifications make the lighting blink.** When an app shows a notification, the lighting blinks. A rule per app sets the colour, the pattern, the urgency and the devices. The app reads only the app name and the urgency of a notification, never the subject or the text. It can respect the desktop's "do not disturb" and has quiet hours. Nothing blinks while the PC is locked.
- **The lighting follows the music.** The lighting pulses with what the PC plays. The level comes from the sound source you choose, normally what the PC is playing now (`parec` or `pw-record`); nothing is recorded or saved. Choose the effect (brightness pulses, or a colour from quiet to loud), how strongly it swings (calm to strong) and the devices.
- **Music on the Everest Max keys.** The Everest Max can show the music on its keys through its live colour stream, many frames a second: Equalizer, Equalizer from the middle, Bass pulse, Wave, Rings, Sparks and Colour wheel. The ring around the keyboard can be a level meter at the same time. Nothing of this is saved into the keyboard; when the music stops or you switch it off, your own lighting is back.

<p align="center">
  <img src="docs/4.0/everest-max-light-effects.png" alt="Everest Max > Light effects: the music settings with the keyboard effect and the ring as a level meter" width="900"/>
</p>

Both only write live: nothing is saved to a device. The Makalu is left out because it saves every lighting change in its memory. The Everest 60 blinks for notifications, but is too slow for the music and does not take part. Each device also has these settings in its own rail as **Light effects** (see [Features page](#features-page)).

---

## Session lighting

Switch on the feature "Session lighting" and open **Settings > General > Lighting and power**. While the PC is locked, or without keyboard and mouse input for a number of minutes you choose, the lighting of your devices dims to a percentage or switches off. It comes back exactly as it was on unlock or on the next key press. Each device can be left out. The idle time is read from GNOME, KDE or logind; where none answers, the idle option is greyed out. Session lighting uses the same live commands as the brightness sliders and never writes to a device's memory.

<p align="center">
  <img src="docs/4.0/settings-general.png" alt="Settings > General: language, backup, lighting and power, game mode, OpenRGB" width="640"/>
</p>

---

## Game mode

<p align="center">
  <img src="docs/4.0/displaypad-profile-game-mode.png" alt="A profile with a program and game mode options" width="900"/>
</p>

A profile can switch on by itself when a program starts: pick the program on the Profile page. With the feature "Game mode" and the box "Allow game mode" in Settings > General, the profile can also do the following while its program runs:

- lock the Super key's launcher (KDE and GNOME),
- hold back notifications (do not disturb),
- apply a scene.

Everything is put back when the program ends. A line under the options says when your desktop cannot do one of them. The Everest Max has its own game mode in its Settings (Fn + Pause switches it on the keyboard).

---

## Quick access, search and dashboard

### Quick access

<p align="center">
  <img src="docs/4.0/quick-access.png" alt="Quick access: one card per plugged-in device" width="900"/>
</p>

The page after Home has a card per plugged-in device with what you change most: the active profile, the Everest effect and brightness, the Makalu DPI stage and lighting brightness, the DisplayPad brightness and page, the MacroPad brightness, and your scenes. The tray menu has a "Profile" entry per device too.

### Search

<p align="center">
  <img src="docs/4.0/search.png" alt="Search with Ctrl+K" width="900"/>
</p>

The magnifier in the top bar, or **Ctrl+K**, finds pages and settings by name. Pick a result with the arrows and Enter: the app jumps there and lights up the setting.

### Dashboard

<p align="center">
  <img src="docs/4.0/dashboard.png" alt="The tablet dashboard" width="900"/>
</p>

A page for a tablet beside your monitor. Switch on the feature "Dashboard", pair the tablet like a phone and open the Dashboard (the Dashboard button on the Virtual pads screen opens it on the PC). You arrange tiles yourself: clock, PC info, Now Playing and any of your virtual pads, in sizes 1x1, 2x1 and 2x2. The PC reads its numbers only while a dashboard is open.

---

## Macros

<p align="center">
  <img src="docs/4.0/macros.png" alt="Settings > Macros" width="900"/>
</p>

Macros are software-executed sequences that run when the assigned key is pressed. Open **Settings > Macros** to create and manage them. The Everest Max and the Makalu also show the macro library in a **Macro** tab of their own.

- **New macro, duplicate, delete.** Each macro has a unique name.
- **Steps.** Add steps at the bottom of the list, reorder them with the arrows, delete with the bin. A **Rec** button on a key step captures the next key you press.
- **Run** tries the macro at once. **Export** and **Import** share a macro as a JSON file.
- Changes save when you press **Apply**.

### Step types

| Step | Description | Value |
|------|-------------|-------|
| **Key Tap** | Press and release a key | Key name (e.g. `ctrl`, `a`, `f1`) |
| **Key Down** | Press and hold a key | Key name |
| **Key Up** | Release a held key | Key name |
| **Mouse Click** | Click a mouse button | `left`, `right`, `middle`, `back`, `forward` |
| **Mouse Move** | Move the cursor to an absolute position | `x, y` (e.g. `500, 300`) |
| **Mouse Scroll** | Scroll the mouse wheel | `up 3` or `down 5` |
| **Delay** | Wait before the next step | Milliseconds (e.g. `200`) |
| **Type Text** | Type a string | Any text |
| **Shell** | Run a shell command | Command (e.g. `firefox`) |
| **URL** | Open a URL in the default browser | URL |
| **Folder** | Open a folder in the file manager | Path |

With the optional features on, a step can also send an **HTTP** request or an **MQTT** message (it can wait for the answer, 5 seconds at most), switch a **profile**, control **Spotify**, set **OpenRGB** lighting or apply a **scene**.

Mouse paths (a recorded mouse movement) are recorded in the classic interface (`--classic`). This screen shows and keeps a recorded path but does not record one.

### Repeat modes

| Mode | Description |
|------|-------------|
| **Once** | Run the steps once |
| **N Times** | Repeat the steps a number of times |
| **Toggle** | The first key press starts looping, the second stops |

### Assigning macros to keys

Pick **Macro** as the action type for a DisplayPad key, a MacroPad key, or an Everest Max key. A list shows all macros by name.

### Input tools

Macros and the Keypress and Text actions need **xdotool** (X11) or **ydotool** (Wayland) to simulate the keyboard and the mouse:

```bash
# Fedora / Nobara
sudo dnf install xdotool

# Debian / Ubuntu
sudo apt install xdotool

# Arch / CachyOS / Manjaro
sudo pacman -S xdotool
```

The app uses whichever is available. The [system check](#system-check) tells you when neither is installed and can install it for you.

---

## OBS Studio

OBS connection settings live under **Settings > OBS**. Once connected, OBS actions (scene switch, record, stream) are available as an action type on all devices: the DisplayPad, the MacroPad, the Everest Max D-keys and virtual pads.

- Host, port and password. Leave the password empty to keep the saved one.
- **Connect & load scenes** and **Disconnect**.
- The scene list fills in after connecting.

---

## Plugins

BaseCamp Linux has a **plugin system** that lets you extend the app without modifying core files. Plugins are loaded from `~/.config/mountain-time-sync/plugins/` on startup.

### What plugins can do

- **Panel plugins**: Add a screen of their own with custom GUI content (these panels are CustomTkinter widgets and show in the classic interface for now: start with `--classic` to open one)
- **Action plugins**: Register new button action types for DisplayPad (K1-K12) and Everest Max (D1-D4)
- **Service plugins**: Run background tasks that start with the app and stop on shutdown
- **DisplayPad widgets**: Render live images onto DisplayPad buttons (e.g. live data, status indicators)
- **Everest Max D1 to D4 pictures**: Put a picture on a numpad D-key, for things that change now and then rather than live (see [docs/PLUGINS.md](docs/PLUGINS.md))
- **Combined**: A single plugin can be all of the above at once

### Plugin Manager

<p align="center">
  <img src="docs/4.0/plugins.png" alt="Settings > Plugins" width="900"/>
</p>

The **Plugins** entry under Settings shows all installed plugins with status, type badges and an enable/disable toggle. No restart needed to disable a plugin.

Below that, **Available plugins** lists everything published in the community repository [basecamp-plugins](https://github.com/ramisotti13-eng/basecamp-plugins), fetched on startup and refreshable with the reload button. One click installs a plugin into your config folder. Current entries are DisplayPad Clock, System Monitor, Philips Hue, Snippets, DisplayPad Pipe Text and DisplayPad Video. You can also install from a GitHub URL or a local folder through the manual install row, so a plugin you are still writing does not have to be published first.

<p align="center">
  <img src="docs/4.2/hue-key.png" alt="A DisplayPad key with the Hue action: the room Office, Brighter" width="900"/>
</p>

Philips Hue (1.5.0) adds the key action **Hue**: pick a light, a room or a scene from what your bridge knows, then what the key does (toggle, on, off, brighter, darker, brightness, colour, scene, scene on/off). "Scene on/off" switches a lit room off and sets the scene in a dark one, so one key does both. Nothing is typed. "Brighter" and "darker" change the brightness by 10 percent and are meant for "repeat while held".

The app also checks for plugin updates by itself, shortly after it starts and twice a day after that, whether or not the Plugins screen is ever opened. The Plugins entry in Settings then carries a blue badge with the number of updates, a message with a **Show** button says so once (if the app started into the tray, it waits until you open the window), and in the list each plugin with a newer version has a blue dot and the new version number. Select it for its **Update** button, or press **Update all** above the list to bring every one of them up to date from a single download. A restart of the app is needed so the new code is actually loaded.

> Plugins that need a third-party Python package (for example DisplayPad Video, which uses `opencv-python`) only work on a source install. The AppImage ships its own bundled interpreter and cannot see packages you installed with the system `pip`.

### Plugin pages

<p align="center">
  <img src="docs/4.0/plugin-page.png" alt="Settings > Plugins > Now Playing with its page" width="900"/>
</p>

A plugin can have a page under Settings > Plugins: text, pictures, progress bars, buttons, switches, sliders and lists, drawn by the window itself, so it works in the new interface without `--classic`. Now Playing uses it for the track, play / pause, mute and volume, and for its settings over several keys. How to give your plugin one is in [docs/PLUGINS.md](docs/PLUGINS.md#plugin-pages).

### Included: Now Playing

A bundled **Now Playing** plugin shows what's currently playing in your browser (YouTube, Spotify, etc.) via MPRIS:

- A page under Settings > Plugins with the cover, title, artist, progress, play/pause and volume/mute
- Live widget on any DisplayPad button, with the album cover when the player reports one (also from browsers installed as Flatpak)
- Across a block of DisplayPad keys: see [Now Playing over several keys](#now-playing-over-several-keys)
- Play/pause action type for button assignment
- Requires `playerctl` (`sudo dnf install playerctl` / `sudo apt install playerctl` / `sudo pacman -S playerctl`)

### Writing your own plugins

See **[docs/PLUGINS.md](docs/PLUGINS.md)** for the full plugin development guide with API reference, styling guide, thread safety rules, and complete example plugins. The examples also exist as folders you can copy straight into your plugins directory, under [docs/examples](docs/examples).

---

## Control interface and action chains

While the app is running it exposes a local control socket (`$XDG_RUNTIME_DIR/basecamp-control.sock`) so external programs can drive lighting, switch pages, push images and redefine keys, e.g. turn the keyboard red when a meeting is near. Keys can also chain several actions, jump to a page, or redefine another key.

```sh
# Everest 60 side ring to red
basecamp --ctl '{"cmd":"rgb","device":"everest60","args":["side-static","255","0","0"]}'

# Put the DisplayPad on a page, by the name you gave it
basecamp --ctl '{"cmd":"dp_page","page":"Editor"}'

# Back to the page you came from
basecamp --ctl '{"cmd":"dp_page","page":"prev"}'

# What is there? Devices, GUI tabs, DisplayPad pages and the page it is on
basecamp --ctl '{"cmd":"list"}'
```

`dp_page` makes the pad follow whatever you are doing. A wrapper script that flips to a page of code snippets while your editor is open, and back when it exits, is three lines:

```sh
#!/bin/sh
basecamp --ctl '{"cmd":"dp_page","page":"Editor"}'
"$@"
basecamp --ctl '{"cmd":"dp_page","page":"prev"}'
```

A page can carry a note and a short hint per key (the Note button under the key grid, and the hint field beside it). They come up in a small box whenever you switch to that page, from a key on the pad, the tray or `dp_page`: a cheat sheet for the keys under your hand. The box never takes the focus, so it cannot steal your typing, and a page without a note or hints stays silent. Add `"hints":false` to a `dp_page` command to switch without it.

Note that `page` and `dp_page` are two different things: `page` switches the GUI tab (`displaypad`, `everest60`, `macros`, ...), `dp_page` switches the pad's own key page. The app does not have to be visible for either, minimized to tray is fine.

See **[docs/CONTROL_INTERFACE.md](docs/CONTROL_INTERFACE.md)** for the full command list and the `page` / `set_key` action types.

---

## Settings, backup and updates

**Settings** is the gear at the right of the top bar. Its rail has General, Features, Macros, OBS, Scenes, Light effects, Companion, Home Assistant, Plugins, Remote access and System. A feature that is off hides its entry.

### Backup and restore

<p align="center">
  <img src="docs/4.0/settings-general.png" alt="Settings > General with Backup / Restore" width="640"/>
</p>

**Settings > General** has **Back up all settings...** and **Restore from a backup...**. The backup is one ZIP with profiles, virtual pads, pictures and libraries, macros, plugins and their settings. It does not hold the log or the pairing of your phones.

Restore checks the file first and shows what is in it, saves your current settings as an automatic backup beside the file, replaces them, keeps the pairing of your phones and restarts the app. A ZIP with paths outside the settings folder, links or absurd sizes is refused before anything is touched.

### Window size

The window opens at 1280 x 720, the size Mountain's Base Camp opens at, and can be made larger or down to 1100 x 700. It remembers its size and position for the next start. **Settings > General > Remember the window size** switched off makes it open at 1280 x 720 every time.

### Animations on keys

**Settings > General > Animations on keys** (on by default) lets the keys the app draws itself move; today that is the weather symbol. On the DisplayPad it moves about six times a second, and only while the page is shown and the pad is lit. Virtual pads, pad windows and the phone play it as a small GIF. Switched off, the weather key shows the still symbol. GIFs you put on a key are not affected.

### Profiles

The Everest Max, the Makalu and the DisplayPad each have a **Profile** page. A profile keeps the device's lighting, bindings, pictures and settings under a name. Switching writes the whole profile to the device. The profiles are in software; the devices' own profile slots are never used. Profiles are stored under `~/.config/mountain-time-sync/`. **Import 3.x profile...** in Settings > General brings in an old profile folder.

### Profiles that follow the focused window

A profile with a program can switch in two ways, chosen in the box next to the program on the Profile page: **while the program runs** (the way since 3.x) or **while its window has the focus**. So the terminal can have one set and the browser another, and both kinds of profile can exist side by side.

- **Switch it on first:** Settings > Features > "Profiles follow the focused window" (off by default; while it is off nothing watches the focus and a focus rule does nothing).
- **Which wins:** a window with the focus that matches a profile wins over a running program, which wins over the profile you chose by hand. When the focused window matches no profile any more, the device goes back to the profile it had before the first match. If two profiles match the same window, the one that is already active stays, otherwise the later one in the list wins.
- **No flicker:** a change of the focus counts after it has held 400 ms, so Alt+Tab through your windows does not run through the profiles.
- **How a window is matched:** by the program it belongs to (the same way as a running program) and by its window class (WM_CLASS, or the class of a KWin window), so Flatpak and Electron apps match by their app name too. Window titles are never read.
- **Where it works:** KDE Plasma on Wayland and X11 (a small KWin script tells the app, over the session bus), other desktops on X11, and Windows. GNOME on Wayland has no way for a program to see the focused window without an extension; there the switch is grey and says why. Game mode still follows "while the program runs" only.

### Automatic updates

On startup the app quietly asks GitHub if there is a newer release. If there is, three things happen at once:

1. A popup appears with two buttons (Update now or Later).
2. The **Settings** gear shows a badge, so the hint stays visible even if you dismissed the popup.
3. Settings > General > Update has a **Version history** with the notes of every version, and the release notes of a waiting update.

Click "Update now" and the app downloads the new version in the background with live progress, installs it, and offers a Restart button. A new major version always comes as a full AppImage. A smaller update can come as a source patch (a 200 KB tarball, named `overlay4-*` for 4.x) that installs in a couple of seconds.

Source updates are verified against a SHA-256 checksum that ships alongside the tarball on the GitHub release. A tarball without a checksum is treated as suspect, and a checksum mismatch aborts the install before anything is extracted. The extraction uses Python's `tarfile.data_filter`, which refuses path-traversal entries, symlinks pointing outside the destination and setuid bits.

The AUR package installs the AppImage, so it gets the popup like any other AppImage install. `paru -Syu` only brings something when a new AppImage is published, and pacman goes on showing the version of the AppImage it installed, not the one you run. From source the popup does not appear, since `git pull` is the update there; the gear still shows that there is something to pull.

### Autostart on Linux

The **Start at login** switch in Settings > General writes `~/.config/autostart/basecamp-linux.desktop` for you, with `--minimized` so the app starts in the tray. If you prefer to write it yourself, this works on GNOME, KDE, XFCE, Cinnamon and most other desktops:

```ini
[Desktop Entry]
Type=Application
Name=BaseCamp Linux
Exec=basecamp-linux --minimized
Icon=basecamp-linux
X-GNOME-Autostart-enabled=true
```

If you installed from the AppImage, replace `basecamp-linux` in the `Exec=` line with the full path to your AppImage. Started from the classic interface with `--classic`, the switch adds `--classic`. `--install` refreshes an existing entry with the AppImage's current path.

---

## System check

<p align="center">
  <img src="docs/4.0/system-check.png" alt="Settings > System: programs the keys need and the device rule" width="900"/>
</p>

Some functions use programs of your system, for example `xdotool` for keypress keys or `playerctl` for the Now Playing plugin. While a program is missing, the functions that need it are off. The system check (feature "System check", on by default) looks at start and offers to fix what is missing:

- **A start window** lists what is missing for the keys and features you use, and the device rule `99-mountain.rules` when it is missing or outdated. Answer Install, Later or "Don't ask again".
- **Install** runs your package manager. Your system asks for your password. On a system where the app cannot install (immutable systems, no `pkexec`), the window shows the command to run in a terminal.
- **Settings > System** shows every program, what it is for and what uses it right now.
- On Wayland it can set up the `ydotool` service (a udev rule for `/dev/uinput` and `ydotoold` at login). That changes your system, so it asks first.
- When you press a key that needs a missing program, a message says which.

---

## Bug report

<p align="center">
  <img src="docs/4.0/bug-report.png" alt="The bug report window lists every file before you save" width="900"/>
</p>

**Settings > General > Make a bug report...** lists the files, then saves one ZIP for a GitHub issue. It holds the app's log, your version, distribution, kernel, desktop and session, the devices it saw, the plugins, and your settings with the private things taken out: pairing tokens, shell and app commands, text and macro texts, URLs, HTTP headers and passwords show as `<hidden>`, your home folder as `~`, your user and host name are replaced. Look at the list before you save. **Send...** opens your mail program or the issue page; nothing is sent by the app itself.

If a Makalu Max is plugged in, the report can include the **read-out** of the mouse, see [Makalu Max](#makalu-max).

---

## Troubleshooting

### The classic interface starts instead of the new one

The terminal says why, in a line that starts with `[BaseCamp] The new interface cannot start`. From source, install pywebview and a web view as [From source](#from-source) describes. An AppImage older than 4.0 that updated itself cannot get the web view that way: download the 4.0 AppImage. `--web` starts the new interface without the fallback, so its own error shows.

### The new interface's window stays blank

Qt WebEngine, the AppImage's web view, runs its pages in a sandbox that needs
user namespaces. Where it cannot have them (started as root, Ubuntu 23.10 and
newer restricting them through AppArmor, or a container) the app switches the
sandbox off by itself and says so in the terminal. If the window still stays
blank, try `QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu"` in front of the command,
and tell us what the terminal shows. `--classic` works in any case.

### No update ever shows up (Arch, openSUSE and others)

Up to 3.2.0 the AppImage could not make HTTPS connections on distributions that keep their certificates somewhere else than Fedora does: the update check failed without a word, and the plugin list stayed empty. 3.2.1 fixes that, but an older AppImage cannot fetch 3.2.1 by itself. Start it once like this and take the update it then offers:

```bash
SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt ./BaseCamp-Linux-x86_64-fedora.AppImage
```

On openSUSE the file is `/etc/ssl/ca-bundle.pem`. The AUR package does this for you from 3.1.4-2 on.

### Keyboard Firmware

> **Important:** This software requires keyboard firmware **57** (the first number in the version string).
> The full version `57.24.20` refers to three separate components:
> - `57`: keyboard main firmware
> - `24`: numpad firmware
> - `20`: displaypad firmware
>
> If your version shows as `57.0.0`, your keyboard firmware is correct: the `.0.0` simply means the Numpad and Displaypad are not connected or not detected at that moment.
>
> If your keyboard firmware is not `57`, download and install it manually:
> **[Mountain_Everest_57.24.20.zip](https://mountain.gg/assets/Software/Mountain_Everest_57.24.20.zip)**

### Numpad / Displaypad not detected (version shows `57.0.0`)

If your Numpad or Displaypad firmware shows as `0`, the keyboard is not detecting them. Try the following steps:

1. **Unplug and reconnect** the Numpad and Displaypad cables to the keyboard.
2. **Power cycle** the keyboard by unplugging and replugging the main USB cable.
3. Run the Mountain Base Camp firmware updater on Windows with all components connected. It will detect and update the Numpad and Displaypad firmware automatically.
4. If a component is still not detected, try a different USB port or cable.

### Main display stuck on Mountain logo (rare)

In rare cases the Everest Max's main display shows the original Mountain logo and cannot be overwritten with a new image: the upload appears to complete but the logo stays.

**Cause:** The keyboard's internal flash controller gets into a stuck state.

**Fix:** reset the dial image with the control interface. This resets the flash controller and clears the stuck state:

```bash
basecamp --ctl '{"cmd":"everest_max.reset_dial"}'
```

### DisplayPad not detected / keys not rendered (USB interface quirk)

On some systems (seen on Ubuntu 24.04 / Linux Mint 22) the DisplayPad enumerates
but its command interface never appears, so the app shows it as *not connected*,
the startup logo is missing, and key images don't render. The kernel log shows:

```
usb 3-3: config 1 has an invalid interface number: 3 but max is 2
usb 3-3: config 1 has no interface number 2
usbhid 3-3:1.1: couldn't find an input interrupt endpoint
```

**Cause:** the DisplayPad reports its USB interfaces out of order and `usbhid`
rejects interface 3 (which BaseCamp needs for commands and key events).

**Fix** (thanks @FransM): tell `usbhid` to skip the broken input sync for this
device:

```bash
echo 'options usbhid quirks=0x3282:0x0009:0x4000' | \
  sudo tee /etc/modprobe.d/mountain-displaypad.conf
sudo update-initramfs -u   # Debian/Ubuntu/Mint
# Fedora/Nobora: sudo dracut --force
```

Then reboot. `0x4000` is `HID_QUIRK_NO_INPUT_SYNC`. After this the command
interface appears and the DisplayPad works normally.

---

## Translations

BaseCamp Linux ships in English and German and follows your system locale on first start. Pick the language in **Settings > General > Language**.

Every other language is one JSON file, without any programming: copy `lang/en.json` to `lang/<code>.json`, translate the values, and it appears in the language menu. `python3 tools/check_translation.py <code>` lists what is missing. The full guide is **[docs/TRANSLATING.md](docs/TRANSLATING.md)**. The phone pages show English or German for now.

---

## Support

If you find this project useful, consider supporting its development:

<p align="center">
  <a href="https://ko-fi.com/D1D61WIJRD"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Support me on Ko-fi" /></a>
</p>

---

## License

GPL v3 + Non-Commercial: free for personal and open-source use, commercial use prohibited. See [LICENSE](LICENSE) for details.

Credits: key designer symbols are [Tabler Icons](https://tabler.io/icons) 3.52.0 by Paweł Kuna, MIT licence (resources/icons/LICENSE).
