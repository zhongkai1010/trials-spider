@echo off
REM 所有临床试验数据处理任务批处理文件
REM 用于Windows任务计划程序调用，依次执行CDE和CTR的所有任务

REM 设置编码为UTF-8
chcp 65001 >nul 2>&1

REM 获取脚本所在目录的父目录（项目根目录）
set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."

REM 切换到项目根目录
cd /d "%PROJECT_ROOT%"

echo ========================================
echo 开始执行所有临床试验数据处理任务
echo ========================================
echo.

REM ========================================
REM 第一部分：CDE临床试验数据处理任务
REM ========================================
echo ========================================
echo 第一部分：CDE临床试验数据处理任务
echo ========================================
echo.

REM 步骤1: 执行CDE数据采集任务
echo [CDE步骤1/2] 开始执行CDE数据采集任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\cde_scraper;%PYTHONPATH%"
python apps\cde_scraper\main.py
set "CDE_SCRAPER_RESULT=%ERRORLEVEL%"

if %CDE_SCRAPER_RESULT% NEQ 0 (
    echo 错误: CDE数据采集任务执行失败，错误代码: %CDE_SCRAPER_RESULT%
    echo 跳过CDE数据解析任务
    set "CDE_PARSER_RESULT=0"
    goto :CTR_TASKS
)

echo [CDE步骤1/2] CDE数据采集任务执行完成
echo.

REM 步骤2: 执行CDE数据解析任务
echo [CDE步骤2/2] 开始执行CDE数据解析任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\cde_parser;%PYTHONPATH%"
python apps\cde_parser\main.py
set "CDE_PARSER_RESULT=%ERRORLEVEL%"

if %CDE_PARSER_RESULT% NEQ 0 (
    echo 错误: CDE数据解析任务执行失败，错误代码: %CDE_PARSER_RESULT%
) else (
    echo [CDE步骤2/2] CDE数据解析任务执行完成
)
echo.

REM ========================================
REM 第二部分：CTR临床试验数据处理任务
REM ========================================
:CTR_TASKS
echo ========================================
echo 第二部分：CTR临床试验数据处理任务
echo ========================================
echo.

REM 步骤1: 执行CTR数据采集任务
echo [CTR步骤1/3] 开始执行CTR数据采集任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\ctr_scraper;%PYTHONPATH%"
python apps\ctr_scraper\main.py
set "CTR_SCRAPER_RESULT=%ERRORLEVEL%"

if %CTR_SCRAPER_RESULT% NEQ 0 (
    echo 错误: CTR数据采集任务执行失败，错误代码: %CTR_SCRAPER_RESULT%
    echo 跳过后续CTR任务
    set "CTR_DOWNLOAD_RESULT=0"
    set "CTR_PARSER_RESULT=0"
    goto :SUMMARY
)

echo [CTR步骤1/3] CTR数据采集任务执行完成
echo.

REM 步骤2: 执行CTR页面下载任务
echo [CTR步骤2/3] 开始执行CTR页面下载任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\ctr_download;%PYTHONPATH%"
python apps\ctr_download\main.py
set "CTR_DOWNLOAD_RESULT=%ERRORLEVEL%"

if %CTR_DOWNLOAD_RESULT% NEQ 0 (
    echo 错误: CTR页面下载任务执行失败，错误代码: %CTR_DOWNLOAD_RESULT%
    echo 跳过CTR数据解析任务
    set "CTR_PARSER_RESULT=0"
    goto :SUMMARY
)

echo [CTR步骤2/3] CTR页面下载任务执行完成
echo.

REM 步骤3: 执行CTR数据解析任务
echo [CTR步骤3/3] 开始执行CTR数据解析任务...
set "PYTHONPATH=%PROJECT_ROOT%\apps\ctr_parser;%PYTHONPATH%"
python apps\ctr_parser\main.py
set "CTR_PARSER_RESULT=%ERRORLEVEL%"

if %CTR_PARSER_RESULT% NEQ 0 (
    echo 错误: CTR数据解析任务执行失败，错误代码: %CTR_PARSER_RESULT%
) else (
    echo [CTR步骤3/3] CTR数据解析任务执行完成
)
echo.

REM ========================================
REM 任务执行总结
REM ========================================
:SUMMARY
echo ========================================
echo 所有任务执行总结
echo ========================================
echo.

REM 检查CDE任务结果
if %CDE_SCRAPER_RESULT% EQU 0 (
    echo [成功] CDE数据采集任务
) else (
    echo [失败] CDE数据采集任务 (错误代码: %CDE_SCRAPER_RESULT%)
)

if %CDE_PARSER_RESULT% EQU 0 (
    echo [成功] CDE数据解析任务
) else (
    echo [失败] CDE数据解析任务 (错误代码: %CDE_PARSER_RESULT%)
)

echo.

REM 检查CTR任务结果
if %CTR_SCRAPER_RESULT% EQU 0 (
    echo [成功] CTR数据采集任务
) else (
    echo [失败] CTR数据采集任务 (错误代码: %CTR_SCRAPER_RESULT%)
)

if %CTR_DOWNLOAD_RESULT% EQU 0 (
    echo [成功] CTR页面下载任务
) else (
    echo [失败] CTR页面下载任务 (错误代码: %CTR_DOWNLOAD_RESULT%)
)

if %CTR_PARSER_RESULT% EQU 0 (
    echo [成功] CTR数据解析任务
) else (
    echo [失败] CTR数据解析任务 (错误代码: %CTR_PARSER_RESULT%)
)

echo.

REM 计算总体结果
set "TOTAL_ERRORS=0"
if %CDE_SCRAPER_RESULT% NEQ 0 set /a TOTAL_ERRORS+=1
if %CDE_PARSER_RESULT% NEQ 0 set /a TOTAL_ERRORS+=1
if %CTR_SCRAPER_RESULT% NEQ 0 set /a TOTAL_ERRORS+=1
if %CTR_DOWNLOAD_RESULT% NEQ 0 set /a TOTAL_ERRORS+=1
if %CTR_PARSER_RESULT% NEQ 0 set /a TOTAL_ERRORS+=1

if %TOTAL_ERRORS% EQU 0 (
    echo ========================================
    echo 所有临床试验数据处理任务全部完成
    echo ========================================
    exit /b 0
) else (
    echo ========================================
    echo 警告: 有 %TOTAL_ERRORS% 个任务执行失败
    echo ========================================
    exit /b 1
)

