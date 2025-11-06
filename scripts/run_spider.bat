@echo off
REM =============================================================================
REM 执行 spiders 文件夹中的子文件夹的 run.py 文件
REM
REM 用法:
REM     run_spider.bat [spider_name]
REM
REM     如果不提供参数，将从配置文件读取默认的 spider 名称
REM     配置文件: scripts/spider_config.json
REM
REM 适用于 Windows 任务计划程序调用
REM =============================================================================

REM 设置脚本所在目录
set SCRIPT_DIR=%~dp0
REM 设置项目根目录（scripts 的父目录）
set PROJECT_ROOT=%SCRIPT_DIR%..

REM 切换到项目根目录（确保脚本在正确的目录下执行）
cd /d "%PROJECT_ROOT%"
if errorlevel 1 (
    echo [错误] 无法切换到项目根目录: %PROJECT_ROOT%
    exit /b 1
)

REM 设置 Python 路径（如果系统中有多个 Python 版本，可以在这里指定）
REM 例如: set PYTHON_PATH=C:\Python39\python.exe
REM 如果未设置，将使用系统 PATH 中的 python
if "%PYTHON_PATH%"=="" (
    set PYTHON_PATH=python
)

REM 获取要执行的 spider 名称（从命令行参数获取，如果没有则使用配置文件中的默认值）
set SPIDER_NAME=%1

REM 构建脚本路径
set SCRIPT_PATH=%SCRIPT_DIR%run_spider.py

REM 检查 Python 是否可用
%PYTHON_PATH% --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 无法找到 Python，请确保 Python 已安装并添加到系统 PATH
    echo [提示] 或者设置 PYTHON_PATH 环境变量指向 Python 可执行文件
    exit /b 1
)

REM 检查脚本文件是否存在
if not exist "%SCRIPT_PATH%" (
    echo [错误] 脚本文件不存在: %SCRIPT_PATH%
    exit /b 1
)

REM 记录执行信息
echo =============================================================================
echo 执行时间: %date% %time%
echo 项目根目录: %PROJECT_ROOT%
echo 脚本路径: %SCRIPT_PATH%
if not "%SPIDER_NAME%"=="" (
    echo Spider 名称: %SPIDER_NAME%
) else (
    echo Spider 名称: (从配置文件读取)
)
echo =============================================================================
echo.

REM 执行脚本
REM 注意：使用引号包裹脚本路径，防止路径中有空格导致问题
if "%SPIDER_NAME%"=="" (
    REM 没有提供参数，使用配置文件中的默认值
    echo [信息] 使用配置文件中的默认 spider
    %PYTHON_PATH% "%SCRIPT_PATH%"
) else (
    REM 提供了 spider 名称参数
    echo [信息] 执行指定的 spider: %SPIDER_NAME%
    %PYTHON_PATH% "%SCRIPT_PATH%" %SPIDER_NAME%
)

REM 检查执行结果
if errorlevel 1 (
    echo.
    echo [错误] 脚本执行失败，退出码: %errorlevel%
    exit /b %errorlevel%
) else (
    echo.
    echo [完成] 脚本执行成功
    exit /b 0
)

