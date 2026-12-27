; The installer of the toolkit's own window (phase 146). Built by dev/release/build_installer.py, which
; gives Version, Release (the unpacked release), Window (the program and WebView2's files), Out and Name.
; For one user, with no administrator: the toolkit's updater has to be able to write there afterwards.
#define App "M2 GUI-Kit"
#define Exe "M2 GUI-Kit.exe"

[Setup]
AppId={{6B0E7C1D-3B7A-4C52-9C0E-6D2B7F41A9E3}
AppName={#App}
AppVersion={#Version}
AppVerName={#App} {#Version} (experimental)
AppPublisher=ProJ-Yeet
AppPublisherURL=https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit
AppSupportURL=https://github.com/ProJ-Yeet/Medieval2-GUI-Toolkit/issues
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#App}
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
LicenseFile={#Release}\LICENSE
SetupIconFile={#Release}\web\img\guitoolkit.ico
UninstallDisplayIcon={app}\{#Exe}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
OutputDir={#Out}
OutputBaseFilename={#Name}
VersionInfoVersion={#Version}
VersionInfoDescription={#App} installer

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "zh"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

; What an older version left goes first: the updater refuses a program folder with a file it does not know.
; Not config\updates, and nothing of the user's: that is in their own folder.
[InstallDelete]
Type: filesandordirs; Name: "{app}\toolkit\unittransfer"
Type: filesandordirs; Name: "{app}\toolkit\web"
Type: filesandordirs; Name: "{app}\toolkit\vendor"
Type: filesandordirs; Name: "{app}\toolkit\runtime"
Type: filesandordirs; Name: "{app}\toolkit\config\updates"

[Files]
Source: "{#Window}\*"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Release}\*"; DestDir: "{app}\toolkit"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#App}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#App}"; Filename: "{app}\{#Exe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Exe}"; Description: "{cm:LaunchProgram,{#App}}"; Flags: nowait postinstall skipifsilent

; What the updater and Python wrote among the program's own files. The user's folder stays.
[UninstallDelete]
Type: filesandordirs; Name: "{app}\toolkit"
Type: dirifempty; Name: "{app}"
