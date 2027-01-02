@echo off
setlocal
cd /d "%~dp0"
set "BASE=%LOCALAPPDATA%\LOTRO Voice Next"
set "VENV=%BASE%\runtime-020"
set "UV=%BASE%\tools\uv.exe"
set "UV_PYTHON_INSTALL_DIR=%BASE%\python"
set "UV_CACHE_DIR=%BASE%\download-cache"
if not exist "%VENV%\Scripts\pythonw.exe" goto first
rem The marker is a copy of the requirements, so an update installs what it adds.
"%SystemRoot%\System32\fc.exe" /b "%VENV%\ready.txt" requirements.txt >nul 2>&1 || goto first
rem Its Python may have been removed, or be out of reach for whatever opened this.
"%VENV%\Scripts\python.exe" -I -S -c "" >nul 2>&1
if "%errorlevel%"=="0" goto launch
:first
if /i "%~1"=="--check" goto prepare
rem Shortcuts start minimised. Setup deserves a visible window.
if not defined LVN_VISIBLE (
  set "LVN_VISIBLE=1"
  start "LOTRO Voice Next" "%SystemRoot%\System32\cmd.exe" /c call "%~f0"
  exit /b 0
)
echo.
echo   LOTRO Voice Next
echo   Getting ready. This takes a minute or two and is rarely needed again.
echo   The app opens by itself when it is done.
echo.
echo   Python and the voice, text and window libraries are downloaded from
echo   GitHub and PyPI into your own user folder. Nothing else is changed.
echo   "%BASE%"
echo.
:prepare
if exist "%~dp0uv.exe" (
  set "UV=%~dp0uv.exe"
  goto runtime
)
if not exist "%BASE%\tools" mkdir "%BASE%\tools"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop';$hash='4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f';$zip=Join-Path $env:BASE 'tools\uv.zip';$ProgressPreference='SilentlyContinue';Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip;$sha=[Security.Cryptography.SHA256]::Create();$actual=[BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($zip))).Replace('-','');if($actual -ne $hash){throw 'Invalid uv archive checksum'};Add-Type -AssemblyName System.IO.Compression.FileSystem;$a=[IO.Compression.ZipFile]::OpenRead($zip);try{[IO.Compression.ZipFileExtensions]::ExtractToFile($a.GetEntry('uv.exe'),$env:UV,$true)}finally{$a.Dispose()}"
if errorlevel 1 goto fail
:runtime
if not exist "%VENV%\Scripts\python.exe" goto python
"%VENV%\Scripts\python.exe" -I -S -c "" >nul 2>&1
if "%errorlevel%"=="0" goto packages
:python
rem An exact version, because uv reaches a general one through a folder link, which Windows may refuse to follow.
"%UV%" --no-config venv --clear --managed-python --python 3.12.16 "%VENV%"
if errorlevel 1 goto fail
:packages
"%UV%" --no-config pip install --require-hashes --only-binary :all: --python "%VENV%\Scripts\python.exe" -r requirements.txt
if errorlevel 1 goto fail
"%VENV%\Scripts\python.exe" -I -c "import ptts, PIL, PySide6.QtWidgets, PySide6.QtSvg, PySide6.QtNetwork, winrt.windows.media.ocr"
rem On a processor without AVX2 Windows ends this at ptts. That leaves a negative number, which "if errorlevel 1" does not see.
if "%errorlevel%"=="-1073741795" goto processor
if not "%errorlevel%"=="0" goto fail
copy /y requirements.txt "%VENV%\ready.txt" >nul
:launch
if /i "%~1"=="--check" goto check
start "" "%VENV%\Scripts\pythonw.exe" -E -s "%~dp0app.py"
exit /b 0
:check
"%VENV%\Scripts\python.exe" -u -X faulthandler smoke.py
exit /b %errorlevel%
:processor
echo.
echo The voices cannot run on this computer. They need a processor with AVX2, as nearly all have since about 2015.
goto stop
:fail
echo.
echo Setup could not finish. Check your internet connection and the message above, then open the app again.
:stop
if /i "%~1"=="--check" exit /b 1
pause
exit /b 1
