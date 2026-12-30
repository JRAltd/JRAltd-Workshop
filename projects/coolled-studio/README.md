# CoolLED Studio

A modern dark PySide6 (Qt) Windows desktop application for controlling **CoolLED1248-compatible** Bluetooth Low Energy (BLE) LED matrix displays directly from Windows 10/11 — no phone or Android emulator required.

## Supported Hardware & Protocols

CoolLED Studio auto-detects the device protocol and matrix dimensions from BLE advertisements (and lets you override them manually at any time):

| Protocol Family | Broadcast Names | Pixel Encoding | Transfer Protocol |
| --- | --- | --- | --- |
| **Classic 1248 / CoolLEDX** | `CoolLEDX`, `CoolLED`, `CoolLEDA`, `CoolLEDS` | RGB 3-Plane (8-color) or 1-Bit Mono | 128-byte chunks + XOR checksum |
| **CoolLED536** | `CoolLED536` | RGB 3-Plane or 1-Bit Mono | Begin-transfer handshake (`0x0A`) + 128-byte chunks |
| **CoolLEDM / CoolLEDU** | `CoolLEDM`, `CoolLEDU`, `iLedBike` | RGB 3-Plane or 1-Bit Mono | LZSS compression + CoolLED CRC-32 + 1024-byte chunks |
| **CoolLEDUX** | `CoolLEDUX`, `iLedClock`, `iLedOpen`, `iDevilEyes`, `iLedHat` | 12-bit RGB444 (4096 colors) | LZSS + CRC-32 + Notification ACK + Play (`0x1A`) + RTC Sync |

Common matrix sizes (`16×64`, `16×32`, `16×48`, `16×96`, `12×48`, `32×32`, `32×64`, `32×128`) are built in as presets, alongside custom width/height spinboxes.

## Features

- **Premade Design Gallery (12 CoolLED1248-Style Animations)**: Built-in animated designs that automatically adapt to any matrix size — *Devil Eyes*, *Cyber Wink Eyes*, *Rainbow Equalizer*, *Neon Heartbeat*, *Matrix Digital Rain*, *Retro Arcade Chase*, *Neon Fireworks*, *Rainbow Plasma Wave*, *Pixel Flames*, *Red/Blue Strobe*, *Neon Chevrons*, and *Neon OPEN Sign* — with one-click send, `.jt` export, and direct handoff to the Pixel Canvas for customization.
- **Live Hardware LED Preview**: Persistent dot-matrix simulator at the top of the window with realistic LED glow, live scrolling, animation playback, brightness dimming, mirror toggle, and hardware color quantization preview.
- **BLE Scanner & Virtual Simulator**: Auto-discovers CoolLED signs over native Windows WinRT BLE (`bleak`), inspects raw manufacturer data, supports a diagnostic "Show all BLE devices" toggle, and includes a built-in **Virtual Simulator** (`--demo`) for offline testing.
- **Text Studio**: Scrolling & static text with inline color tags (`<#00FFFF>HELLO <#FF00FF>WORLD`), Rainbow mode, Windows system font picker, bold stroke, alignment, scroll effects, speed control, and preset saving.
- **Image, GIF & `.jt` Uploader**: Drag-and-drop PNG/JPG/BMP/WEBP/GIF/APNG and CoolLED1248/JT-Edit `.jt` files with Contain/Cover/Stretch/Crop placement, brightness/contrast/invert tuning, automatic 40-frame firmware safety subsampling, `.jt` export, and one-click handoff to the pixel editor.
- **Built-In Pixel-Art & Animation Canvas**: Draw, Erase, Flood Fill, Line, Rectangle, Eyedropper, Undo/Redo, wrap-shift arrows, Flip H, multi-frame timeline with Onion Skinning, and `.jt` / animated GIF import & export.
- **Live PC Widgets**: Stream live **Digital Clock**, **CPU + RAM Gauges**, **NVIDIA GPU Load & Temp**, **Network Mbps**, or **Custom Alert Banners** to your LED panel on a configurable refresh interval.
- **Presets, Playlist & Protocol Inspector**: Save presets to `~/.coolled_studio/presets.json`, run auto-rotating playlists, toggle display power/brightness/mirror/RTC sync, and inspect raw TX/RX BLE frames in real time.

## Quick Start (Windows 10 / 11)

1. Install **Python 3.11 or 3.12+** (ensure **Add Python to PATH** is checked).
2. Double-click `start_studio.bat` (automatically creates `.venv`, installs dependencies, and launches the app).

### Useful Command-Line Options

```bat
:: Launch directly with the Virtual LED Simulator connected
start_studio.bat --demo

:: Run a quick terminal BLE scan to verify your sign's broadcast name & matrix size
start_studio.bat --scan-only

:: Scan ALL nearby BLE devices (helpful if your panel uses an unusual broadcast name)
start_studio.bat --scan-only --all --timeout 8
```

## Building a Windows Installer (`CoolLEDStudio-Setup.exe`)

- **Download Pre-Built Installer**: Every push to `main` touching `projects/coolled-studio/` runs the Windows GitHub Actions workflow and publishes **`CoolLEDStudio-Setup.exe`** (and a portable `.zip`) under **Releases** on `JRAltd/JRAltd-Workshop`. The installer defaults to `E:\Software\CoolLED Studio` (when `E:\` is present) or `%LOCALAPPDATA%\Programs\CoolLED Studio`.
- **Build Locally on Windows**:
  - Double-click `build_installer.bat` to package the app with PyInstaller + Inno Setup 6 (`installer.iss`) into `dist\CoolLEDStudio-Setup.exe`.
  - Or double-click `build_exe.bat` to build a single portable `dist\CoolLEDStudio.exe`.

## Running Tests

```bash
pip install -e ".[dev]"
pytest
```

## Troubleshooting BLE on Windows

- **Sign not found in scan**: Make sure the CoolLED1248 mobile app is **closed** on your phone — BLE displays only accept one active connection and stop advertising while connected to a phone.
- **Do not pair in Windows Settings**: BLE GATT devices communicate directly via `bleak` without pairing in Windows Bluetooth settings. If you previously paired it, remove/forget it in Windows Bluetooth settings and reconnect from CoolLED Studio.
- **Wrong colors or scrambled layout**: Open **1. Connect & Setup** and switch between `CoolLEDX / Classic 1248`, `CoolLEDM`, or `CoolLEDUX`, or toggle between `RGB 3-Plane`, `Monochrome`, and `RGB444`.
