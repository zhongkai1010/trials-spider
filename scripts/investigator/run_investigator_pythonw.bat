@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
start "" pythonw "apps\investigator\main.py" %*
endlocal
