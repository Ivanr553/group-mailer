; Inno Setup script for GroupMailer-Setup.exe.
;
; Installs the PyInstaller folder (dist\GroupMailer: GroupMailer.exe,
; GroupMailerAgent.exe and _internal\) for the current user only, so there is
; no admin prompt: %LOCALAPPDATA%\Programs\Group Mailer.
;
; Build on Windows after PyInstaller, from the repo root:
;
;   iscc /DAppVersion=1.0.0 /DAppVersionNumeric=1.0.0.0 packaging\installer.iss
;
; (The build workflow reads both values from groupmailer.__version__ with
; packaging\make_version_info.py.) Output: dist\GroupMailer-Setup.exe.
;
; Optional: /DAppSourceDir=<folder> and /DAppOutputDir=<folder> (relative paths are
; relative to this file).

#ifndef AppVersion
  #error Pass the version: iscc /DAppVersion=1.0.0 /DAppVersionNumeric=1.0.0.0 packaging\installer.iss
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric AppVersion
#endif
#ifndef AppSourceDir
  #define AppSourceDir "..\dist\GroupMailer"
#endif
#ifndef AppOutputDir
  #define AppOutputDir "..\dist"
#endif

#define AppName "Group Mailer"
#define AppExe "GroupMailer.exe"

[Setup]
; Never change AppId: Windows uses it to recognise upgrades and the uninstaller.
AppId={{084E16D8-4BC7-4370-A820-F91854C8E142}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Group Mailer
AppPublisherURL=https://github.com/Ivanr553/group-mailer
AppSupportURL=https://github.com/Ivanr553/group-mailer/blob/main/docs/windows-install.md
AppUpdatesURL=https://github.com/Ivanr553/group-mailer/releases

; Per-user install: no admin rights, no UAC prompt.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Group Mailer
DisableDirPage=yes
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

; Close a running Group Mailer before replacing its files.
CloseApplications=yes
RestartApplications=no

UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=groupmailer.ico
WizardStyle=modern

OutputDir={#AppOutputDir}
OutputBaseFilename=GroupMailer-Setup
Compression=lzma2
SolidCompression=yes

VersionInfoVersion={#AppVersionNumeric}
VersionInfoProductVersion={#AppVersionNumeric}
VersionInfoTextVersion={#AppVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoCompany=Group Mailer
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
SelectTasksLabel2=Choose what you'd like, then click Next.
FinishedLabel=Group Mailer is installed. You can open it any time from the Start menu.

[Tasks]
; Checked by default (no "unchecked" flag): easier for most people.
Name: "desktopicon"; Description: "Put a Group Mailer shortcut on the desktop"; GroupDescription: "Shortcuts:"
; Windows "Controlled folder access" (ransomware protection) blocks unknown apps
; from writing to Documents, Desktop and, on many PCs, OneDrive. See [Code].
Name: "allowcfa"; Description: "Let Group Mailer save to your OneDrive folder (needed if Windows ransomware protection is on)"; GroupDescription: "Windows security:"

[InstallDelete]
; Start each upgrade with a clean runtime folder, so files a newer version no
; longer uses don't linger.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#AppSourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; Only the app gets shortcuts. GroupMailerAgent.exe is started by AI apps, not people.
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open Group Mailer now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Code]
{ Controlled folder access (CFA, Windows "ransomware protection").

  When the "allowcfa" task is selected, after files are installed:
  1. Check, without admin rights, whether CFA is on (1) or in audit mode (2).
  2. Only then run one elevated PowerShell command (one UAC prompt) that adds
     GroupMailer.exe and GroupMailerAgent.exe to the allowed apps.
  If the person says No to UAC, or Defender refuses (Tamper Protection, a
  policy, another antivirus), the install still succeeds and we explain the
  manual steps. Silent installs never prompt (step 2 is skipped, and the
  check is a no-op when CFA is off, as on CI runners).
  On uninstall, entries we added are removed the same way, best effort. }

const
  CfaRegKey = 'Software\Group Mailer';
  CfaRegValue = 'ControlledFolderAccessAllowedDir';
  CfaHelpUrl = 'https://github.com/Ivanr553/group-mailer/blob/main/docs/windows-install.md#if-windows-blocks-group-mailer-from-saving-to-onedrive';

function PowerShellExe: String;
begin
  Result := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
end;

{ A PowerShell single-quoted string literal. }
function PsQuote(const S: String): String;
begin
  Result := S;
  StringChangeEx(Result, '''', '''''', True);
  Result := '''' + Result + '''';
end;

function PsParams(const Script: String): String;
begin
  Result := '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "' + Script + '"';
end;

function CfaAppList(const Dir: String): String;
begin
  Result := PsQuote(AddBackslash(Dir) + 'GroupMailer.exe') + ',' +
            PsQuote(AddBackslash(Dir) + 'GroupMailerAgent.exe');
end;

{ True when Controlled folder access is on (1) or in audit mode (2). Needs no admin. }
function ControlledFolderAccessOn: Boolean;
var
  Code: Integer;
begin
  Result := False;
  if Exec(PowerShellExe,
          PsParams('try { $v = [int](Get-MpPreference -ErrorAction Stop).EnableControlledFolderAccess; exit (10 + $v) } catch { exit 99 }'),
          '', SW_HIDE, ewWaitUntilTerminated, Code) then
  begin
    Log(Format('Controlled folder access check: exit code %d (11 = on, 12 = audit, 10 = off, 99 = unavailable)', [Code]));
    Result := (Code = 11) or (Code = 12);
  end
  else
    Log('Controlled folder access check: could not start PowerShell');
end;

procedure ExplainManualCfaSteps;
var
  Code: Integer;
begin
  if MsgBox('Windows ransomware protection is on, and Group Mailer could not be added to its allowed apps automatically.' + #13#10#13#10 +
            'Group Mailer may not be able to save to your OneDrive folder until you allow it in Windows Security. It only takes a minute.' + #13#10#13#10 +
            'Open the instructions now?', mbInformation, MB_YESNO) = IDYES then
    ShellExec('open', CfaHelpUrl, '', '', SW_SHOWNORMAL, ewNoWait, Code);
end;

procedure AllowThroughControlledFolderAccess;
var
  Code: Integer;
  Dir: String;
begin
  if not ControlledFolderAccessOn then
    exit;
  if WizardSilent then
  begin
    Log('Controlled folder access is on, but this is a silent install: not asking for admin rights.');
    exit;
  end;
  Dir := ExpandConstant('{app}');
  if ShellExec('runas', PowerShellExe,
               PsParams('try { Add-MpPreference -ControlledFolderAccessAllowedApplications ' + CfaAppList(Dir) + ' -ErrorAction Stop; exit 0 } catch { exit 1 }'),
               '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0) then
  begin
    Log('Added Group Mailer to the Controlled folder access allowed apps.');
    RegWriteStringValue(HKCU, CfaRegKey, CfaRegValue, Dir);
  end
  else
  begin
    Log(Format('Could not add Group Mailer to the Controlled folder access allowed apps (code %d).', [Code]));
    ExplainManualCfaSteps;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('allowcfa') then
    AllowThroughControlledFolderAccess;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
  Dir: String;
begin
  if CurUninstallStep <> usUninstall then
    exit;
  { Only if this installer added the entries (and so only then a UAC prompt). }
  if not RegQueryStringValue(HKCU, CfaRegKey, CfaRegValue, Dir) then
    exit;
  if not UninstallSilent then
    ShellExec('runas', PowerShellExe,
              PsParams('try { Remove-MpPreference -ControlledFolderAccessAllowedApplications ' + CfaAppList(Dir) + ' -ErrorAction Stop; exit 0 } catch { exit 1 }'),
              '', SW_HIDE, ewWaitUntilTerminated, Code);
  RegDeleteValue(HKCU, CfaRegKey, CfaRegValue);
  RegDeleteKeyIfEmpty(HKCU, CfaRegKey);
end;
