@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\institution"
python -m workers.11_cn_similarity.main %*
endlocal
