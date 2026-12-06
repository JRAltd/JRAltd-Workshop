@echo off
setlocal DisableDelayedExpansion
title JRAltd_Inc // Neon Tech -- Windows 11 Cursor Pack Installer
set "SELF_BAT=%~f0"
set "PACK_DIR=%~dp0"
set "VALIDATE_ONLY=%~1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$c = Get-Content -LiteralPath $env:SELF_BAT -Encoding UTF8; $idx = [array]::IndexOf($c, '# === POWERSHELL_PAYLOAD ==='); Invoke-Expression (($c[($idx+1)..($c.Length-1)]) -join \"`n\")"
if /i not "%~1"=="--validate" pause
exit /b 0

# === POWERSHELL_PAYLOAD ===
$ErrorActionPreference = 'Stop'
$src = $env:PACK_DIR.TrimEnd('\')
$validateOnly = ($env:VALIDATE_ONLY -eq '--validate')

Write-Host ''
Write-Host '  ================================================================' -ForegroundColor Cyan
Write-Host '    JRAltd_Inc // NEON TECH -- WINDOWS 11 CURSOR PACK INSTALLER' -ForegroundColor Green
Write-Host '  ================================================================' -ForegroundColor Cyan
Write-Host ''

$requiredFiles = @(
    '01_Normal.cur','02_Help.cur','03_Working.ani','04_Busy.ani',
    '05_Precision.cur','06_Text.cur','07_Handwriting.cur','08_Unavailable.cur',
    '09_Resize_NS.cur','10_Resize_WE.cur','11_Resize_NWSE.cur','12_Resize_NESW.cur',
    '13_Move.cur','14_Alternate.cur','15_Link.cur','16_Pin.cur','17_Person.cur'
)

foreach ($f in $requiredFiles) {
    $p = Join-Path $src $f
    if (!(Test-Path -LiteralPath $p)) {
        throw "Missing cursor file: $p (Please extract the entire ZIP archive before running Install_NeonTech.bat!)"
    }
}

if ($validateOnly) {
    Write-Host "  [VALIDATION OK] Source path verified: $src" -ForegroundColor Green
    Write-Host "  [VALIDATION OK] All 17 primary cursors + Bonus variants found." -ForegroundColor Green
    return
}

Write-Host '  Choose a cursor preset to install & activate live on Windows 11:' -ForegroundColor White
Write-Host '    [1] Default Pack       (JR Pointer + Cyber-Gauntlet Link + 60Hz Spinners) [Recommended]' -ForegroundColor Cyan
Write-Host '    [2] Clean Unbranded    (Unbranded Pointer + Cyber-Gauntlet Link + 60Hz Spinners)' -ForegroundColor Gray
Write-Host '    [3] Full Animated      (Pulsing Neon Pointer & Link + 60Hz Spinners)' -ForegroundColor Green
Write-Host '    [4] Tactical Minimal   (JR Pointer + Tactical Chevron Link + 60Hz Spinners)' -ForegroundColor Gray
Write-Host ''

$choice = Read-Host '  Press [Enter] for [1] or type 1-4'
if ([string]::IsNullOrWhiteSpace($choice)) { $choice = '1' }

# Install to C:\Windows\Cursors\JRAltd Neon Tech if elevated, otherwise seamless per-user %LOCALAPPDATA%\Cursors\JRAltd Neon Tech
$dest = Join-Path $env:LOCALAPPDATA 'Cursors\JRAltd Neon Tech'
$winDest = Join-Path $env:SystemRoot 'Cursors\JRAltd Neon Tech'
try {
    New-Item -ItemType Directory -Path $winDest -Force -ErrorAction Stop | Out-Null
    $testFile = Join-Path $winDest '.write_test'
    [IO.File]::WriteAllText($testFile, 'ok')
    Remove-Item -LiteralPath $testFile -Force
    $dest = $winDest
} catch {
    New-Item -ItemType Directory -Path $dest -Force | Out-Null
}

$bonusDest = Join-Path $dest 'Bonus'
New-Item -ItemType Directory -Path $bonusDest -Force | Out-Null

Get-ChildItem -LiteralPath $src -File | Where-Object { $_.Extension -in '.cur','.ani','.png','.inf','.txt' } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $dest $_.Name) -Force
}

$srcBonus = Join-Path $src 'Bonus'
if (Test-Path -LiteralPath $srcBonus) {
    Get-ChildItem -LiteralPath $srcBonus -File | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $bonusDest $_.Name) -Force
    }
}

$normalFile = '01_Normal.cur'
$linkFile   = '15_Link.cur'
$schemeActive = 'JRAltd Neon Tech'

switch ($choice.Trim()) {
    '2' {
        $normalFile   = 'Bonus\01_Normal_Unbranded.cur'
        $schemeActive = 'JRAltd Neon Tech (Clean)'
    }
    '3' {
        $normalFile   = 'Bonus\01_Normal_Pulse.ani'
        $linkFile     = 'Bonus\15_Link_Pulse.ani'
        $schemeActive = 'JRAltd Neon Tech (Full Animated)'
    }
    '4' {
        $linkFile     = 'Bonus\15_Link_Tactical_Chevron.cur'
        $schemeActive = 'JRAltd Neon Tech (Tactical)'
    }
}

function Get-SchemeString([string]$nFile, [string]$lFile) {
    $slots = @(
        $nFile, '02_Help.cur', '03_Working.ani', '04_Busy.ani',
        '05_Precision.cur', '06_Text.cur', '07_Handwriting.cur', '08_Unavailable.cur',
        '09_Resize_NS.cur', '10_Resize_WE.cur', '11_Resize_NWSE.cur', '12_Resize_NESW.cur',
        '13_Move.cur', '14_Alternate.cur', $lFile, '16_Pin.cur', '17_Person.cur'
    )
    return (($slots | ForEach-Object { Join-Path $dest $_ }) -join ',')
}

$schemesKey = 'HKCU:\Control Panel\Cursors\Schemes'
if (!(Test-Path $schemesKey)) { New-Item -Path $schemesKey -Force | Out-Null }

Set-ItemProperty -Path $schemesKey -Name 'JRAltd Neon Tech' -Value (Get-SchemeString '01_Normal.cur' '15_Link.cur')
Set-ItemProperty -Path $schemesKey -Name 'JRAltd Neon Tech (Clean)' -Value (Get-SchemeString 'Bonus\01_Normal_Unbranded.cur' '15_Link.cur')
Set-ItemProperty -Path $schemesKey -Name 'JRAltd Neon Tech (Full Animated)' -Value (Get-SchemeString 'Bonus\01_Normal_Pulse.ani' 'Bonus\15_Link_Pulse.ani')
Set-ItemProperty -Path $schemesKey -Name 'JRAltd Neon Tech (Tactical)' -Value (Get-SchemeString '01_Normal.cur' 'Bonus\15_Link_Tactical_Chevron.cur')

$curKey = 'HKCU:\Control Panel\Cursors'
$activeMap = [ordered]@{
    'Arrow'       = Join-Path $dest $normalFile
    'Help'        = Join-Path $dest '02_Help.cur'
    'AppStarting' = Join-Path $dest '03_Working.ani'
    'Wait'        = Join-Path $dest '04_Busy.ani'
    'Crosshair'   = Join-Path $dest '05_Precision.cur'
    'IBeam'       = Join-Path $dest '06_Text.cur'
    'NWPen'       = Join-Path $dest '07_Handwriting.cur'
    'No'          = Join-Path $dest '08_Unavailable.cur'
    'SizeNS'      = Join-Path $dest '09_Resize_NS.cur'
    'SizeWE'      = Join-Path $dest '10_Resize_WE.cur'
    'SizeNWSE'    = Join-Path $dest '11_Resize_NWSE.cur'
    'SizeNESW'    = Join-Path $dest '12_Resize_NESW.cur'
    'SizeAll'     = Join-Path $dest '13_Move.cur'
    'UpArrow'     = Join-Path $dest '14_Alternate.cur'
    'Hand'        = Join-Path $dest $linkFile
    'Pin'         = Join-Path $dest '16_Pin.cur'
    'Person'      = Join-Path $dest '17_Person.cur'
}

Set-ItemProperty -Path $curKey -Name '(Default)' -Value $schemeActive
Set-ItemProperty -Path $curKey -Name 'Scheme Source' -Value 1 -Type DWord
foreach ($k in $activeMap.Keys) {
    Set-ItemProperty -Path $curKey -Name $k -Value $activeMap[$k]
}

$cs = @"
using System;
using System.Runtime.InteropServices;
public static class NativeCursorUpdater {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
}
"@
Add-Type -TypeDefinition $cs -ErrorAction SilentlyContinue
[NativeCursorUpdater]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x01 -bor 0x02) | Out-Null

Write-Host ''
Write-Host "  [SUCCESS] Installed files to: $dest" -ForegroundColor Green
Write-Host "  [ACTIVE]  Activated Windows 11 Scheme: $schemeActive" -ForegroundColor Cyan
Write-Host '  Tip: All 4 Neon Tech presets are also saved in Mouse Settings (main.cpl -> Pointers)!' -ForegroundColor DarkGray
Write-Host ''
