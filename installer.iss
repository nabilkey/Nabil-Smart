; Neba Remote Control Agent - Windows Installer (Inno Setup)
[Setup]
AppName=Neba Remote Agent
AppVersion=1.0.0
AppPublisher=Neba Remote Control
DefaultDirName={autopf}\NebaRemoteAgent
DefaultGroupName=Neba Remote Control
OutputDir=dist
OutputBaseFilename=NebaRemoteAgent_Setup
SetupIconFile=assets\neba.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin

[Files]
Source: "dist\NebaRemoteAgent_Secure.exe"; DestDir: "{app}"; DestName: "NebaRemoteAgent.exe"; Flags: ignoreversion

[Icons]
Name: "{group}\Neba Remote Agent"; Filename: "{app}\NebaRemoteAgent.exe"
Name: "{autodesktop}\Neba Remote Agent"; Filename: "{app}\NebaRemoteAgent.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Run]
Filename: "{app}\NebaRemoteAgent.exe"; Description: "Launch Neba Remote Agent"; Flags: nowait postinstall skipifsilent
