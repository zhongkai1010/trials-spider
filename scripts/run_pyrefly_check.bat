@echo off
setlocal
cd /d "%~dp0.."
python scripts\run_pyrefly_check.py %*
exit /b %ERRORLEVEL%
