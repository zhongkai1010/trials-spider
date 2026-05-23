@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\region"
python -m workers.3_xzqh_mca.main %*
endlocal
