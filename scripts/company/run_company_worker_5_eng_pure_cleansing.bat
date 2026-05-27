@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\company"
python -m workers.5_eng_pure_cleansing.main %*
endlocal
