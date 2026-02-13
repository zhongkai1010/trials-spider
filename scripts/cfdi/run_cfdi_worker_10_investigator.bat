@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\cfdi"
python -m workers.investigator %*
endlocal
