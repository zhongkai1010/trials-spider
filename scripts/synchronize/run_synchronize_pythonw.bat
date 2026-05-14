@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
start "" pythonw "apps\synchronize\main.py" %*
endlocal
