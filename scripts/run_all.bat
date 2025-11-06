@echo off
chcp 65001 >nul 2>&1
if errorlevel 1 chcp 936 >nul 2>&1

setlocal enabledelayedexpansion

echo ============================================================
echo 开始执行爬虫任务
echo ============================================================

set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."
cd /d "%PROJECT_ROOT%"
set "PROJECT_ROOT=%CD%"

echo 项目目录: %PROJECT_ROOT%

set "LOG_DIR=%PROJECT_ROOT%\logs"
if not exist "%LOG_DIR%" (
    echo 创建日志目录: %LOG_DIR%
    mkdir "%LOG_DIR%"
)

set "DATE_STR=%date%"
set "TIME_STR=%time%"
set "DATE_CLEAN="
set "TIME_CLEAN="

set "TEMP_DATE=!DATE_STR!"
set "TEMP_TIME=!TIME_STR!"

for /l %%i in (0,1,9) do (
    set "TEMP_DATE=!TEMP_DATE:%%i=%%i !"
    set "TEMP_TIME=!TEMP_TIME:%%i=%%i !"
)

for %%a in (!TEMP_DATE!) do (
    if "%%a" geq "0" if "%%a" leq "9" (
        set "DATE_CLEAN=!DATE_CLEAN!%%a"
    )
)

for %%a in (!TEMP_TIME!) do (
    if "%%a" geq "0" if "%%a" leq "9" (
        set "TIME_CLEAN=!TIME_CLEAN!%%a"
    )
)

if "!TIME_CLEAN:~5,1!"=="" set "TIME_CLEAN=!TIME_CLEAN!0"
if "!TIME_CLEAN:~4,1!"=="" set "TIME_CLEAN=!TIME_CLEAN!0"
if "!TIME_CLEAN:~3,1!"=="" set "TIME_CLEAN=!TIME_CLEAN!0"
if "!TIME_CLEAN:~2,1!"=="" set "TIME_CLEAN=!TIME_CLEAN!0"
if "!TIME_CLEAN:~1,1!"=="" set "TIME_CLEAN=0!TIME_CLEAN!"
if "!TIME_CLEAN:~0,1!"=="" set "TIME_CLEAN=00!TIME_CLEAN!"

set "TIMESTAMP=!DATE_CLEAN!_!TIME_CLEAN!"
set "LOG_FILE=%LOG_DIR%\run_all_!TIMESTAMP!.log"

echo 日志文件: !LOG_FILE!

set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"

echo ============================================================ >> "!LOG_FILE!"
echo 开始执行所有爬虫: %date% %time% >> "!LOG_FILE!"
echo 项目目录: %PROJECT_ROOT% >> "!LOG_FILE!"
echo ============================================================ >> "!LOG_FILE!"

echo.
echo 开始执行 CDE 爬虫...

echo. >> "!LOG_FILE!"
echo ============================================================ >> "!LOG_FILE!"
echo 执行 CDE 爬虫 >> "!LOG_FILE!"
echo ============================================================ >> "!LOG_FILE!"
set "CDE_SCRIPT=%PROJECT_ROOT%\spiders\cde\run.py"
if exist "%CDE_SCRIPT%" (
    echo 执行脚本: %CDE_SCRIPT%
    python "%CDE_SCRIPT%" >> "!LOG_FILE!" 2>&1
    set "CDE_EXIT_CODE=!ERRORLEVEL!"
    echo CDE 爬虫退出代码: !CDE_EXIT_CODE!
    echo CDE 爬虫退出代码: !CDE_EXIT_CODE! >> "!LOG_FILE!"
) else (
    echo [错误] CDE 脚本未找到: %CDE_SCRIPT%
    echo [错误] CDE 脚本未找到: %CDE_SCRIPT% >> "!LOG_FILE!"
    set "CDE_EXIT_CODE=1"
)

echo.
echo 开始执行 CTR 爬虫...
echo. >> "!LOG_FILE!"
echo ============================================================ >> "!LOG_FILE!"
echo 执行 CTR 爬虫 >> "!LOG_FILE!"
echo ============================================================ >> "!LOG_FILE!"
set "CTR_SCRIPT=%PROJECT_ROOT%\spiders\ctr\run.py"
if exist "%CTR_SCRIPT%" (
    echo 执行脚本: %CTR_SCRIPT%
    python "%CTR_SCRIPT%" >> "!LOG_FILE!" 2>&1
    set "CTR_EXIT_CODE=!ERRORLEVEL!"
    echo CTR 爬虫退出代码: !CTR_EXIT_CODE!
    echo CTR 爬虫退出代码: !CTR_EXIT_CODE! >> "!LOG_FILE!"
) else (
    echo [错误] CTR 脚本未找到: %CTR_SCRIPT%
    echo [错误] CTR 脚本未找到: %CTR_SCRIPT% >> "!LOG_FILE!"
    set "CTR_EXIT_CODE=1"
)

echo. >> "!LOG_FILE!"
echo ============================================================ >> "!LOG_FILE!"
echo 执行结束: %date% %time% >> "!LOG_FILE!"
echo CDE 退出代码: !CDE_EXIT_CODE! >> "!LOG_FILE!"
echo CTR 退出代码: !CTR_EXIT_CODE! >> "!LOG_FILE!"
echo ============================================================ >> "!LOG_FILE!"

echo.
echo ============================================================
echo 执行结果汇总
echo ============================================================
echo CDE 爬虫退出代码: !CDE_EXIT_CODE!
echo CTR 爬虫退出代码: !CTR_EXIT_CODE!
echo 日志文件: !LOG_FILE!
echo ============================================================

if !CDE_EXIT_CODE! neq 0 (
    echo [错误] CDE 爬虫执行失败，退出代码: !CDE_EXIT_CODE!
)
if !CTR_EXIT_CODE! neq 0 (
    echo [错误] CTR 爬虫执行失败，退出代码: !CTR_EXIT_CODE!
)

if !CDE_EXIT_CODE! neq 0 exit /b 1
if !CTR_EXIT_CODE! neq 0 exit /b 1

echo 所有爬虫执行成功！
exit /b 0

endlocal
