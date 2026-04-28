@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\synchronize"
python -m workers.1_syn_region.main %*
endlocal
