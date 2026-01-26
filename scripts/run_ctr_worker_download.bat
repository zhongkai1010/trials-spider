@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONPATH=%CD%"
cd "apps\ctr"
python -m workers.download %*
endlocal
