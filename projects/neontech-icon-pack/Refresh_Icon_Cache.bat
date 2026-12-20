@echo off
title JRAltd_Inc Neon Tech - Refresh Windows Icon Cache
echo ============================================================
echo   Refreshing Windows 11 Icon ^& Thumbnail Cache...
echo ============================================================
taskkill /f /im explorer.exe >nul 2>&1
timeout /t 1 /nobreak >nul
del /f /q /a "%LocalAppData%\IconCache.db" >nul 2>&1
del /f /s /q /a "%LocalAppData%\Microsoft\Windows\Explorer\iconcache_*.db" >nul 2>&1
del /f /s /q /a "%LocalAppData%\Microsoft\Windows\Explorer\thumbcache_*.db" >nul 2>&1
timeout /t 1 /nobreak >nul
start explorer.exe
echo Done! Explorer has been restarted with fresh icons.
timeout /t 3
