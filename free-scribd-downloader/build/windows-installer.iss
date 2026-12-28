; Inno Setup 6 — per-user Windows application installer.
#ifndef AppVersion
  #define AppVersion "0.6.16"
#endif

[Setup]
AppId={{4C7E21C7-CA61-4760-BA97-D2287D5F0616}
AppName=Free Scribd Downloader QA
AppVersion={#AppVersion}
AppVerName=Free Scribd Downloader QA {#AppVersion}
AppPublisher=bahattab
AppPublisherURL=https://github.com/bahattab/scribd-downloader
AppSupportURL=https://github.com/bahattab/scribd-downloader/issues
AppUpdatesURL=https://github.com/bahattab/scribd-downloader/releases
DefaultDirName={localappdata}\Programs\Free Scribd Downloader QA 0.6.16
DefaultGroupName=Free Scribd Downloader QA 0.6.16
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
VersionInfoDescription=Free Scribd Downloader QA setup

; Entire adjacent OCR and Office runtime trees are included; no downloader at install/run time.
[Files]
Source: "..\dist\FreeScribdDownloader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked

[Icons]
Name: "{group}\Free Scribd Downloader QA"; Filename: "{app}\FreeScribdDownloader.exe"; WorkingDir: "{app}"; Parameters: "--data-dir ""{localappdata}\FreeScribdDownloader-QA-0616"""
Name: "{autodesktop}\Free Scribd Downloader QA"; Filename: "{app}\FreeScribdDownloader.exe"; WorkingDir: "{app}"; Parameters: "--data-dir ""{localappdata}\FreeScribdDownloader-QA-0616"""; Tasks: desktopicon

; No automatic launch of the QA candidate at installation time.

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  OfficeDir: String;
  PinContents: AnsiString;
begin
  Result := '';
  { This is a diagnostic build. Never replace an existing program, including
    the stable edition or an earlier QA candidate. }
  if FileExists(ExpandConstant('{app}\FreeScribdDownloader.exe')) then
  begin
    Result := 'Choose an empty QA installation folder. This candidate will not replace an installed application.';
    Exit;
  end;
  OfficeDir := ExpandConstant('{app}\office');
  if DirExists(OfficeDir) then
  begin
    { Do not delete or merge an unknown/different conversion runtime.
      The same pinned runtime can be repaired in-place; otherwise the
      installed app's own uninstaller must remove its files first. }
    if not FileExists(ExpandConstant('{app}\FreeScribdDownloader.exe')) or
       not FileExists(OfficeDir + '\OFFICE-PROVENANCE.txt') or
       not FileExists(OfficeDir + '\OFFICE-FILES.json') or
       not LoadStringFromFile(OfficeDir + '\OFFICE-PIN.json', PinContents) or
       (Pos('ee44cbdb322e78eb730ccc4f6a3363443f71918b8ac7970dd3297a44da4588db', String(PinContents)) = 0) then
      Result := 'The selected folder already contains an unknown or different Office runtime. Choose another folder, or uninstall the existing Free Scribd Downloader installation first. No Office folder has been deleted.';
  end;
end;
