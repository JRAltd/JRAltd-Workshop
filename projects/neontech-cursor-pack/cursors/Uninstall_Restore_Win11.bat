@echo off
setlocal DisableDelayedExpansion
title JRAltd_Inc // Neon Tech -- Restore Default Windows 11 Cursors
set "SELF_BAT=%~f0"
set "VALIDATE_ONLY=%~1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$c = Get-Content -LiteralPath $env:SELF_BAT -Encoding UTF8; $idx = [array]::IndexOf($c, '# === POWERSHELL_PAYLOAD ==='); Invoke-Expression (($c[($idx+1)..($c.Length-1)]) -join \"`n\")"
if /i not "%~1"=="--validate" pause
exit /b 0

# === POWERSHELL_PAYLOAD ===
$ErrorActionPreference = 'Stop'
if ($env:VALIDATE_ONLY -eq '--validate') {
    Write-Host '  [VALIDATION OK] Uninstaller payload parsed cleanly.' -ForegroundColor Green
    return
}

Write-Host ''
Write-Host '  Restoring default Windows 11 Aero cursors...' -ForegroundColor Yellow

$sys = Join-Path $env:SystemRoot 'cursors'
$curKey = 'HKCU:\Control Panel\Cursors'
$defaults = [ordered]@{
    'Arrow'       = Join-Path $sys 'aero_arrow.cur'
    'Help'        = Join-Path $sys 'aero_helpsel.cur'
    'AppStarting' = Join-Path $sys 'aero_working.ani'
    'Wait'        = Join-Path $sys 'aero_busy.ani'
    'Crosshair'   = ''
    'IBeam'       = ''
    'NWPen'       = Join-Path $sys 'aero_pen.cur'
    'No'          = Join-Path $sys 'aero_unavail.cur'
    'SizeNS'      = Join-Path $sys 'aero_ns.cur'
    'SizeWE'      = Join-Path $sys 'aero_ew.cur'
    'SizeNWSE'    = Join-Path $sys 'aero_nwse.cur'
    'SizeNESW'    = Join-Path $sys 'aero_nesw.cur'
    'SizeAll'     = Join-Path $sys 'aero_move.cur'
    'UpArrow'     = Join-Path $sys 'aero_up.cur'
    'Hand'        = Join-Path $sys 'aero_link.cur'
    'Pin'         = Join-Path $sys 'aero_pin.cur'
    'Person'      = Join-Path $sys 'aero_person.cur'
}

Set-ItemProperty -Path $curKey -Name '(Default)' -Value 'Windows Default'
Set-ItemProperty -Path $curKey -Name 'Scheme Source' -Value 2 -Type DWord
foreach ($k in $defaults.Keys) {
    Set-ItemProperty -Path $curKey -Name $k -Value $defaults[$k]
}

$schemesKey = 'HKCU:\Control Panel\Cursors\Schemes'
if (Test-Path $schemesKey) {
    foreach ($s in @('JRAltd Neon Tech','JRAltd Neon Tech (Clean)','JRAltd Neon Tech (Full Animated)','JRAltd Neon Tech (Tactical)')) {
        Remove-ItemProperty -Path $schemesKey -Name $s -ErrorAction SilentlyContinue
    }
}

$cs = @"
using System;
using System.Runtime.InteropServices;
public static class NativeCursorReset {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
}
"@
Add-Type -TypeDefinition $cs -ErrorAction SilentlyContinue
[NativeCursorReset]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x01 -bor 0x02) | Out-Null

Write-Host '  [DONE] Default Windows 11 Aero cursors restored live!' -ForegroundColor Green
Write-Host ''
