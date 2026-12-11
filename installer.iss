; Script de Inno Setup para generar el instalador de Carlo Magno - Módulo Gerencial
[Setup]
AppName=Carlo Magno - Módulo Gerencial
AppVersion=1.0.0
AppPublisher=Carlo Magno
DefaultDirName={autopf}\CarloMagnoGerencial
DefaultGroupName=Carlo Magno Gerencial
OutputDir=installer_output
OutputBaseFilename=CarloMagnoGerencial_Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\CarloMagnoGerencial.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\ui_assets\*"; DestDir: "{app}\ui_assets"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "db.sqlite3"; DestDir: "{userappdata}\CarloMagno"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{group}\Carlo Magno Gerencial"; Filename: "{app}\CarloMagnoGerencial.exe"
Name: "{autodesktop}\Carlo Magno Gerencial"; Filename: "{app}\CarloMagnoGerencial.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CarloMagnoGerencial.exe"; Description: "{cm:LaunchProgram,Carlo Magno Gerencial}"; Flags: nowait postinstall skipifsilent
