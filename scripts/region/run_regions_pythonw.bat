@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
start "" pythonw "apps\region\main.py" %*
endlocal
