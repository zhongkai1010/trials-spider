@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\cde"
python -m workers.9_problem %*
endlocal
