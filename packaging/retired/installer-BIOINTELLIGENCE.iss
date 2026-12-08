; Inno Setup script -> BIOINTELLIGENCE_Setup_1.0.0.exe
; Build order: build_windows.bat (PyInstaller) then this script.
#define AppName "BIOINTELLIGENCE"
#define AppVersion "1.0.0"
#define AppPublisher "Manojkumar Munusamy"

[Setup]
AppId={{2D9F4A17-5B6C-4E81-93A2-C47E1B5D0101}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\dist_installer
OutputBaseFilename=BIOINTELLIGENCE_Setup_{#AppVersion}
SetupIconFile=..\biointel\assets\biointel.ico
UninstallDisplayIcon={app}\BIOINTELLIGENCE.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\BIOINTELLIGENCE\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\BIOINTELLIGENCE.exe"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\BIOINTELLIGENCE.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\BIOINTELLIGENCE.exe"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent
