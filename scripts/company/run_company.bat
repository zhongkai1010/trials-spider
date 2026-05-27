@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
python "apps\company\main.py" %*
endlocal
