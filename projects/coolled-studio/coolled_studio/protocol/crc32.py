"""CoolLED CRC-32 checksum routines for CoolLEDM/U and CoolLEDUX/iLedClock.

- ``crc32_coolled``: 32-shift-per-byte CRC matching CoolledMUtils / Java CrcCode.
- ``crc32_coolledux``: Hardware-verified 8-shift-per-byte CRC-32/MPEG-2 variant
  used by CoolLEDUX / iLedClock firmware.
"""

from __future__ import annotations

CRC32_POLYNOMIAL = 0x04C11DB7


def crc32_coolled(data: bytes) -> int:
    """Compute the unsigned 32-bit CoolLEDM/U CRC over ``data``."""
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
    """Compute the CoolLEDM/U CRC-32 and return it as 4 big-endian bytes."""
    return crc32_coolled(data).to_bytes(4, byteorder="big")


def crc32_coolledux(data: bytes) -> int:
    """Compute the hardware-verified CoolLEDUX / iLedClock CRC-32 (8 bits/byte)."""
    crc = 0xFFFFFFFF
    for byte_val in data:
        b = byte_val & 0xFF
        for _ in range(8):
            crc_high = crc & 0x80000000
            data_high = b & 0x80
            crc = (crc << 1) & 0xFFFFFFFF
            if crc_high:
                crc ^= CRC32_POLYNOMIAL
            if data_high:
                crc ^= CRC32_POLYNOMIAL
            b = (b << 1) & 0xFF
    return crc & 0xFFFFFFFF


def crc32_coolledux_bytes(data: bytes) -> bytes:
    """Compute the CoolLEDUX / iLedClock CRC-32 as 4 big-endian bytes."""
    return crc32_coolledux(data).to_bytes(4, byteorder="big")
