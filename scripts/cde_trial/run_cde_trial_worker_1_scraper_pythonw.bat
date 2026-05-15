@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\cde_trial"
start pythonw -m workers.scraper %*
endlocal
