@echo off
setlocal
title Build AegisShield Windows Installer (win-x64 Self-Contained)
cd /d "%~dp0"

echo [1/2] Publishing self-contained win-x64 Release build...
if exist "publish\win-x64" rmdir /s /q "publish\win-x64"
dotnet publish "AegisShield.csproj" -c Release -r win-x64 --self-contained true -p:DebugType=None -p:DebugSymbols=false -o "publish\win-x64"
if errorlevel 1 (
    echo ERROR: dotnet publish failed.
    pause
    exit /b 1
)

echo.
echo [2/2] Compiling Inno Setup installer package...
set "ISCC="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo ERROR: Inno Setup 6 ^(ISCC.exe^) was not found.
    pause
    exit /b 1
)

"%ISCC%" "installer.iss"
if errorlevel 1 (
    echo ERROR: Inno Setup compilation failed.
    pause
    exit /b 1
)

echo.
echo SUCCESS! Installer created at: "%~dp0dist\AegisShield-Setup.exe"
pause
