; CAA Downloader Lite — Windows Installer Script (Inno Setup 6)

#ifndef MyAppVersion
  #define MyAppVersion "2.6.0"
#endif

#define MyAppName "CAA Downloader Lite"
#define MyAppPublisher "CAA"
#define MyAppURL "https://github.com/CAA-Family/CAA-Downloader"
#define MyAppSupportURL "https://t.me/CAA_Family"
#define MyAppExeName "CAA Downloader Lite.exe"

[Setup]
AppId={{7A4E1C8D-3B92-4F55-8E21-CAALITE00001}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppSupportURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ShowLanguageDialog=yes
UsePreviousLanguage=no
OutputDir=output
OutputBaseFilename=CAA_Downloader_Lite_Setup
SetupIconFile=app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
DisableProgramGroupPage=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fa"; MessagesFile: "languages\Persian.isl"
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "az"; MessagesFile: "languages\Azerbaijani.isl"

[CustomMessages]
en.TaskGroupIntegrations=System & Browser Integrations:
en.TaskDesktopIcon=Create a desktop shortcut
en.TaskBrowserHost=Enable automatic browser connection (Edge, Chrome, Brave, Opera, Vivaldi, Firefox)
en.StatusConfiguring=Configuring CAA Downloader Lite...

fa.TaskGroupIntegrations=یکپارچه‌سازی سیستم و مرورگرها:
fa.TaskDesktopIcon=ایجاد میانبر روی دسکتاپ
fa.TaskBrowserHost=اتصال خودکار به مرورگرها (Edge، Chrome، Brave، Opera، Vivaldi، Firefox)
fa.StatusConfiguring=در حال پیکربندی CAA Downloader Lite...

tr.TaskGroupIntegrations=Sistem ve Tarayıcı Entegrasyonları:
tr.TaskDesktopIcon=Masaüstü kısayolu oluştur
tr.TaskBrowserHost=Otomatik tarayıcı bağlantısını etkinleştir (Edge, Chrome, Brave, Opera, Vivaldi, Firefox)
tr.StatusConfiguring=CAA Downloader Lite yapılandırılıyor...

az.TaskGroupIntegrations=Sistem və Brauzer İnteqrasiyaları:
az.TaskDesktopIcon=İş masasında qısayol yarat
az.TaskBrowserHost=Avtomatik brauzer bağlantısını aktiv et (Edge, Chrome, Brave, Opera, Vivaldi, Firefox)
az.StatusConfiguring=CAA Downloader Lite tənzimlənir...

[Tasks]
Name: "desktopicon"; Description: "{cm:TaskDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "browserhost"; Description: "{cm:TaskBrowserHost}"; GroupDescription: "{cm:TaskGroupIntegrations}"

[Files]
Source: "..\dist\CAA Downloader Lite\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "{code:GetPostInstallArgs}"; StatusMsg: "{cm:StatusConfiguring}"; Flags: runhidden waituntilterminated runasoriginaluser
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--setup-uninstall"; Flags: runhidden waituntilterminated; RunOnceId: "CAALiteUninstall"

[Code]
function GetPostInstallArgs(Param: String): String;
begin
  Result := '--setup-install --lang=' + ActiveLanguage;
  if WizardIsTaskSelected('browserhost') then
    Result := Result + ' --register-native-host';
end;
