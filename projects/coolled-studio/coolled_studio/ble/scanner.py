"""Async BLE scanner for discovering CoolLED1248-compatible LED panels on Windows."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from ..protocol.constants import KNOWN_DEVICE_PREFIXES
from ..protocol.device_type import ColorMode, DeviceFamily, detect_color_mode, detect_device_family
from ..protocol.scan_record import ScanRecordInfo, parse_manufacturer_data

logger = logging.getLogger(__name__)


@dataclass
class DiscoveredDevice:
    """Represents a discovered BLE LED sign (or generic BLE device in diagnostic mode)."""

    name: str
    address: str
    rssi: int
    device_family: DeviceFamily
    color_mode: ColorMode
    scan_info: ScanRecordInfo | None = None
    raw_manufacturer_data: dict[int, bytes] = field(default_factory=dict)
    ble_device: Any = None
    is_known_coolled: bool = True
    is_simulator: bool = False

    @property
    def panel_width(self) -> int:
        return self.scan_info.columns if self.scan_info else 64

    @property
    def panel_height(self) -> int:
        return self.scan_info.rows if self.scan_info else 16

    @property
    def manufacturer_hex(self) -> str:
        if not self.raw_manufacturer_data:
            return "-"
        parts = [f"0x{cid:04X}: {payload.hex(' ')}" for cid, payload in self.raw_manufacturer_data.items()]
        return " | ".join(parts)


def is_coolled_name(name: str) -> bool:
    """Return True if the advertised BLE name matches any known CoolLED prefix."""
    lower = (name or "").strip().lower()
    if not lower:
        return False
    return any(lower.startswith(prefix.lower()) for prefix in KNOWN_DEVICE_PREFIXES)


async def scan_ble_devices(
    timeout: float = 5.0,
    include_all: bool = False,
) -> list[DiscoveredDevice]:
    """Scan nearby Bluetooth Low Energy devices using ``bleak``.

    Args:
        timeout: Scan duration in seconds.
        include_all: If True, return all named BLE devices (helpful for diagnosing
            unknown broadcast names); otherwise filter to recognized CoolLED devices.
    """
    from bleak import BleakScanner

    discovered: dict[str, DiscoveredDevice] = {}

    def _on_detected(device: Any, adv_data: Any) -> None:
        name = (getattr(adv_data, "local_name", None) or getattr(device, "name", None) or "").strip()
        known = is_coolled_name(name)
        if not known and not include_all:
            return
        if not name and not include_all:
            return

        display_name = name or "(Unnamed BLE Device)"
        raw_mfr: dict[int, bytes] = dict(getattr(adv_data, "manufacturer_data", {}) or {})
        scan_info: ScanRecordInfo | None = None
        for company_id, payload in raw_mfr.items():
            parsed = parse_manufacturer_data(company_id, bytes(payload))
            if parsed is not None:
                scan_info = parsed
                break

        family = detect_device_family(display_name)
        color_mode = detect_color_mode(
            family,
            scan_info.color_type if scan_info else None,
        )

        rssi = getattr(adv_data, "rssi", None)
        if rssi is None:
            rssi = -99

        discovered[device.address] = DiscoveredDevice(
            name=display_name,
            address=device.address,
            rssi=int(rssi),
            device_family=family,
            color_mode=color_mode,
            scan_info=scan_info,
            raw_manufacturer_data=raw_mfr,
            ble_device=device,
            is_known_coolled=known,
        )

    logger.info("Starting BLE scan (timeout=%.1fs, include_all=%s)", timeout, include_all)
    scanner = BleakScanner(detection_callback=_on_detected)
    await scanner.start()
    try:
        await asyncio.sleep(timeout)
    finally:
        await scanner.stop()

    results = sorted(
        discovered.values(),
        key=lambda d: (not d.is_known_coolled, -d.rssi, d.name.lower()),
    )
    logger.info("BLE scan complete: %d device(s) found", len(results))
    return results


def make_simulator_device(
    width: int = 64,
    height: int = 16,
    family: DeviceFamily = DeviceFamily.COOLLED_X,
    color_mode: ColorMode = ColorMode.RGB_3PLANE,
) -> DiscoveredDevice:
    """Create a virtual Demo Simulator LED panel for offline testing & preview."""
    return DiscoveredDevice(
        name=f"CoolLED Virtual ({width}x{height})",
        address="SIM:00:12:48:00:01",
        rssi=-35,
        device_family=family,
        color_mode=color_mode,
        scan_info=ScanRecordInfo(
            device_id=0x1248,
            rows=height,
            columns=width,
            color_type=3 if color_mode == ColorMode.RGB444 else (0 if color_mode == ColorMode.MONO_1BIT else 1),
            fw_version=1,
        ),
        is_known_coolled=True,
        is_simulator=True,
    )
