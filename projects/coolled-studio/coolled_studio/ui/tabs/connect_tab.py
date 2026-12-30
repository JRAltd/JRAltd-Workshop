"""Bluetooth Scanner, Device Configuration, and Virtual Simulator tab."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...ble.scanner import DiscoveredDevice
from ...protocol.constants import PANEL_SIZE_PRESETS
from ...protocol.device_type import ColorMode, DeviceFamily


class ConnectTab(QWidget):
    """BLE device scanner, protocol/dimension configuration, and simulator launcher."""

    scan_requested = Signal(float, bool)  # timeout_s, include_all
    connect_requested = Signal(object)    # DiscoveredDevice
    disconnect_requested = Signal()
    simulator_requested = Signal()
    config_changed = Signal(int, int, object, object)  # width, height, family, color_mode

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._devices: list[DiscoveredDevice] = []
        self._updating_controls = False
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(14, 14, 14, 14)

        # Scanner controls
        scan_group = QGroupBox("Bluetooth Low Energy (BLE) Discovery")
        scan_layout = QVBoxLayout(scan_group)

        toolbar = QHBoxLayout()
        self.scan_btn = QPushButton("Scan for LED Displays")
        self.scan_btn.setObjectName("PrimaryButton")
        self.scan_btn.clicked.connect(self._on_scan_clicked)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(2, 20)
        self.timeout_spin.setValue(5)
        self.timeout_spin.setSuffix(" s")

        self.show_all_chk = QCheckBox("Show all BLE devices (diagnostic)")
        self.sim_btn = QPushButton("Connect Virtual Simulator")
        self.sim_btn.setObjectName("AccentButton")
        self.sim_btn.clicked.connect(self.simulator_requested.emit)

        toolbar.addWidget(self.scan_btn)
        toolbar.addWidget(QLabel("Scan:"))
        toolbar.addWidget(self.timeout_spin)
        toolbar.addWidget(self.show_all_chk)
        toolbar.addStretch()
        toolbar.addWidget(self.sim_btn)
        scan_layout.addLayout(toolbar)

        # Discovered devices table
        self.device_table = QTableWidget(0, 6)
        self.device_table.setHorizontalHeaderLabels(
            ["Device Name", "MAC Address", "RSSI", "Protocol Family", "Detected Size", "Raw Mfr Data"]
        )
        self.device_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.device_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.device_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.device_table.setAlternatingRowColors(True)
        header = self.device_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.device_table.doubleClicked.connect(self._on_connect_clicked)
        scan_layout.addWidget(self.device_table)

        action_row = QHBoxLayout()
        self.connect_btn = QPushButton("Connect Selected")
        self.connect_btn.setObjectName("PrimaryButton")
        self.connect_btn.clicked.connect(self._on_connect_clicked)
        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.setObjectName("DangerButton")
        self.disconnect_btn.setEnabled(False)
        self.disconnect_btn.clicked.connect(self.disconnect_requested.emit)
        self.scan_status = QLabel("Tip: Power on your CoolLED1248 sign and close the phone app so it can advertise.")
        self.scan_status.setObjectName("MutedLabel")

        action_row.addWidget(self.connect_btn)
        action_row.addWidget(self.disconnect_btn)
        action_row.addSpacing(12)
        action_row.addWidget(self.scan_status, 1)
        scan_layout.addLayout(action_row)
        layout.addWidget(scan_group, 2)

        # Panel & Protocol configuration group
        cfg_group = QGroupBox("Panel Geometry && Protocol Settings (Auto-Detected / Overridable)")
        cfg_layout = QFormLayout(cfg_group)

        preset_row = QHBoxLayout()
        self.size_preset_combo = QComboBox()
        for label, w, h in PANEL_SIZE_PRESETS:
            self.size_preset_combo.addItem(label, (w, h))
        self.size_preset_combo.currentIndexChanged.connect(self._on_size_preset_changed)

        self.width_spin = QSpinBox()
        self.width_spin.setRange(16, 256)
        self.width_spin.setValue(64)
        self.width_spin.setPrefix("W: ")
        self.width_spin.valueChanged.connect(self._emit_config)

        self.height_spin = QSpinBox()
        self.height_spin.setRange(8, 64)
        self.height_spin.setValue(16)
        self.height_spin.setPrefix("H: ")
        self.height_spin.valueChanged.connect(self._emit_config)

        preset_row.addWidget(self.size_preset_combo, 2)
        preset_row.addWidget(self.width_spin)
        preset_row.addWidget(self.height_spin)
        cfg_layout.addRow("Matrix Size:", preset_row)

        proto_row = QHBoxLayout()
        self.family_combo = QComboBox()
        for fam in DeviceFamily:
            self.family_combo.addItem(fam.display_name, fam)
        self.family_combo.currentIndexChanged.connect(self._emit_config)

        self.color_combo = QComboBox()
        for cm in ColorMode:
            self.color_combo.addItem(cm.display_name, cm)
        self.color_combo.currentIndexChanged.connect(self._emit_config)

        proto_row.addWidget(self.family_combo, 1)
        proto_row.addWidget(self.color_combo, 1)
        cfg_layout.addRow("Protocol / Color:", proto_row)

        layout.addWidget(cfg_group, 1)

    def _on_scan_clicked(self) -> None:
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("Scanning...")
        self.scan_status.setText("Scanning nearby Bluetooth LE devices...")
        self.scan_requested.emit(float(self.timeout_spin.value()), self.show_all_chk.isChecked())

    def set_scan_results(self, devices: list[DiscoveredDevice], error: str | None = None) -> None:
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("Scan for LED Displays")
        self._devices = list(devices)
        self.device_table.setRowCount(len(devices))

        for row, dev in enumerate(devices):
            size_str = dev.scan_info.matrix_size if dev.scan_info else "Manual (64x16)"
            items = [
                QTableWidgetItem(dev.name),
                QTableWidgetItem(dev.address),
                QTableWidgetItem(f"{dev.rssi} dBm"),
                QTableWidgetItem(dev.device_family.display_name),
                QTableWidgetItem(size_str),
                QTableWidgetItem(dev.manufacturer_hex),
            ]
            for col, item in enumerate(items):
                if col in (2, 4):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.device_table.setItem(row, col, item)

        if error:
            self.scan_status.setText(f"Scan error: {error}")
        elif devices:
            self.device_table.selectRow(0)
            self.scan_status.setText(f"Found {len(devices)} device(s). Select one and click Connect.")
        else:
            self.scan_status.setText(
                "No CoolLED signs found. Try enabling 'Show all BLE devices' or check Windows Bluetooth."
            )

    def set_connected_state(self, connected: bool) -> None:
        self.disconnect_btn.setEnabled(connected)

    def sync_config_controls(
        self,
        width: int,
        height: int,
        family: DeviceFamily,
        color_mode: ColorMode,
    ) -> None:
        self._updating_controls = True
        try:
            self.width_spin.setValue(width)
            self.height_spin.setValue(height)
            idx_f = self.family_combo.findData(family)
            if idx_f >= 0:
                self.family_combo.setCurrentIndex(idx_f)
            idx_c = self.color_combo.findData(color_mode)
            if idx_c >= 0:
                self.color_combo.setCurrentIndex(idx_c)
        finally:
            self._updating_controls = False

    def _on_size_preset_changed(self) -> None:
        data = self.size_preset_combo.currentData()
        if not data:
            return
        w, h = data
        self._updating_controls = True
        try:
            self.width_spin.setValue(w)
            self.height_spin.setValue(h)
        finally:
            self._updating_controls = False
        self._emit_config()

    def _emit_config(self) -> None:
        if self._updating_controls:
            return
        self.config_changed.emit(
            self.width_spin.value(),
            self.height_spin.value(),
            self.family_combo.currentData(),
            self.color_combo.currentData(),
        )

    def _on_connect_clicked(self) -> None:
        row = self.device_table.currentRow()
        if 0 <= row < len(self._devices):
            self.connect_requested.emit(self._devices[row])
