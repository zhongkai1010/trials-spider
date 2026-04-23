@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\investigator"
python -m workers.8_none_lang_cleansing.main %*
endlocal
