[Setup]
AppId=Kikoskia.LOTROVoiceNext
AppName=LOTRO Voice Next
AppVersion=0.7.0-preview.1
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
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "Fresh copy\*"; DestDir: "{app}"; Excludes: "__pycache__\*,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\LOTRO Voice Next - Read and learn"; Filename: "{app}\Learn-LOTRO.cmd"; WorkingDir: "{app}"
Name: "{autoprograms}\LOTRO Voice Next"; Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"
Name: "{autodesktop}\LOTRO Voice Next"; Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; Description: "Launch LOTRO Voice Next and finish setup"; Flags: postinstall nowait skipifsilent shellexec
