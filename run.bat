@echo off
title OBS Vertical Formatter
python -m obs_vertical %*
if errorlevel 1 pause
