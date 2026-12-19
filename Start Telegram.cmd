@echo off
setlocal
cd /d "%~dp0"
set "runtime=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%runtime%" (
    "%runtime%" server.py --telegram --open
) else (
    python server.py --telegram --open
)
if errorlevel 1 pause
