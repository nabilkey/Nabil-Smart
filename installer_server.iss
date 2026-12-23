; Neba Remote Control Server - Windows Installer (Inno Setup)
[Setup]
AppName=Neba Remote Control Server
AppVersion=1.0.0
AppPublisher=Neba Remote Control
DefaultDirName={autopf}\NebaRemoteServer
DefaultGroupName=Neba Remote Control
OutputDir=dist
OutputBaseFilename=NebaRemoteServer_Setup
SetupIconFile=assets\neba.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin

[Files]
Source: "dist\NebaRemoteServer_Desktop_v2.exe"; DestDir: "{app}"; DestName: "NebaRemoteServer.exe"; Flags: ignoreversion

[Icons]
Name: "{group}\Neba Remote Server"; Filename: "{app}\NebaRemoteServer.exe"
Name: "{autodesktop}\Neba Remote Server"; Filename: "{app}\NebaRemoteServer.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Run]
Filename: "{app}\NebaRemoteServer.exe"; Description: "Launch Neba Remote Server"; Flags: nowait postinstall skipifsilent
