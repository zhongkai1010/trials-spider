@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\investigator"
python -m workers.4_institution_name.main %*
endlocal
