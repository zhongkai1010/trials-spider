@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
python "apps\regions\main.py" %*
endlocal
