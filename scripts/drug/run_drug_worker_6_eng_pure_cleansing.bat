@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\drug"
python -m workers.6_eng_pure_cleansing.main %*
endlocal
