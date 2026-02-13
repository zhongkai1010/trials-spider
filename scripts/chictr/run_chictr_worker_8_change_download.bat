@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\chictr"
python -m workers.change_download %*
endlocal
