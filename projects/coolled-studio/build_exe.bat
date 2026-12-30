@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   Building CoolLED Studio Windows Executable (.exe)
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\pip.exe" install -r requirements.txt
)

".venv\Scripts\pip.exe" install --upgrade pyinstaller

".venv\Scripts\pyinstaller.exe" ^
    --noconfirm ^
    --clean ^
    --windowed ^
    --onefile ^
    --name "CoolLEDStudio" ^
    --hidden-import "bleak.backends.winrt" ^
    --hidden-import "bleak.backends.winrt.client" ^
    --hidden-import "bleak.backends.winrt.scanner" ^
    --hidden-import "qasync" ^
    --collect-submodules "bleak" ^
    main.py

if errorlevel 1 (
    echo ERROR: PyInstaller build failed.
    pause
    exit /b 1
)

echo.
echo Build succeeded! Executable created at:
echo   %~dp0dist\CoolLEDStudio.exe
pause
endlocal
