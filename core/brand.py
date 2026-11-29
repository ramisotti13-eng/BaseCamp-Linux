"""The product name and the identifiers of this application, in one place.

The application is called Alpenglow on Linux and on Windows. Up to
4.0 it was called BaseCamp Linux. Every name a user reads takes NAME (window
title, tray, About, notifications, the autostart entry's visible name); the
language files and the web interface's strings say "Alpenglow" as plain text
(the language system has no placeholder for it), checked by
tools/test_brand.py.

"Base Camp" (also "BaseCamp" in Mountain's file and service names) is
Mountain's own software. Texts about it are not about this application and
keep that name.

The technical ids below are what outside things depend on: a folder, a
package, a file name, a registry value. Each says KEEP (stays as it is, with
the reason) or CHANGE (takes the new name, with how an existing installation
is carried over). A KEEP that only goes away when the owner renames the
repository and the packages is marked "until the repository is renamed".

This module imports nothing, so a start-up file or a helper process can use it.
"""

#: The product name, everywhere a user reads it.
NAME = "Alpenglow"
#: What it is, in a line (About, desktop entries' Comment=, the README later).
SUBTITLE = "Unofficial software for Mountain Everest, Makalu and DisplayPad"
#: The name up to 4.0, for "formerly ..." texts only.
FORMER_NAME = "BaseCamp Linux"
#: "Alpenglow (formerly BaseCamp Linux)".
NAME_WITH_FORMER = "%s (formerly %s)" % (NAME, FORMER_NAME)

#: CHANGE. The User-Agent of the application's own web requests (update
#: check, downloads, URL actions). Nothing outside filters on it.
USER_AGENT = NAME

# ── KEEP ──────────────────────────────────────────────────────────────────────

#: KEEP. The configuration folder (~/.config/mountain-time-sync,
#: %APPDATA%\mountain-time-sync), on both systems: a new name would lose every
#: setting, profile and page of an existing installation, and a configuration
#: copied between the systems must land in the same place.
#: core/platform/paths.py APP_DIR_NAME.
CONFIG_DIR_NAME = "mountain-time-sync"

#: KEEP until the repository is renamed. The GitHub repository: the update
#: check (core/updates.py RELEASES_URL), the links to the project and its
#: issues, and the report address of the Makalu Max read-out all point there.
GITHUB_REPO = "ramisotti13-eng/BaseCamp-Linux"
REPO_URL = "https://github.com/" + GITHUB_REPO

#: KEEP until the packages are renamed. The AUR package (pacman -Q
#: basecamp-linux tells core/platform/install.py that the AUR installed it);
#: the same name for a Debian package.
PACKAGE_NAME = "basecamp-linux"

#: KEEP until the repository is renamed. The AppImage's file name
#: (BaseCamp-Linux-x86_64-<version>.AppImage, build_appimage_debian.sh) and
#: the program inside it (BaseCamp-Linux.spec): the in-app updater of an
#: installed copy and the users' own launchers look for these names.
APPIMAGE_PREFIX = "BaseCamp-Linux-x86_64"
FROZEN_PROGRAM = "BaseCamp-Linux"

#: KEEP. The Linux desktop id: the menu entry
#: (~/.local/share/applications/basecamp-linux.desktop), the autostart entry
#: (~/.config/autostart/basecamp-linux.desktop, shared/config.py
#: AUTOSTART_FILE) and the icon name. An existing autostart entry keeps
#: working under this file name; only its visible Name= changes
#: (core/platform/autostart.py migrate()). KDE and systemd also name the
#: autostart unit after it (app-basecamp-linux@autostart.service).
LINUX_DESKTOP_ID = "basecamp-linux"

#: KEEP. ~/.local/share/basecamp-linux: the source overlay of the in-app
#: update (_overlay_bootstrap.py, which runs before any of this is importable)
#: and the source install's files. Renaming it would drop an installed update.
DATA_DIR_NAME = "basecamp-linux"

#: KEEP (internal). The prefix of the Windows named objects: the device claim
#: mutexes (core/hw), the stop events of the controllers
#: (core/platform/procstop.py) and the tray's events
#: (core/platform/trayctl.py). Nobody sees them; old and new builds that see
#: the same names also keep out of each other's way.
WIN_OBJECT_PREFIX = "Local\\BaseCamp-"

#: KEEP (internal). %LOCALAPPDATA%\BaseCamp: the runtime folder on Windows
#: (control channel token, frames, media covers; core/platform/paths.py
#: runtime_dir). Short-lived files nobody opens by hand.
WIN_RUNTIME_DIR = "BaseCamp"

# ── CHANGE ────────────────────────────────────────────────────────────────────

#: CHANGE. The name of the Windows autostart value under
#: HKCU\Software\Microsoft\Windows\CurrentVersion\Run, which Task Manager and
#: Settings show as the program's name. An existing value of a former name is
#: moved over (with Task Manager's on/off mark) by
#: core/platform/autostart.py migrate().
WIN_RUN_VALUE = NAME
FORMER_WIN_RUN_VALUES = ("BaseCamp",)

#: CHANGE (new with the Windows build). The Windows release assets:
#: Alpenglow-<version>-setup.exe (the installer) and
#: Alpenglow-<version>-portable.zip (the portable folder), each with a
#: `.sha256` sidecar (packaging/windows/build.ps1, alpenglow.iss
#: OutputBaseFilename). The in-app updater recognises them by this prefix and
#: these endings, case-insensitively (core/updates.py windows_asset).
WIN_ASSET_PREFIX = NAME + "-"
WIN_SETUP_SUFFIX = "-setup.exe"
WIN_PORTABLE_SUFFIX = "-portable.zip"
