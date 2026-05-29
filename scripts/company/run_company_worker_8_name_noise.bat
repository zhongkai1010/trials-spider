@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\company"
python -m workers.8_name_noise.main %*
endlocal
