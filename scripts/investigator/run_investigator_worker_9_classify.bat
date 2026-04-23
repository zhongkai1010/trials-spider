@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\investigator"
python -m workers.9_classify.main %*
endlocal
