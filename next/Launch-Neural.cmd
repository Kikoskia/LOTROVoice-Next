@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run Setup-Neural.ps1 first.
 pause
 exit /b 1
)
set LOTRO_NEURAL_DEVICE=cpu
set LOTRO_NEURAL_BACKEND=kokoro
if /i "%~1"=="gpu" set LOTRO_NEURAL_DEVICE=cuda
if /i "%~1"=="qwen" (
 set LOTRO_NEURAL_BACKEND=qwen
 set LOTRO_NEURAL_DEVICE=cuda
)
.venv\Scripts\python.exe LTSET.py
pause

