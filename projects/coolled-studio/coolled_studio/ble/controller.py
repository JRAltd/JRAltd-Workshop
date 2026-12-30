"""High-level unified LED controller routing commands across CoolLEDX/M/U/UX."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from PIL import Image

from ..media.converter import encode_animation_frames, encode_frame
from ..protocol import commands_advanced as adv
from ..protocol import commands_classic as classic
from ..protocol.constants import LIGHT536_BEGIN_DELAY_S, MODE_SCROLL_LEFT, MODE_STATIC
from ..protocol.device_type import ColorMode, DeviceFamily
from .connection import BleTransport
from .scanner import DiscoveredDevice


@dataclass
class PanelConfig:
    """Active hardware configuration (auto-detected on connect, user-overridable)."""

    width: int = 64
    height: int = 16
    family: DeviceFamily = DeviceFamily.COOLLED_X
    color_mode: ColorMode = ColorMode.RGB_3PLANE
    brightness: int = 180
    speed: int = 160
    mode: int = MODE_SCROLL_LEFT
    power_on: bool = True
    mirrored: bool = False
    threshold: int = 127


class CoolLedController:
    """Unified async API for controlling any CoolLED1248-compatible LED display."""

    def __init__(self, transport: BleTransport | None = None) -> None:
        self.transport = transport or BleTransport()
        self.config = PanelConfig()

    @property
    def is_connected(self) -> bool:
        return self.transport.is_connected

    async def connect(self, device: DiscoveredDevice, apply_detected_config: bool = True) -> bool:
        ok = await self.transport.connect(device)
        if ok and apply_detected_config:
            self.config.family = device.device_family
            self.config.color_mode = device.color_mode
            if device.scan_info is not None:
                self.config.width = device.scan_info.columns
                self.config.height = device.scan_info.rows
        return ok

    async def disconnect(self) -> None:
        await self.transport.disconnect()

    async def set_power(self, on: bool) -> None:
        self.config.power_on = on
        pkt = (
            adv.cmd_power_advanced(on)
            if self.config.family.uses_advanced_protocol
            else classic.cmd_power(on)
        )
        await self.transport.send_sequence([pkt], note_prefix=f"Power {'ON' if on else 'OFF'}")

    async def set_brightness(self, brightness: int) -> None:
        value = max(0, min(255, int(brightness)))
        self.config.brightness = value
        pkt = (
            adv.cmd_brightness_advanced(value)
            if self.config.family.uses_advanced_protocol
            else classic.cmd_brightness(value)
        )
        await self.transport.send_sequence([pkt], note_prefix=f"Brightness {value}")

    async def set_speed(self, speed: int) -> None:
        value = max(0, min(255, int(speed)))
        self.config.speed = value
        if not self.config.family.uses_advanced_protocol:
            await self.transport.send_sequence(
                [classic.cmd_speed(value)], note_prefix=f"Speed {value}"
            )

    async def set_mode(self, mode: int) -> None:
        value = max(1, min(8, int(mode)))
        self.config.mode = value
        if not self.config.family.uses_advanced_protocol:
            await self.transport.send_sequence(
                [classic.cmd_mode(value)], note_prefix=f"Mode {value}"
            )

    async def set_mirror(self, mirrored: bool) -> None:
        self.config.mirrored = mirrored
        pkt = (
            adv.cmd_mirror_advanced(mirrored)
            if self.config.family.uses_advanced_protocol
            else classic.cmd_mirror(mirrored)
        )
        await self.transport.send_sequence([pkt], note_prefix=f"Mirror {mirrored}")

    async def sync_clock_rtc(self) -> None:
        """Synchronize hardware clock (supported on CoolLEDUX / iLedClock panels)."""
        now = datetime.now()
        pkt = adv.cmd_ux_sync_time(
            year=now.year,
            month=now.month,
            day=now.day,
            weekday=now.isoweekday(),
            hour=now.hour,
            minute=now.minute,
            second=now.second,
        )
        await self.transport.send_sequence([pkt], note_prefix="RTC Time Sync")

    async def _send_advanced_program(self, content_block: bytes, label: str) -> None:
        show_count = 1 if self.config.family.is_ux else 0
        start_pkt, data_pkts = adv.build_program_transfer(
            content_block, content_count=1, show_count=show_count
        )

        if self.config.family.is_ux:
            await self.transport.write_frame_and_wait_ack(
                start_pkt, timeout=2.5, note=f"{label} Start (UX)"
            )
        else:
            await self.transport.send_sequence([start_pkt], note_prefix=f"{label} Start")

        await self.transport.send_sequence(data_pkts, note_prefix=f"{label} Chunk")

        if self.config.family.is_ux:
            await self.transport.send_sequence([adv.cmd_ux_play()], note_prefix="UX Play")

    async def send_image(
        self,
        image: Image.Image,
        mode: int | None = None,
        speed: int | None = None,
        as_text_length: int | None = None,
    ) -> None:
        """Send a rendered text banner or static image to the active LED panel."""
        effective_mode = mode if mode is not None else self.config.mode
        effective_speed = speed if speed is not None else self.config.speed
        self.config.mode = effective_mode
        self.config.speed = effective_speed

        pixel_bits = encode_frame(
            image,
            color_mode=self.config.color_mode,
            threshold=self.config.threshold,
        )

        if self.config.family.uses_advanced_protocol:
            content = adv.build_draw_content(
                bitmap_data=pixel_bits,
                show_width=image.width,
                show_height=image.height,
                mode=effective_mode,
                speed=effective_speed,
            )
            await self._send_advanced_program(content, label="Image")
            return

        # Classic protocol (CoolLEDX / Light1248 / CoolLED536)
        if self.config.family.uses_begin_transfer:
            await self.transport.send_sequence([classic.cmd_begin_transfer()], note_prefix="Begin")
            await asyncio.sleep(LIGHT536_BEGIN_DELAY_S)

        if as_text_length is not None and as_text_length > 0:
            packets = classic.cmd_text_packets(pixel_bits, text_length=as_text_length)
            label = "Text"
        else:
            packets = classic.cmd_draw_packets(pixel_bits)
            label = "Image"

        await self.transport.send_sequence(packets, note_prefix=label)
        # Apply speed and display mode immediately after content upload
        await self.transport.send_sequence(
            [classic.cmd_mode(effective_mode), classic.cmd_speed(effective_speed)],
            note_prefix="Apply Mode/Speed",
        )

    async def send_animation(
        self,
        frames: Sequence[Image.Image],
        delay_ms: int = 120,
    ) -> None:
        """Send a multi-frame animation to the active LED panel."""
        if not frames:
            raise ValueError("Animation must contain at least one frame")
        if len(frames) == 1:
            await self.send_image(frames[0], mode=MODE_STATIC)
            return

        width, height = frames[0].size
        normalized = [
            f if f.size == (width, height) else f.resize((width, height), Image.Resampling.NEAREST)
            for f in frames
        ]
        anim_bits = encode_animation_frames(
            normalized,
            color_mode=self.config.color_mode,
            threshold=self.config.threshold,
        )

        if self.config.family.uses_advanced_protocol:
            content = adv.build_animation_content(
                anim_data=anim_bits,
                show_width=width,
                show_height=height,
                delay_ms=delay_ms,
            )
            await self._send_advanced_program(content, label="Animation")
            return

        if self.config.family.uses_begin_transfer:
            await self.transport.send_sequence([classic.cmd_begin_transfer()], note_prefix="Begin")
            await asyncio.sleep(LIGHT536_BEGIN_DELAY_S)

        packets = classic.cmd_animation_packets(
            combined_frames_bits=anim_bits,
            frame_count=len(normalized),
            delay_ms=delay_ms,
        )
        await self.transport.send_sequence(packets, note_prefix="Animation")
