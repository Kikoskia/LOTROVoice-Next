[Setup]
AppId=Kikoskia.LOTROVoiceNext
AppName=LOTRO Voice Next
AppVersion=0.9.3-preview.1
AppPublisher=LOTRO Voice Next contributors
AppPublisherURL=https://github.com/Kikoskia/LOTROVoice-Next
DefaultDirName={localappdata}\Programs\LOTROVoiceNext
PrivilegesRequired=lowest
; The app says that it is open. Otherwise the old copy would go on running, and come forward in place of the new one.
AppMutex=Kikoskia.LOTROVoiceNext
#if Ver >= 0x06070000
; What Setup opens would inherit this and not be allowed to follow the folder link to our own Python.
; It protects installers that write where others can write, too. This one stays in the person's own folders.
RedirectionGuard=no
#endif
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
[Messages]
SetupAppRunningError=%1 is open.%n%nRight-click its icon near the clock and choose Quit. Then click OK to continue, or Cancel to exit.
UninstallAppRunningError=%1 is open.%n%nRight-click its icon near the clock and choose Quit. Then click OK to continue, or Cancel to exit.
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"
[Files]
Source: "Fresh copy\*"; DestDir: "{app}"; Excludes: "__pycache__\*,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
[InstallDelete]
; Left over from earlier previews.
Type: files; Name: "{autoprograms}\LOTRO Voice Next - Read and learn.lnk"
Type: files; Name: "{app}\Learn-LOTRO.cmd"
Type: files; Name: "{app}\learning.py"
Type: files; Name: "{app}\acting_assets.py"
Type: files; Name: "{app}\acting_worker.py"
Type: files; Name: "{app}\direction.py"
Type: files; Name: "{app}\gallery.py"
Type: files; Name: "{app}\listening.html"
Type: files; Name: "{app}\live_benchmark.py"
Type: files; Name: "{app}\scenes.py"
Type: files; Name: "{app}\stock.py"
Type: files; Name: "{app}\studio.py"
Type: files; Name: "{app}\studio_benchmark.py"
Type: files; Name: "{app}\studio_setup.py"
Type: files; Name: "{app}\test_studio.py"
[Icons]
Name: "{autoprograms}\LOTRO Voice Next"; Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\lotro-voice.ico"; Flags: runminimized
Name: "{autodesktop}\LOTRO Voice Next"; Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\lotro-voice.ico"; Flags: runminimized; Tasks: desktopicon
[Run]
#ifdef Check
; For check_installer.py, where nobody is there to click.
Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; Flags: postinstall nowait shellexec
#else
Filename: "{app}\Start LOTRO Voice.cmd"; WorkingDir: "{app}"; Description: "Open LOTRO Voice Next"; Flags: postinstall nowait skipifsilent shellexec
#endif
