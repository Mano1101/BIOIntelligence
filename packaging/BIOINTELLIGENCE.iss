; Inno Setup script for BIOINTELLIGENCE 1.0.0.
;
; Compile this AFTER BUILD_WINDOWS.bat has produced dist\BIOINTELLIGENCE.
; Open it in Inno Setup and press Build > Compile, or from a command prompt:
;
;     "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\BIOINTELLIGENCE.iss
;
; The installer is written to installer\BIOINTELLIGENCE_Setup_1.0.0.exe.

#define AppName "BIOINTELLIGENCE"
#define AppVersion "1.0.0"
#define AppPublisher "Manojkumar Munusamy"
#define AppExe "BIOINTELLIGENCE.exe"
#define SourceDir "..\dist\BIOINTELLIGENCE"

; Stop with a readable message rather than a wall of "file not found".
#if !FileExists(AddBackslash(SourcePath) + SourceDir + "\" + AppExe)
  #error The application has not been built yet. Run packaging\BUILD_WINDOWS.bat first, then compile this script.
#endif

[Setup]
; A fixed AppId is what lets an upgrade replace the previous install instead
; of sitting beside it, and what lets Windows uninstall it. Never change it.
AppId={{2D9F4A17-5B6C-4E81-93A2-C47E1B5D0101}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\installer
OutputBaseFilename={#AppName}_Setup_{#AppVersion}
SetupIconFile=..\biointel\assets\biointel.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName} {#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
; Windows 10 1809 and later.
MinVersion=10.0.17763
DisableProgramGroupPage=yes

; "x64compatible" only exists from Inno Setup 6.3. On 6.0 to 6.2 the
; compiler stops with "Value of [Setup] section directive is invalid", which
; is one of the ways this script used to refuse to build.
#if VER >= EncodeVer(6,3,0)
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#else
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent
