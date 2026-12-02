#ifndef AppVersion
  #define AppVersion "0.1.0a4"
#endif

[Setup]
AppId={{B1A5F94E-52AE-4C6D-9F1D-5BDF1A8E8B31}
AppName=HookStorm
AppVersion={#AppVersion}
AppPublisher=HookStorm
DefaultDirName={localappdata}\Programs\HookStorm
DefaultGroupName=HookStorm
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist\installer
OutputBaseFilename=HookStorm-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\HookStorm.exe
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64compatible

[Files]
Source: "..\dist\HookStorm\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\HookStorm"; Filename: "{app}\HookStorm.exe"
Name: "{autodesktop}\HookStorm"; Filename: "{app}\HookStorm.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Run]
Filename: "{app}\HookStorm.exe"; Description: "Launch HookStorm"; Flags: postinstall nowait skipifsilent
