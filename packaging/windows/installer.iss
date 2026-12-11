; Per-user installer: no administrator rights needed. Built by build.py.
[Setup]
AppId={{6D0B6C0E-5B1B-4B8E-9C55-8B7B0B7D2E41}
AppName=Video Downloader
AppVersion={#Version}
AppPublisher=sudo-vinter
AppPublisherURL=https://github.com/sudo-vinter/video-downloader
DefaultDirName={localappdata}\Programs\Video Downloader
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=Video-Downloader-Setup
SetupIconFile=..\..\videodownloader\data\icon.ico
UninstallDisplayIcon={app}\Video Downloader.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Video Downloader"; Filename: "{app}\Video Downloader.exe"; AppUserModelID: "sudo-vinter.VideoDownloader"
Name: "{autodesktop}\Video Downloader"; Filename: "{app}\Video Downloader.exe"; Tasks: desktopicon

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Run]
Filename: "{app}\Video Downloader.exe"; Description: "{cm:LaunchProgram,Video Downloader}"; Flags: nowait postinstall skipifsilent
