@echo off
rem Armora Image Tool - double-click launcher for Windows.
rem Needs Python 3.9+ from python.org (the "py" launcher is installed with it).
setlocal
cd /d "%~dp0"
echo Starting Armora Image Tool on http://127.0.0.1:7860 ...
start "" http://127.0.0.1:7860
py -3 -m imagetool serve --write
if errorlevel 1 (
  echo.
  echo The tool did not start. Is Python 3 installed? Try:  py -3 --version
  pause
)
