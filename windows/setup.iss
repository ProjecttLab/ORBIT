[Setup]
AppId=ProjecttLab.ORBIT.Desktop
AppName=ORBIT
AppVersion={#OrbitVersion}
AppPublisher=ProjecttLab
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
[Files]
Source: "..\dist\ORBIT.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\ORBIT"; Filename: "{app}\ORBIT.exe"; AppUserModelID: "ProjecttLab.ORBIT.Desktop"
Name: "{autodesktop}\ORBIT"; Filename: "{app}\ORBIT.exe"; Tasks: desktopicon; AppUserModelID: "ProjecttLab.ORBIT.Desktop"
[Run]
Filename: "{app}\ORBIT.exe"; Description: "Open ORBIT"; Flags: nowait postinstall skipifsilent
[UninstallDelete]
Type: files; Name: "{app}\ORBIT.previous.exe"
Type: filesandordirs; Name: "{localappdata}\ORBIT\builds"
Type: filesandordirs; Name: "{localappdata}\ORBIT\WebView"
