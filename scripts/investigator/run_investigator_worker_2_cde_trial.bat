@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\investigator"
python -m workers.2_cde_trial.main %*
endlocal
