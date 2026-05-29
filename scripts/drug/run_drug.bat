@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\drug"
python "apps\drug\main.py" %*
endlocal
