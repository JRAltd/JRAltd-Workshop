"""Integration tests for CoolLedController, PresetStore, SystemMetrics, and PySide6 GUI."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

from coolled_studio.ble.connection import PacketLogEntry
from coolled_studio.ble.controller import CoolLedController
from coolled_studio.ble.scanner import is_coolled_name, make_simulator_device
from coolled_studio.protocol.constants import MODE_SCROLL_LEFT
from coolled_studio.protocol.device_type import ColorMode, DeviceFamily
from coolled_studio.services.presets import PresetStore
from coolled_studio.services.system_metrics import (
    SystemMetricsCollector,
    SystemSnapshot,
    render_widget_frame,
)


def test_is_coolled_name_filter():
    assert is_coolled_name("CoolLEDX")
    assert is_coolled_name("CoolLEDM-1234")
    assert is_coolled_name("CoolLEDUX")
    assert is_coolled_name("CoolLED1248")
    assert is_coolled_name("iLedClock")
    assert not is_coolled_name("AirPods Pro")
    assert not is_coolled_name("")


@pytest.mark.parametrize(
    "family,color_mode",
    [
        (DeviceFamily.COOLLED_X, ColorMode.RGB_3PLANE),
        (DeviceFamily.COOLLED_536, ColorMode.MONO_1BIT),
        (DeviceFamily.COOLLED_M, ColorMode.RGB_3PLANE),
        (DeviceFamily.COOLLED_UX, ColorMode.RGB444),
    ],
)
def test_controller_end_to_end_across_all_families(family: DeviceFamily, color_mode: ColorMode):
    async def _run() -> list[PacketLogEntry]:
        logged: list[PacketLogEntry] = []
        ctrl = CoolLedController()
        ctrl.transport.on_packet_logged = logged.append

        sim = make_simulator_device(width=64, height=16, family=family, color_mode=color_mode)
        assert await ctrl.connect(sim)
        assert ctrl.is_connected

        await ctrl.set_power(True)
        await ctrl.set_brightness(200)
        await ctrl.set_mirror(False)

        img = Image.new("RGB", (64, 16), (0, 0, 0))
        img.putpixel((5, 5), (0, 255, 255))
        await ctrl.send_image(img, mode=MODE_SCROLL_LEFT, speed=180, as_text_length=5)

        f2 = Image.new("RGB", (64, 16), (0, 0, 0))
        f2.putpixel((10, 8), (255, 0, 255))
        await ctrl.send_animation([img, f2], delay_ms=100)

        if family.is_ux:
            await ctrl.sync_clock_rtc()

        await ctrl.disconnect()
        assert not ctrl.is_connected
        return logged

    logs = asyncio.run(_run())
    tx_logs = [entry for entry in logs if entry.direction == "TX"]
    assert len(tx_logs) >= 5
    if family.is_ux:
        assert any("UX Play" in entry.note for entry in tx_logs)


def test_preset_store_persistence(tmp_path: Path):
    store_path = tmp_path / "presets.json"
    store = PresetStore(store_path)
    initial_count = len(store.presets)
    assert initial_count >= 3

    added = store.add_preset("Stream Break", "text", {"text": "BRB!"}, duration_s=12)
    assert store_path.exists()

    reloaded = PresetStore(store_path)
    assert len(reloaded.presets) == initial_count + 1
    assert any(p.id == added.id and p.name == "Stream Break" for p in reloaded.presets)

    assert reloaded.delete_preset(added.id) is True
    assert len(PresetStore(store_path).presets) == initial_count


def test_system_metrics_and_widget_rendering():
    collector = SystemMetricsCollector()
    snap = collector.sample()
    assert snap.timestamp is not None

    fixed = SystemSnapshot(
        timestamp=datetime(2026, 12, 29, 18, 45, 12),
        cpu_percent=42.0,
        ram_percent=68.5,
        ram_used_gb=10.9,
        ram_total_gb=16.0,
        gpu_percent=75.0,
        gpu_temp_c=64.0,
        net_down_mbps=12.4,
        net_up_mbps=3.2,
    )
    for wtype in ("clock", "cpu_ram", "gpu", "network", "alert"):
        frame = render_widget_frame(wtype, 64, 16, fixed, notification_text="DEPLOY OK")
        assert frame.size == (64, 16)
        assert frame.getbbox() is not None


def test_premade_gallery_all_designs(tmp_path: Path):
    from coolled_studio.media.jt_format import load_jt_file, save_jt_file
    from coolled_studio.media.premade_gallery import PREMADE_DESIGNS, render_premade_design
    from coolled_studio.protocol.constants import SAFE_MAX_ANIMATION_FRAMES

    assert len(PREMADE_DESIGNS) == 12
    for width, height in [(64, 16), (48, 12), (32, 32)]:
        for design in PREMADE_DESIGNS:
            info, frames = render_premade_design(design.id, width, height)
            assert info.id == design.id
            assert 1 < len(frames) <= SAFE_MAX_ANIMATION_FRAMES
            assert all(f.size == (width, height) for f in frames)
            # Ensure every design renders visible non-black pixels on at least one frame
            assert any(f.getbbox() is not None for f in frames)

    # Verify a premade design round-trips cleanly through .jt export/import
    _, devil_frames = render_premade_design("devil-eyes", 64, 16)
    jt_file = save_jt_file(devil_frames, tmp_path / "devil_eyes.jt", delay_ms=150)
    doc = load_jt_file(jt_file)
    assert doc.is_animation is True
    assert len(doc.frames) == len(devil_frames)


def test_gui_main_window_offscreen_smoke():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    PySide6 = pytest.importorskip("PySide6")
    assert PySide6 is not None

    from PySide6.QtWidgets import QApplication

    from coolled_studio.ui.main_window import MainWindow
    from coolled_studio.ui.theme import DARK_STYLESHEET

    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(DARK_STYLESHEET)

    win = MainWindow(demo_mode=False)
    assert win.tabs.count() == 7

    # Exercise ConnectTab QComboBox dropdown changes (regression test for PySide6 str unboxing bug)
    win.connect_tab.family_combo.setCurrentIndex(4)  # CoolLEDUX
    assert isinstance(win.controller.config.family, DeviceFamily)
    assert win.controller.config.family == DeviceFamily.COOLLED_UX
    assert win.controller.config.family.uses_advanced_protocol is True
    assert isinstance(win.controller.config.color_mode, ColorMode)

    # Exercise live Show-All BLE filter on ConnectTab
    sim_cool = make_simulator_device(32, 16, DeviceFamily.COOLLED_UX, ColorMode.RGB444)
    other_ble = make_simulator_device(64, 16)
    other_ble.is_known_coolled = False
    other_ble.name = "Other BLE Sensor"
    win.connect_tab.set_scan_results([sim_cool, other_ble])
    assert win.connect_tab.device_table.rowCount() == 1
    win.connect_tab.show_all_chk.setChecked(True)
    assert win.connect_tab.device_table.rowCount() == 2

    # Exercise panel resize propagation across all tabs + preset dropdown sync
    win._on_panel_config_changed(48, 12, DeviceFamily.COOLLED_M, ColorMode.RGB_3PLANE)
    win.connect_tab.sync_config_controls(48, 12, DeviceFamily.COOLLED_M, ColorMode.RGB_3PLANE)
    assert win.controller.config.width == 48
    assert win.controller.config.height == 12
    assert win.connect_tab.size_preset_combo.currentData() == (48, 12)

    # Exercise gallery category filtering
    win.gallery_tab._set_category("Eyes & Faces")
    assert len(win.gallery_tab._card_frames) == 2

    # Exercise pixel canvas drawing, shift, undo/redo
    canvas = win.canvas_tab.canvas
    canvas.clear_canvas()
    canvas.shift(1, 0)
    canvas.undo()
    canvas.redo()

    win.close()
