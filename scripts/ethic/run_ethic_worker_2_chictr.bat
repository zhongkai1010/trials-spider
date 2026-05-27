@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\ethic"
python -m workers.2_chictr.main %*
endlocal
