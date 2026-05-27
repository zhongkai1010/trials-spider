@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\ethic"
python -m workers.9_match_institution.main %*
endlocal
