"""BLE protocol constants for CoolLED1248-compatible LED matrix panels.

Supports both Classic (CoolLED / CoolLEDX / CoolLED536) and Advanced
(CoolLEDM / CoolLEDU / CoolLEDUX) BLE protocols.
"""

from __future__ import annotations

# Standard CoolLED GATT UUIDs (shared across CoolLEDX/M/U/UX variants)
UUID_SERVICE = "0000fff0-0000-1000-8000-00805f9b34fb"
UUID_CHARACTERISTIC = "0000fff1-0000-1000-8000-00805f9b34fb"

# Recognized CoolLED BLE advertisement name prefixes
KNOWN_DEVICE_PREFIXES: tuple[str, ...] = (
    "CoolLEDUX",
    "CoolLEDM",
    "CoolLEDU",
    "CoolLED536",
    "CoolLEDX",
    "CoolLEDA",
    "CoolLEDS",
    "CoolLED",
    "iLedClock",
    "iLedOpen",
    "iLedHatC",
    "iLedHat",
    "iDevilEyes",
    "iLedBike",
)

# BLE link & chunking parameters
BLE_MTU_MAX_SIZE = 247
BLE_MTU_MIN_SIZE = 23
BLE_WRITE_CHUNK_MAX = 180
BLE_WRITE_CHUNK_MIN = 20
BLE_PACKET_DELAY_S = 0.015  # 15 ms inter-chunk delay
LIGHT536_BEGIN_DELAY_S = 0.050  # 50 ms delay after begin-transfer on CoolLED536

# Wire framing markers (0x01 ... 0x03 with 0x02 XOR 0x04 escaping)
FRAME_START = 0x01
FRAME_END = 0x03
ESCAPE_BYTE = 0x02
ESCAPE_XOR = 0x04

# Classic protocol command IDs (CoolLED / CoolLEDX / CoolLED536)
CMD_MUSIC = 0x01
CMD_TEXT = 0x02
CMD_DRAW = 0x03
CMD_ANIMATION = 0x04
CMD_ICON = 0x05
CMD_MODE = 0x06
CMD_SPEED = 0x07
CMD_BRIGHTNESS = 0x08
CMD_SWITCH = 0x09
CMD_BEGIN_TRANSFER = 0x0A
CMD_MIRROR = 0x0C
CMD_DEVICE_INFO = 0x1F

# Advanced protocol command IDs (CoolLEDM / CoolLEDU / CoolLEDUX)
CMD_M_START = 0x02
CMD_M_DATA = 0x03
CMD_M_BRIGHTNESS = 0x04
CMD_M_SWITCH = 0x05
CMD_UX_SYNC_TIME = 0x09
CMD_UX_PLAY = 0x1A

# Payload chunking sizes
CLASSIC_HEADER_ZERO_BYTES = 24
CLASSIC_TEXT_META_SIZE = 80
CLASSIC_CHUNK_SIZE = 128
ADVANCED_CHUNK_SIZE = 1024

# Safe animation frame limit enforced by most CoolLED1248 firmware
SAFE_MAX_ANIMATION_FRAMES = 40

# Color type identifiers reported in advertisement scan records
COLOR_TYPE_SINGLE = 0
COLOR_TYPE_SEVEN = 1
COLOR_TYPE_COLORFUL = 2
COLOR_TYPE_UX = 3
COLOR_TYPE_CLOCK = 4

COLOR_TYPE_NAMES: dict[int, str] = {
    COLOR_TYPE_SINGLE: "Single Color",
    COLOR_TYPE_SEVEN: "7-Color RGB",
    COLOR_TYPE_COLORFUL: "Colorful RGB",
    COLOR_TYPE_UX: "UX Full-Color (RGB444)",
    COLOR_TYPE_CLOCK: "Clock",
}

# Display animation/scroll modes (1-indexed wire values)
MODE_STATIC = 1
MODE_SCROLL_LEFT = 2
MODE_SCROLL_RIGHT = 3
MODE_SCROLL_UP = 4
MODE_SCROLL_DOWN = 5
MODE_SNOWFLAKE = 6
MODE_PICTURE = 7
MODE_LASER = 8

DISPLAY_MODES: dict[int, str] = {
    MODE_STATIC: "Static",
    MODE_SCROLL_LEFT: "Scroll Left",
    MODE_SCROLL_RIGHT: "Scroll Right",
    MODE_SCROLL_UP: "Scroll Up",
    MODE_SCROLL_DOWN: "Scroll Down",
    MODE_SNOWFLAKE: "Snowflake",
    MODE_PICTURE: "Picture",
    MODE_LASER: "Laser",
}

# Common CoolLED1248 matrix panel presets: (label, width, height)
PANEL_SIZE_PRESETS: list[tuple[str, int, int]] = [
    ("16 x 64 (Standard Strip)", 64, 16),
    ("16 x 32 (Compact Strip)", 32, 16),
    ("16 x 48 (Medium Strip)", 48, 16),
    ("16 x 96 (Wide Strip)", 96, 16),
    ("12 x 48 (Classic 1248)", 48, 12),
    ("32 x 32 (Square Matrix)", 32, 32),
    ("32 x 64 (Large Panel)", 64, 32),
    ("32 x 128 (XL Banner)", 128, 32),
]

# Standard 8-color LED palette for RGB 3-bitplane panels + vibrant UX colors
QUICK_PALETTE: list[tuple[str, str]] = [
    ("Red", "#FF0000"),
    ("Green", "#00FF00"),
    ("Blue", "#0044FF"),
    ("Yellow", "#FFFF00"),
    ("Cyan", "#00FFFF"),
    ("Magenta", "#FF00FF"),
    ("White", "#FFFFFF"),
    ("Orange", "#FF8000"),
    ("Off", "#000000"),
]
