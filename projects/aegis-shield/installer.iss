#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{7E3F9C42-5A18-4D9B-B621-9A4E81C30F55}
AppName=AegisShield Unified AI & Network Defense
AppVersion={#AppVersion}
AppVerName=AegisShield Unified AI & Network Defense {#AppVersion}
AppPublisher=JRAltd Inc.
AppPublisherURL=https://jraltdinc.us/
AppSupportURL=https://jraltdinc.us/
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DefaultDirName={autopf}\AegisShield
DefaultGroupName=AegisShield
UninstallDisplayName=AegisShield Unified AI & Network Defense
UninstallDisplayIcon={app}\AegisShield.exe
OutputDir=dist
OutputBaseFilename=AegisShield-Setup
SetupIconFile=Assets\AegisShield.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
CloseApplications=force

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startupicon"; Description: "Start AegisShield quietly in the system tray when Windows starts"; GroupDescription: "Background Protection:"

[Files]
Source: "publish\win-x64\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "Launch AegisShield (Admin - Full Firewall Auto-Block).bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "Emergency Clear AegisShield Firewall Rules.bat"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\AegisShield Web Dashboard"; Filename: "{app}\AegisShield.exe"; Parameters: "--open"
Name: "{group}\AegisShield (Admin - Full Firewall Auto-Block)"; Filename: "{app}\Launch AegisShield (Admin - Full Firewall Auto-Block).bat"; IconFilename: "{app}\AegisShield.exe"
Name: "{group}\Emergency Clear AegisShield Firewall Rules"; Filename: "{app}\Emergency Clear AegisShield Firewall Rules.bat"
Name: "{group}\Uninstall AegisShield"; Filename: "{uninstallexe}"
Name: "{autodesktop}\AegisShield"; Filename: "{app}\AegisShield.exe"; Parameters: "--open"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "AegisShield"; ValueData: """{app}\AegisShield.exe"""; Flags: uninsdeletevalue; Tasks: startupicon

[Run]
Filename: "{app}\AegisShield.exe"; Parameters: "--open"; Description: "Launch AegisShield & Open Web Dashboard (Admin Firewall Mode)"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -Command ""Get-Process AegisShield -ErrorAction SilentlyContinue | Stop-Process -Force; Get-NetFirewallRule -DisplayName 'AegisShield_*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue"""; Flags: runhidden; RunOnceId: "CleanupAegisShieldFirewallRules"
