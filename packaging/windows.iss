; Inno Setup recipe for Nuqta-Setup.exe. packaging/build.py runs it.
[Setup]
AppId={{6E0B3D5A-51B0-4C0E-9C6B-2F1C7E1B7A41}
AppName=Nuqta
AppVersion=1.0.0
AppPublisher=Nuqta
DefaultDirName={autopf}\Nuqta
DefaultGroupName=Nuqta
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Nuqta-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Nuqta.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Nuqta\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Nuqta"; Filename: "{app}\Nuqta.exe"
Name: "{autodesktop}\Nuqta"; Filename: "{app}\Nuqta.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Nuqta.exe"; Description: "{cm:LaunchProgram,Nuqta}"; Flags: nowait postinstall skipifsilent
