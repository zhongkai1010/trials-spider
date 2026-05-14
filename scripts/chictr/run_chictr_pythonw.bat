@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
start "" pythonw "apps\chictr\main.py" %*
endlocal
