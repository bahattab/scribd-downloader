; Inno Setup 6 — per-user Windows application installer.
#ifndef AppVersion
  #define AppVersion "0.7.1"
#endif

[Setup]
AppId={{8AA82B60-04B9-4D7D-A605-BACBEFC40050}
AppName=Free Scribd Downloader
AppVersion={#AppVersion}
AppVerName=Free Scribd Downloader {#AppVersion}
AppPublisher=bahattab
AppPublisherURL=https://github.com/bahattab/scribd-downloader
AppSupportURL=https://github.com/bahattab/scribd-downloader/issues
AppUpdatesURL=https://github.com/bahattab/scribd-downloader/releases
DefaultDirName={localappdata}\Programs\Free Scribd Downloader
DefaultGroupName=Free Scribd Downloader
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=Free-Scribd-Downloader-{#AppVersion}-Windows-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\FreeScribdDownloader.exe
CloseApplications=yes
SetupLogging=no
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Free Scribd Downloader setup

; The OCR runtime is included; nothing is downloaded at install time.
[Files]
Source: "..\dist\FreeScribdDownloader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked

[Icons]
Name: "{group}\Free Scribd Downloader"; Filename: "{app}\FreeScribdDownloader.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Free Scribd Downloader"; Filename: "{app}\FreeScribdDownloader.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\FreeScribdDownloader.exe"; Description: "Launch Free Scribd Downloader"; Flags: nowait postinstall skipifsilent

[Code]
{ Version 0.7.0 kept its own LibreOffice copy in the "office" folder. It is no
  longer used, so an upgrade removes it. A folder without the files that the
  0.7.0 installer wrote there belongs to somebody else and is left alone. }
procedure CurStepChanged(CurStep: TSetupStep);
var
  OfficeDir: String;
  PinContents: AnsiString;
begin
  if CurStep <> ssInstall then
    exit;
  OfficeDir := ExpandConstant('{app}\office');
  if FileExists(ExpandConstant('{app}\FreeScribdDownloader.exe')) and
     FileExists(OfficeDir + '\OFFICE-PROVENANCE.txt') and
     FileExists(OfficeDir + '\OFFICE-FILES.json') and
     LoadStringFromFile(OfficeDir + '\OFFICE-PIN.json', PinContents) and
     (Pos('ee44cbdb322e78eb730ccc4f6a3363443f71918b8ac7970dd3297a44da4588db', String(PinContents)) > 0) then
    if not DelTree(OfficeDir, True, True, True) then
      Log('Some files of the old conversion runtime could not be removed.');
end;
