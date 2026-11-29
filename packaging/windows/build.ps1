# Builds the Windows release of Alpenglow:
#
#   dist\Alpenglow\                         the folder (packaging\windows\alpenglow.spec)
#   dist\Alpenglow-<version>-portable.zip   the same folder as a zip, with .sha256
#   dist\Alpenglow-<version>-setup.exe      the installer (alpenglow.iss), with .sha256,
#                                           when Inno Setup 6 (ISCC.exe) is found
#
#   pwsh -File packaging\windows\build.ps1 [-Python <python.exe>] [-NoInstaller] [-RequireInstaller]
#
# -Python: the Python to build with (it must have tools\windows\requirements-win.txt).
# Default: .venv-win\Scripts\python.exe of this checkout, made with `py -3.11` and the
# requirements when it does not exist. PyInstaller is installed into that Python from
# packaging\windows\requirements-build.txt (a no-op when the pinned version is there).
# The version is bundle_version.app_version() (APP_VERSION in gui.py).
# ISCC.exe: $env:ISCC, else on PATH, else the usual Inno Setup 6 folders.
param(
    [string]$Python = '',
    [switch]$NoInstaller,
    [switch]$RequireInstaller
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3

$here = $PSScriptRoot
$root = (Resolve-Path (Join-Path $here '..\..')).Path
Set-Location $root
$dist = Join-Path $root 'dist'
$work = Join-Path $root 'build\windows'
$name = 'Alpenglow'          # core/brand.py NAME (also the spec's folder and program)

function Invoke-Checked([string]$what, [scriptblock]$block) {
    & $block
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit $LASTEXITCODE)" }
}

# ---- Python ------------------------------------------------------------------
if (-not $Python) {
    $Python = Join-Path $root '.venv-win\Scripts\python.exe'
    if (-not (Test-Path $Python)) {
        Write-Output '>> .venv-win missing: creating it with Python 3.11'
        if (Get-Command py -ErrorAction SilentlyContinue) {
            Invoke-Checked 'venv' { py -3.11 -m venv (Join-Path $root '.venv-win') }
        } else {
            Invoke-Checked 'venv' { python -m venv (Join-Path $root '.venv-win') }
        }
        Invoke-Checked 'pip install requirements-win' {
            & $Python -m pip install --disable-pip-version-check -r (Join-Path $root 'tools\windows\requirements-win.txt') }
    }
}
if (-not (Test-Path $Python)) { throw "no Python at $Python" }
Invoke-Checked 'pip install requirements-build' {
    & $Python -m pip install --disable-pip-version-check -q -r (Join-Path $here 'requirements-build.txt') }

$version = (& $Python -c 'import bundle_version; print(bundle_version.app_version())').Trim()
if ($LASTEXITCODE -ne 0 -or -not $version) { throw 'could not read the version (bundle_version.app_version)' }
$numeric = (& $Python -c "import bundle_version; print('.'.join(map(str, bundle_version.numeric_version())))").Trim()
Write-Output ">> $name $version"

# ---- The folder ----------------------------------------------------------------
$folder = Join-Path $dist $name
Invoke-Checked 'PyInstaller' {
    & $Python -m PyInstaller --noconfirm --clean --log-level WARN `
        --distpath $dist --workpath $work (Join-Path $here 'alpenglow.spec') }
foreach ($exe in @("$name.exe", 'basecamp-controller.exe', 'makalu-controller.exe',
                   'everest60-controller.exe', 'basecamp-tray.exe')) {
    if (-not (Test-Path (Join-Path $folder $exe))) { throw "the build has no $exe" }
}

# ---- Code signing (DISABLED) -----------------------------------------------------
# A hook for later, nothing is signed today (no certificate; SmartScreen warns about an
# unsigned setup). To switch it on: set $signing to $true and ALPENGLOW_SIGNTOOL to a
# SignTool command line with $f where the file goes, e.g.
#   signtool.exe sign /fd sha256 /tr http://timestamp.example /td sha256 /a $f
# It signs the programs of the folder before they are zipped, and the setup and its
# uninstaller through Inno Setup's SignTool (alpenglow.iss, Sign).
$signing = $false
$signTool = $env:ALPENGLOW_SIGNTOOL
if ($signing -and $signTool) {
    Get-ChildItem $folder -Filter *.exe | ForEach-Object {
        $cmd = $signTool.Replace('$f', '"' + $_.FullName + '"')
        Invoke-Checked "signing $($_.Name)" { cmd.exe /d /c $cmd }
    }
} elseif ($signTool) {
    Write-Output '>> ALPENGLOW_SIGNTOOL is set, but code signing is switched off in build.ps1'
}

# ---- The portable zip ------------------------------------------------------------
function Write-Sha256([string]$file) {
    $hash = (Get-FileHash -Algorithm SHA256 $file).Hash.ToLowerInvariant()
    $line = "$hash  $([IO.Path]::GetFileName($file))`n"
    [IO.File]::WriteAllText("$file.sha256", $line, [Text.UTF8Encoding]::new($false))
}

$zip = Join-Path $dist "$name-$version-portable.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
Add-Type -AssemblyName System.IO.Compression.FileSystem
# The zip holds the folder Alpenglow\ itself, so it unpacks into one folder.
[IO.Compression.ZipFile]::CreateFromDirectory($folder, $zip,
    [IO.Compression.CompressionLevel]::Optimal, $true)
Write-Sha256 $zip

# ---- The installer ---------------------------------------------------------------
function Find-Iscc {
    if ($env:ISCC -and (Test-Path $env:ISCC)) { return $env:ISCC }
    $cmd = Get-Command iscc -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @()
    if (${env:ProgramFiles(x86)}) { $candidates += Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe' }
    if ($env:ProgramFiles) { $candidates += Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe' }
    if ($env:LOCALAPPDATA) { $candidates += Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe' }
    foreach ($c in $candidates) { if (Test-Path $c) { return $c } }
    return $null
}

$setup = $null
if (-not $NoInstaller) {
    $iscc = Find-Iscc
    if ($iscc) {
        $isccArgs = @("/DAppVersion=$version", "/DAppVersionNumeric=$numeric",
                      "/DSourceDir=$folder", "/DOutputDir=$dist")
        if ($signing -and $signTool) {
            # Inno Setup puts the file for $f; its own quoting is $q.
            $isccArgs += @('/DSign', "/Salpenglow=$($signTool.Replace('$f', '$q$f$q'))")
        }
        Invoke-Checked 'Inno Setup' { & $iscc /Q @isccArgs (Join-Path $here 'alpenglow.iss') }
        $setup = Join-Path $dist "$name-$version-setup.exe"
        if (-not (Test-Path $setup)) { throw "Inno Setup made no $setup" }
        Write-Sha256 $setup
    } elseif ($RequireInstaller) {
        throw 'Inno Setup 6 (ISCC.exe) not found'
    } else {
        Write-Output '>> Inno Setup 6 (ISCC.exe) not found: no installer, only the folder and the zip'
    }
}

# ---- Summary -------------------------------------------------------------------
$size = (Get-ChildItem $folder -Recurse -File | Measure-Object Length -Sum).Sum
Write-Output ('>> {0}  {1:N1} MB' -f $folder, ($size / 1MB))
foreach ($f in @($zip, $setup)) {
    if ($f) { Write-Output ('>> {0}  {1:N1} MB' -f $f, ((Get-Item $f).Length / 1MB)) }
}
