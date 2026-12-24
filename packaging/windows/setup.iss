; setup.exe: install.ps1 run with no admin rights, in its own window (its steps and uv's bars), the app opening at the end.
; Two pages: the app's folder, then the matches' (their videos: Documents, else the user's folder when OneDrive keeps
; Documents). Run again, or over an install made by install.ps1 alone, they hold the install's own, moved when changed;
; the first has a button to uninstall what Setup installed.
; Silent: /DIR= and /MATCHES= instead.
; Its uninstaller runs the installed install.ps1 to remove the app, asking whether the matches go too.
;
;   ISCC.exe /DVersion=1.2 packaging\windows\setup.iss    (Inno Setup 6.5 or later: GitHub's Windows runners have it)
;
; Its version is the release's tag, which the Installers workflow passes; "dev" built by hand without one.
;
; It changes rarely (SmartScreen's reputation is per file): the code comes from GitHub at install, then updates itself.

#define Name "Volleyball Stats"
#ifndef Version
  #define Version "dev"
#endif
; Another one (/DId=) to try it beside the install of the machine.
#ifndef Id
  #define Id "{AA8FB1F0-2846-4A9B-BD8D-774F9FCE21B0}"
#endif

[Setup]
AppId={{#Id}
AppName={#Name}
AppVersion={#Version}
AppPublisher=volleyball-stats
AppPublisherURL=https://github.com/josselinbuils/volleyball-stats
DefaultDirName={localappdata}\Programs\{#Name}
PrivilegesRequired=lowest
DisableWelcomePage=yes
DisableDirPage=no
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage
SetupIconFile=volleyball-stats.ico
UninstallDisplayIcon={app}\packaging\windows\volleyball-stats.ico
UninstallDisplayName={#Name}
WizardStyle=modern
OutputDir=dist
OutputBaseFilename=volleyball-stats-setup
Compression=lzma2
SolidCompression=yes
; x64 Windows only: on ARM neither ffmpeg's build (tools.BUILDS) nor torch's, refused before anything is installed.
ArchitecturesAllowed=x64os
#if Ver >= EncodeVer(6, 7, 0)
; Inherited by install.ps1 when Setup is not elevated (never here): uv's links to its Python would be refused.
RedirectionGuard=no
#endif

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
fr.Installing=Installation de {#Name} : suivez son avancée dans la fenêtre qui s'ouvre.
en.Installing=Installing {#Name}: follow it in the window that opens.
fr.Failed=L'installation n'a pas abouti : la fenêtre en dit la raison. Relancez cette installation une fois réglé.
en.Failed=The installation did not finish: its window says why. Run this installation again once fixed.
fr.Uninstall=&Désinstaller…
en.Uninstall=&Uninstall…
fr.Taken=Ce dossier contient déjà d'autres matchs : choisissez-en un autre.
en.Taken=This folder already holds other matches: choose another.
fr.Matches=Supprimer aussi vos matchs (vidéos et statistiques) ?
en.Matches=Also delete your matches (videos and statistics)?
fr.MatchesFolder=Dossier des matchs
en.MatchesFolder=Matches folder
fr.MatchesWhy=Leurs vidéos : plusieurs Go par match.
en.MatchesWhy=Their videos: several GB a match.

[Files]
Source: "..\..\install.ps1"; DestDir: "{tmp}"; Flags: dontcopy

[UninstallDelete]
Type: dirifempty; Name: "{app}"

[Code]
function Quoted(Text: String): String;
begin
  Result := Text;
  StringChangeEx(Result, '''', '''''', True);
  Result := '''' + Result + '''';
end;

{ install.ps1 in a PowerShell window, after Settings (its environment variables); its exit code. The 64-bit PowerShell
  (Setup is 32-bit: its own would make uv take a 32-bit Python, which has no torch). }
function RunScript(Script: String; Settings: String): Integer;
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sysnative}\WindowsPowerShell\v1.0\powershell.exe'), '-NoProfile -ExecutionPolicy Bypass -Command "' + Settings + '$env:VOLLEYBALL_STATS_DIR = '
    + Quoted(ExpandConstant('{app}')) + '; iex (Get-Content -Raw -Encoding UTF8 -LiteralPath ' + Quoted(Script)
    + '); if ($VolleyballStatsFailed) { exit 1 }"', '', SW_SHOW, ewWaitUntilTerminated, Code);
  Result := Code;
end;

const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#Id}_is1';

var
  MatchesPage: TInputDirWizardPage;
  UninstallButton: TNewButton;
  { The folder of the install there is, none else; what the matches' page was filled with. }
  Previous, Filled: String;
  { Whether that install is Setup's own, which Windows can uninstall. }
  Registered, Leaving: Boolean;

function CreateFile(Name: String; Access, Share, Security, Creation, Flags, Template: LongWord): THandle;
  external 'CreateFileW@kernel32.dll stdcall';
function FinalPath(Handle: THandle; Path: String; Size, Flags: LongWord): LongWord;
  external 'GetFinalPathNameByHandleW@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): BOOL;
  external 'CloseHandle@kernel32.dll stdcall';

{ Where a folder really is, through the junctions. }
function RealPath(Path: String): String;
var
  Handle: THandle;
  Size: LongWord;
begin
  Result := Path;
  { Shared, an existing one, opened as a folder. }
  Handle := CreateFile(Path, 0, 7, 0, 3, $02000000, 0);
  if Handle = THandle(-1) then
    Exit;
  SetLength(Result, 2000);
  Size := FinalPath(Handle, Result, 2000, 0);
  CloseHandle(Handle);
  SetLength(Result, Size);
  if Pos('\\?\', Result) = 1 then
    Delete(Result, 1, 4);
end;

{ Where the matches of the app in Dir are, '' without any. }
function MatchesOf(Dir: String): String;
var
  Outputs: String;
begin
  Result := '';
  Outputs := AddBackslash(Dir) + 'outputs';
  if (Dir <> '') and DirExists(Outputs) then
    Result := ExtractFileDir(RealPath(Outputs));
end;

{ Whether a match is in Dir's outputs. }
function HoldsMatches(Dir: String): Boolean;
var
  Found: TFindRec;
  Matches: String;
begin
  Result := False;
  Matches := AddBackslash(Dir) + 'outputs\matches\';
  if FindFirst(Matches + '*', Found) then
  try
    repeat
      Result := FileExists(Matches + Found.Name + '\source.json');
    until Result or not FindNext(Found);
  finally
    FindClose(Found);
  end;
end;

{ Documents, unless OneDrive keeps it: the videos would fill its room online. }
function MatchesDefault(): String;
var
  Docs, Cloud: String;
begin
  Docs := ExpandConstant('{userdocs}');
  Cloud := GetEnv('OneDrive');
  if (Docs = '') or ((Cloud <> '') and (Pos(Lowercase(AddBackslash(Cloud)), Lowercase(AddBackslash(Docs))) = 1)) then
    Docs := GetEnv('USERPROFILE');
  Result := AddBackslash(Docs) + '{#Name}';
end;

{ The matches' folder of the app there is, else of the one kept in the chosen folder, else the usual one. }
function MatchesNow(): String;
begin
  Result := MatchesOf(Previous);
  if Result = '' then
    Result := MatchesOf(WizardDirValue());
  if Result = '' then
    Result := MatchesDefault();
end;

{ Windows' own way out, from here too: it asks whether the matches go. }
procedure UninstallClick(Sender: TObject);
var
  Command: String;
  Code: Integer;
begin
  if RegQueryStringValue(HKCU, UninstallKey, 'UninstallString', Command)
    and Exec(RemoveQuotes(Command), '', '', SW_SHOW, ewNoWait, Code) then
  begin
    Leaving := True;
    WizardForm.Close;
  end;
end;

{ Closed for the uninstaller: nothing to confirm. }
procedure CancelButtonClick(CurPageID: Integer; var Cancel, Confirm: Boolean);
begin
  Confirm := not Leaving;
end;

{ The folder of the install the launcher names (install.ps1 run without Setup), '' without any. }
function Named(): String;
var
  Lines: TArrayOfString;
  I: Integer;
begin
  Result := '';
  if LoadStringsFromFile(GetEnv('USERPROFILE') + '\.local\bin\volleyball-stats.cmd', Lines) then
    for I := 0 to GetArrayLength(Lines) - 1 do
      if (Result = '') and (Pos('cd /d "', Lines[I]) = 1) then
        Result := Copy(Lines[I], 8, Length(Lines[I]) - 8);
  if Pos('%USERPROFILE%', Result) = 1 then
    Result := GetEnv('USERPROFILE') + Copy(Result, 14, Length(Result));
end;

procedure InitializeWizard();
begin
  Registered := RegQueryStringValue(HKCU, UninstallKey, 'Inno Setup: App Path', Previous) and DirExists(Previous);
  if not Registered then
  begin
    Previous := Named();
    if (Previous <> '') and not DirExists(Previous) then
      Previous := '';
    if (Previous <> '') and (ExpandConstant('{param:DIR}') = '') then
      WizardForm.DirEdit.Text := Previous;
  end;
  MatchesPage := CreateInputDirPage(wpSelectDir, CustomMessage('MatchesFolder'), CustomMessage('MatchesWhy'), '', False, '');
  MatchesPage.Add('');
  Filled := MatchesNow();
  MatchesPage.Values[0] := ExpandConstant('{param:MATCHES}');
  if MatchesPage.Values[0] = '' then
    MatchesPage.Values[0] := Filled;
  { Setup's own few MB: the app takes several GB more. }
  WizardForm.DiskSpaceLabel.Visible := False;
  UninstallButton := TNewButton.Create(WizardForm);
  UninstallButton.Parent := WizardForm;
  UninstallButton.Caption := CustomMessage('Uninstall');
  UninstallButton.Left := WizardForm.ClientWidth - WizardForm.CancelButton.Left - WizardForm.CancelButton.Width;
  UninstallButton.Top := WizardForm.CancelButton.Top;
  UninstallButton.Width := WizardForm.CalculateButtonWidth([CustomMessage('Uninstall')]);
  UninstallButton.Height := WizardForm.CancelButton.Height;
  UninstallButton.Anchors := [akLeft, akBottom];
  UninstallButton.OnClick := @UninstallClick;
  UninstallButton.Visible := False;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  UninstallButton.Visible := (CurPageID = wpSelectDir) and Registered;
  { The last page: what follows is the installation. }
  if CurPageID = MatchesPage.ID then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
  { Not over a folder the user chose. }
  if (CurPageID = MatchesPage.ID) and (MatchesPage.Values[0] = Filled) then
  begin
    Filled := MatchesNow();
    MatchesPage.Values[0] := Filled;
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Matches, Now: String;
begin
  Result := True;
  if CurPageID = MatchesPage.ID then
  begin
    Matches := RemoveBackslashUnlessRoot(MatchesPage.Values[0]);
    Now := MatchesNow();
    { The same ones through the app's links: they come back into its folder. }
    if HoldsMatches(Now) and HoldsMatches(Matches) and (CompareText(MatchesOf(Matches), Now) <> 0) then
    begin
      SuppressibleMsgBox(CustomMessage('Taken'), mbError, MB_OK, IDOK);
      Result := False;
    end;
  end;
end;

function Moving(): Boolean;
begin
  Result := (Previous <> '') and (CompareText(RemoveBackslash(Previous), RemoveBackslash(WizardDirValue())) <> 0);
end;

function Install(From: String): Boolean;
begin
  ExtractTemporaryFile('install.ps1');
  Result := RunScript(ExpandConstant('{tmp}\install.ps1'), '$env:VOLLEYBALL_STATS_PAUSE = 1; $env:VOLLEYBALL_STATS_FROM = ' + Quoted(From)
    + '; $env:VOLLEYBALL_STATS_MATCHES = ' + Quoted(MatchesPage.Values[0]) + '; ') = 0;
end;

{ An install that moves: before Setup writes its new folder down, so that a failure leaves the one there is, to move again. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if Moving() then
  begin
    WizardForm.PreparingLabel.Caption := CustomMessage('Installing');
    WizardForm.PreparingLabel.Visible := True;
    WizardForm.Update;
    if not Install(Previous) then
      Result := CustomMessage('Failed');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not Moving() then
  begin
    WizardForm.StatusLabel.Caption := CustomMessage('Installing');
    if not Install('') then
      SuppressibleMsgBox(CustomMessage('Failed'), mbError, MB_OK, IDOK);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  What: String;
begin
  if (CurUninstallStep = usUninstall) and FileExists(ExpandConstant('{app}\install.ps1')) then
  begin
    What := '1';
    if not UninstallSilent and (MsgBox(CustomMessage('Matches'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then
      What := 'matches';
    RunScript(ExpandConstant('{app}\install.ps1'), '$env:VOLLEYBALL_STATS_UNINSTALL = ' + Quoted(What) + '; ');
  end;
end;
