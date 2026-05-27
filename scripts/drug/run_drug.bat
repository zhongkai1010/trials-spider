@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
python "apps\drug\main.py" %*
endlocal
