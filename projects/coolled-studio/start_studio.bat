@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   CoolLED Studio — CoolLED1248 Windows Controller
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] Creating Python virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python 3.11+ was not found on PATH.
        echo Install Python from https://www.python.org/downloads/ and check "Add Python to PATH".
        pause
        exit /b 1
    )
    echo [2/2] Installing dependencies...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\pip.exe" install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: Dependency installation failed.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" main.py %*
endlocal
