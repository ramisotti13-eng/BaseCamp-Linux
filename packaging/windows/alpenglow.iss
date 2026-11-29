; Inno Setup 6 script of the Windows installer of Alpenglow.
;
; Built by packaging\windows\build.ps1, which passes the version and the folders:
;   ISCC /DAppVersion=4.1.0 /DAppVersionNumeric=4.1.0.0 /DSourceDir=<dist\Alpenglow> /DOutputDir=<dist> alpenglow.iss
; Output: Alpenglow-<version>-setup.exe.
;
; Per user, no administrator rights: {localappdata}\Programs\Alpenglow, a Start menu
; entry, an optional desktop icon, optionally "start with Windows". A running
; Alpenglow is asked to quit before the files are replaced (and ended when it does not).
;
; Silent mode for the in-app updater:
;   Alpenglow-<version>-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
; installs over the existing copy (same folder, same choices) and starts Alpenglow
; again afterwards; /NOLAUNCH leaves it closed. A silent setup does not touch the
; autostart entry: that is the application's own setting.
;
; The uninstaller removes the program and its entries (Start menu, desktop, the
; autostart value). It leaves the configuration in %APPDATA%\mountain-time-sync
; alone (core/brand.py CONFIG_DIR_NAME: profiles, pages, settings), so a later
; install finds everything again.
;
; Names from core/brand.py, written out (tools/test_windows_packaging.py checks
; that they agree): NAME, SUBTITLE, WIN_RUN_VALUE, REPO_URL.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric "0.0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\Alpenglow"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

#define AppName "Alpenglow"
#define AppExe "Alpenglow.exe"
#define AppSubtitle "Unofficial software for Mountain Everest, Makalu and DisplayPad"
#define RepoUrl "https://github.com/ramisotti13-eng/BaseCamp-Linux"
; The autostart value: the same one the application writes (core/platform/autostart.py,
; RUN_VALUE = core/brand.py WIN_RUN_VALUE) with the same command line
; (shared/config.py _autostart_exec: the program with --minimized).
#define RunValue "Alpenglow"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
#define ApprovedKey "Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"

[Setup]
; Never change the AppId: it is how a new setup finds the installed copy.
AppId={{16C3C190-6374-46FD-9ABB-58AB04A12788}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppComments={#AppSubtitle}
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
AppUpdatesURL={#RepoUrl}/releases
VersionInfoVersion={#AppVersionNumeric}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DisableDirPage=yes
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=..\..\resources\app_icon.ico
OutputDir={#OutputDir}
OutputBaseFilename={#AppName}-{#AppVersion}-setup
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=auto
SetupMutex={#AppName}-setup
SetupLogging=yes
; Programs still holding files of {app} after the quit in PrepareToInstall (below)
; are closed through the Restart Manager; Alpenglow is started again by [Run].
CloseApplications=yes
RestartApplications=no
; ---- Code signing (DISABLED) ---------------------------------------------------------
; A hook for later; nothing is signed today. build.ps1 defines Sign and passes the
; SignTool "alpenglow" (/Salpenglow=...) only when signing is switched on there.
#ifdef Sign
SignTool=alpenglow
SignedUninstaller=yes
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
english.AutostartGroup=Start:
german.AutostartGroup=Start:
english.AutostartTask=Start %1 when I sign in to Windows
german.AutostartTask=%1 bei der Anmeldung an Windows starten

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "{cm:AutostartTask,{#AppName}}"; GroupDescription: "{cm:AutostartGroup}"; Flags: unchecked

[InstallDelete]
; The bundled libraries of the version before: a new build brings its own set, and an
; old module left beside it must not be picked up.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; Comment: "{#AppSubtitle}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Comment: "{#AppSubtitle}"; Tasks: desktopicon

[Registry]
; Start with Windows, chosen in an interactive setup. Task Manager's "disabled" mark of
; an earlier entry is removed with it, as the application's enable() does.
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "{#RunValue}"; ValueData: """{app}\{#AppExe}"" --minimized"; Tasks: autostart; Check: not WizardSilent
Root: HKCU; Subkey: "{#ApprovedKey}"; ValueType: none; ValueName: "{#RunValue}"; Flags: deletevalue dontcreatekey; Tasks: autostart; Check: not WizardSilent
; The uninstaller removes the entry however it was made (by this setup or in the
; application); nothing is written here at install time.
Root: HKCU; Subkey: "{#RunKey}"; ValueType: none; ValueName: "{#RunValue}"; Flags: uninsdeletevalue dontcreatekey
Root: HKCU; Subkey: "{#ApprovedKey}"; ValueType: none; ValueName: "{#RunValue}"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; The silent setup of the in-app updater starts the application again.
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: StartAfterSilentSetup

[Code]
// True when the command line has `Name` (e.g. /NOLAUNCH), in any case.
function HasParam(const Name: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), Name) = 0 then
      Result := True;
end;

function StartAfterSilentSetup: Boolean;
begin
  Result := WizardSilent and not HasParam('/NOLAUNCH');
end;

// The running programs of {app}: Alpenglow.exe, the controllers, the tray. Counted, or
// ended when Terminate is set. Through WMI; only this user's processes show a path.
function AppProcesses(Terminate: Boolean): Integer;
var
  Locator, Service, Items, Item: Variant;
  Dir, Path: String;
  I: Integer;
begin
  Result := 0;
  Dir := Lowercase(AddBackslash(ExpandConstant('{app}')));
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Items := Service.ExecQuery('SELECT ProcessId, ExecutablePath FROM Win32_Process');
    for I := 0 to Items.Count - 1 do
    begin
      Item := Items.ItemIndex(I);
      if not VarIsNull(Item.ExecutablePath) then
      begin
        Path := Item.ExecutablePath;    // a Variant: into a String first
        Path := Lowercase(Path);
        if Pos(Dir, Path) = 1 then
        begin
          Result := Result + 1;
          if Terminate then
            Item.Terminate(0);
        end;
      end;
    end;
  except
    Log('Listing the running programs failed: ' + GetExceptionMessage);
  end;
end;

// Ask a running Alpenglow to quit the way its tray's Quit does (the control channel:
// Alpenglow.exe --ctl {"cmd":"quit"}), so its controllers stop cleanly and give the
// devices their lighting back; end what is still running after 20 seconds.
procedure QuitRunningApp;
var
  Code, Waited: Integer;
begin
  if AppProcesses(False) = 0 then
    Exit;
  Log('Alpenglow is running: asking it to quit');
  if FileExists(ExpandConstant('{app}\{#AppExe}')) then
    Exec(ExpandConstant('{app}\{#AppExe}'), '--ctl "{\"cmd\":\"quit\"}"', '',
         SW_HIDE, ewWaitUntilTerminated, Code);
  Waited := 0;
  while (AppProcesses(False) > 0) and (Waited < 20000) do
  begin
    Sleep(250);
    Waited := Waited + 250;
  end;
  if AppProcesses(False) > 0 then
  begin
    Log('Alpenglow did not quit in time: ending its processes');
    AppProcesses(True);
    Sleep(1000);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitRunningApp;
  Result := '';
end;

function InitializeUninstall: Boolean;
begin
  QuitRunningApp;
  Result := True;
end;
