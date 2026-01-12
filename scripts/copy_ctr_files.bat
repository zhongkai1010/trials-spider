@echo off
chcp 65001 >nul

REM 设置源目录和目标目录
set "SOURCE_DIR=D:\中国临床试验注册中心"
set "TARGET_DIR=D:\projects\spider-trials\data\ctr\html"

REM 检查源目录是否存在
if not exist "%SOURCE_DIR%" (
    echo 错误: 源目录不存在: %SOURCE_DIR%
    pause
    exit /b 1
)

REM 创建目标目录（如果不存在）
if not exist "%TARGET_DIR%" (
    echo 创建目标目录: %TARGET_DIR%
    mkdir "%TARGET_DIR%"
)

REM 显示开始信息
echo ========================================
echo 开始复制文件
echo ========================================
echo 源目录: %SOURCE_DIR%
echo 目标目录: %TARGET_DIR%
echo.

REM 使用 xcopy 复制所有文件（包括子目录）
xcopy "%SOURCE_DIR%\*" "%TARGET_DIR%\" /E /I /Y /Q

if %errorlevel% equ 0 (
    echo.
    echo ========================================
    echo 复制完成！
    echo ========================================
) else (
    echo.
    echo ========================================
    echo 复制过程中出现错误
    echo ========================================
)

pause