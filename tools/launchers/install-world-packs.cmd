@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-world-packs.ps1" %*
set "RC=%ERRORLEVEL%"
if "%~1"=="" (
    echo.
    if %RC% NEQ 0 (
        echo Pack installation failed with exit code %RC%.
    )
    pause
)
exit /b %RC%
