"""Advanced CoolLEDM / CoolLEDU / CoolLEDUX / iLedClock command & program builders.

Supports both:
- CoolLEDM / CoolLEDU: 1024-byte LZSS chunks + CoolLEDM CRC-32
- CoolLEDUX / iLedClock: Login handshake (0x0D 55..55 00), 240-byte LZSS chunks
  with per-chunk ACK, UX CRC-32, and 0x03 0x01 RGB444 frame blocks.
"""

from __future__ import annotations

from typing import Sequence

from .constants import (
    ADVANCED_CHUNK_SIZE,
    CMD_M_BRIGHTNESS,
    CMD_M_DATA,
    CMD_M_START,
    CMD_M_SWITCH,
    CMD_MIRROR,
    CMD_UX_PLAY,
    CMD_UX_SYNC_TIME,
)
from .crc32 import crc32_coolled_bytes, crc32_coolledux_bytes
from .framing import frame_packet, int_to_2bytes_be, int_to_4bytes_be, xor_checksum
from .lzss import lzss_compress

UX_CHUNK_SIZE = 240
UX_LOGIN_PAYLOAD = bytes([0x0D, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x00])


def cmd_ux_login() -> bytes:
    """Session login/handshake packet required by CoolLEDUX / iLedClock on connect."""
    return frame_packet(UX_LOGIN_PAYLOAD)


def cmd_power_advanced(on: bool) -> bytes:
    """Turn the LED panel on or off on M/U/UX firmware (0x05)."""
    return frame_packet(bytes([CMD_M_SWITCH, 0x01 if on else 0x00]))


def cmd_brightness_advanced(brightness: int) -> bytes:
    """Set panel brightness 0..255 on M/U/UX firmware (0x04)."""
    clamped = max(0, min(255, int(brightness)))
    return frame_packet(bytes([CMD_M_BRIGHTNESS, clamped]))


def cmd_mirror_advanced(enabled: bool) -> bytes:
    """Toggle horizontal mirror / flip (0x0C)."""
    return frame_packet(bytes([CMD_MIRROR, 0x01 if enabled else 0x00]))


def cmd_ux_play() -> bytes:
    """Finalize and start playback of an uploaded program on CoolLEDUX (0x1A 0x00)."""
    return frame_packet(bytes([CMD_UX_PLAY, 0x00]))


def cmd_ux_sync_time(
    year: int,
    month: int,
    day: int,
    weekday: int,
    hour: int,
    minute: int,
    second: int,
) -> bytes:
    """Synchronize RTC clock on CoolLEDUX / iLedClock displays (0x09)."""
    payload = bytes([
        CMD_UX_SYNC_TIME,
        year % 100,
        month & 0xFF,
        day & 0xFF,
        weekday & 0xFF,
        hour & 0xFF,
        minute & 0xFF,
        second & 0xFF,
    ])
    return frame_packet(payload)


def _build_content_header(
    content_type: int,
    show_width: int,
    show_height: int,
    layer_type: int = 0,
    start_col: int = 0,
    start_row: int = 0,
) -> bytes:
    return (
        bytes([content_type & 0xFF])
        + bytes(7)
        + bytes([layer_type & 0xFF])
        + int_to_2bytes_be(start_col)
        + int_to_2bytes_be(start_row)
        + int_to_2bytes_be(show_width)
        + int_to_2bytes_be(show_height)
    )


def build_draw_content(
    bitmap_data: bytes,
    show_width: int,
    show_height: int,
    mode: int = 1,
    speed: int = 128,
    stay_time: int = 0,
    layer_type: int = 0,
    start_col: int = 0,
    start_row: int = 0,
) -> bytes:
    """Build Graffiti/Image content block (type 0x02) for M/U/UX program transfer."""
    header = _build_content_header(
        0x02, show_width, show_height, layer_type, start_col, start_row
    )
    inner = (
        header
        + bytes([mode & 0xFF, speed & 0xFF, stay_time & 0xFF])
        + int_to_4bytes_be(len(bitmap_data))
        + bitmap_data
    )
    return int_to_4bytes_be(len(inner) + 4) + inner


def build_animation_content(
    anim_data: bytes,
    show_width: int,
    show_height: int,
    delay_ms: int = 120,
    layer_type: int = 0,
    start_col: int = 0,
    start_row: int = 0,
) -> bytes:
    """Build Animation content block (type 0x03) for CoolLEDM / CoolLEDU."""
    header = _build_content_header(
        0x03, show_width, show_height, layer_type, start_col, start_row
    )
    inner = (
        header
        + bytes([0x00])
        + int_to_2bytes_be(max(10, min(65535, int(delay_ms))))
        + int_to_4bytes_be(len(anim_data))
        + anim_data
    )
    return int_to_4bytes_be(len(inner) + 4) + inner


def build_ux_animation_content(
    encoded_frames: Sequence[bytes],
    show_width: int,
    show_height: int,
    delays_ms: Sequence[int] | int = 120,
    layer_type: int = 0,
    start_col: int = 0,
    start_row: int = 0,
) -> bytes:
    """Build hardware-verified CoolLEDUX / iLedClock frame/animation block (0x03 0x01).

    Works for both 1-frame static images and multi-frame RGB444 animations.
    """
    frame_count = len(encoded_frames)
    if isinstance(delays_ms, int):
        delay_list = [max(20, min(65535, int(delays_ms)))] * frame_count
    else:
        delay_list = [max(20, min(65535, int(d))) for d in delays_ms]

    inner = bytearray()
    inner.extend(bytes([0x03, 0x01]))
    inner.extend(bytes(6))
    inner.append(layer_type & 0xFF)
    inner.extend(int_to_2bytes_be(start_col))
    inner.extend(int_to_2bytes_be(start_row))
    inner.extend(int_to_2bytes_be(show_width))
    inner.extend(int_to_2bytes_be(show_height))
    inner.append(0x00)
    inner.extend(int_to_2bytes_be(frame_count))
    for d in delay_list:
        inner.extend(int_to_2bytes_be(d))
    for frame_bytes in encoded_frames:
        inner.extend(frame_bytes)
    return int_to_4bytes_be(len(inner) + 4) + bytes(inner)


def build_program_data(
    content_block: bytes,
    content_count: int = 1,
    show_count: int = 0,
    nonce: int = 0,
) -> bytes:
    """Wrap one or more content blocks in the 10-byte program envelope."""
    prefix = bytes([nonce & 0xFF]) + bytes(7)
    return prefix + bytes([content_count & 0xFF, show_count & 0xFF]) + content_block


def build_start_packet(
    uncompressed_program: bytes,
    content_count: int = 1,
    show_count: int = 0,
    index: int = 0,
    use_ux_crc: bool = False,
) -> bytes:
    """Build the 0x02 program start packet carrying CRC-32 and raw byte length."""
    crc = crc32_coolledux_bytes(uncompressed_program) if use_ux_crc else crc32_coolled_bytes(uncompressed_program)
    payload = (
        bytes([CMD_M_START])
        + crc
        + int_to_4bytes_be(len(uncompressed_program))
        + bytes([index & 0xFF, content_count & 0xFF, show_count & 0xFF])
    )
    return frame_packet(payload)


def build_data_packets(
    compressed_data: bytes,
    chunk_size: int = ADVANCED_CHUNK_SIZE,
) -> list[bytes]:
    """Split LZSS-compressed program payload into framed 0x03 data packets."""
    if not compressed_data:
        return []

    total_len_bytes = int_to_4bytes_be(len(compressed_data))
    packets: list[bytes] = []

    for chunk_idx, offset in enumerate(range(0, len(compressed_data), chunk_size)):
        chunk = compressed_data[offset : offset + chunk_size]
        chunk_prefix = (
            bytes([0x00])
            + total_len_bytes
            + int_to_2bytes_be(chunk_idx)
            + int_to_2bytes_be(len(chunk))
        )
        body = chunk_prefix + chunk
        checksum = xor_checksum(body)
        packets.append(frame_packet(bytes([CMD_M_DATA]) + body + bytes([checksum])))

    return packets


def build_program_transfer(
    content_block: bytes,
    content_count: int = 1,
    show_count: int = 0,
    index: int = 0,
    is_ux: bool = False,
) -> tuple[bytes, list[bytes]]:
    """Build the full (start_packet, data_packets) sequence for M/U/UX upload."""
    program = build_program_data(
        content_block, content_count=content_count, show_count=show_count
    )
    start_pkt = build_start_packet(
        program,
        content_count=content_count,
        show_count=show_count,
        index=index,
        use_ux_crc=is_ux,
    )
    compressed = lzss_compress(program)
    data_pkts = build_data_packets(
        compressed,
        chunk_size=UX_CHUNK_SIZE if is_ux else ADVANCED_CHUNK_SIZE,
    )
    return start_pkt, data_pkts
