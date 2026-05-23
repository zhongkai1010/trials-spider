@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\region"
python -m workers.5_generate.main %*
endlocal

