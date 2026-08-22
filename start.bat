@echo off
title geezcodE - Architect First IDE
cd /d %~dp0
python start.py
if errorlevel 1 (
  echo.
  echo  [geezcodE] Failed to start. See the error message above.
  pause
)