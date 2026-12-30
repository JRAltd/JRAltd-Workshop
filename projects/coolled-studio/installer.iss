#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{C0011ED0-1248-4B9E-A510-CA11ED570001}
AppName=CoolLED Studio
AppVersion={#AppVersion}
AppPublisher=JRAltd
DefaultDirName={code:GetDefaultDir}
DefaultGroupName=CoolLED Studio
UninstallDisplayIcon={app}\CoolLEDStudio.exe
OutputDir=dist
OutputBaseFilename=CoolLEDStudio-Setup
SetupIconFile=coolled_icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
CloseApplications=yes
RestartApplications=yes
DirExistsWarning=no

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startupicon"; Description: "Launch automatically when Windows starts"; GroupDescription: "Startup:"; Flags: unchecked

#ifndef BuildDist
  #define BuildDist "dist\CoolLEDStudio"
#endif

[Files]
Source: "{#BuildDist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\CoolLED Studio"; Filename: "{app}\CoolLEDStudio.exe"
Name: "{group}\CoolLED Studio (Demo Simulator)"; Filename: "{app}\CoolLEDStudio.exe"; Parameters: "--demo"
Name: "{group}\Uninstall CoolLED Studio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\CoolLED Studio"; Filename: "{app}\CoolLEDStudio.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "CoolLEDStudio"; ValueData: """{app}\CoolLEDStudio.exe"""; Flags: uninsdeletevalue; Tasks: startupicon

[Run]
Filename: "{app}\CoolLEDStudio.exe"; Description: "Launch CoolLED Studio"; Flags: nowait postinstall skipifsilent

[Code]
function GetDefaultDir(Param: String): String;
begin
  if DirExists('E:\') then
    Result := 'E:\Software\CoolLED Studio'
  else
    Result := ExpandConstant('{localappdata}\Programs\CoolLED Studio');
end;
