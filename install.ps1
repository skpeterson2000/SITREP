# SITREP installer for Windows.
#
# SITREP needs only Python's standard library, 3.11 or newer, so there is no
# virtual environment and nothing for pip to fetch. What this does: finds
# that Python (and offers it, through winget, when there is none), builds
# SITREP.exe with SITREP's icon on it, and offers SITREP on the Start Menu
# and the desktop. A portable copy, the zip with python\ in it, brings its
# own Python and needs only the last two.
#
#     powershell -ExecutionPolicy Bypass -File install.ps1
#
# The execution policy on a Windows client defaults to Restricted, which is
# why that first part is not optional. It applies to this one command and
# changes nothing about the machine. It runs from wherever this folder is:
# there is no path in it to edit.
#
# Why SITREP.exe is built here and not downloaded: an unsigned .exe from the
# internet gets Windows' "unrecognized app" screen, and the way past it is
# hidden on purpose. One compiled on this machine, from source in this
# folder, is this machine's own.

[CmdletBinding()]
param(
    [switch]$Shortcut,      # put SITREP on the Start Menu and the desktop without asking
    [switch]$Yes,           # install whatever is missing without asking
    [switch]$NoInstall,     # only say what is missing; install nothing
    [switch]$Remove,        # take the shortcuts and SITREP.exe away again
    [switch]$Help
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$name = 'SITREP'
$icon = Join-Path $root 'sitrep\static\icons\sitrep.ico'
$exe = Join-Path $root 'SITREP.exe'
$cmd = Join-Path $root 'sitrep.cmd'
$menuLink = Join-Path ([Environment]::GetFolderPath('Programs')) 'SITREP.lnk'
$deskLink = Join-Path ([Environment]::GetFolderPath('Desktop')) 'SITREP.lnk'

function Ok   ($m) { Write-Host "  [ ok ]  $m"  -ForegroundColor Green }
function Miss ($m) { Write-Host "  [miss]  $m"  -ForegroundColor Yellow }
function Warn ($m) { Write-Host "  [warn]  $m"  -ForegroundColor Yellow }
function Bad  ($m) { Write-Host "  [FAIL]  $m"  -ForegroundColor Red }

if ($Help) {
    Write-Host @"

  SITREP on Windows

    powershell -ExecutionPolicy Bypass -File install.ps1
    ... -Shortcut     put SITREP on the Start Menu and the desktop without asking
    ... -Yes          install Python if it is missing, without asking
    ... -NoInstall    only say what is missing; install nothing
    ... -Remove       take the shortcuts and SITREP.exe away again

  Afterwards, start SITREP from the Start Menu, the desktop, SITREP.exe or
  sitrep.cmd. It opens in this machine's browser.

"@
    exit 0
}

Write-Host ""
Write-Host "  SITREP - Windows install" -ForegroundColor Cyan
Write-Host "  $root"
Write-Host ""

if ($Remove) {
    foreach ($f in @($menuLink, $deskLink, $exe)) {
        if (Test-Path $f) { Remove-Item -Force $f; Ok "removed $f" }
    }
    Write-Host "  The folder itself, and the settings in it, are left as they are."
    exit 0
}

# Windows puts Desktop and Documents on OneDrive by default, so this is
# where a zip gets unzipped. Said once, not blocked: it works, but the
# state SITREP keeps (its report log, incidents, the P25 history) is then
# synced too, and "files on demand" can turn one of them into a cloud
# placeholder. A folder off the sync, C:\SITREP say, has neither problem.
if ($root -like '*OneDrive*') {
    Warn "this folder is inside OneDrive, so what SITREP keeps here is synced too."
    Write-Host "          It works, but a copy in a folder OneDrive does not sync - C:\SITREP, say -"
    Write-Host "          cannot be broken by a file going online-only."
}

$interactive = -not [Console]::IsInputRedirected
function Ask ($question) {
    # Yes unless the answer starts with n. Nobody at the keyboard: no.
    if (-not $interactive) { return $false }
    $answer = Read-Host "  $question [Y/n]"
    return -not ($answer -and $answer.Trim().ToLower().StartsWith('n'))
}

# ---------------------------------------------------------------- python
# The py launcher is the reliable way to find a real Python on Windows:
# "python" on PATH is often the Microsoft Store stub, which is not one.
function Find-Python {
    foreach ($try in @(@('py', '-3'), @('python'), @('python3'))) {
        $found = Get-Command $try[0] -ErrorAction SilentlyContinue
        if (-not $found) { continue }
        $extra = @()
        if ($try.Count -gt 1) { $extra = $try[1..($try.Count - 1)] }
        try {
            $v = & $found.Source @extra -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $v) {
            return @{ Exe = $found.Source; Args = $extra; Version = $v.Trim() }
        }
    }
    return $null
}

function Too-Old ($version) {
    $parts = $version.Split('.')
    return ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 11))
}

$portable = Join-Path $root 'python\python.exe'
if (Test-Path $portable) {
    $v = (& $portable -c "import sys; print('%d.%d' % sys.version_info[:2])").Trim()
    Ok "portable copy - python $v is bundled with it"
} else {
    $py = Find-Python
    if ($py -and (Too-Old $py.Version)) {
        Miss "python $($py.Version) is here, but SITREP needs 3.11 or newer"
        $py = $null
    }
    if (-not $py) {
        $winget = Get-Command winget -ErrorAction SilentlyContinue
        Miss "Python 3.11 or newer is not installed - SITREP is written in it"
        if ($NoInstall) {
            Write-Host "          (-NoInstall: not offered. Get it from https://www.python.org/downloads/windows/)"
        } elseif (-not $winget) {
            Write-Host "          winget is not on this machine. Get Python from"
            Write-Host "          https://www.python.org/downloads/windows/ and run this again."
        } elseif ($Yes -or (Ask "Install Python 3.12 now with winget?")) {
            Write-Host "          Installing Python ..."
            & $winget.Source install --id Python.Python.3.12 --exact --silent --accept-source-agreements --accept-package-agreements | Out-Null
            $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                        [Environment]::GetEnvironmentVariable('Path', 'User')
            $py = Find-Python
        }
    }
    if (-not $py) {
        Bad "no Python 3.11 or newer. Install it from python.org (tick 'Add python.exe"
        Write-Host "          to PATH') and run this again."
        exit 1
    }
    Ok "python $($py.Version) - SITREP needs nothing else"
}

# --------------------------------------------------------------- SITREP.exe
# The thing a person double-clicks, with the program's own icon on it. A
# .cmd cannot carry one; a small SITREP.exe that starts sitrep.cmd beside it
# can, and every Windows has the C# compiler to build it with (it ships in
# the .NET Framework). Source in tools\launcher\SITREP.cs; built here, not
# committed.
$csc = Join-Path ([Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()) 'csc.exe'
if (Test-Path $csc) {
    & $csc /nologo /target:winexe /optimize+ "/out:$exe" "/win32icon:$icon" `
        /reference:System.Windows.Forms.dll (Join-Path $root 'tools\launcher\SITREP.cs') | Out-Null
    if ($LASTEXITCODE -eq 0 -and (Test-Path $exe)) { Ok "SITREP.exe built, with its icon - double-click that" }
    else { Warn "SITREP.exe would not build; sitrep.cmd starts SITREP just the same" }
} else {
    Warn "no C# compiler at $csc; sitrep.cmd starts SITREP just the same"
}

# --------------------------------------------------------------- shortcuts
# SITREP on the Start Menu and the desktop, with its icon: the way a
# Windows program is found and started. Offered; -Shortcut says yes without
# asking, and a shortcut already there is refreshed, since it points at this
# folder and a copy that moved would otherwise leave one pointing at nothing.
function Write-Link ($path) {
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($path)
    $s.TargetPath = if (Test-Path $exe) { $exe } else { $cmd }
    $s.WorkingDirectory = $root
    $s.Description = 'SITREP - alerts, incidents and radio round the station, on a map'
    $s.IconLocation = "$icon,0"
    $s.WindowStyle = 7                 # the console minimized; the window is the browser's
    $s.Save()
}
$want = $Shortcut -or $Yes -or (Test-Path $menuLink) -or (Test-Path $deskLink)
if (-not $want -and -not $NoInstall) { $want = Ask "Put SITREP on the Start Menu and the desktop, with its icon?" }
if ($want) {
    foreach ($link in @($menuLink, $deskLink)) {
        try { Write-Link $link; Ok "shortcut: $link" }
        catch { Warn "could not write $link : $($_.Exception.Message)" }
    }
}

# ------------------------------------------------- what is not here, said
Write-Host ""
Miss "the full-screen kiosk (launch.sh) is for a Linux unit; here SITREP opens in the browser"
Write-Host "          OP25, SongBird and GhostNet run on their own Pis; Settings points SITREP at"
Write-Host "          them over the network. The first start may ask Windows Firewall to let"
Write-Host "          SITREP answer other machines: allow it for private networks only."
Write-Host ""
Write-Host "  Start SITREP with the Start Menu, the desktop shortcut, or:" -ForegroundColor Cyan
Write-Host "      .\sitrep.cmd"
Write-Host "  It opens at http://localhost:8095/"
Write-Host ""
