@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
python "apps\synchronize\main.py" %*
endlocal
