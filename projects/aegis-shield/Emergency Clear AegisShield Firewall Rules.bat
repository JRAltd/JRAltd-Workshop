@echo off
title Emergency Clear All AegisShield Windows Firewall Rules
echo Requesting Administrator privilege to remove all AegisShield_* Windows Firewall rules...
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -Command \"Get-NetFirewallRule -DisplayName ''AegisShield_*'' -ErrorAction SilentlyContinue | Remove-NetFirewallRule; Write-Host ''All AegisShield Windows Firewall rules have been removed.'' -ForegroundColor Green; Pause\"'"
