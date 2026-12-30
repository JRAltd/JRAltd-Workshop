"""Saved Presets, Sequential Playlist Runner, Hardware Controls, and BLE Packet Log tab."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ...ble.connection import PacketLogEntry
from ...services.presets import LedPreset, PresetStore


class PresetsAndControlsTab(QWidget):
    """Manage saved presets, run rotating playlists, tweak panel hardware, and inspect BLE logs."""

    apply_preset_requested = Signal(object, bool)  # LedPreset, send_immediately
    power_requested = Signal(bool)
    brightness_requested = Signal(int)
    mirror_requested = Signal(bool)
    sync_rtc_requested = Signal()

    def __init__(self, store: PresetStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._playlist_running = False
        self._playlist_idx = 0
        self._playlist_timer = QTimer(self)
        self._playlist_timer.timeout.connect(self._advance_playlist)
        self._build_ui()
        self.refresh_presets()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(14, 14, 14, 14)

        top_row = QHBoxLayout()

        # Presets & Playlist panel
        presets_group = QGroupBox("Saved Presets && Auto-Rotating Playlist")
        p_layout = QVBoxLayout(presets_group)

        self.preset_list = QListWidget()
        self.preset_list.doubleClicked.connect(self._on_send_selected)
        p_layout.addWidget(self.preset_list, 1)

        p_btns = QHBoxLayout()
        send_btn = QPushButton("Send Selected")
        send_btn.setObjectName("PrimaryButton")
        send_btn.clicked.connect(self._on_send_selected)

        load_btn = QPushButton("Load into Editor")
        load_btn.clicked.connect(self._on_load_selected)

        self.playlist_btn = QPushButton("Start Playlist Loop")
        self.playlist_btn.setObjectName("AccentButton")
        self.playlist_btn.clicked.connect(self._toggle_playlist)

        del_btn = QPushButton("Delete")
        del_btn.setObjectName("DangerButton")
        del_btn.clicked.connect(self._on_delete_selected)

        p_btns.addWidget(send_btn)
        p_btns.addWidget(load_btn)
        p_btns.addWidget(self.playlist_btn)
        p_btns.addWidget(del_btn)
        p_layout.addLayout(p_btns)

        self.playlist_status = QLabel("Playlist stopped.")
        self.playlist_status.setObjectName("MutedLabel")
        p_layout.addWidget(self.playlist_status)

        top_row.addWidget(presets_group, 3)

        # Hardware Controls panel
        hw_group = QGroupBox("Display Hardware Controls")
        hw_layout = QVBoxLayout(hw_group)

        power_row = QHBoxLayout()
        on_btn = QPushButton("Display ON")
        on_btn.setObjectName("PrimaryButton")
        on_btn.clicked.connect(lambda: self.power_requested.emit(True))
        off_btn = QPushButton("Display OFF")
        off_btn.setObjectName("DangerButton")
        off_btn.clicked.connect(lambda: self.power_requested.emit(False))
        power_row.addWidget(on_btn)
        power_row.addWidget(off_btn)
        hw_layout.addLayout(power_row)

        hw_layout.addWidget(QLabel("Hardware Brightness (0 – 255):"))
        br_row = QHBoxLayout()
        self.brightness_slider = QSlider(Qt.Orientation.Horizontal)
        self.brightness_slider.setRange(0, 255)
        self.brightness_slider.setValue(180)
        self.brightness_slider.sliderReleased.connect(
            lambda: self.brightness_requested.emit(self.brightness_slider.value())
        )
        self.brightness_val = QLabel("180")
        self.brightness_val.setFixedWidth(34)
        self.brightness_slider.valueChanged.connect(lambda v: self.brightness_val.setText(str(v)))
        apply_br_btn = QPushButton("Apply")
        apply_br_btn.clicked.connect(
            lambda: self.brightness_requested.emit(self.brightness_slider.value())
        )
        br_row.addWidget(self.brightness_slider, 1)
        br_row.addWidget(self.brightness_val)
        br_row.addWidget(apply_br_btn)
        hw_layout.addLayout(br_row)

        self.mirror_btn = QPushButton("Flip / Mirror Display: OFF")
        self.mirror_btn.setCheckable(True)
        self.mirror_btn.toggled.connect(self._on_mirror_toggled)
        hw_layout.addWidget(self.mirror_btn)

        rtc_btn = QPushButton("Sync Hardware Clock (CoolLEDUX)")
        rtc_btn.clicked.connect(self.sync_rtc_requested.emit)
        hw_layout.addWidget(rtc_btn)
        hw_layout.addStretch()

        top_row.addWidget(hw_group, 2)
        layout.addLayout(top_row, 2)

        # BLE Packet Diagnostic Log
        log_group = QGroupBox("BLE Wire Protocol Inspector (TX / RX Log)")
        log_layout = QVBoxLayout(log_group)
        self.packet_log = QPlainTextEdit()
        self.packet_log.setReadOnly(True)
        self.packet_log.setMaximumBlockCount(400)
        self.packet_log.setStyleSheet(
            "QPlainTextEdit { font-family: Consolas, 'DejaVu Sans Mono', monospace; font-size: 11px; }"
        )
        log_layout.addWidget(self.packet_log)

        clear_row = QHBoxLayout()
        clear_row.addStretch()
        clear_btn = QPushButton("Clear Packet Log")
        clear_btn.clicked.connect(self.packet_log.clear)
        clear_row.addWidget(clear_btn)
        log_layout.addLayout(clear_row)

        layout.addWidget(log_group, 1)

    def refresh_presets(self) -> None:
        self.preset_list.clear()
        for preset in self._store.presets:
            item = QListWidgetItem(
                f"{preset.name}   [{preset.kind.upper()} • {preset.duration_s}s]"
            )
            item.setData(Qt.ItemDataRole.UserRole, preset)
            self.preset_list.addItem(item)
        if self._store.presets:
            self.preset_list.setCurrentRow(0)

    def append_packet_log(self, entry: PacketLogEntry) -> None:
        line = f"[{entry.timestamp}] {entry.direction} ({entry.length:3d}B) {entry.note:22s} | {entry.hex_preview}"
        self.packet_log.appendPlainText(line)

    def stop_playlist(self) -> None:
        self._playlist_running = False
        self._playlist_timer.stop()
        self.playlist_btn.setText("Start Playlist Loop")
        self.playlist_status.setText("Playlist stopped.")

    def _selected_preset(self) -> LedPreset | None:
        item = self.preset_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_send_selected(self) -> None:
        preset = self._selected_preset()
        if preset is not None:
            self.apply_preset_requested.emit(preset, True)

    def _on_load_selected(self) -> None:
        preset = self._selected_preset()
        if preset is not None:
            self.apply_preset_requested.emit(preset, False)

    def _on_delete_selected(self) -> None:
        preset = self._selected_preset()
        if preset is not None:
            self._store.delete_preset(preset.id)
            self.refresh_presets()

    def _toggle_playlist(self) -> None:
        if self._playlist_running:
            self.stop_playlist()
            return
        if not self._store.presets:
            return
        self._playlist_running = True
        self._playlist_idx = 0
        self.playlist_btn.setText("Stop Playlist Loop")
        self._advance_playlist()

    def _advance_playlist(self) -> None:
        if not self._playlist_running or not self._store.presets:
            self.stop_playlist()
            return
        preset = self._store.presets[self._playlist_idx % len(self._store.presets)]
        self._playlist_idx = (self._playlist_idx + 1) % len(self._store.presets)
        self.playlist_status.setText(f"Playing preset: {preset.name} ({preset.duration_s}s)")
        self.apply_preset_requested.emit(preset, True)
        self._playlist_timer.start(max(2, preset.duration_s) * 1000)

    def _on_mirror_toggled(self, checked: bool) -> None:
        self.mirror_btn.setText(f"Flip / Mirror Display: {'ON' if checked else 'OFF'}")
        self.mirror_requested.emit(checked)
