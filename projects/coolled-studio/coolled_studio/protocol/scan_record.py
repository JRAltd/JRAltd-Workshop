"""BLE advertisement & scan-record parser for CoolLED1248-compatible devices.

Handles both:
1. Windows/Bleak manufacturer data dict `{company_id: bytes}` where Bleak
   separates the 2-byte company ID into the dict key, leaving:
     [0..5]  MAC address (6 bytes, forward or reversed)
     [6]     height / rows (1 byte)
     [7..8]  width / columns (2 bytes BE)
     [9]     color_type (1 byte: 0=Single, 1=7-Color, 2=Colorful, 3=UX, 4=Clock)
     [10]    firmware version (1 byte)
2. Full raw 31-byte Android scan record layout:
     [9..10]  device_id (2 bytes BE)
     [17]     rows
     [18..19] columns (2 bytes BE)
     [20]     color_type
     [21]     firmware version
"""

from __future__ import annotations

from dataclasses import dataclass

from .constants import COLOR_TYPE_NAMES

# Valid CoolLED hardware LED matrix heights
_VALID_MATRIX_HEIGHTS = frozenset({8, 12, 16, 20, 24, 32, 48, 64})


@dataclass(frozen=True)
class ScanRecordInfo:
    """Decoded hardware metadata from a CoolLED BLE advertisement."""

    device_id: int
    rows: int
    columns: int
    color_type: int
    fw_version: int

    @property
    def width(self) -> int:
        return self.columns

    @property
    def height(self) -> int:
        return self.rows

    @property
    def matrix_size(self) -> str:
        """Human-readable W x H label matching the UI Width/Height spinboxes."""
        return f"{self.columns}x{self.rows} (W×H)"

    @property
    def color_type_name(self) -> str:
        return COLOR_TYPE_NAMES.get(self.color_type, f"Unknown ({self.color_type})")


def _is_plausible_dimensions(rows: int, cols: int) -> bool:
    """Validate that rows/cols match real CoolLED LED matrix panel geometry."""
    return rows in _VALID_MATRIX_HEIGHTS and 16 <= cols <= 512 and (cols % 8 == 0)


def parse_manufacturer_data(company_id: int, data: bytes) -> ScanRecordInfo | None:
    """Extract panel dimensions and color type from Bleak manufacturer data."""
    if not data:
        return None

    # Primary Windows/Bleak layout: [0..5]=MAC, [6]=rows, [7..8]=cols_BE, [9]=color, [10]=fw
    if len(data) >= 9:
        rows = data[6]
        cols = (data[7] << 8) | data[8]
        color_type = data[9] if len(data) > 9 else 1
        fw_version = data[10] if len(data) > 10 else 0
        if _is_plausible_dimensions(rows, cols) and color_type <= 10:
            return ScanRecordInfo(
                device_id=company_id,
                rows=rows,
                columns=cols,
                color_type=color_type,
                fw_version=fw_version,
            )

    # Secondary layout with leading offset (some adapters prepend header bytes)
    if len(data) >= 16:
        rows = data[11]
        cols = (data[12] << 8) | data[13]
        color_type = data[14]
        fw_version = data[15]
        if _is_plausible_dimensions(rows, cols) and color_type <= 10:
            return ScanRecordInfo(
                device_id=company_id,
                rows=rows,
                columns=cols,
                color_type=color_type,
                fw_version=fw_version,
            )

    return None


def parse_raw_scan_record(data: bytes) -> ScanRecordInfo | None:
    """Parse a raw 31-byte BLE advertisement scan record (Android format)."""
    if len(data) < 22:
        return None
    device_id = (data[9] << 8) | data[10]
    rows = data[17]
    cols = (data[18] << 8) | data[19]
    if not _is_plausible_dimensions(rows, cols):
        return None
    return ScanRecordInfo(
        device_id=device_id,
        rows=rows,
        columns=cols,
        color_type=data[20],
        fw_version=data[21],
    )
