@echo off
REM CDE临床试验数据采集和解析任务批处理文件
REM 用于Windows任务计划程序调用，依次执行采集和解析任务

REM 设置编码为UTF-8
chcp 65001 >nul 2>&1

REM 获取脚本所在目录的父目录（项目根目录）
set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."

REM 切换到项目根目录
cd /d "%PROJECT_ROOT%"

echo ========================================
echo 开始执行CDE临床试验数据处理任务
echo ========================================
echo.

REM 步骤1: 执行CDE数据采集任务
echo [步骤1/2] 开始执行CDE数据采集任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\cde_scraper;%PYTHONPATH%"
python apps\cde_scraper\main.py
set "SCRAPER_RESULT=%ERRORLEVEL%"

if %SCRAPER_RESULT% NEQ 0 (
    echo 错误: CDE数据采集任务执行失败，错误代码: %SCRAPER_RESULT%
    echo 跳过数据解析任务
    exit /b %SCRAPER_RESULT%
)

echo [步骤1/2] CDE数据采集任务执行完成
echo.

REM 步骤2: 执行CDE数据解析任务
echo [步骤2/2] 开始执行CDE数据解析任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\cde_parser;%PYTHONPATH%"
python apps\cde_parser\main.py
set "PARSER_RESULT=%ERRORLEVEL%"

if %PARSER_RESULT% NEQ 0 (
    echo 错误: CDE数据解析任务执行失败，错误代码: %PARSER_RESULT%
    exit /b %PARSER_RESULT%
)

echo [步骤2/2] CDE数据解析任务执行完成
echo.

echo ========================================
echo CDE临床试验数据处理任务全部完成
echo ========================================
exit /b 0

