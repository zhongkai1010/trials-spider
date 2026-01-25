@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONPATH=%CD%"
python "scripts\run_institution_worker.py" cn_name %*
endlocal
