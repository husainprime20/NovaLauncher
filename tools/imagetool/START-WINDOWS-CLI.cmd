@echo off
rem Command line companion: no extra dependencies beyond Python 3.
setlocal
cd /d "%~dp0"
py -3 -m imagetool %*
