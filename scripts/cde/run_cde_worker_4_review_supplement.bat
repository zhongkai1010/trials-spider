@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\cde"
python -m workers.4_review_supplement %*
endlocal
