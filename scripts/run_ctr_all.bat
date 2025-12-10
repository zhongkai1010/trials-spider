@echo off
REM CTR临床试验数据采集、下载和解析任务批处理文件
REM 用于Windows任务计划程序调用，依次执行采集、下载和解析任务

REM 设置编码为UTF-8
chcp 65001 >nul 2>&1

REM 获取脚本所在目录的父目录（项目根目录）
set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."

REM 切换到项目根目录
cd /d "%PROJECT_ROOT%"

echo ========================================
echo 开始执行CTR临床试验数据处理任务
echo ========================================
echo.

REM 步骤1: 执行CTR数据采集任务
echo [步骤1/3] 开始执行CTR数据采集任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\ctr_scraper;%PYTHONPATH%"
python apps\ctr_scraper\main.py
set "SCRAPER_RESULT=%ERRORLEVEL%"

if %SCRAPER_RESULT% NEQ 0 (
    echo 错误: CTR数据采集任务执行失败，错误代码: %SCRAPER_RESULT%
    echo 跳过后续任务
    exit /b %SCRAPER_RESULT%
)

echo [步骤1/3] CTR数据采集任务执行完成
echo.

REM 步骤2: 执行CTR页面下载任务
echo [步骤2/3] 开始执行CTR页面下载任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\ctr_download;%PYTHONPATH%"
python apps\ctr_download\main.py
set "DOWNLOAD_RESULT=%ERRORLEVEL%"

if %DOWNLOAD_RESULT% NEQ 0 (
    echo 错误: CTR页面下载任务执行失败，错误代码: %DOWNLOAD_RESULT%
    echo 跳过数据解析任务
    exit /b %DOWNLOAD_RESULT%
)

echo [步骤2/3] CTR页面下载任务执行完成
echo.

REM 步骤3: 执行CTR数据解析任务
echo [步骤3/3] 开始执行CTR数据解析任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\ctr_parser;%PYTHONPATH%"
python apps\ctr_parser\main.py
set "PARSER_RESULT=%ERRORLEVEL%"

if %PARSER_RESULT% NEQ 0 (
    echo 错误: CTR数据解析任务执行失败，错误代码: %PARSER_RESULT%
    exit /b %PARSER_RESULT%
)

echo [步骤3/3] CTR数据解析任务执行完成
echo.

echo ========================================
echo CTR临床试验数据处理任务全部完成
echo ========================================
exit /b 0

