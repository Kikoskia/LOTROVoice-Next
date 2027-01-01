[Setup]
AppId=Kikoskia.LOTROVoiceNext
AppName=LOTRO Voice Next
AppVersion=0.9.0-preview.1
AppPublisher=LOTRO Voice Next contributors
AppPublisherURL=https://github.com/Kikoskia/LOTROVoice-Next
DefaultDirName={localappdata}\Programs\LOTROVoiceNext
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
OutputDir=.
OutputBaseFilename=LOTROVoice-Next-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=lotro-voice.ico
UninstallDisplayIcon={app}\lotro-voice.ico
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"
[Files]
Source: "Fresh copy\*"; DestDir: "{app}"; Excludes: "__pycache__\*,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
[InstallDelete]
; Left over from earlier previews.
Type: files; Name: "{autoprograms}\LOTRO Voice Next - Read and learn.lnk"
Type: files; Name: "{app}\Learn-LOTRO.cmd"
Type: files; Name: "{app}\learning.py"
[Icons]
Name: "{autoprograms}\LOTRO Voice Next"; Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\lotro-voice.ico"; Flags: runminimized
Name: "{autodesktop}\LOTRO Voice Next"; Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\lotro-voice.ico"; Flags: runminimized; Tasks: desktopicon
[Run]
Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; Description: "Open LOTRO Voice Next"; Flags: postinstall nowait skipifsilent shellexec
