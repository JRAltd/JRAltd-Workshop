"""Main application window for CoolLED Studio."""

from __future__ import annotations

import asyncio
import logging

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..ble.connection import PacketLogEntry
from ..ble.controller import CoolLedController
from ..ble.scanner import DiscoveredDevice, make_simulator_device, scan_ble_devices
from ..media.text_renderer import render_text_banner
from ..protocol.constants import MODE_SCROLL_LEFT
from ..protocol.device_type import ColorMode, DeviceFamily
from ..services.presets import LedPreset, PresetStore
from .tabs import (
    CanvasTab,
    ConnectTab,
    GalleryTab,
    MediaTab,
    PresetsAndControlsTab,
    TextTab,
    WidgetsTab,
)
from .widgets import LedMatrixPreview

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """Top-level CoolLED Studio window with live LED preview header and tabbed workspace."""

    def __init__(self, demo_mode: bool = False) -> None:
        super().__init__()
        self.setWindowTitle(f"{__app_name__} v{__version__} — CoolLED1248 Windows Controller")
        self.resize(1120, 820)

        self.controller = CoolLedController()
        self.preset_store = PresetStore()
        self._tasks: set[asyncio.Task] = set()

        self.controller.transport.on_connection_changed = self._on_connection_changed
        self.controller.transport.on_packet_logged = self._on_packet_logged
        self.controller.transport.on_progress = self._on_transfer_progress

        self._build_ui()
        self._wire_signals()

        if demo_mode:
            self._schedule(self._connect_simulator())

    def _schedule(self, coro) -> asyncio.Task:
        """Launch an async coroutine safely on the active qasync/asyncio loop."""
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setSpacing(10)
        root.setContentsMargins(12, 12, 12, 12)

        # --- Top Header & Quick Controls Bar ---
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(14, 10, 14, 10)

        title = QLabel("COOLLED STUDIO")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #00e5ff; letter-spacing: 1px;")
        subtitle = QLabel("CoolLED1248 / X / M / U / UX")
        subtitle.setObjectName("MutedLabel")

        self.status_pill = QLabel("DISCONNECTED")
        self.status_pill.setObjectName("StatusPillDisconnected")

        self.quick_power_btn = QPushButton("Power ON")
        self.quick_power_btn.setCheckable(True)
        self.quick_power_btn.setChecked(True)
        self.quick_power_btn.clicked.connect(self._on_quick_power)

        self.quick_bright_slider = QSlider(Qt.Orientation.Horizontal)
        self.quick_bright_slider.setRange(0, 255)
        self.quick_bright_slider.setValue(180)
        self.quick_bright_slider.setFixedWidth(120)
        self.quick_bright_slider.valueChanged.connect(self._on_quick_bright_preview)
        self.quick_bright_slider.sliderReleased.connect(self._on_quick_bright_commit)

        self.quantize_chk = QCheckBox("Hardware Color Preview")
        self.quantize_chk.setChecked(True)
        self.quantize_chk.stateChanged.connect(
            lambda: self.led_preview.set_quantize_preview(self.quantize_chk.isChecked())
        )

        top_layout.addWidget(title)
        top_layout.addWidget(subtitle)
        top_layout.addSpacing(12)
        top_layout.addWidget(self.status_pill)
        top_layout.addStretch()
        top_layout.addWidget(self.quantize_chk)
        top_layout.addSpacing(8)
        top_layout.addWidget(QLabel("Bright:"))
        top_layout.addWidget(self.quick_bright_slider)
        top_layout.addWidget(self.quick_power_btn)
        root.addWidget(top_bar)

        # --- Persistent Live LED Matrix Preview Card ---
        preview_card = QFrame()
        preview_card.setObjectName("PreviewCard")
        pv_layout = QVBoxLayout(preview_card)
        pv_layout.setContentsMargins(10, 8, 10, 8)
        pv_layout.setSpacing(4)

        pv_header = QHBoxLayout()
        self.preview_info_lbl = QLabel("Live LED Matrix Simulator — 64 x 16 | CoolLEDX / RGB 3-Plane")
        self.preview_info_lbl.setObjectName("MutedLabel")
        pv_header.addWidget(self.preview_info_lbl)
        pv_header.addStretch()
        pv_layout.addLayout(pv_header)

        self.led_preview = LedMatrixPreview(
            self.controller.config.width, self.controller.config.height
        )
        pv_layout.addWidget(self.led_preview)
        root.addWidget(preview_card)

        # --- Main Tabbed Workspace ---
        self.tabs = QTabWidget()
        self.connect_tab = ConnectTab()
        self.gallery_tab = GalleryTab(self.controller.config.width, self.controller.config.height)
        self.text_tab = TextTab(self.controller.config.width, self.controller.config.height)
        self.media_tab = MediaTab(self.controller.config.width, self.controller.config.height)
        self.canvas_tab = CanvasTab(self.controller.config.width, self.controller.config.height)
        self.widgets_tab = WidgetsTab(self.controller.config.width, self.controller.config.height)
        self.presets_tab = PresetsAndControlsTab(self.preset_store)

        self.tabs.addTab(self.connect_tab, "1. Connect")
        self.tabs.addTab(self.gallery_tab, "2. Gallery")
        self.tabs.addTab(self.text_tab, "3. Text Studio")
        self.tabs.addTab(self.media_tab, "4. Media / .jt")
        self.tabs.addTab(self.canvas_tab, "5. Pixel Canvas")
        self.tabs.addTab(self.widgets_tab, "6. PC Widgets")
        self.tabs.addTab(self.presets_tab, "7. Presets && Controls")
        root.addWidget(self.tabs, 1)

        # --- Bottom Status & Transfer Progress Bar ---
        footer = QHBoxLayout()
        self.status_lbl = QLabel("Ready — Connect a CoolLED1248 sign or launch the Virtual Simulator.")
        self.status_lbl.setObjectName("MutedLabel")
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(220)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        footer.addWidget(self.status_lbl, 1)
        footer.addWidget(self.progress_bar)
        root.addLayout(footer)

    def _wire_signals(self) -> None:
        # Connect tab
        self.connect_tab.scan_requested.connect(
            lambda timeout, show_all: self._schedule(self._run_scan(timeout, show_all))
        )
        self.connect_tab.connect_requested.connect(
            lambda dev: self._schedule(self._connect_device(dev))
        )
        self.connect_tab.disconnect_requested.connect(
            lambda: self._schedule(self._disconnect_device())
        )
        self.connect_tab.simulator_requested.connect(
            lambda: self._schedule(self._connect_simulator())
        )
        self.connect_tab.config_changed.connect(self._on_panel_config_changed)

        # Premade Gallery tab
        self.gallery_tab.preview_anim_updated.connect(self.led_preview.set_animation)
        self.gallery_tab.send_anim_requested.connect(
            lambda frames, delay: self._schedule(self._send_anim_safe(frames, delay))
        )
        self.gallery_tab.open_in_canvas_requested.connect(self._open_frames_in_canvas)

        # Text tab
        self.text_tab.preview_updated.connect(self.led_preview.set_image)
        self.text_tab.send_requested.connect(
            lambda img, mode, speed, tlen: self._schedule(
                self._send_image_safe(img, mode, speed, as_text_length=tlen)
            )
        )
        self.text_tab.save_preset_requested.connect(self._on_save_text_preset)

        # Media tab
        self.media_tab.preview_image_updated.connect(self.led_preview.set_image)
        self.media_tab.preview_anim_updated.connect(self.led_preview.set_animation)
        self.media_tab.send_image_requested.connect(
            lambda img, mode, speed: self._schedule(self._send_image_safe(img, mode, speed))
        )
        self.media_tab.send_anim_requested.connect(
            lambda frames, delay: self._schedule(self._send_anim_safe(frames, delay))
        )
        self.media_tab.open_in_canvas_requested.connect(self._open_frames_in_canvas)

        # Canvas tab
        self.canvas_tab.preview_image_updated.connect(self.led_preview.set_image)
        self.canvas_tab.preview_anim_updated.connect(self.led_preview.set_animation)
        self.canvas_tab.send_image_requested.connect(
            lambda img, mode, speed: self._schedule(self._send_image_safe(img, mode, speed))
        )
        self.canvas_tab.send_anim_requested.connect(
            lambda frames, delay: self._schedule(self._send_anim_safe(frames, delay))
        )

        # Live PC Widgets tab
        self.widgets_tab.preview_updated.connect(self.led_preview.set_image)
        self.widgets_tab.send_frame_requested.connect(
            lambda img, mode, speed: self._schedule(
                self._send_image_safe(img, mode, speed, quiet_if_disconnected=True)
            )
        )

        # Presets & Controls tab
        self.presets_tab.apply_preset_requested.connect(self._on_apply_preset)
        self.presets_tab.power_requested.connect(
            lambda on: self._schedule(self._set_power_safe(on))
        )
        self.presets_tab.brightness_requested.connect(
            lambda val: self._schedule(self._set_brightness_safe(val))
        )
        self.presets_tab.mirror_requested.connect(
            lambda m: self._schedule(self._set_mirror_safe(m))
        )
        self.presets_tab.sync_rtc_requested.connect(
            lambda: self._schedule(self._sync_rtc_safe())
        )

        # Trigger initial text preview in the simulator header
        self.text_tab.refresh_preview()

    def _update_preview_header(self) -> None:
        cfg = self.controller.config
        self.preview_info_lbl.setText(
            f"Live LED Matrix Simulator — {cfg.width} x {cfg.height} | "
            f"{cfg.family.display_name} | {cfg.color_mode.display_name}"
        )

    def _on_panel_config_changed(
        self,
        width: int,
        height: int,
        family: DeviceFamily | str,
        color_mode: ColorMode | str,
    ) -> None:
        from ..protocol.device_type import coerce_color_mode, coerce_device_family

        fam = coerce_device_family(family)
        cm = coerce_color_mode(color_mode)

        cfg = self.controller.config
        cfg.width = width
        cfg.height = height
        cfg.family = fam
        cfg.color_mode = cm

        self.led_preview.set_panel_size(width, height)
        self.led_preview.set_color_mode(cm)
        self.gallery_tab.set_panel_size(width, height)
        self.text_tab.set_panel_size(width, height)
        self.media_tab.set_panel_size(width, height)
        self.canvas_tab.set_panel_size(width, height)
        self.widgets_tab.set_panel_size(width, height)
        self._update_preview_header()

    def _on_connection_changed(self, connected: bool, message: str) -> None:
        self.connect_tab.set_connected_state(connected)
        self.status_lbl.setText(message)
        if connected:
            dev = self.controller.transport.device
            badge = f"SIMULATOR: {dev.name}" if (dev and dev.is_simulator) else f"CONNECTED: {dev.name if dev else ''}"
            self.status_pill.setText(badge)
            self.status_pill.setObjectName("StatusPillConnected")
        else:
            self.status_pill.setText("DISCONNECTED")
            self.status_pill.setObjectName("StatusPillDisconnected")
            self.widgets_tab.stop_streaming()
            self.presets_tab.stop_playlist()
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

    def _on_packet_logged(self, entry: PacketLogEntry) -> None:
        self.presets_tab.append_packet_log(entry)

    def _on_transfer_progress(self, sent: int, total: int) -> None:
        if total <= 1:
            self.progress_bar.setVisible(False)
            return
        self.progress_bar.setVisible(True)
        pct = int(round(100 * sent / total))
        self.progress_bar.setValue(pct)
        if sent >= total:
            self.progress_bar.setVisible(False)

    async def _run_scan(self, timeout: float, include_all: bool) -> None:
        try:
            devices = await scan_ble_devices(timeout=timeout, include_all=include_all)
            self.connect_tab.set_scan_results(devices)
            coolled_n = sum(1 for d in devices if d.is_known_coolled)
            self.status_lbl.setText(
                f"BLE scan finished — {coolled_n} CoolLED sign(s), {len(devices)} total BLE device(s)."
            )
        except Exception as exc:
            logger.exception("BLE scan failed")
            self.connect_tab.set_scan_results([], error=str(exc))
            self.status_lbl.setText(f"BLE scan failed: {exc}")

    async def _connect_device(self, device: DiscoveredDevice) -> None:
        self.status_lbl.setText(f"Connecting to {device.name} [{device.address}]...")
        try:
            apply_auto = not self.connect_tab.is_manual_lock_enabled()
            await self.controller.connect(device, apply_detected_config=apply_auto)
            cfg = self.controller.config
            self.connect_tab.sync_config_controls(cfg.width, cfg.height, cfg.family, cfg.color_mode)
            self._on_panel_config_changed(cfg.width, cfg.height, cfg.family, cfg.color_mode)
        except Exception as exc:
            logger.exception("BLE connect failed")
            self.status_lbl.setText(f"Connection failed: {exc}")
            QMessageBox.warning(self, "Connection Error", f"Could not connect to {device.name}:\n{exc}")

    async def _connect_simulator(self) -> None:
        cfg = self.controller.config
        sim = make_simulator_device(
            width=cfg.width,
            height=cfg.height,
            family=cfg.family,
            color_mode=cfg.color_mode,
        )
        await self.controller.connect(sim, apply_detected_config=False)
        self._update_preview_header()

    async def _disconnect_device(self) -> None:
        await self.controller.disconnect()

    def _require_connection(self, quiet: bool = False) -> bool:
        if self.controller.is_connected:
            return True
        if not quiet:
            QMessageBox.information(
                self,
                "Not Connected",
                "Please connect to your CoolLED1248 display (or click 'Connect Virtual Simulator') on the Connect tab first.",
            )
        return False

    async def _send_image_safe(
        self,
        image: Image.Image,
        mode: int,
        speed: int,
        as_text_length: int | None = None,
        quiet_if_disconnected: bool = False,
    ) -> None:
        if not self._require_connection(quiet=quiet_if_disconnected):
            return
        try:
            self.status_lbl.setText("Uploading frame to LED display...")
            await self.controller.send_image(
                image,
                mode=mode,
                speed=speed,
                as_text_length=as_text_length,
            )
            self.status_lbl.setText("Uploaded to LED display.")
        except Exception as exc:
            logger.exception("Upload failed")
            self.status_lbl.setText(f"Upload failed: {exc}")
            if not quiet_if_disconnected:
                QMessageBox.warning(self, "Upload Error", str(exc))

    async def _send_anim_safe(self, frames: list[Image.Image], delay_ms: int) -> None:
        if not self._require_connection():
            return
        try:
            self.status_lbl.setText(f"Uploading {len(frames)}-frame animation...")
            await self.controller.send_animation(frames, delay_ms=delay_ms)
            self.status_lbl.setText(f"Uploaded {len(frames)}-frame animation.")
        except Exception as exc:
            logger.exception("Animation upload failed")
            self.status_lbl.setText(f"Animation upload failed: {exc}")
            QMessageBox.warning(self, "Animation Upload Error", str(exc))

    def _on_quick_power(self, checked: bool) -> None:
        self.quick_power_btn.setText("Power ON" if checked else "Power OFF")
        self.led_preview.set_power(checked)
        if self.controller.is_connected:
            self._schedule(self._set_power_safe(checked))

    def _on_quick_bright_preview(self, value: int) -> None:
        self.led_preview.set_brightness(value)

    def _on_quick_bright_commit(self) -> None:
        value = self.quick_bright_slider.value()
        if self.controller.is_connected:
            self._schedule(self._set_brightness_safe(value))

    async def _set_power_safe(self, on: bool) -> None:
        self.led_preview.set_power(on)
        self.quick_power_btn.blockSignals(True)
        self.quick_power_btn.setChecked(on)
        self.quick_power_btn.setText("Power ON" if on else "Power OFF")
        self.quick_power_btn.blockSignals(False)
        if not self._require_connection():
            return
        try:
            await self.controller.set_power(on)
            self.status_lbl.setText(f"Display turned {'ON' if on else 'OFF'}.")
        except Exception as exc:
            self.status_lbl.setText(f"Power command error: {exc}")

    async def _set_brightness_safe(self, value: int) -> None:
        self.led_preview.set_brightness(value)
        self.quick_bright_slider.blockSignals(True)
        self.quick_bright_slider.setValue(value)
        self.quick_bright_slider.blockSignals(False)
        if not self._require_connection():
            return
        try:
            await self.controller.set_brightness(value)
            self.status_lbl.setText(f"Brightness set to {value}.")
        except Exception as exc:
            self.status_lbl.setText(f"Brightness command error: {exc}")

    async def _set_mirror_safe(self, mirrored: bool) -> None:
        self.led_preview.set_mirrored(mirrored)
        if not self._require_connection():
            return
        try:
            await self.controller.set_mirror(mirrored)
            self.status_lbl.setText(f"Mirror/flip {'enabled' if mirrored else 'disabled'}.")
        except Exception as exc:
            self.status_lbl.setText(f"Mirror command error: {exc}")

    async def _sync_rtc_safe(self) -> None:
        if not self._require_connection():
            return
        try:
            await self.controller.sync_clock_rtc()
            self.status_lbl.setText("Hardware RTC clock synchronized.")
        except Exception as exc:
            self.status_lbl.setText(f"RTC sync error: {exc}")

    def _open_frames_in_canvas(self, frames: list[Image.Image], delay_ms: int) -> None:
        self.canvas_tab.load_frames(frames, delay_ms)
        self.tabs.setCurrentWidget(self.canvas_tab)

    def _on_save_text_preset(self, name: str, payload: dict) -> None:
        self.preset_store.add_preset(name=name, kind="text", payload=payload, duration_s=8)
        self.presets_tab.refresh_presets()
        self.status_lbl.setText(f"Saved preset '{name}'.")

    def _on_apply_preset(self, preset: LedPreset, send_now: bool) -> None:
        if preset.kind == "text":
            self.text_tab.load_payload(preset.payload)
            if send_now:
                cfg = self.controller.config
                mode = int(preset.payload.get("mode", MODE_SCROLL_LEFT))
                speed = int(preset.payload.get("speed", 180))
                img = render_text_banner(
                    text=str(preset.payload.get("text", "")),
                    panel_width=cfg.width,
                    panel_height=cfg.height,
                    font_size=int(preset.payload.get("font_size", max(8, cfg.height - 2))),
                    color=str(preset.payload.get("color", "#00FFFF")),
                    bg_color=str(preset.payload.get("bg_color", "#000000")),
                    rainbow=bool(preset.payload.get("rainbow", False)),
                    allow_scroll_overflow=(mode != 1),
                )
                self.led_preview.set_image(img, mode, speed)
                self._schedule(
                    self._send_image_safe(
                        img,
                        mode,
                        speed,
                        as_text_length=max(1, len(str(preset.payload.get("text", "")))),
                    )
                )
            else:
                self.tabs.setCurrentWidget(self.text_tab)

    def closeEvent(self, event) -> None:
        self.widgets_tab.stop_streaming()
        self.presets_tab.stop_playlist()
        if self.controller.is_connected:
            self._schedule(self.controller.disconnect())
        super().closeEvent(event)
