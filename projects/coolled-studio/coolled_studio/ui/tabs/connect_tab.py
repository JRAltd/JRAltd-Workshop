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
from ...protocol.device_type import (
    ColorMode,
    DeviceFamily,
    coerce_color_mode,
    coerce_device_family,
)


class ConnectTab(QWidget):
    """BLE device scanner, protocol/dimension configuration, and simulator launcher."""

    scan_requested = Signal(float, bool)  # timeout_s, include_all (always fetches all for live filtering)
    connect_requested = Signal(object)    # DiscoveredDevice
    disconnect_requested = Signal()
    simulator_requested = Signal()
    config_changed = Signal(int, int, object, object)  # width, height, DeviceFamily, ColorMode

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._all_devices: list[DiscoveredDevice] = []
        self._visible_devices: list[DiscoveredDevice] = []
        self._updating_controls = False
        self._build_ui()

    def is_manual_lock_enabled(self) -> bool:
        """Return True if the user locked manual panel size & protocol overrides."""
        return self.lock_manual_chk.isChecked()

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
        self.timeout_spin.setValue(6)
        self.timeout_spin.setSuffix(" s")

        self.show_all_chk = QCheckBox("Show all BLE devices (diagnostic)")
        self.show_all_chk.stateChanged.connect(self._refresh_table)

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
        self.size_preset_combo.addItem("Custom Size", None)
        self.size_preset_combo.currentIndexChanged.connect(self._on_size_preset_changed)

        self.width_spin = QSpinBox()
        self.width_spin.setRange(16, 512)
        self.width_spin.setValue(64)
        self.width_spin.setPrefix("W: ")
        self.width_spin.valueChanged.connect(self._on_manual_dims_changed)

        self.height_spin = QSpinBox()
        self.height_spin.setRange(8, 64)
        self.height_spin.setValue(16)
        self.height_spin.setPrefix("H: ")
        self.height_spin.valueChanged.connect(self._on_manual_dims_changed)

        preset_row.addWidget(self.size_preset_combo, 2)
        preset_row.addWidget(self.width_spin)
        preset_row.addWidget(self.height_spin)
        cfg_layout.addRow("Matrix Size:", preset_row)

        proto_row = QHBoxLayout()
        self.family_combo = QComboBox()
        for fam in DeviceFamily:
            self.family_combo.addItem(fam.display_name, fam.value)
        self.family_combo.currentIndexChanged.connect(self._emit_config)

        self.color_combo = QComboBox()
        for cm in ColorMode:
            self.color_combo.addItem(cm.display_name, cm.value)
        self.color_combo.currentIndexChanged.connect(self._emit_config)

        proto_row.addWidget(self.family_combo, 1)
        proto_row.addWidget(self.color_combo, 1)
        cfg_layout.addRow("Protocol / Color:", proto_row)

        self.lock_manual_chk = QCheckBox(
            "Lock manual size && protocol (do not overwrite with BLE auto-detect on connect)"
        )
        cfg_layout.addRow("", self.lock_manual_chk)

        layout.addWidget(cfg_group, 1)

    def _on_scan_clicked(self) -> None:
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("Scanning...")
        self.scan_status.setText("Scanning nearby Bluetooth LE devices...")
        # Always discover all BLE devices under the hood so toggling "Show all" works instantly
        self.scan_requested.emit(float(self.timeout_spin.value()), True)

    def set_scan_results(self, devices: list[DiscoveredDevice], error: str | None = None) -> None:
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("Scan for LED Displays")
        self._all_devices = list(devices)
        self._refresh_table(error=error)

    def _refresh_table(self, _state: int | None = None, error: str | None = None) -> None:
        show_all = self.show_all_chk.isChecked()
        visible = [d for d in self._all_devices if show_all or d.is_known_coolled]
        self._visible_devices = visible
        self.device_table.setRowCount(len(visible))

        for row, dev in enumerate(visible):
            if dev.scan_info:
                size_str = dev.scan_info.matrix_size
            elif dev.is_known_coolled:
                size_str = "Manual"
            else:
                size_str = "-"

            proto_str = dev.device_family.display_name if dev.is_known_coolled else "Other BLE"
            items = [
                QTableWidgetItem(dev.name),
                QTableWidgetItem(dev.address),
                QTableWidgetItem(f"{dev.rssi} dBm"),
                QTableWidgetItem(proto_str),
                QTableWidgetItem(size_str),
                QTableWidgetItem(dev.manufacturer_hex),
            ]
            for col, item in enumerate(items):
                if col in (2, 4):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.device_table.setItem(row, col, item)

        if error:
            self.scan_status.setText(f"Scan error: {error}")
        elif visible:
            self.device_table.selectRow(0)
            coolled_count = sum(1 for d in self._all_devices if d.is_known_coolled)
            self.scan_status.setText(
                f"Showing {len(visible)} device(s) ({coolled_count} CoolLED, {len(self._all_devices)} total BLE). Select one and click Connect."
            )
        elif self._all_devices:
            self.scan_status.setText(
                f"Found {len(self._all_devices)} BLE device(s), none matched CoolLED names — check 'Show all BLE devices' to inspect."
            )
        else:
            self.scan_status.setText(
                "No BLE devices found. Check Windows Bluetooth is ON and close the CoolLED1248 phone app."
            )

    def set_connected_state(self, connected: bool) -> None:
        self.disconnect_btn.setEnabled(connected)

    def _sync_preset_dropdown(self, width: int, height: int) -> None:
        matched_idx = -1
        for i in range(self.size_preset_combo.count()):
            data = self.size_preset_combo.itemData(i)
            if data == (width, height):
                matched_idx = i
                break
        if matched_idx >= 0:
            self.size_preset_combo.setCurrentIndex(matched_idx)
        else:
            self.size_preset_combo.setCurrentIndex(self.size_preset_combo.count() - 1)

    def sync_config_controls(
        self,
        width: int,
        height: int,
        family: DeviceFamily,
        color_mode: ColorMode,
    ) -> None:
        fam = coerce_device_family(family)
        cm = coerce_color_mode(color_mode)
        self._updating_controls = True
        try:
            self.width_spin.setValue(width)
            self.height_spin.setValue(height)
            self._sync_preset_dropdown(width, height)
            idx_f = self.family_combo.findData(fam.value)
            if idx_f >= 0:
                self.family_combo.setCurrentIndex(idx_f)
            idx_c = self.color_combo.findData(cm.value)
            if idx_c >= 0:
                self.color_combo.setCurrentIndex(idx_c)
        finally:
            self._updating_controls = False

    def _on_size_preset_changed(self) -> None:
        if self._updating_controls:
            return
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

    def _on_manual_dims_changed(self) -> None:
        if self._updating_controls:
            return
        self._updating_controls = True
        try:
            self._sync_preset_dropdown(self.width_spin.value(), self.height_spin.value())
        finally:
            self._updating_controls = False
        self._emit_config()

    def _emit_config(self) -> None:
        if self._updating_controls:
            return
        fam = coerce_device_family(self.family_combo.currentData())
        cm = coerce_color_mode(self.color_combo.currentData())
        self.config_changed.emit(
            self.width_spin.value(),
            self.height_spin.value(),
            fam,
            cm,
        )

    def _on_connect_clicked(self) -> None:
        row = self.device_table.currentRow()
        if 0 <= row < len(self._visible_devices):
            self.connect_requested.emit(self._visible_devices[row])
