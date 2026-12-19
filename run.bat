@echo off
cd /d "%~dp0"
if "%~1"=="" (
    start "" pythonw -m obs_vertical
) else (
    python -m obs_vertical %*
    if errorlevel 1 pause
)
