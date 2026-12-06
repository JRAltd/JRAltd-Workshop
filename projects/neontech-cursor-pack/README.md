# JRAltd_Inc // Neon Tech — Windows 11 Mouse Cursor Pack

[![Download Cursor Pack ZIP](https://img.shields.io/badge/Download-NeonTech__Cursor__Pack__v1.0.0.zip-00E5FF?style=for-the-badge&logo=windows11&logoColor=black)](https://github.com/JRAltd/JRAltd-Workshop/releases/download/neontech-cursor-pack-v1.0.0/JRAltd_NeonTech_Cursor_Pack_Win11.zip)
[![Windows 11 Compatible](https://img.shields.io/badge/Windows_11-All_17_Native_Roles-39FF14?style=for-the-badge)](https://github.com/JRAltd/JRAltd-Workshop/tree/main/projects/neontech-cursor-pack/cursors)

A complete **Windows 11 multi-DPI custom mouse cursor suite** designed to pair with the **JRAltd_Inc // Neon Tech** Windhawk Icon Pack. Built with 3D split-lit Electric Cyan (`#00EDFF`) & Radioactive Neon Lime (`#3DFF1A`) beveled cyber-glass, high-contrast dark obsidian outer sheaths for crisp readability on both light and dark themes, etched internal PCB circuitry, and smooth 60Hz animated cyber-reactor spinners.

![Neon Tech Cursor Pack Showcase](./Preview.png)

![Live 60Hz Animated Cursors](./Animated_Preview.gif)

---

## Highlights

- **Complete 17-Role Windows 11 Coverage**: Includes all 15 classic pointers **plus** Windows 11's newer `Location Select` (`Pin`) and `Person Select` (`Person`) roles.
- **True Multi-DPI HiDPI Containers**:
  - Static `.cur` files embed **5 native 32-bit ARGB layers** (`32×32`, `48×48`, `64×64`, `96×96`, `128×128`) for zero blur across 1080p, 1440p, and 4K displays.
  - Animated `.ani` spinners embed **multi-DPI RIFF `ACON` frames** (`32×32`, `48×48`, `64×64`) for smooth native playback with **zero third-party software** required.
- **4 Built-In Style Presets + Bonus Variants**:
  1. **Default Pack** — `JR` monogram pointer + Cyber-Gauntlet Link + 60Hz Working/Busy spinners
  2. **Clean Unbranded** — Pure PCB-etched pointer (no text) + Cyber-Gauntlet Link + 60Hz spinners
  3. **Full Animated** — Breathing neon-pulse Pointer & Cyber-Gauntlet (`.ani`) + 60Hz spinners
  4. **Tactical Minimal** — `JR` pointer + minimalist split-chevron Tactical Link + 60Hz spinners

---

## Quick Installation

### Option 1: Instant 1-Click Live Install *(Recommended — No Admin Required)*
1. Download **[JRAltd_NeonTech_Cursor_Pack_Win11.zip](https://github.com/JRAltd/JRAltd-Workshop/releases/download/neontech-cursor-pack-v1.0.0/JRAltd_NeonTech_Cursor_Pack_Win11.zip)** and extract it anywhere.
2. Double-click **`Install_NeonTech.bat`**.
3. Press **Enter** for the Default preset (or type `1`–`4` to pick your favorite preset).
4. Your cursors update **immediately live on screen**, and all 4 presets are registered in Windows Mouse Settings (`main.cpl` → **Pointers**) so you can switch anytime!

### Option 2: Classic Windows `.inf` Install
1. Right-click **`cursors/Install.inf`** → **Install** *(or Show more options → Install)*.
2. Press `Win + R`, run `main.cpl`, open the **Pointers** tab, select **JRAltd Neon Tech**, and click **Apply**.

### Restore Default Windows 11 Cursors
Double-click **`Uninstall_Restore_Win11.bat`** at any time to immediately revert to standard Windows 11 Aero cursors.

---

## Repository Layout

```text
projects/neontech-cursor-pack/
├── cursors/                        # Ready-to-install cursor pack + Bonus variants + installers
│   ├── 01_Normal.cur .. 17_Person.cur / .ani
│   ├── Bonus/                      # Unbranded pointer, pulsing .ani variants, tactical chevron link
│   ├── Install_NeonTech.bat        # 1-click live installer (4 presets, per-user fallback)
│   ├── Install.inf                 # Classic Windows right-click -> Install manifest
│   └── Uninstall_Restore_Win11.bat # 1-click Windows 11 Aero restore script
├── scripts/
│   └── build_neontech_cursors.py   # Procedural 512px -> Multi-DPI .cur/.ani generator
├── Preview.png                     # Full 18-card showcase poster
└── Animated_Preview.gif            # Live 60Hz animation showcase
```
