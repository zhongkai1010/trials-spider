@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\synchronize"
python -m workers.2_syn_cfdi.main %*
endlocal
