@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\drug"
python -m workers.1_cde.main %*
endlocal
