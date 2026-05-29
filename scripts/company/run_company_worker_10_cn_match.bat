@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\company"
python -m workers.10_cn_match.main %*
endlocal
