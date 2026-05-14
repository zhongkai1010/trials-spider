@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
start "" pythonw "apps\cde_trial\main.py" %*
endlocal
