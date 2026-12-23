# Installs the new build over an earlier release that is in use, then checks that the user's
# files are untouched, the leftovers are gone and the app starts. For a disposable Windows machine.
param(
    [Parameter(Mandatory)][string]$NewSetup,
    [string]$OldSetup = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$version = [regex]::Match((Get-Content "$root\app_local.py" -Raw), '(?m)^APP_VERSION = "([\d.]+)"').Groups[1].Value
$uninstallKeys = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
$desktop = [Environment]::GetFolderPath('Desktop')
$programs = [Environment]::GetFolderPath('Programs')
$oldName = 'AI Influencer Media Grabber'
$newName = 'Media Grabber'

function Assert($condition, $message) {
    if (-not $condition) { throw "FAILED: $message" }
    Write-Host "ok   $message"
}
function Install($setup) {
    $process = Start-Process $setup '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS=desktopicon /LOG=setup.log' -Wait -PassThru
    if ($process.ExitCode) { Get-Content setup.log -Tail 40; throw "Setup ended with code $($process.ExitCode)" }
}
function Installed { @(Get-ItemProperty $uninstallKeys -ErrorAction SilentlyContinue | Where-Object DisplayName -like '*Media Grabber*') }
function Start-App($folder) {
    $script:app = Start-Process "$folder\python_runtime\python.exe" 'app_local.py --no-browser' -WorkingDirectory $folder -PassThru -WindowStyle Hidden
    foreach ($i in 1..90) {
        try { return (Invoke-RestMethod 'http://127.0.0.1:5000/api/health_check' -TimeoutSec 2) } catch { Start-Sleep 1 }
    }
    throw 'The app did not start'
}
function Hashes($files) { ($files | ForEach-Object { (Get-FileHash $_).Hash }) -join ',' }

$userFiles = @()
$existing = $null
if ($OldSetup) {
    Install $OldSetup
    $existing = (Installed)[0].InstallLocation.TrimEnd('\')
    $old = Start-App $existing
    Write-Host "Running $($old.version) from $existing"
    $data = "$HOME\Documents\Media Grabber"
    $history = '[{"id": "keep-me", "url": "https://example.com/1", "title": "Kept", "uploader": "someone", "platform": "Instagram", "file_path": "C:\\kept.mp4", "timestamp": "2026-12-01 10:00:00"}]'
    $userFiles = "$data\Instagram\someone\video.mp4", "$data\Caption Projects\song\project.json", "$data\Fonts\Mine.ttf",
        "$data\cookies\cookies.txt", "$existing\static\fonts\custom\Mine.ttf", "$existing\ai_models\mine.bin"
    foreach ($file in $userFiles) {
        New-Item (Split-Path $file) -ItemType Directory -Force | Out-Null
        Set-Content $file "user content of $file"
    }
    Set-Content "$data\history.json" $history
    $before = Hashes $userFiles
    # The app can update its download tools itself, so a newer copy may already be there.
    $packages = "$existing\python_runtime\Lib\site-packages"
    Set-Content "$packages\yt_dlp\from_newer_version.py" ''
    New-Item "$packages\yt_dlp-2099.1.1.dist-info" -ItemType Directory -Force | Out-Null
    Set-Content "$packages\yt_dlp-2099.1.1.dist-info\METADATA" "Metadata-Version: 2.1`nName: yt-dlp`nVersion: 2099.1.1"
    # The old app is still running here, as it often is when someone installs an update.
}

Install $NewSetup
$entries = Installed
Assert ($entries.Count -eq 1) 'one installed app is listed in Windows'
Assert ($entries[0].DisplayVersion -eq $version) "Windows lists version $version"
Assert ($entries[0].DisplayName -like "$newName*") "Windows lists it as $newName"
$folder = $entries[0].InstallLocation.TrimEnd('\')
if ($existing) {
    Assert ($folder -eq $existing) 'the earlier version was replaced in its own folder'
    Assert ((Hashes $userFiles) -eq $before) 'user files are unchanged'
    Assert (-not (Test-Path "$packages\yt_dlp\from_newer_version.py")) 'download tools are not a mix of two versions'
}
Assert (Test-Path "$desktop\$newName.lnk") 'desktop shortcut has the new name'
Assert (-not (Test-Path "$desktop\$oldName.lnk")) 'old desktop shortcut is gone'
Assert (Test-Path "$programs\$newName\$newName.lnk") 'Start menu shortcut has the new name'
Assert (-not (Test-Path "$programs\$oldName")) 'old Start menu folder is gone'
$retired = [regex]::Matches((Get-Content "$root\installer.iss" -Raw), 'Type: files; Name: "\{app\}\\([^"]+)"') | ForEach-Object { $_.Groups[1].Value }
$left = @($retired | Where-Object { Test-Path "$folder\$_" })
Assert ($retired.Count -gt 0 -and $left.Count -eq 0) "none of the $($retired.Count) retired files are left $left"

$health = Start-App $folder
Assert ($health.version -eq $version) "the app starts as version $($health.version)"
Assert ((Invoke-WebRequest 'http://127.0.0.1:5000/' -UseBasicParsing).Content -like "*<title>$newName</title>*") 'the main screen opens'
$pins = Get-Content "$root\requirements.txt" | Where-Object { $_ -match '^(yt-dlp|gallery-dl)==' }
foreach ($pin in $pins) {
    $name, $wanted = $pin -split '=='
    $found = & "$folder\python_runtime\python.exe" -c "import importlib.metadata as m; print(m.version('$name'))"
    Assert ($found -eq $wanted) "$name is $wanted"
}
if ($existing) {
    Assert ((Get-Content "$data\history.json" -Raw) -like '*keep-me*') 'history is kept'
    Assert ((Hashes $userFiles) -eq $before) 'user files are unchanged after the app started'
}
Stop-Process $app.Id -Force

# The app stays next to the clock after its window closes, so it is often running when it is removed.
$health = Start-App $folder
$uninstaller = (Installed)[0].UninstallString.Trim('"')
Start-Process $uninstaller '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait
foreach ($i in 1..30) { if (-not (Installed)) { break }; Start-Sleep 1 }
$running = @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like "$folder\python_runtime\*" })
Assert ($running.Count -eq 0) 'uninstalling ends the running app'
Assert (-not (Test-Path "$folder\python_runtime\python.exe")) 'uninstalling removes the program'
if ($existing) { Assert ((Hashes $userFiles) -eq $before) 'user files are unchanged after uninstalling' }
