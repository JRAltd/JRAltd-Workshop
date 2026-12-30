"""Classic CoolLED / CoolLEDX / CoolLED536 (Light1248) command packet builders.

Uses 128-byte chunks with per-chunk XOR checksum and standard wire framing.
"""

from __future__ import annotations

from .constants import (
    CLASSIC_CHUNK_SIZE,
    CLASSIC_HEADER_ZERO_BYTES,
    CLASSIC_TEXT_META_SIZE,
    CMD_ANIMATION,
    CMD_BEGIN_TRANSFER,
    CMD_BRIGHTNESS,
    CMD_DEVICE_INFO,
    CMD_DRAW,
    CMD_MIRROR,
    CMD_MODE,
    CMD_SPEED,
    CMD_SWITCH,
    CMD_TEXT,
)
from .framing import frame_packet, int_to_2bytes_be, xor_checksum


def _chunk_classic_payload(cmd_byte: int, payload_body: bytes) -> list[bytes]:
    """Split payload_body into 128-byte chunks with metadata + XOR checksum."""
    if not payload_body:
        return []

    total_len_bytes = int_to_2bytes_be(len(payload_body))
    packets: list[bytes] = []

    for chunk_idx, offset in enumerate(range(0, len(payload_body), CLASSIC_CHUNK_SIZE)):
        chunk = payload_body[offset : offset + CLASSIC_CHUNK_SIZE]
        chunk_prefix = (
            bytes([0x00])
            + total_len_bytes
            + int_to_2bytes_be(chunk_idx)
            + bytes([len(chunk) & 0xFF])
        )
        body = chunk_prefix + chunk
        checksum = xor_checksum(body)
        packets.append(frame_packet(bytes([cmd_byte]) + body + bytes([checksum])))

    return packets


def cmd_begin_transfer() -> bytes:
    """Begin-transfer handshake required by CoolLED536 before bulk payloads."""
    return frame_packet(bytes([CMD_BEGIN_TRANSFER]))


def cmd_power(on: bool) -> bytes:
    """Turn the LED panel on or off (Classic 0x09)."""
    return frame_packet(bytes([CMD_SWITCH, 0x01 if on else 0x00]))


def cmd_brightness(brightness: int) -> bytes:
    """Set panel brightness 0..255 (Classic 0x08)."""
    clamped = max(0, min(255, int(brightness)))
    return frame_packet(bytes([CMD_BRIGHTNESS, clamped]))


def cmd_speed(speed: int) -> bytes:
    """Set scroll/display speed 0..255 (Classic 0x07)."""
    clamped = max(0, min(255, int(speed)))
    return frame_packet(bytes([CMD_SPEED, clamped]))


def cmd_mode(mode: int) -> bytes:
    """Set display mode 1..8 (Classic 0x06)."""
    clamped = max(1, min(8, int(mode)))
    return frame_packet(bytes([CMD_MODE, clamped]))


def cmd_mirror(enabled: bool) -> bytes:
    """Mirror / flip the display horizontally (0x0C)."""
    return frame_packet(bytes([CMD_MIRROR, 0x01 if enabled else 0x00]))


def cmd_device_info() -> bytes:
    """Request firmware/device info (0x1F)."""
    return frame_packet(bytes([CMD_DEVICE_INFO]))


def cmd_text_packets(pixel_bits: bytes, text_length: int) -> list[bytes]:
    """Build chunked 0x02 text-image packets for CoolLEDX / Light1248.

    Layout:
      24 zero bytes + text_len(1B or 2B) + 80B char-width metadata
      + pixel_bits_len(2B BE) + pixel_bits
    """
    body = bytearray(CLASSIC_HEADER_ZERO_BYTES)
    if text_length > 255:
        body.extend(int_to_2bytes_be(text_length))
        meta_len = CLASSIC_TEXT_META_SIZE - 1
    else:
        body.append(text_length & 0xFF)
        meta_len = CLASSIC_TEXT_META_SIZE

    char_meta = bytearray(meta_len)
    for i in range(min(text_length, meta_len)):
        char_meta[i] = 0x30
    body.extend(char_meta)

    body.extend(int_to_2bytes_be(len(pixel_bits)))
    body.extend(pixel_bits)
    return _chunk_classic_payload(CMD_TEXT, bytes(body))


def cmd_draw_packets(pixel_bits: bytes) -> list[bytes]:
    """Build chunked 0x03 static image/graffiti packets for CoolLEDX / Light1248.

    Layout:
      24 zero bytes + pixel_bits_len(2B BE) + pixel_bits
    """
    body = bytearray(CLASSIC_HEADER_ZERO_BYTES)
    body.extend(int_to_2bytes_be(len(pixel_bits)))
    body.extend(pixel_bits)
    return _chunk_classic_payload(CMD_DRAW, bytes(body))


def cmd_animation_packets(
    combined_frames_bits: bytes,
    frame_count: int,
    delay_ms: int = 120,
    include_length_prefix: bool = False,
) -> list[bytes]:
    """Build chunked 0x04 animation packets for CoolLEDX / Light1248.

    Layout:
      24 zero bytes + frame_count(1B) + delay_ms(2B BE)
      + [optional pixel_len(2B BE) for JT raw] + combined_frames_bits
    """
    body = bytearray(CLASSIC_HEADER_ZERO_BYTES)
    body.append(max(1, min(255, int(frame_count))))
    body.extend(int_to_2bytes_be(max(10, min(65535, int(delay_ms)))))
    if include_length_prefix:
        body.extend(int_to_2bytes_be(len(combined_frames_bits)))
    body.extend(combined_frames_bits)
    return _chunk_classic_payload(CMD_ANIMATION, bytes(body))
