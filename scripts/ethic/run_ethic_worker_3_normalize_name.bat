@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\ethic"
python -m workers.3_normalize_name.main %*
endlocal
