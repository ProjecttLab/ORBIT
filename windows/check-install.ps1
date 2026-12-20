# Runs in a fresh Windows runner profile. Check the real per-user registrations.
$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:LOCALAPPDATA 'Programs\ORBIT'
$app = Join-Path $folder 'ORBIT.exe'
$linkPath = Join-Path ([Environment]::GetFolderPath('Programs')) 'ORBIT.lnk'
$desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'ORBIT.lnk'
$uninstall = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ProjecttLab.ORBIT.Desktop_is1'
$appPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\App Paths\ORBIT.exe'
$wsh = New-Object -ComObject WScript.Shell

function Start-CheckedProgram([string]$File, [string[]]$Flags) {
    $p = Start-Process -FilePath $File -ArgumentList $Flags -Wait -PassThru
    if ($p.ExitCode -ne 0) {
        Get-Content "$env:TEMP\orbit-smoke-error.txt" -ErrorAction SilentlyContinue
        throw "$File exited with code $($p.ExitCode)"
    }
}

function Test-OrbitRegistration {
    if (!(Test-Path $app)) { throw "Missing installed EXE $app" }
    foreach ($shortcut in @($linkPath, $desktop)) {
        if (!(Test-Path $shortcut)) { throw "Missing $shortcut" }
        $target = $wsh.CreateShortcut($shortcut).TargetPath
        if ($target -ne $app) { throw "Incorrect shortcut target $target" }
        Write-Output "Verified $shortcut -> $target"
    }
    $info = Get-ItemProperty -Path $uninstall
    if ($info.DisplayName -ne 'ORBIT' -or !$info.UninstallString -or
        $info.DisplayVersion -ne (Get-Content VERSION -Raw).Trim()) {
        throw 'Incorrect Windows Installed apps entry'
    }
    if ((Get-Item $appPath).GetValue('') -ne $app) { throw 'App Paths registration is missing' }
    Write-Output "Verified Installed apps, App Paths and uninstaller for $($info.DisplayVersion)"
}

function Test-OrbitStartMenu {
    # Some Server images have no interactive Start shell. In that case the
    # shortcut and registry checks above still run and remain mandatory.
    if (!(Get-Command Get-StartApps -ErrorAction SilentlyContinue)) {
        Write-Warning 'Windows Start catalog unavailable on this server'
        return
    }
    $entries = @(Get-StartApps)
    if (!$entries.Count) {
        Write-Warning 'Windows Start catalog returned no entries in this session'
        return
    }
    for ($i = 0; $i -lt 15; $i++) {
        $items = @(Get-StartApps -Name 'ORBIT' | Where-Object { $_.Name -eq 'ORBIT' })
        if ($items.Count) {
            Write-Output "Windows Start catalog found ORBIT with ID $($items[0].AppID)"
            return
        }
        Start-Sleep -Seconds 1
    }
    throw 'ORBIT missing from Get-StartApps'
}

function Uninstall-Orbit {
    Start-CheckedProgram (Join-Path $folder 'unins000.exe') @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART')
    foreach ($entry in @($app,$desktop,$linkPath,$appPath,$uninstall)) {
        if (Test-Path $entry) { throw "Uninstall left $entry" }
    }
}

if ((Test-Path $app) -or (Test-Path $uninstall) -or (Test-Path $linkPath) -or (Test-Path $desktop)) {
    throw 'Installation tests require a clean disposable Windows profile.'
}
$flags = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART')
Start-CheckedProgram '.\dist\ORBIT-Setup.exe' $flags
Test-OrbitRegistration
Test-OrbitStartMenu
# Move only the shortcut made in the clean test account. Setup should restore it.
Move-Item -LiteralPath $linkPath -Destination (Join-Path $env:RUNNER_TEMP 'old-orbit-shortcut.lnk')
Start-CheckedProgram '.\dist\ORBIT-Setup.exe' $flags
Test-OrbitRegistration
Test-OrbitStartMenu
Write-Output 'Verified that Setup restores a missing Start shortcut.'
Start-CheckedProgram ($wsh.CreateShortcut($linkPath).TargetPath) @('--smoke-test')
# Simulate the old updater replacing the installed executable.
Copy-Item '.\dist\ORBIT.exe' $app -Force
Start-CheckedProgram $app @('--smoke-test')
Test-OrbitRegistration
Uninstall-Orbit
# Simulate receiving the legacy file in Downloads with no install.
Start-CheckedProgram '.\dist\ORBIT.exe' @('/VERYSILENT')
Test-OrbitRegistration
Uninstall-Orbit
Write-Output 'Verified direct setup, installed update, first run outside the app folder, and uninstall.'
