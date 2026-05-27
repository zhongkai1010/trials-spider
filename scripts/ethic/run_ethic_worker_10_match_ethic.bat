@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\ethic"
python -m workers.10_match_ethic.main %*
endlocal
