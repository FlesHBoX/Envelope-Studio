; Build the onedir application with build.bat before compiling in Inno Setup 6.
[Setup]
AppId=EnvelopeStudio
AppName=Envelope Studio
AppVersion=0.7.2
DefaultDirName={localappdata}\Programs\Envelope Studio
DefaultGroupName=Envelope Studio
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=EnvelopeStudio-0.7.2-Setup
SetupIconFile=resources\app.ico
UninstallDisplayIcon={app}\EnvelopeStudio.exe
Compression=lzma2
SolidCompression=yes
ChangesAssociations=yes
WizardStyle=modern

[Files]
Source: "dist\EnvelopeStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "resources\document.ico"; DestDir: "{app}"; Flags: ignoreversion

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "associate"; Description: "Register Envelope Studio file associations and printing commands"; Flags: checkedonce

[Icons]
Name: "{group}\Envelope Studio"; Filename: "{app}\EnvelopeStudio.exe"
Name: "{usersendto}\Envelope Studio - Print"; Filename: "{app}\EnvelopeStudio.exe"; Parameters: "--print"; Tasks: associate
Name: "{userdesktop}\Envelope Studio"; Filename: "{app}\EnvelopeStudio.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Classes\.envlp\OpenWithProgids"; ValueType: string; ValueName: "EnvelopeStudio.Document"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Document"; ValueType: string; ValueData: "Envelope Studio document"; Flags: uninsdeletekey; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Document\DefaultIcon"; ValueType: string; ValueData: "{app}\document.ico"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Document\shell\open\command"; ValueType: string; ValueData: """{app}\EnvelopeStudio.exe"" ""%1"""; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Document\shell"; ValueType: string; ValueData: "open"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Document\shell\print"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Single"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Document\shell\print\command"; ValueType: string; ValueData: """{app}\EnvelopeStudio.exe"" --print ""%1"""; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.envlpt\OpenWithProgids"; ValueType: string; ValueName: "EnvelopeStudio.Template"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Template"; ValueType: string; ValueData: "Envelope Studio template"; Flags: uninsdeletekey; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Template\DefaultIcon"; ValueType: string; ValueData: "{app}\document.ico"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\EnvelopeStudio.Template\shell\open\command"; ValueType: string; ValueData: """{app}\EnvelopeStudio.exe"" ""%1"""; Tasks: associate

[Run]
Filename: "{app}\EnvelopeStudio.exe"; Description: "Launch Envelope Studio"; Flags: nowait postinstall skipifsilent
