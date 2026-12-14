@echo off
setlocal
if not defined DOTNET_GCgen0size set "DOTNET_GCgen0size=0x400000"
if not defined GODOT_BIN set "GODOT_BIN=godot"
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if "%~1"=="" (
    start "" /D "%ROOT%" "%GODOT_BIN%" --path "%ROOT%\game"
    exit /b %ERRORLEVEL%
)
"%GODOT_BIN%" --path "%ROOT%\game" %*
exit /b %ERRORLEVEL%
