; Installer Inno Setup di Media Transcriber
; Compila con:  ISCC.exe build\MediaTranscriber.iss
#define AppName "Media Transcriber"
#define AppVersion "1.0.0"
#define AppExe "Media Transcriber.exe"
#define Root ".."

[Setup]
AppId={{6E2B3C71-4A8D-4F7E-9C1B-3D5A7F9E1C24}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Riccardo Ponte
AppPublisherURL=https://github.com/riccardoponte/Media-Transcriber
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Root}\release
OutputBaseFilename=Media-Transcriber-Setup-{#AppVersion}
SetupIconFile={#Root}\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=no
WizardStyle=modern
DisableProgramGroupPage=yes
LicenseFile={#Root}\LICENSE

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "Crea un'icona sul desktop"; GroupDescription: "Collegamenti:"
Name: "contextmenu"; Description: "Aggiungi ""Trascrivi con Media Transcriber"" al menu contestuale dei file audio e video"; GroupDescription: "Integrazione con Windows:"; Flags: unchecked

[Files]
Source: "{#Root}\dist\Media Transcriber\*"; DestDir: "{app}"; Excludes: "\models\*,\bin\*,*.ps1,self_test.json"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Root}\models\whisper\large-v3-turbo\*"; DestDir: "{app}\models\whisper\large-v3-turbo"; Flags: ignoreversion nocompression
Source: "{#Root}\bin\ffmpeg.exe"; DestDir: "{app}\bin"; Flags: ignoreversion
Source: "{#Root}\scripts\Install_Context_Menu.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\scripts\Remove_Context_Menu.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Install_Context_Menu.ps1"" -AppExe ""{app}\{#AppExe}"""; Flags: runhidden; Tasks: contextmenu
Filename: "{app}\{#AppExe}"; Description: "Avvia {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Remove_Context_Menu.ps1"""; Flags: runhidden; RunOnceId: "RemoveCtx"
