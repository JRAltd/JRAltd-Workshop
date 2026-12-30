"""BLE GATT connection & chunked transport manager (with Virtual Simulator support)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from ..protocol.constants import (
    BLE_PACKET_DELAY_S,
    BLE_WRITE_CHUNK_MAX,
    BLE_WRITE_CHUNK_MIN,
    UUID_CHARACTERISTIC,
)
from .scanner import DiscoveredDevice

logger = logging.getLogger(__name__)


@dataclass
class PacketLogEntry:
    """Record of a transmitted or received BLE packet for diagnostics."""

    timestamp: str
    direction: str  # "TX" or "RX"
    length: int
    hex_preview: str
    note: str = ""


class BleTransport:
    """Manages a single BLE connection (or Virtual Simulator) and framed packet I/O."""

    def __init__(self) -> None:
        self._client: Any = None
        self._device: DiscoveredDevice | None = None
        self._chunk_size: int = BLE_WRITE_CHUNK_MIN
        self._connected: bool = False
        self._notify_event: asyncio.Event | None = None
        self._last_notify: bytes = b""
        self._cancel_requested: bool = False
        self._lock = asyncio.Lock()

        # Optional callbacks for UI updates
        self.on_connection_changed: Callable[[bool, str], None] | None = None
        self.on_packet_logged: Callable[[PacketLogEntry], None] | None = None
        self.on_progress: Callable[[int, int], None] | None = None

    @property
    def is_connected(self) -> bool:
        if not self._connected or self._device is None:
            return False
        if self._device.is_simulator:
            return True
        return self._client is not None and bool(self._client.is_connected)

    @property
    def device(self) -> DiscoveredDevice | None:
        return self._device

    @property
    def write_chunk_size(self) -> int:
        return self._chunk_size

    def _emit_log(self, direction: str, data: bytes, note: str = "") -> None:
        if self.on_packet_logged is None:
            return
        preview = data[:32].hex(" ")
        if len(data) > 32:
            preview += f" ... (+{len(data) - 32}B)"
        entry = PacketLogEntry(
            timestamp=datetime.now().strftime("%H:%M:%S.%f")[:-3],
            direction=direction,
            length=len(data),
            hex_preview=preview,
            note=note,
        )
        self.on_packet_logged(entry)

    def _handle_disconnect(self, _client: Any) -> None:
        was_connected = self._connected
        self._connected = False
        name = self._device.name if self._device else "Device"
        logger.info("BLE device disconnected: %s", name)
        if was_connected and self.on_connection_changed:
            self.on_connection_changed(False, f"Disconnected from {name}")

    def _handle_notify(self, _sender: Any, data: bytearray) -> None:
        payload = bytes(data)
        self._last_notify = payload
        if self._notify_event is not None:
            self._notify_event.set()
        self._emit_log("RX", payload, "BLE Notify")

    async def connect(self, device: DiscoveredDevice) -> bool:
        """Connect to a physical CoolLED BLE panel or attach the Virtual Simulator."""
        if self.is_connected:
            await self.disconnect()

        self._device = device

        if device.is_simulator:
            self._connected = True
            self._chunk_size = BLE_WRITE_CHUNK_MAX
            self._emit_log("RX", b"\x01\x00\x01\x00\x03", "Virtual Simulator Ready")
            if self.on_connection_changed:
                self.on_connection_changed(True, f"Connected (Simulator): {device.name}")
            return True

        from bleak import BleakClient

        target = device.ble_device if device.ble_device is not None else device.address
        logger.info("Connecting to %s [%s]...", device.name, device.address)

        client = BleakClient(target, disconnected_callback=self._handle_disconnect)
        await client.connect()
        self._client = client

        try:
            mtu = getattr(client, "mtu_size", 23) or 23
            usable = max(BLE_WRITE_CHUNK_MIN, mtu - 3)
            self._chunk_size = min(usable, BLE_WRITE_CHUNK_MAX)
        except Exception:
            self._chunk_size = BLE_WRITE_CHUNK_MIN

        try:
            await client.start_notify(UUID_CHARACTERISTIC, self._handle_notify)
        except Exception as exc:
            logger.warning("Could not subscribe to notifications: %s", exc)

        self._connected = True
        if self.on_connection_changed:
            self.on_connection_changed(
                True,
                f"Connected to {device.name} (MTU chunk {self._chunk_size}B)",
            )
        return True

    async def disconnect(self) -> None:
        """Disconnect cleanly from the active panel."""
        self._cancel_requested = True
        if self._client is not None:
            try:
                if self._client.is_connected:
                    try:
                        await self._client.stop_notify(UUID_CHARACTERISTIC)
                    except Exception:
                        pass
                    await self._client.disconnect()
            except Exception as exc:
                logger.warning("Disconnect error: %s", exc)
            finally:
                self._client = None

        was_connected = self._connected
        name = self._device.name if self._device else ""
        self._connected = False
        self._device = None
        if was_connected and self.on_connection_changed:
            self.on_connection_changed(False, f"Disconnected from {name}")

    def cancel_transfer(self) -> None:
        """Request cancellation of any in-flight multi-packet upload."""
        self._cancel_requested = True

    async def write_frame(self, frame: bytes, note: str = "") -> None:
        """Write a single framed packet, splitting into BLE MTU chunks with pacing."""
        if not self.is_connected:
            raise RuntimeError("Not connected to an LED display")

        self._emit_log("TX", frame, note)

        if self._device and self._device.is_simulator:
            await asyncio.sleep(0.003)
            return

        chunk_size = max(BLE_WRITE_CHUNK_MIN, self._chunk_size)
        for offset in range(0, len(frame), chunk_size):
            if self._cancel_requested:
                raise asyncio.CancelledError("Transfer canceled")
            chunk = frame[offset : offset + chunk_size]
            await self._client.write_gatt_char(
                UUID_CHARACTERISTIC,
                chunk,
                response=False,
            )
            if offset + chunk_size < len(frame):
                await asyncio.sleep(BLE_PACKET_DELAY_S)

    async def write_frame_and_wait_ack(
        self,
        frame: bytes,
        timeout: float = 2.5,
        note: str = "",
    ) -> bytes | None:
        """Send a framed packet and await a notification ACK (used on CoolLEDUX)."""
        if self._device and self._device.is_simulator:
            await self.write_frame(frame, note=note)
            ack = b"\x01\x00\x02\x02\x00\x03"
            self._emit_log("RX", ack, "Simulator ACK")
            return ack

        self._notify_event = asyncio.Event()
        try:
            await self.write_frame(frame, note=note)
            await asyncio.wait_for(self._notify_event.wait(), timeout=timeout)
            return self._last_notify
        except asyncio.TimeoutError:
            logger.warning("Timed out waiting for BLE notification ACK after %.1fs", timeout)
            return None
        finally:
            self._notify_event = None

    async def send_sequence(
        self,
        frames: list[bytes],
        note_prefix: str = "Packet",
    ) -> None:
        """Send a list of framed packets sequentially under the transport lock."""
        async with self._lock:
            self._cancel_requested = False
            total = len(frames)
            for idx, frame in enumerate(frames):
                if self._cancel_requested:
                    raise asyncio.CancelledError("Transfer canceled")
                await self.write_frame(frame, note=f"{note_prefix} {idx + 1}/{total}")
                if self.on_progress:
                    self.on_progress(idx + 1, total)
                if idx + 1 < total:
                    await asyncio.sleep(BLE_PACKET_DELAY_S)
