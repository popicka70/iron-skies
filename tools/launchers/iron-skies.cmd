@echo off
setlocal
if not defined DOTNET_GCgen0size set "DOTNET_GCgen0size=0x400000"
if "%~1"=="" (
    start "" /D "%~dp0." "%~dp0iron-skies.exe"
    exit /b %ERRORLEVEL%
)
"%~dp0iron-skies.exe" %*
exit /b %ERRORLEVEL%
