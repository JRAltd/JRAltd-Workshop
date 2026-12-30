"""CoolLED BLE protocol package."""

from .constants import (
    DISPLAY_MODES,
    KNOWN_DEVICE_PREFIXES,
    MODE_LASER,
    MODE_PICTURE,
    MODE_SCROLL_DOWN,
    MODE_SCROLL_LEFT,
    MODE_SCROLL_RIGHT,
    MODE_SCROLL_UP,
    MODE_SNOWFLAKE,
    MODE_STATIC,
    PANEL_SIZE_PRESETS,
    QUICK_PALETTE,
    SAFE_MAX_ANIMATION_FRAMES,
    UUID_CHARACTERISTIC,
    UUID_SERVICE,
)
from .crc32 import (
    crc32_coolled,
    crc32_coolled_bytes,
    crc32_coolledux,
    crc32_coolledux_bytes,
)
from .device_type import (
    ColorMode,
    DeviceFamily,
    coerce_color_mode,
    coerce_device_family,
    detect_color_mode,
    detect_device_family,
)
from .framing import escape_data, frame_packet, unescape_data, unframe_packet
from .lzss import lzss_compress, lzss_decompress
from .scan_record import ScanRecordInfo, parse_manufacturer_data, parse_raw_scan_record

__all__ = [
    "ColorMode",
    "DISPLAY_MODES",
    "DeviceFamily",
    "KNOWN_DEVICE_PREFIXES",
    "MODE_LASER",
    "MODE_PICTURE",
    "MODE_SCROLL_DOWN",
    "MODE_SCROLL_LEFT",
    "MODE_SCROLL_RIGHT",
    "MODE_SCROLL_UP",
    "MODE_SNOWFLAKE",
    "MODE_STATIC",
    "PANEL_SIZE_PRESETS",
    "QUICK_PALETTE",
    "SAFE_MAX_ANIMATION_FRAMES",
    "ScanRecordInfo",
    "UUID_CHARACTERISTIC",
    "UUID_SERVICE",
    "coerce_color_mode",
    "coerce_device_family",
    "crc32_coolled",
    "crc32_coolled_bytes",
    "crc32_coolledux",
    "crc32_coolledux_bytes",
    "detect_color_mode",
    "detect_device_family",
    "escape_data",
    "frame_packet",
    "lzss_compress",
    "lzss_decompress",
    "parse_manufacturer_data",
    "parse_raw_scan_record",
    "unescape_data",
    "unframe_packet",
]
