"""Device family and pixel-encoding detection for CoolLED1248-compatible displays."""

from __future__ import annotations

from enum import Enum

from .constants import (
    COLOR_TYPE_CLOCK,
    COLOR_TYPE_COLORFUL,
    COLOR_TYPE_SEVEN,
    COLOR_TYPE_SINGLE,
    COLOR_TYPE_UX,
)


class DeviceFamily(Enum):
    """Protocol family supported by a CoolLED1248-compatible display.

    Note: Intentionally inherits from Enum (not str) so PySide6 QComboBox
    userData preserves the enum instance instead of unboxing to a plain str.
    """

    COOLLED_X = "coolledx"       # Classic 128B chunk protocol (CoolLEDX / CoolLED1248)
    COOLLED_536 = "coolled536"   # Classic 128B chunk protocol + begin_transfer (0x0A)
    COOLLED_M = "coolledm"       # Advanced 1024B LZSS + CRC-32 program protocol
    COOLLED_U = "cooledu"        # Advanced 1024B LZSS + CRC-32 (CoolLEDU / iLedBike)
    COOLLED_UX = "cooledux"      # Advanced LZSS + UX CRC-32 + RGB444 + Login/ACK

    @property
    def display_name(self) -> str:
        return {
            DeviceFamily.COOLLED_X: "CoolLEDX / Classic 1248",
            DeviceFamily.COOLLED_536: "CoolLED536 (Classic + Handshake)",
            DeviceFamily.COOLLED_M: "CoolLEDM (Advanced LZSS)",
            DeviceFamily.COOLLED_U: "CoolLEDU (Advanced LZSS)",
            DeviceFamily.COOLLED_UX: "CoolLEDUX / iLedClock (RGB444)",
        }[self]

    @property
    def uses_advanced_protocol(self) -> bool:
        return self in (
            DeviceFamily.COOLLED_M,
            DeviceFamily.COOLLED_U,
            DeviceFamily.COOLLED_UX,
        )

    @property
    def is_ux(self) -> bool:
        return self == DeviceFamily.COOLLED_UX

    @property
    def uses_begin_transfer(self) -> bool:
        return self == DeviceFamily.COOLLED_536


class ColorMode(Enum):
    """Wire pixel format expected by the LED matrix hardware."""

    RGB_3PLANE = "rgb_3plane"   # Separate R, G, B 1-bit column-major planes (CoolLEDX / 7-color)
    MONO_1BIT = "mono_1bit"     # Single 1-bit column-major plane (single-color 12x48 etc.)
    RGB444 = "rgb444"           # 12-bit RGB444 column-major (CoolLEDUX / iLedClock)

    @property
    def display_name(self) -> str:
        return {
            ColorMode.RGB_3PLANE: "RGB 3-Plane (8-Color)",
            ColorMode.MONO_1BIT: "Monochrome (1-Bit)",
            ColorMode.RGB444: "RGB444 (4096 Colors)",
        }[self]


def coerce_device_family(value: DeviceFamily | str | None) -> DeviceFamily:
    """Safely convert a DeviceFamily or string value into a DeviceFamily enum."""
    if isinstance(value, DeviceFamily):
        return value
    if isinstance(value, str):
        for fam in DeviceFamily:
            if value == fam.value or value == fam.name:
                return fam
    return DeviceFamily.COOLLED_X


def coerce_color_mode(value: ColorMode | str | None) -> ColorMode:
    """Safely convert a ColorMode or string value into a ColorMode enum."""
    if isinstance(value, ColorMode):
        return value
    if isinstance(value, str):
        for cm in ColorMode:
            if value == cm.value or value == cm.name:
                return cm
    return ColorMode.RGB_3PLANE


# Ordered from most-specific prefix to least-specific prefix
_FAMILY_PREFIXES: tuple[tuple[str, DeviceFamily], ...] = (
    ("CoolLEDUX", DeviceFamily.COOLLED_UX),
    ("iLedClock", DeviceFamily.COOLLED_UX),
    ("iLedOpen", DeviceFamily.COOLLED_UX),
    ("iLedHatC", DeviceFamily.COOLLED_UX),
    ("iDevilEyes", DeviceFamily.COOLLED_UX),
    ("iLedHat", DeviceFamily.COOLLED_UX),
    ("CoolLEDU", DeviceFamily.COOLLED_U),
    ("iLedBike", DeviceFamily.COOLLED_U),
    ("CoolLEDM", DeviceFamily.COOLLED_M),
    ("CoolLED536", DeviceFamily.COOLLED_536),
    ("CoolLEDX", DeviceFamily.COOLLED_X),
    ("CoolLEDA", DeviceFamily.COOLLED_X),
    ("CoolLEDS", DeviceFamily.COOLLED_X),
    ("CoolLED", DeviceFamily.COOLLED_X),
)


def detect_device_family(ble_name: str) -> DeviceFamily:
    """Detect protocol family from the device's BLE advertised name."""
    cleaned = (ble_name or "").strip()
    lower = cleaned.lower()
    for prefix, family in _FAMILY_PREFIXES:
        if lower.startswith(prefix.lower()):
            return family
    return DeviceFamily.COOLLED_X


def detect_color_mode(family: DeviceFamily, scan_color_type: int | None = None) -> ColorMode:
    """Determine the appropriate pixel wire encoding from family and scan metadata."""
    fam = coerce_device_family(family)
    if fam == DeviceFamily.COOLLED_UX or scan_color_type in (COLOR_TYPE_UX, COLOR_TYPE_CLOCK):
        return ColorMode.RGB444
    if scan_color_type == COLOR_TYPE_SINGLE:
        return ColorMode.MONO_1BIT
    if scan_color_type in (COLOR_TYPE_SEVEN, COLOR_TYPE_COLORFUL):
        return ColorMode.RGB_3PLANE
    return ColorMode.RGB_3PLANE
