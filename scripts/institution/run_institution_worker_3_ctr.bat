@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\institution"
python -m workers.3_ctr.main %*
endlocal
