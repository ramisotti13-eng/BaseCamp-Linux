# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec of the Windows build: one folder, dist/Alpenglow/.

    Alpenglow.exe               the application (appentry.py: gui.run(), the
                                web interface in a WebView2 window; the classic
                                interface where that cannot open)
    basecamp-controller.exe     the Everest Max controller (emax_entry.py)
    makalu-controller.exe       the Makalu controller (makalu_entry.py)
    everest60-controller.exe    the Everest 60 controller (everest60_entry.py)
    basecamp-tray.exe           the tray icon (tray_entry.py)
    _internal/                  Python, the libraries and the data, shared by all five

The helpers keep the names the Linux build gives them (core/runtime.py
HELPER_PROGRAMS, with .exe: runtime.helper_program); the application finds
them beside its own program, as on Linux. Every program is a windowed one, so
none opens a console window, whoever starts it. The helpers give their
output through the pipes the application hands them.

The model is the Linux specs (BaseCamp-Linux.spec and the four helper specs);
what differs:
- pywebview's Windows backend (WinForms with WebView2 through pythonnet)
  instead of Qt WebEngine. The WebView2 runtime is the system's, never
  bundled; ui_web/launch.py says so when it is missing. pywebview's and
  pythonnet's own PyInstaller hooks bring its .NET assemblies, the
  WebView2 loader and Python.Runtime.dll; pyinstaller-hooks-contrib brings
  clr_loader's.
- comtypes and pycaw (Core Audio), the winrt packages (the media session),
  hidapi (hid.pyd carries the library; no separate DLL).
- No source overlay: _overlay_bootstrap.py is not a runtime hook here. The
  Windows build is updated by its setup, never by a source overlay, so a
  stray ~/.local/share/basecamp-linux/source-overlay cannot change it.
  BUNDLED_VERSION is carried all the same (the version this build was made
  from, in one file).
- No udev rule.

Built by packaging/windows/build.ps1 (pyinstaller --distpath dist).
"""
import ast
import importlib.util
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32 import versioninfo as vi

ROOT = os.path.abspath(os.path.join(SPECPATH, '..', '..'))
sys.path.insert(0, ROOT)

from bundle_version import app_version, bundle_version_data, numeric_version  # noqa: E402
from core import brand, runtime  # noqa: E402

# The web interface needs these on Windows; without them gui.run() would only
# ever start the classic interface, which a release must not ship by accident.
_missing = [m for m in ('webview', 'clr', 'clr_loader', 'comtypes', 'pycaw', 'hid',
                        'winrt.windows.media.control')
            if importlib.util.find_spec(m) is None]
if _missing:
    raise SystemExit('alpenglow.spec: %s not installed (tools/windows/requirements-win.txt)'
                     % ', '.join(_missing))


def _src(*parts):
    return os.path.join(ROOT, *parts)


VERSION = app_version()
_BUNDLE_VERSION = [bundle_version_data(workpath)]

# -- What the application needs -----------------------------------------------

# core.devices.install_all() imports the service modules by name at run time;
# gui.run() reaches ui_web through imports inside functions. Both whole.
_CORE_MODULES = collect_submodules('core')
_WEB_MODULES = collect_submodules('ui_web')

# pywebview picks its backend by importing webview.platforms.<name> inside a
# function; on Windows that is winforms, which loads edgechromium (WebView2)
# and, for a machine without WebView2, mshtml. clr is pythonnet.
_WEB_HIDDEN = ['webview', 'webview.platforms.winforms', 'webview.platforms.edgechromium',
               'webview.platforms.mshtml', 'webview.platforms.win32', 'clr', 'clr_loader']

# core/platform/*_win.py import these inside functions (found by the analysis
# all the same; named so a refactoring cannot lose them silently).
_WIN_HIDDEN = ['hid', 'comtypes', 'comtypes.client', 'pystray._win32',
               'winrt.runtime', 'winrt.system', 'winrt.windows.foundation',
               'winrt.windows.foundation.collections', 'winrt.windows.media.control',
               'winrt.windows.storage.streams', 'tzdata'] + collect_submodules('pycaw')

# The classic interface (gui_classic, loaded by gui._load_classic only when it
# starts) and what the Linux spec names besides.
_APP_HIDDEN = ['PIL', 'PIL._tkinter_finder', 'PIL._imagingtk', 'psutil', 'pystray',
               'obsws_python', 'devices.macros', 'devices.macros.panel', 'shared.macros',
               'devices.plugins', 'devices.plugins.panel', 'shared.plugins',
               'shared.plugin_api', 'gui', 'gui_classic']


def _plugin_imports():
    """What the bundled plugins import. They are data (plugins/, copied to the
    user's folder and imported from there), so the analysis never sees them;
    whatever they import must be in the bundle. Only names this Python can
    find; the plugins' own relative imports are left out."""
    found = set()
    for dirpath, _dirs, files in os.walk(_src('plugins')):
        for fn in files:
            if not fn.endswith('.py'):
                continue
            with open(os.path.join(dirpath, fn), encoding='utf-8') as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    found.update(a.name for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    found.add(node.module)
    keep = []
    for name in sorted(found):
        try:
            if importlib.util.find_spec(name.split('.')[0]) is not None:
                keep.append(name)
        except (ImportError, ValueError):
            pass
    return keep


# Toolkits and backends this build does not carry. Excluded so a build machine
# that happens to have them does not drag them in.
_EXCLUDES = ['PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'qtpy', 'gi',
             'webview.platforms.qt', 'webview.platforms.gtk', 'webview.platforms.cef',
             'webview.platforms.cocoa', 'webview.platforms.android']

_APP_DATAS = _BUNDLE_VERSION + [
    (_src('lang'), 'lang'),
    (_src('resources'), 'resources'),
    (_src('core', 'vpads', 'template_icons'), 'core/vpads/template_icons'),
    (_src('default_presets.json'), '.'),
    (_src('default_makalu_presets.json'), '.'),
    (_src('default_presets_60.json'), '.'),
    (_src('CHANGELOG.md'), '.'),
    (_src('plugins'), 'plugins'),
    (_src('ui_web', 'static'), 'ui_web/static'),
] + collect_data_files('tzdata')  # zoneinfo has no zones on Windows without it

ICON = _src('resources', 'app_icon.ico')


def _version_resource(description, program):
    """The program file's version resource: Task Manager shows its
    FileDescription as the process' name."""
    nums = numeric_version(VERSION)
    strings = [
        vi.StringStruct('CompanyName', brand.NAME),
        vi.StringStruct('FileDescription', description),
        vi.StringStruct('FileVersion', VERSION),
        vi.StringStruct('InternalName', program),
        vi.StringStruct('OriginalFilename', program + '.exe'),
        vi.StringStruct('ProductName', brand.NAME),
        vi.StringStruct('ProductVersion', VERSION),
        vi.StringStruct('Comments', brand.SUBTITLE),
    ]
    return vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[vi.StringFileInfo([vi.StringTable('040904B0', strings)]),
              vi.VarFileInfo([vi.VarStruct('Translation', [1033, 1200])])])


def _exe(analysis, name, description, *, helper):
    """A windowed program of the folder. A helper that fails shows no
    traceback dialog (nobody would close it, and the application waits for
    it); its error goes to the stderr the application reads."""
    return EXE(
        PYZ(analysis.pure),
        analysis.scripts,
        [],
        exclude_binaries=True,
        name=name,
        icon=ICON,
        version=_version_resource(description, name),
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=helper,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )


app = Analysis(
    [_src('appentry.py')],
    pathex=[ROOT],
    binaries=[],
    datas=_APP_DATAS,
    hiddenimports=(_APP_HIDDEN + _CORE_MODULES + _WEB_MODULES + _WEB_HIDDEN + _WIN_HIDDEN
                   + _plugin_imports()),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=_EXCLUDES,
    noarchive=False,
    optimize=0,
)

# -- The helpers --------------------------------------------------------------

# program -> (entry script, hidden imports, description). Every program of
# core/runtime.py HELPER_PROGRAMS must be here: the application starts it.
_HELPERS = {
    'basecamp-controller': ('emax_entry.py',
                            ['emax_controller', 'hid', 'usb', 'usb.core', 'usb.util',
                             'PIL', 'psutil', 'obsws_python',
                             'shared.ipc', 'shared.macros', 'shared.config'],
                            brand.NAME + ' Everest Max controller'),
    'makalu-controller': ('makalu_entry.py', ['hid', 'devices.makalu67.controller'],
                          brand.NAME + ' Makalu controller'),
    'everest60-controller': ('everest60_entry.py', ['hid', 'devices.everest60.controller'],
                             brand.NAME + ' Everest 60 controller'),
    'basecamp-tray': ('tray_entry.py',
                      ['pystray', 'pystray._win32', 'PIL', 'tray_helper', 'core.brand',
                       'core.platform.trayctl', 'core.platform.procstop'],
                      brand.NAME + ' tray icon'),
}
if set(_HELPERS) != set(runtime.HELPER_PROGRAMS):
    raise SystemExit('alpenglow.spec: helpers %s, core/runtime.py HELPER_PROGRAMS %s'
                     % (sorted(_HELPERS), sorted(runtime.HELPER_PROGRAMS)))

_programs = [_exe(app, brand.NAME, brand.NAME, helper=False), app.binaries, app.datas]
for _name, (_entry, _hidden, _description) in sorted(_HELPERS.items()):
    _a = Analysis(
        [_src(_entry)],
        pathex=[ROOT],
        binaries=[],
        datas=_BUNDLE_VERSION + ([(_src('lang'), 'lang'), (_src('resources'), 'resources')]
                                 if _name == runtime.TRAY_PROGRAM else []),
        hiddenimports=_hidden,
        hookspath=[],
        hooksconfig={},
        runtime_hooks=[],
        excludes=_EXCLUDES,
        noarchive=False,
        optimize=0,
    )
    _programs += [_exe(_a, _name, _description, helper=True), _a.binaries, _a.datas]

coll = COLLECT(
    *_programs,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=brand.NAME,
)
