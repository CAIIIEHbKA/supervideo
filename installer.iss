; SuperVideo - Installer Script for Inno Setup 6
; Автоматическое улучшение домашних видео с помощью AI

#define MyAppName "SuperVideo"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "SuperVideo"
#define MyAppURL "https://github.com/yourusername/supervideo"
#define MyAppExeName "SuperVideo.exe"

[Setup]
AppId={{B8F3A4E2-9C71-4D1F-A5B6-2E8D4F9A1C3E}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=LICENSE.txt
OutputDir=dist
OutputBaseFilename=SuperVideo_Setup_v{#MyAppVersion}
SetupIconFile=branding\icon.ico
UninstallDisplayIcon={app}\branding\icon.ico
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
WizardImageFile=branding\wizard_image.png
WizardSmallImageFile=branding\wizard_small.png
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableWelcomePage=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; Только shell-пакет. Большие runtime-компоненты устанавливаются из приложения.
Source: "dist\SuperVideo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Брендинг
Source: "branding\*"; DestDir: "{app}\branding"; Flags: ignoreversion recursesubdirs createallsubdirs
; Документация
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion isreadme
Source: "LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Меню «Пуск»
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\branding\icon.ico"; Comment: "AI улучшение домашних видео"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
; Рабочий стол
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\branding\icon.ico"; Comment: "AI улучшение домашних видео"; Tasks: desktopicon

[Run]
; Запуск после установки
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
