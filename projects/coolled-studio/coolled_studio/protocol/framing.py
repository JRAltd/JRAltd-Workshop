"""Wire packet framing and escaping for CoolLED BLE protocols.

Frame layout:
    0x01 | escape(length_2B_BE + payload) | 0x03

Escape rule:
    Any byte in [0x01, 0x02, 0x03] is encoded as [0x02, byte ^ 0x04].
"""

from __future__ import annotations

from .constants import ESCAPE_BYTE, ESCAPE_XOR, FRAME_END, FRAME_START


def int_to_2bytes_be(value: int) -> bytes:
    """Encode an unsigned 16-bit integer as 2 big-endian bytes."""
    return (value & 0xFFFF).to_bytes(2, byteorder="big")


def int_to_4bytes_be(value: int) -> bytes:
    """Encode an unsigned 32-bit integer as 4 big-endian bytes."""
    return (value & 0xFFFFFFFF).to_bytes(4, byteorder="big")


def xor_checksum(data: bytes) -> int:
    """Compute a single-byte XOR checksum across all bytes."""
    checksum = 0x00
    for byte in data:
        checksum ^= byte
    return checksum


def escape_data(data: bytes) -> bytes:
    """Escape control bytes 0x01..0x03 as [0x02, byte ^ 0x04]."""
    out = bytearray()
    for byte in data:
        if 0x01 <= byte <= 0x03:
            out.append(ESCAPE_BYTE)
            out.append(byte ^ ESCAPE_XOR)
        else:
            out.append(byte)
    return bytes(out)


def unescape_data(data: bytes) -> bytes:
    """Reverse CoolLED byte escaping ([0x02, x] -> x ^ 0x04)."""
    out = bytearray()
    i = 0
    length = len(data)
    while i < length:
        if data[i] == ESCAPE_BYTE and i + 1 < length:
            out.append(data[i + 1] ^ ESCAPE_XOR)
            i += 2
        else:
            out.append(data[i])
            i += 1
    return bytes(out)


def frame_packet(payload: bytes) -> bytes:
    """Wrap a raw command payload in CoolLED wire framing."""
    inner = int_to_2bytes_be(len(payload)) + payload
    return bytes([FRAME_START]) + escape_data(inner) + bytes([FRAME_END])


def unframe_packet(frame: bytes) -> bytes | None:
    """Extract and validate a payload from a CoolLED wire frame.

    Returns None if the frame markers are invalid or length is too short.
    """
    if len(frame) < 4 or frame[0] != FRAME_START or frame[-1] != FRAME_END:
        return None
    unescaped = unescape_data(frame[1:-1])
    if len(unescaped) < 2:
        return None
    return unescaped[2:]
