@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\synchronize"
python -m workers.4_syn_cde.main %*
endlocal
