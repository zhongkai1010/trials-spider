@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%"
cd "apps\synchronize"
python -m workers.6_syn_institution.main %*
endlocal
