@echo off
setlocal
cd /d "%~dp0..\.."
set "PYTHONPATH=%CD%;%CD%\apps\company"
python -m workers.3_cn_eng_mixed_cleansing.main %*
endlocal
