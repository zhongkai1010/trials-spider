@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\cfdi"
start pythonw -m workers.scraper %*
endlocal
