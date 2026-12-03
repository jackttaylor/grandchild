; Inno Setup script: turns dist\Grandchild into a normal Windows installer.
; Build with:  iscc packaging\installer.iss   (after running PyInstaller)
; Installs for the current user only, so it doesn't need administrator permission.

#define AppName "Grandchild"
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{8C5A2F1E-6B4D-4E8A-9C3B-2F7D1A0E5B64}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Grandchild contributors
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Grandchild-Setup-{#AppVersion}
SetupIconFile=grandchild.ico
UninstallDisplayIcon={app}\Grandchild.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Put a Grandchild shortcut on the desktop"; Flags: checkedonce

[Files]
Source: "..\dist\Grandchild\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\Grandchild.exe"; Comment: "See why your computer is slow and fix the easy things"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\Grandchild.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Grandchild.exe"; Description: "Open Grandchild now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "schtasks.exe"; Parameters: "/Delete /F /TN ""Grandchild weekly check-up"""; Flags: runhidden; RunOnceId: "RemoveTask"
