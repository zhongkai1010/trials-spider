@echo off
setlocal
cd /d "%~dp0.."

echo ============================================================
echo  [ruff] 项目代码格式化
echo ============================================================

echo.
echo  [1/2] ruff format ...
echo.
ruff format .

echo.
echo  [2/2] ruff check --fix ...
echo.
ruff check --fix .

echo.
echo ============================================================
echo  [ruff] 完成
echo ============================================================
endlocal
