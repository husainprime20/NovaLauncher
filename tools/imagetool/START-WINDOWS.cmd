@echo off
rem Armora Image Tool - native desktop app for Windows.
rem Needs Python 3.9+ (python.org) and the Qt binding once: py -3 -m pip install PySide6-Essentials
setlocal
cd /d "%~dp0"
py -3 start_gui.py %*
if errorlevel 1 (
  echo.
  echo If that failed because PySide6 is missing, run:
  echo     py -3 -m pip install PySide6-Essentials
  pause
)
