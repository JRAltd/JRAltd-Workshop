@echo off
title Launch AegisShield (Standard Mode)
cd /d "%~dp0"
if exist "%~dp0bin\Release\net8.0-windows\AegisShield.exe" (
    start "" "%~dp0bin\Release\net8.0-windows\AegisShield.exe" --open
) else (
    echo Building AegisShield Release binary first...
    dotnet build -c Release
    start "" "%~dp0bin\Release\net8.0-windows\AegisShield.exe" --open
)
