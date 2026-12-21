; Script Inno Setup pour GMT Studio - Gabon Media Time
; Compile avec Inno Setup 6 (ISCC.exe) -> output\Setup_GMT_Studio.exe

[Setup]
AppId={{8B6E4A1D-2F93-4C5E-9A71-3D2B6E8C4F10}
AppName=GMT Studio
AppVersion=1.2.0
AppVerName=GMT Studio 1.2.0
AppPublisher=Gabon Media Time
AppPublisherURL=https://gabonmediatime.com
AppSupportURL=https://gabonmediatime.com
AppUpdatesURL=https://gabonmediatime.com
DefaultDirName={autopf}\GMT Studio
DefaultGroupName=GMT Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=output
OutputBaseFilename=Setup_GMT_Studio
SetupIconFile=assets\gmt_studio.ico
UninstallDisplayIcon={app}\assets\gmt_studio.ico
UninstallDisplayName=GMT Studio
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\GMT_Studio.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "assets\gmt_studio.ico"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "assets\cadres\*.png"; DestDir: "{app}\assets\cadres"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\GMT Studio"; Filename: "{app}\GMT_Studio.exe"; IconFilename: "{app}\assets\gmt_studio.ico"
Name: "{autodesktop}\GMT Studio"; Filename: "{app}\GMT_Studio.exe"; IconFilename: "{app}\assets\gmt_studio.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\GMT_Studio.exe"; Description: "{cm:LaunchProgram,GMT Studio}"; Flags: nowait postinstall skipifsilent
