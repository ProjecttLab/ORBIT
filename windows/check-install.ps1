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

function Get-OrbitStartup {
    return [Microsoft.Win32.Registry]::GetValue('HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run','ProjecttLab.ORBIT',$null)
}

function Test-VoiceRuntime {
    $runtime = (Get-ChildItem (Join-Path $env:LOCALAPPDATA 'ORBIT\builds') -Directory | Where-Object {Test-Path (Join-Path $_.FullName 'voice.py')} | Select-Object -First 1).FullName
    if (!$runtime) {throw 'Missing packaged voice runtime'}
    $python = Join-Path $runtime 'python.exe'
    & $python -I -X utf8 -c "import voice, assistant; assert voice.draft('orbin whatsapp app') == 'open WhatsApp'; assert assistant.split('open gmail and find mail from Aman') == ['search gmail for mail from Aman']"
    if ($LASTEXITCODE) {throw 'Packaged voice command normalization failed'}
    & $python -I -u -X utf8 (Join-Path $runtime 'voice.py') install
    if ($LASTEXITCODE) {throw 'Voice download and verification failed'}
    & $python -I -u -X utf8 (Join-Path $runtime 'voice.py') enhance
    if ($LASTEXITCODE) {throw 'Enhanced English setup failed'}
    & $python -I -X utf8 (Resolve-Path '.\tests\check_voice.py').Path
    if ($LASTEXITCODE) {throw 'Packaged voice recognition failed'}
    & $python -I -u -X utf8 (Join-Path $runtime 'voice.py') whisper
    if ($LASTEXITCODE) {throw 'Whisper setup failed'}
    & $python -I -X utf8 (Resolve-Path '.\tests\check_voice.py').Path --whisper
    if ($LASTEXITCODE) {throw 'Packaged Whisper recognition failed'}
}

function Test-LoginLaunch {
    if ((Get-OrbitStartup) -ne ('"'+$app+'" --startup')) {throw 'Incorrect sign-in command'}
    # Run only in the clean disposable account. No microphone access in this test.
    $prefs = 'HKCU:\Software\ProjecttLab\ORBIT\Voice'
    New-Item -Path $prefs -Force | Out-Null
    New-ItemProperty -Path $prefs -Name TrayExplicit -Value 1 -PropertyType DWord -Force | Out-Null
    New-ItemProperty -Path $prefs -Name Tray -Value 0 -PropertyType DWord -Force | Out-Null
    Start-Process -FilePath $app -ArgumentList '--startup'
    for ($n=0; $n -lt 30; $n++) {
        Start-Sleep -Milliseconds 500
        $shell = Get-Process -Name 'ORBIT.Desktop' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($shell) {break}
    }
    if (!$shell) {throw 'Sign-in did not launch ORBIT'}
    Start-Sleep -Seconds 8
    $shell.Refresh()
    if ($shell.HasExited -or $shell.MainWindowHandle -ne 0) {throw 'ORBIT did not start hidden'}
    Start-Process -FilePath $app
    for ($n=0; $n -lt 30; $n++) {
        Start-Sleep -Milliseconds 500
        $shell.Refresh()
        if ($shell.MainWindowHandle -ne 0 -and $shell.MainWindowTitle -eq 'ORBIT') {break}
    }
    if ($shell.MainWindowHandle -eq 0 -or $shell.MainWindowTitle -ne 'ORBIT') {throw 'Could not restore the hidden ORBIT window'}
    if (!$shell.CloseMainWindow() -or !$shell.WaitForExit(15000)) {throw 'ORBIT did not close after restoring'}
    Start-Sleep -Seconds 2
    Write-Output 'Verified startup registration, hidden launch, single instance restore and exit.'
}

function Uninstall-Orbit {
    Start-CheckedProgram (Join-Path $folder 'unins000.exe') @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART')
    if (Get-OrbitStartup) {throw "Startup registration survived uninstall"}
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
if (Get-OrbitStartup) {throw 'Fresh silent setup should leave startup off'}
# Move only the shortcut made in the clean test account. Setup should restore it.
Move-Item -LiteralPath $linkPath -Destination (Join-Path $env:RUNNER_TEMP 'old-orbit-shortcut.lnk')
Start-CheckedProgram '.\dist\ORBIT-Setup.exe' ($flags + @('/TASKS="desktopicon,startup"'))
Test-OrbitRegistration
Test-OrbitStartMenu
Write-Output 'Verified that Setup restores a missing Start shortcut.'
Start-CheckedProgram ($wsh.CreateShortcut($linkPath).TargetPath) @('--smoke-test')
Test-VoiceRuntime
# An older in-app release replaces only ORBIT.exe. Normal launch must sync its version.
Set-ItemProperty -Path $uninstall -Name DisplayVersion -Value '1.1.0'
Test-LoginLaunch
Test-OrbitRegistration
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
