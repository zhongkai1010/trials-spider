@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\institution"
python -m workers.12_cn_classification.main %*
endlocal

