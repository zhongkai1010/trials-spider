@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\nmpa"
python -m workers.publicity_supplement %*
endlocal
