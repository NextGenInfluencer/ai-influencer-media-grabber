; Script generated for Inno Setup 6
; Media Grabber installer. Built by build_staging.py, which passes the version from app_local.py.

#define MyAppName "Media Grabber"
#define OldAppName "AI Influencer Media Grabber"
#ifndef MyAppVersion
  #error Build the installer with: python build_staging.py
#endif
#define MyAppPublisher "NextGenInfluencer"
#define MyAppURL "https://github.com/NextGenInfluencer/ai-influencer-media-grabber"
#define MyAppExeName "launch-silent.vbs"
#ifndef MyStagingDir
#define MyStagingDir "dist\app_staging"
#endif
#ifndef MyOutputDir
#define MyOutputDir "dist"
#endif

[Setup]
; Keep this ID: it makes the installer replace earlier versions in their own folder.
AppId={{A1F11E9C-8924-4B2E-9C21-6D99026E2C7E}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={localappdata}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#MyOutputDir}
OutputBaseFilename=Media-Grabber-v{#MyAppVersion}-Setup
SetupIconFile=assets\app_icon.ico
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\assets\app_icon.ico
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Only files that earlier versions installed and this one no longer has. Never list a folder that
; can hold the user's own files, such as static\fonts\custom or ai_models.
Type: files; Name: "{app}\ai_core\cloud.py"
Type: files; Name: "{app}\ai_core\comfy.py"
Type: files; Name: "{app}\ai_core\face.py"
Type: files; Name: "{app}\ai_core\vision.py"
Type: files; Name: "{app}\ai_core\workflows\flux_kontext_edit.json"
Type: files; Name: "{app}\ai_core\workflows\flux_schnell_t2i.json"
Type: files; Name: "{app}\ai_core\workflows\latentsync.json"
Type: files; Name: "{app}\ai_core\workflows\liveportrait.json"
Type: files; Name: "{app}\ai_core\workflows\wan21_i2v_14b_gguf.json"
Type: files; Name: "{app}\ai_core\workflows\wan22_ti2v_5b.json"
Type: files; Name: "{app}\ai_prompter.py"
Type: files; Name: "{app}\app.py"
Type: files; Name: "{app}\assets\ai_model_manager.py"
Type: files; Name: "{app}\assets\ai_video_engine.py"
Type: files; Name: "{app}\assets\motion_studio.py"
Type: files; Name: "{app}\audit_checks.py"
Type: files; Name: "{app}\characters.py"
Type: files; Name: "{app}\copilot.py"
Type: files; Name: "{app}\docs\creator-completion-plan.md"
Type: files; Name: "{app}\docs\creator-lyrics-guide.md"
Type: files; Name: "{app}\docs\stability-roadmap.md"
Type: files; Name: "{app}\docs\v3.1.4-validation.md"
Type: files; Name: "{app}\docs\v3.1.5-validation.md"
Type: files; Name: "{app}\docs\v320-follow-up-review.md"
Type: files; Name: "{app}\docs\v5-validation.md"
Type: files; Name: "{app}\narrator.py"
Type: files; Name: "{app}\reference_prep.py"
Type: files; Name: "{app}\routes_studio.py"
Type: files; Name: "{app}\static\action_cards.js"
Type: files; Name: "{app}\static\characters.js"
Type: files; Name: "{app}\static\command_center.js"
Type: files; Name: "{app}\static\copilot.css"
Type: files; Name: "{app}\static\copilot.js"
Type: files; Name: "{app}\static\motion_studio.js"
Type: files; Name: "{app}\static\reference_prep.css"
Type: files; Name: "{app}\static\reference_prep.js"
Type: files; Name: "{app}\static\storyboard.js"
Type: files; Name: "{app}\static\vendor\TAILWIND-LICENSE.txt"
Type: files; Name: "{app}\static\vendor\tailwind-3.4.17.js"
Type: files; Name: "{app}\static\video_studio.css"
Type: files; Name: "{app}\static\video_studio.js"
Type: files; Name: "{app}\static\vendor\css\fontawesome-6.4.0.min.css"
Type: files; Name: "{app}\templates\reference_prep.html"
Type: files; Name: "{app}\templates\video_studio.html"
Type: dirifempty; Name: "{app}\ai_core\workflows"
; The download tools can be newer than the copy in this installer, because the app updates them
; itself. Remove them first so files of two versions are never mixed.
Type: filesandordirs; Name: "{app}\python_runtime\Lib\site-packages\yt_dlp"
Type: filesandordirs; Name: "{app}\python_runtime\Lib\site-packages\yt_dlp-*.dist-info"
Type: filesandordirs; Name: "{app}\python_runtime\Lib\site-packages\yt_dlp_ejs"
Type: filesandordirs; Name: "{app}\python_runtime\Lib\site-packages\yt_dlp_ejs-*.dist-info"
Type: filesandordirs; Name: "{app}\python_runtime\Lib\site-packages\gallery_dl"
Type: filesandordirs; Name: "{app}\python_runtime\Lib\site-packages\gallery_dl-*.dist-info"
; Shortcuts under the old name
Type: files; Name: "{autodesktop}\{#OldAppName}.lnk"; Tasks: desktopicon
Type: filesandordirs; Name: "{autoprograms}\{#OldAppName}"

[Files]
Source: "{#MyStagingDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\{#MyAppName}"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\{#MyAppExeName}"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\app_icon.ico"; AppUserModelID: "NextGenInfluencer.MediaGrabber"; Tasks: desktopicon
Name: "{autoprograms}\{#MyAppName}\{#MyAppName}"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\{#MyAppExeName}"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\app_icon.ico"; AppUserModelID: "NextGenInfluencer.MediaGrabber"
Name: "{autoprograms}\{#MyAppName}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\assets\app_icon.ico"

[Code]
// The app keeps running next to the clock after its window closes. Stop it before its files are replaced or
// removed: ask first, so its icon goes too, then force. Only programs in this app's own folders are touched.
procedure CloseRunningApp();
var
  Folder, Script: String;
  ResultCode: Integer;
begin
  Folder := ExpandConstant('{app}');
  if not DirExists(Folder + '\python_runtime') then
    Exit;
  StringChangeEx(Folder, '''', '''''', True);
  Script := '$own = ''' + Folder + '\python_runtime\'', ''' + Folder + '\node_runtime\''; ' +
    'function Get-Own { Get-CimInstance Win32_Process | Where-Object { $path = $_.ExecutablePath; $path -and ($own | Where-Object { $path.StartsWith($_, [StringComparison]::OrdinalIgnoreCase) }) } }; ' +
    'Get-Own | ForEach-Object { taskkill /PID $_.ProcessId }; ' +
    'foreach ($i in 1..10) { if (-not (Get-Own)) { exit }; Start-Sleep -Milliseconds 300 }; ' +
    'Get-Own | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep 1';
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), '-NoProfile -Command "' + Script + '"', '',
    SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseRunningApp();
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    CloseRunningApp();
end;

[Run]
Filename: "{sys}\wscript.exe"; Parameters: """{app}\{#MyAppExeName}"""; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
