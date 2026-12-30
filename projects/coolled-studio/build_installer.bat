@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Building CoolLED Studio Windows Installer (Setup.exe)
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python 3.11+ is required to build the installer.
        pause
        exit /b 1
    )
)

echo [1/3] Installing build dependencies and generating app icon...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\pip.exe" install -q -r requirements.txt pyinstaller
".venv\Scripts\python.exe" main.py --make-icon

set "BUILD_ID=%RANDOM%-%RANDOM%"
set "WORK_DIR=%TEMP%\coolled-build-%BUILD_ID%"
set "DIST_DIR=%TEMP%\coolled-dist-%BUILD_ID%"

echo [2/3] Building standalone CoolLEDStudio.exe bundle...
".venv\Scripts\pyinstaller.exe" --noconfirm --onedir --windowed ^
    --workpath "%WORK_DIR%" ^
    --distpath "%DIST_DIR%" ^
    --name CoolLEDStudio ^
    --icon coolled_icon.ico ^
    --add-data "coolled_icon.ico;." ^
    --add-data "VERSION;." ^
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

echo [3/3] Checking for Inno Setup 6 (ISCC.exe)...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo Inno Setup 6 not found. Installing via winget...
    winget install --id JRSoftware.InnoSetup -e --silent --accept-package-agreements --accept-source-agreements
    if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
    if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
)

if not "%ISCC%"=="" (
    "%ISCC%" "/DBuildDist=%DIST_DIR%\CoolLEDStudio" installer.iss
    if errorlevel 1 (
        echo ERROR: Inno Setup compilation failed.
        pause
        exit /b 1
    )
    echo.
    echo ============================================================
    echo Installer ready: %~dp0dist\CoolLEDStudio-Setup.exe
    echo ============================================================
) else (
    echo.
    echo Standalone app built at: %DIST_DIR%\CoolLEDStudio\CoolLEDStudio.exe
    echo To build Setup.exe, install Inno Setup 6 and run:
    echo   iscc "/DBuildDist=%DIST_DIR%\CoolLEDStudio" installer.iss
)

pause
endlocal
