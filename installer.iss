; Build the onedir application with build.bat before compiling in Inno Setup 6.
#if GetEnv("APP_VERSION") == ""
  #define VersionFile FileOpen(AddBackslash(SourcePath) + "VERSION")
  #define AppVersion Trim(FileRead(VersionFile))
  #expr FileClose(VersionFile)
  #undef VersionFile
#else
  #define AppVersion GetEnv("APP_VERSION")
#endif
[Setup]
AppId=EnvelopeStudio
AppName=Envelope Studio
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Envelope Studio
DefaultGroupName=Envelope Studio
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=EnvelopeStudio-{#AppVersion}-Setup
SetupIconFile=resources\app.ico
UninstallDisplayIcon={app}\EnvelopeStudio.exe
Compression=lzma2
SolidCompression=yes
ChangesAssociations=yes
WizardStyle=modern
LicenseFile=LICENSE

[Files]
Source: "dist\EnvelopeStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "resources\document.ico"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
Type: files; Name: "{app}\_internal\PySide6\Qt6Pdf.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6VirtualKeyboard.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6Qml.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6QmlMeta.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6QmlModels.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6QmlWorkerScript.dll"
Type: files; Name: "{app}\_internal\PySide6\Qt6Quick.dll"
Type: files; Name: "{app}\_internal\PySide6\plugins\imageformats\qpdf.dll"
Type: files; Name: "{app}\_internal\PySide6\plugins\platforminputcontexts\qtvirtualkeyboardplugin.dll"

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
