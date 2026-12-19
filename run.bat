@echo off
cd /d "%~dp0"
title OBS Vertical Formatter
python -m obs_vertical %*
if errorlevel 1 pause
