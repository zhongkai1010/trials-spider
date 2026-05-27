@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\drug"
python -m workers.4_cn_eng_mixed_cleansing.main %*
endlocal
