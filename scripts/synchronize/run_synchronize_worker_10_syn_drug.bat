@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\synchronize"
python -m workers.10_syn_drug.main %*
endlocal
