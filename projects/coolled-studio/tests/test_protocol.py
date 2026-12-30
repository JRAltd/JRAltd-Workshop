"""Tests for CoolLED BLE framing, CRC-32, LZSS, scan records, and command builders."""

from __future__ import annotations

from coolled_studio.protocol import commands_advanced as adv
from coolled_studio.protocol import commands_classic as classic
from coolled_studio.protocol.constants import (
    CMD_ANIMATION,
    CMD_BRIGHTNESS,
    CMD_DRAW,
    CMD_M_BRIGHTNESS,
    CMD_M_DATA,
    CMD_M_START,
    CMD_M_SWITCH,
    CMD_MIRROR,
    CMD_MODE,
    CMD_SPEED,
    CMD_SWITCH,
    CMD_TEXT,
    CMD_UX_PLAY,
    FRAME_END,
    FRAME_START,
)
from coolled_studio.protocol.crc32 import crc32_coolled, crc32_coolled_bytes
from coolled_studio.protocol.device_type import (
    ColorMode,
    DeviceFamily,
    detect_color_mode,
    detect_device_family,
)
from coolled_studio.protocol.framing import (
    escape_data,
    frame_packet,
    unescape_data,
    unframe_packet,
)
from coolled_studio.protocol.lzss import lzss_compress, lzss_decompress
from coolled_studio.protocol.scan_record import parse_manufacturer_data, parse_raw_scan_record


def test_escape_and_unescape_roundtrip():
    raw = bytes(range(256))
    escaped = escape_data(raw)
    # Control bytes 0x01, 0x02, 0x03 must not appear raw (only 0x02 as escape prefix)
    assert 0x01 not in escaped
    assert 0x03 not in escaped
    assert unescape_data(escaped) == raw


def test_frame_and_unframe_packet():
    payload = bytes([0x02, 0x00, 0x01, 0x03, 0xFF, 0xAB, 0x02])
    framed = frame_packet(payload)
    assert framed[0] == FRAME_START
    assert framed[-1] == FRAME_END
    assert unframe_packet(framed) == payload
    assert unframe_packet(b"\x00\x01") is None


def test_crc32_deterministic_and_length():
    c1 = crc32_coolled(b"CoolLED1248")
    c2 = crc32_coolled(b"CoolLED1248")
    c3 = crc32_coolled(b"CoolLED1249")
    assert c1 == c2
    assert c1 != c3
    assert len(crc32_coolled_bytes(b"CoolLED1248")) == 4


def test_lzss_roundtrip_repetitive_and_random():
    samples = [
        b"",
        b"A",
        b"\x00" * 512,
        b"COOLLED1248-" * 80,
        bytes((i * 37 + 11) % 256 for i in range(700)),
        bytes([0, 0, 0, 0, 1, 2, 3, 0, 0, 0, 0, 1, 2, 3] * 40),
    ]
    for sample in samples:
        compressed = lzss_compress(sample)
        assert lzss_decompress(compressed) == sample

    # Repetitive data should compress meaningfully
    rep = b"\x00" * 1000
    assert len(lzss_compress(rep)) < 200


def test_device_family_and_color_detection():
    assert detect_device_family("CoolLEDX") == DeviceFamily.COOLLED_X
    assert detect_device_family("CoolLED1248") == DeviceFamily.COOLLED_X
    assert detect_device_family("CoolLED536-AB") == DeviceFamily.COOLLED_536
    assert detect_device_family("CoolLEDM-9999") == DeviceFamily.COOLLED_M
    assert detect_device_family("CoolLEDU-1234") == DeviceFamily.COOLLED_U
    assert detect_device_family("CoolLEDUX-5678") == DeviceFamily.COOLLED_UX
    assert detect_device_family("iLedClock-01") == DeviceFamily.COOLLED_UX
    assert detect_device_family("iLedBike-02") == DeviceFamily.COOLLED_U

    assert detect_color_mode(DeviceFamily.COOLLED_UX, None) == ColorMode.RGB444
    assert detect_color_mode(DeviceFamily.COOLLED_X, 0) == ColorMode.MONO_1BIT
    assert detect_color_mode(DeviceFamily.COOLLED_X, 1) == ColorMode.RGB_3PLANE


def test_scan_record_parsing_bleak_and_android_layouts():
    # Windows/Bleak layout: 6-byte MAC + rows(16) + cols_BE(64) + color(1) + fw(3)
    mfr = bytes([0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF, 16, 0, 64, 1, 3])
    info = parse_manufacturer_data(0x1234, mfr)
    assert info is not None
    assert info.rows == 16
    assert info.columns == 64
    assert info.color_type == 1
    assert info.fw_version == 3
    assert info.matrix_size == "64x16 (W×H)"

    # Real captured iLedClock advertisement: 0x314D: bc c3 08 00 00 01 10 00 20 04 21
    clock_mfr = bytes.fromhex("bc c3 08 00 00 01 10 00 20 04 21")
    clock_info = parse_manufacturer_data(0x314D, clock_mfr)
    assert clock_info is not None
    assert clock_info.rows == 16
    assert clock_info.columns == 32
    assert clock_info.color_type == 4
    assert clock_info.fw_version == 0x21

    # Random non-CoolLED bytes should be rejected
    assert parse_manufacturer_data(0x004C, bytes([1, 2, 3, 4, 5, 6, 17, 1, 5, 99, 0])) is None

    # Full 31-byte raw Android scan record
    raw = bytearray(31)
    raw[9], raw[10] = 0x12, 0x48
    raw[17] = 12
    raw[18], raw[19] = 0, 48
    raw[20] = 0
    raw[21] = 2
    raw_info = parse_raw_scan_record(bytes(raw))
    assert raw_info is not None
    assert raw_info.matrix_size == "48x12 (W×H)"
    assert raw_info.color_type == 0


def test_classic_commands():
    assert unframe_packet(classic.cmd_power(True)) == bytes([CMD_SWITCH, 1])
    assert unframe_packet(classic.cmd_power(False)) == bytes([CMD_SWITCH, 0])
    assert unframe_packet(classic.cmd_brightness(200)) == bytes([CMD_BRIGHTNESS, 200])
    assert unframe_packet(classic.cmd_speed(150)) == bytes([CMD_SPEED, 150])
    assert unframe_packet(classic.cmd_mode(2)) == bytes([CMD_MODE, 2])
    assert unframe_packet(classic.cmd_mirror(True)) == bytes([CMD_MIRROR, 1])

    text_pkts = classic.cmd_text_packets(bytes(384), text_length=12)
    assert len(text_pkts) >= 4
    first = unframe_packet(text_pkts[0])
    assert first is not None and first[0] == CMD_TEXT

    draw_pkts = classic.cmd_draw_packets(bytes(384))
    assert len(draw_pkts) >= 3
    assert unframe_packet(draw_pkts[0])[0] == CMD_DRAW

    anim_pkts = classic.cmd_animation_packets(bytes(768), frame_count=2, delay_ms=100)
    assert len(anim_pkts) >= 6
    assert unframe_packet(anim_pkts[0])[0] == CMD_ANIMATION


def test_advanced_commands_and_program_transfer():
    from coolled_studio.protocol.crc32 import crc32_coolledux

    assert crc32_coolledux(b"test") == 0xCC743053
    assert unframe_packet(adv.cmd_ux_login()) == adv.UX_LOGIN_PAYLOAD
    assert unframe_packet(adv.cmd_power_advanced(True)) == bytes([CMD_M_SWITCH, 1])
    assert unframe_packet(adv.cmd_brightness_advanced(120)) == bytes([CMD_M_BRIGHTNESS, 120])
    assert unframe_packet(adv.cmd_ux_play()) == bytes([CMD_UX_PLAY, 0])

    content = adv.build_draw_content(bytes(384), show_width=64, show_height=16, mode=2, speed=180)
    start_pkt, data_pkts = adv.build_program_transfer(content, content_count=1, show_count=1)

    start_payload = unframe_packet(start_pkt)
    assert start_payload is not None
    assert start_payload[0] == CMD_M_START
    assert len(start_payload) == 12  # 1 cmd + 4 crc + 4 len + 3 meta

    assert len(data_pkts) >= 1
    first_data = unframe_packet(data_pkts[0])
    assert first_data is not None
    assert first_data[0] == CMD_M_DATA

    # CoolLEDUX 0x03 0x01 animation block + 240B chunk transfer
    ux_block = adv.build_ux_animation_content([bytes(32 * 16 * 2)] * 2, 32, 16, delays_ms=100)
    ux_start, ux_chunks = adv.build_program_transfer(ux_block, content_count=1, show_count=1, is_ux=True)
    assert unframe_packet(ux_start)[0] == CMD_M_START
    assert len(ux_chunks) >= 1
