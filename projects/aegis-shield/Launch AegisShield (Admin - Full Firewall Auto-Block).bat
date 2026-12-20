@echo off
title Launch AegisShield (Administrator - Full Firewall Defense)
cd /d "%~dp0"
if exist "%~dp0AegisShield.exe" (
    powershell -NoProfile -Command "Start-Process -FilePath '%~dp0AegisShield.exe' -ArgumentList '--open' -Verb RunAs"
    exit /b 0
)
if exist "%~dp0bin\Release\net8.0-windows\AegisShield.exe" (
    powershell -NoProfile -Command "Start-Process -FilePath '%~dp0bin\Release\net8.0-windows\AegisShield.exe' -ArgumentList '--open' -Verb RunAs"
) else (
    echo Building AegisShield Release binary first...
    dotnet build -c Release
    powershell -NoProfile -Command "Start-Process -FilePath '%~dp0bin\Release\net8.0-windows\AegisShield.exe' -ArgumentList '--open' -Verb RunAs"
)
