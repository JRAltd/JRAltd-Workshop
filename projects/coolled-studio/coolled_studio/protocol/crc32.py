"""CoolLED-specific CRC-32 checksum used by CoolLEDM / CoolLEDU / CoolLEDUX.

Note: CoolLED firmware implements a non-standard 32-bit-per-byte shift loop
matching the Android CoolLED1248 app's CrcCode.getCrcCode() routine.
"""

from __future__ import annotations

CRC32_POLYNOMIAL = 0x04C11DB7


def crc32_coolled(data: bytes) -> int:
    """Compute the unsigned 32-bit CoolLED CRC over ``data``."""
    crc = 0xFFFFFFFF
    for byte_val in data:
        val = byte_val & 0xFF
        msb = 0x80000000
        for _ in range(32):
            if crc & 0x80000000:
                crc = ((crc << 1) ^ CRC32_POLYNOMIAL) & 0xFFFFFFFF
            else:
                crc = (crc << 1) & 0xFFFFFFFF
            if val & msb:
                crc ^= CRC32_POLYNOMIAL
            msb >>= 1
    return crc


def crc32_coolled_bytes(data: bytes) -> bytes:
    """Compute the CoolLED CRC-32 and return it as 4 big-endian bytes."""
    return crc32_coolled(data).to_bytes(4, byteorder="big")
