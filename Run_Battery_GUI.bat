@echo off
title ESP32 Battery Pulse and EIS Studio
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" /d "%~dp0" "%~dp0.venv\Scripts\pythonw.exe" -m src.gui_app %*
    exit /b 0
)

if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -m src.gui_app %*
    if %ERRORLEVEL% NEQ 0 pause
    exit /b %ERRORLEVEL%
)

if exist "%~dp0Easy_Setup_Wizard.bat" (
    echo [FIRST-TIME SETUP] Virtual environment ^(.venv^) not detected yet.
    echo Launching Easy_Setup_Wizard.bat to install Python dependencies and build ESP32 firmware...
    call "%~dp0Easy_Setup_Wizard.bat"
    exit /b %ERRORLEVEL%
)

echo [ERROR] Neither .venv nor Easy_Setup_Wizard.bat was found in %~dp0.
pause
exit /b 1
