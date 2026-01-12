@echo off
REM CFDI临床试验机构备案数据下载任务批处理文件
REM 用于Windows任务计划程序调用

REM 设置编码为UTF-8
chcp 65001 >nul 2>&1

REM 获取脚本所在目录的父目录（项目根目录）
set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."

REM 切换到项目根目录
cd /d "%PROJECT_ROOT%"

REM 设置PYTHONPATH，将apps/cfdi_download目录添加到Python路径中
set "PYTHONPATH=%PROJECT_ROOT%\apps\cfdi_download;%PYTHONPATH%"

REM 执行CFDI数据下载任务
python apps\cfdi_download\main.py

REM 检查执行结果
if %ERRORLEVEL% NEQ 0 (
    echo 错误: CFDI数据下载任务执行失败，错误代码: %ERRORLEVEL%
    exit /b %ERRORLEVEL%
)

echo CFDI数据下载任务执行完成
exit /b 0

