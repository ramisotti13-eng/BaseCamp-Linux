#!/usr/bin/env bash
# Build a source-overlay tarball (no PyInstaller, takes seconds).
#
# Output: overlay4-<APP_VERSION>.tar.gz at the repo root, containing the
# user-side Python tree (gui.py + webui.py + core/ + shared/ + devices/ +
# ui_web/ + plugins/ + lang/ + default_*.json) plus a VERSION file. Upload that tarball to the
# matching GitHub release; the in-app updater will pick it up and extract
# it to ~/.local/share/basecamp-linux/source-overlay/ on the user's box.
#
# The name is not source-*: 3.x updaters take source-* and would put this 4.x
# tree on a 3.x AppImage without the web view (core/updates.py,
# OVERLAY_PREFIX). Under overlay4-* only 4.x picks it up; 3.x takes the
# release's full AppImage. Never attach a source-* file to a 4.x release.
#
# Native code (libusb, hidapi, customtkinter, pywebview and Qt WebEngine) is
# NOT in here — those still need a full AppImage rebuild when they change.

set -euo pipefail

cd "$(dirname "$0")"

VER=$(grep -oP 'APP_VERSION = "\K[^"]+' gui.py | head -1)
if [[ -z "$VER" ]]; then
    echo "Could not read APP_VERSION from gui.py" >&2
    exit 1
fi

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT

ROOT="$STAGE/source-overlay"
mkdir -p "$ROOT"

# Files & directories that belong in the overlay. Anything native, build
# artefact, or repo-meta is excluded by construction (we cherry-pick).
cp gui.py                       "$ROOT/"
cp gui_classic.py               "$ROOT/"      # the classic interface gui.py loads
cp tray_helper.py               "$ROOT/" 2>/dev/null || true
cp emax_controller.py           "$ROOT/" 2>/dev/null || true
cp default_presets.json         "$ROOT/" 2>/dev/null || true
cp default_presets_60.json      "$ROOT/" 2>/dev/null || true
cp default_makalu_presets.json  "$ROOT/" 2>/dev/null || true
cp CHANGELOG.md                 "$ROOT/"      # the version history the app shows
cp 99-mountain.rules            "$ROOT/"      # the udev rule the system check installs
cp -r lang                      "$ROOT/"
cp -r shared                    "$ROOT/"
cp -r core                      "$ROOT/"
cp -r devices                   "$ROOT/"
cp -r plugins                   "$ROOT/"
# The web interface (4.0): its Python and its page (ui_web/static: HTML, CSS,
# JS and fonts, about 1 MB, served as they are in git). ui_web/__init__.py
# finds the page beside itself, so in the overlay it is the overlay's page.
# pywebview and its backend are native and come with the AppImage only: an
# AppImage from before 4.0 gets this tree and starts the classic interface
# (gui.run(), ui_web/launch.py).
cp -r ui_web                    "$ROOT/"
cp webui.py                     "$ROOT/"
# resources/ (icons, splash images) is intentionally NOT in the overlay, it
# is static and would just bloat the tarball. The one exception is the key
# designer's symbol font (resources/icons, about 2.7 MB): an AppImage updated
# by overlay finds it there (core/key_designer.py looks in the overlay first).
mkdir -p "$ROOT/resources" && cp -r resources/icons "$ROOT/resources/"

# Drop __pycache__ and .pyc from copied trees — they'd just bloat the tarball
find "$ROOT" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find "$ROOT" -type f -name '*.pyc' -delete 2>/dev/null || true

echo "$VER" > "$ROOT/VERSION"

OUT="overlay4-${VER}.tar.gz"
SHA="${OUT}.sha256"
rm -f "$OUT" "$SHA"
tar -C "$STAGE" -czf "$OUT" source-overlay
# Sidecar checksum — the updater REQUIRES this file on the GitHub release
# and will refuse the source update if it's missing or doesn't match.
sha256sum "$OUT" | cut -d' ' -f1 > "$SHA"

SIZE=$(du -h "$OUT" | cut -f1)
echo "Built $OUT ($SIZE)"
echo "Checksum: $(cat "$SHA")"
echo "Upload BOTH '$OUT' and '$SHA' as release assets."
