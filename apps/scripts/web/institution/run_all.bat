@echo off
setlocal enabledelayedexpansion

echo Running institution sync scripts in: %~dp0
for %%f in ("%~dp0sync_*.py") do (
    if /I not "%%~nxf"=="sync_web_to_spider_institution_names.py" (
        echo ------------------------------------------------------------
        echo [RUN] %%~nxf
        py "%%~f"
    ) else (
        echo [SKIP] %%~nxf
    )
)

echo ------------------------------------------------------------
echo Done.
endlocal
