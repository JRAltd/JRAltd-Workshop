"""Live PC Widgets tab: Clock, CPU/RAM/GPU telemetry, Network rate, and Custom Alerts."""

from __future__ import annotations

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...protocol.constants import MODE_STATIC
from ...services.system_metrics import SystemMetricsCollector, render_widget_frame


class WidgetsTab(QWidget):
    """Stream live PC telemetry (clock, CPU, RAM, GPU, network, alerts) to the LED sign."""

    preview_updated = Signal(object, int, int)
    send_frame_requested = Signal(object, int, int)

    def __init__(self, panel_width: int = 64, panel_height: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._panel_width = panel_width
        self._panel_height = panel_height
        self._collector = SystemMetricsCollector()
        self._accent_hex = "#00FFFF"
        self._live_streaming = False
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_tick)

    def set_panel_size(self, width: int, height: int) -> None:
        self._panel_width = width
        self._panel_height = height
        self._render_once(send=False)

    def stop_streaming(self) -> None:
        self._live_streaming = False
        self._timer.stop()
        self.stream_btn.setText("Start Live Streaming to Panel")
        self.stream_btn.setObjectName("PrimaryButton")
        self.stream_btn.style().unpolish(self.stream_btn)
        self.stream_btn.style().polish(self.stream_btn)
        self.live_lbl.setText("Live streaming stopped.")

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(14, 14, 14, 14)

        cfg_group = QGroupBox("Live PC Widget Configuration")
        form = QFormLayout(cfg_group)

        self.widget_combo = QComboBox()
        self.widget_combo.addItem("Digital Clock", "clock")
        self.widget_combo.addItem("CPU + RAM Live Gauges", "cpu_ram")
        self.widget_combo.addItem("NVIDIA GPU Load & Temp", "gpu")
        self.widget_combo.addItem("Network Download / Upload (Mbps)", "network")
        self.widget_combo.addItem("Custom Alert / Notification Box", "alert")
        self.widget_combo.currentIndexChanged.connect(lambda: self._render_once(send=False))
        form.addRow("Widget Mode:", self.widget_combo)

        opts_row = QHBoxLayout()
        self.clock_24h_chk = QCheckBox("24-Hour Clock")
        self.clock_24h_chk.stateChanged.connect(lambda: self._render_once(send=False))
        self.clock_sec_chk = QCheckBox("Show Seconds")
        self.clock_sec_chk.setChecked(True)
        self.clock_sec_chk.stateChanged.connect(lambda: self._render_once(send=False))
        self.accent_btn = QPushButton("Accent Color")
        self.accent_btn.clicked.connect(self._pick_accent)
        self._style_accent_btn()

        opts_row.addWidget(self.clock_24h_chk)
        opts_row.addWidget(self.clock_sec_chk)
        opts_row.addWidget(self.accent_btn)
        opts_row.addStretch()
        form.addRow("Display Options:", opts_row)

        self.alert_edit = QLineEdit("BUILD PASSED!")
        self.alert_edit.setPlaceholderText("Short alert banner text...")
        self.alert_edit.textChanged.connect(lambda: self._render_once(send=False))
        form.addRow("Notification Text:", self.alert_edit)

        interval_row = QHBoxLayout()
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(2, 60)
        self.interval_spin.setValue(5)
        self.interval_spin.setSuffix(" sec")
        interval_lbl = QLabel("Tip: 3–10 seconds is ideal for smooth BLE updates without flooding.")
        interval_lbl.setObjectName("MutedLabel")
        interval_row.addWidget(self.interval_spin)
        interval_row.addWidget(interval_lbl, 1)
        form.addRow("BLE Refresh Interval:", interval_row)

        layout.addWidget(cfg_group)

        # Telemetry readout card
        stats_group = QGroupBox("Current PC Telemetry Snapshot")
        stats_layout = QVBoxLayout(stats_group)
        self.telemetry_lbl = QLabel("Click Preview or Start Live Streaming to sample PC metrics.")
        self.telemetry_lbl.setWordWrap(True)
        stats_layout.addWidget(self.telemetry_lbl)
        layout.addWidget(stats_group)

        # Buttons
        btn_row = QHBoxLayout()
        self.stream_btn = QPushButton("Start Live Streaming to Panel")
        self.stream_btn.setObjectName("PrimaryButton")
        self.stream_btn.setFixedHeight(38)
        self.stream_btn.clicked.connect(self._toggle_streaming)

        self.push_once_btn = QPushButton("Push Snapshot Now")
        self.push_once_btn.setFixedHeight(38)
        self.push_once_btn.clicked.connect(lambda: self._render_once(send=True))

        self.preview_btn = QPushButton("Refresh Preview")
        self.preview_btn.setFixedHeight(38)
        self.preview_btn.clicked.connect(lambda: self._render_once(send=False))

        self.live_lbl = QLabel("Idle")
        self.live_lbl.setObjectName("MutedLabel")

        btn_row.addWidget(self.stream_btn)
        btn_row.addWidget(self.push_once_btn)
        btn_row.addWidget(self.preview_btn)
        btn_row.addSpacing(10)
        btn_row.addWidget(self.live_lbl, 1)
        layout.addLayout(btn_row)
        layout.addStretch()

    def _style_accent_btn(self) -> None:
        self.accent_btn.setStyleSheet(
            f"QPushButton {{ border-left: 14px solid {self._accent_hex}; padding-left: 10px; }}"
        )

    def _pick_accent(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._accent_hex), self, "Select Widget Accent Color")
        if chosen.isValid():
            self._accent_hex = chosen.name().upper()
            self._style_accent_btn()
            self._render_once(send=False)

    def _toggle_streaming(self) -> None:
        if self._live_streaming:
            self.stop_streaming()
            return
        self._live_streaming = True
        self.stream_btn.setText("Stop Live Streaming")
        self.stream_btn.setObjectName("DangerButton")
        self.stream_btn.style().unpolish(self.stream_btn)
        self.stream_btn.style().polish(self.stream_btn)
        self._render_once(send=True)
        self._timer.start(self.interval_spin.value() * 1000)

    def _on_tick(self) -> None:
        if not self._live_streaming:
            return
        self._timer.setInterval(self.interval_spin.value() * 1000)
        self._render_once(send=True)

    def _render_once(self, send: bool) -> None:
        snap = self._collector.sample()
        gpu_txt = f"{snap.gpu_percent:.0f}% ({snap.gpu_temp_c:.0f}C)" if snap.gpu_percent is not None else "N/A"
        self.telemetry_lbl.setText(
            f"Time: {snap.timestamp.strftime('%H:%M:%S')}   |   "
            f"CPU: {snap.cpu_percent:.1f}%   |   "
            f"RAM: {snap.ram_percent:.1f}% ({snap.ram_used_gb:.1f}/{snap.ram_total_gb:.1f} GB)   |   "
            f"GPU: {gpu_txt}   |   "
            f"Net: ↓{snap.net_down_mbps:.2f} / ↑{snap.net_up_mbps:.2f} Mbps"
        )
        q = QColor(self._accent_hex)
        img = render_widget_frame(
            widget_type=str(self.widget_combo.currentData() or "clock"),
            panel_width=self._panel_width,
            panel_height=self._panel_height,
            snapshot=snap,
            use_24h=self.clock_24h_chk.isChecked(),
            show_seconds=self.clock_sec_chk.isChecked(),
            accent_rgb=(q.red(), q.green(), q.blue()),
            notification_text=self.alert_edit.text(),
        )
        self.preview_updated.emit(img, MODE_STATIC, 120)
        if send:
            self.live_lbl.setText(f"Last pushed at {snap.timestamp.strftime('%H:%M:%S')}")
            self.send_frame_requested.emit(img, MODE_STATIC, 120)
