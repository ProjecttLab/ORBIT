[Setup]
AppId=ProjecttLab.ORBIT.Desktop
AppName=ORBIT
AppVersion={#OrbitVersion}
AppPublisher=ProjecttLab
AppVerName=ORBIT {#OrbitVersion}
UninstallDisplayName=ORBIT
AppComments=ORBIT personal AI assistant
DisableWelcomePage=no
DisableReadyPage=no
DisableFinishedPage=no
VersionInfoVersion={#OrbitVersion}.0
VersionInfoDescription=ORBIT Windows Setup
VersionInfoProductName=ORBIT
DefaultDirName={localappdata}\Programs\ORBIT
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=ORBIT-Setup
SetupIconFile=orbit.ico
WizardStyle=modern
UninstallDisplayIcon={app}\ORBIT.exe
CloseApplications=no
Compression=lzma2
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts"
Name: "startup"; Description: "Start ORBIT in the tray when I sign in to Windows"; GroupDescription: "Startup"; Flags: unchecked
[Files]
Source: "..\dist\ORBIT.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{userprograms}\ORBIT"; Filename: "{app}\ORBIT.exe"; WorkingDir: "{app}"; Comment: "ORBIT personal AI assistant"; IconFilename: "{app}\ORBIT.exe"; AppUserModelID: "ProjecttLab.ORBIT.Desktop"
Name: "{autodesktop}\ORBIT"; Filename: "{app}\ORBIT.exe"; Tasks: desktopicon; AppUserModelID: "ProjecttLab.ORBIT.Desktop"
[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "ProjecttLab.ORBIT"; ValueType: string; ValueData: """{app}\ORBIT.exe"" --startup"; Tasks: startup; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\ORBIT.exe"; ValueType: string; ValueData: "{app}\ORBIT.exe"; Flags: uninsdeletekey
[Messages]
WelcomeLabel1=Install ORBIT
WelcomeLabel2=Setup will install ORBIT for your Windows account and add it to the Start menu.%n%nYour existing chats, settings and Ollama models will be kept.
FinishedLabel=ORBIT is installed. Press the Windows key and type ORBIT to open it. You can now delete the downloaded setup file.
[Run]
Filename: "{app}\ORBIT.exe"; Description: "Open ORBIT"; Flags: nowait postinstall skipifsilent
[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\ORBIT\Speech"
Type: files; Name: "{app}\ORBIT.previous.exe"
Type: filesandordirs; Name: "{localappdata}\ORBIT\builds"
Type: filesandordirs; Name: "{localappdata}\ORBIT\WebView"
[Code]
var
  TasksShown: Boolean;

procedure CurPageChanged(CurPageID: Integer);
var
  Shortcut: String;
begin
  if (CurPageID = wpSelectTasks) and (not WizardSilent) and (not TasksShown) then
  begin
    TasksShown := True;
    if WizardIsTaskSelected('desktopicon') then
      Shortcut := 'desktopicon,'
    else
      Shortcut := '!desktopicon,';
    { Keep the actual choice made in the app on reinstalls. }
    if (not RegKeyExists(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\ProjecttLab.ORBIT.Desktop_is1'))
        or RegValueExists(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'ProjecttLab.ORBIT') then
      WizardSelectTasks(Shortcut + 'startup')
    else
      WizardSelectTasks(Shortcut + '!startup');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and TasksShown and (not WizardIsTaskSelected('startup')) then
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'ProjecttLab.ORBIT');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'ProjecttLab.ORBIT');
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\ProjecttLab\ORBIT\Voice');
  end;
end;
