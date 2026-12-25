@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run Setup-Neural.ps1 with -Cuda -Qwen first.
 pause
 exit /b 1
)
.venv\Scripts\python.exe prepare_voices.py %*
pause
