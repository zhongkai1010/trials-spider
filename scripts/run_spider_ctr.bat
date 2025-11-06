@echo off
REM =============================================================================
REM 执行 CTR spider 的快速启动脚本
REM
REM 这是一个便捷脚本，直接调用 run_spider.bat 并传入 ctr 参数
REM 适用于 Windows 任务计划程序
REM =============================================================================

REM 获取当前脚本所在目录
set SCRIPT_DIR=%~dp0

REM 调用主脚本，传入 ctr 参数
call "%SCRIPT_DIR%run_spider.bat" ctr

exit /b %errorlevel%

