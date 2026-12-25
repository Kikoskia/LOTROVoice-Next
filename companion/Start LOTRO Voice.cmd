@echo off
setlocal
cd /d "%~dp0"
set "BASE=%LOCALAPPDATA%\LOTRO Voice Next"
set "VENV=%BASE%\runtime-020"
set "UV=%BASE%\tools\uv.exe"
set "UV_PYTHON_INSTALL_DIR=%BASE%\python"
set "UV_CACHE_DIR=%BASE%\download-cache"
if exist "%VENV%\ready.txt" if exist "%VENV%\Scripts\pythonw.exe" goto launch
echo LOTRO Voice Next  -  Windows x64
echo.
echo Initial setup will download uv, Python and the audio and OCR libraries
echo from GitHub and PyPI into your local application data. No administrator
echo rights or subscription needed. You can remove this folder to uninstall:
echo %BASE%
echo.
if /i "%~1"=="--check" goto prepare
choice /m "Continue with setup"
if errorlevel 2 exit /b 0
:prepare
if exist "%~dp0uv.exe" (
  set "UV=%~dp0uv.exe"
  goto runtime
)
if not exist "%BASE%\tools" mkdir "%BASE%\tools"
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop';$hash='4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f';$zip=Join-Path $env:BASE 'tools\uv.zip';$ProgressPreference='SilentlyContinue';Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip;$sha=[Security.Cryptography.SHA256]::Create();$actual=[BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($zip))).Replace('-','');if($actual -ne $hash){throw 'Invalid uv archive checksum'};Add-Type -AssemblyName System.IO.Compression.FileSystem;$a=[IO.Compression.ZipFile]::OpenRead($zip);try{[IO.Compression.ZipFileExtensions]::ExtractToFile($a.GetEntry('uv.exe'),$env:UV,$true)}finally{$a.Dispose()}"
if errorlevel 1 goto fail
:runtime
if not exist "%VENV%\Scripts\python.exe" (
  "%UV%" --no-config venv --managed-python --python 3.12 "%VENV%"
  if errorlevel 1 goto fail
)
"%UV%" --no-config pip install --only-binary :all: --python "%VENV%\Scripts\python.exe" -r requirements.txt
if errorlevel 1 goto fail
"%VENV%\Scripts\python.exe" -I -c "import tkinter, sherpa_onnx, PIL, winrt.windows.media.ocr"
if errorlevel 1 goto fail
echo Ready>"%VENV%\ready.txt"
:launch
if /i "%~1"=="--check" goto check
start "" "%VENV%\Scripts\pythonw.exe" "%~dp0app.py"
exit /b 0
:check
"%VENV%\Scripts\python.exe" smoke.py
exit /b %errorlevel%
:fail
echo Setup could not finish. Check the message above and retry.
if /i "%~1"=="--check" exit /b 1
pause
exit /b 1
