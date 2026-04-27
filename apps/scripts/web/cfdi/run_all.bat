@echo off
setlocal enabledelayedexpansion

echo Running all Python scripts in: %~dp0
for %%f in ("%~dp0*.py") do (
    echo ------------------------------------------------------------
    echo [RUN] %%~nxf
    py "%%~f"
)

echo ------------------------------------------------------------
echo Done.
endlocal
