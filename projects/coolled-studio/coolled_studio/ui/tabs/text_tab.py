"""Scrolling & Static Text Studio tab with inline color tags, rainbow mode, and presets."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...media.converter import HorizontalAlign, VerticalAlign
from ...media.text_renderer import discover_system_fonts, render_text_banner
from ...protocol.constants import DISPLAY_MODES, MODE_SCROLL_LEFT, QUICK_PALETTE


class TextTab(QWidget):
    """Compose styled scrolling/static text with live preview and one-click send."""

    preview_updated = Signal(object, int, int)       # PIL Image, mode, speed
    send_requested = Signal(object, int, int, int)   # PIL Image, mode, speed, text_len
    save_preset_requested = Signal(str, dict)        # preset_name, payload

    def __init__(self, panel_width: int = 64, panel_height: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._panel_width = panel_width
        self._panel_height = panel_height
        self._text_color = "#00FFFF"
        self._bg_color = "#000000"
        self._current_image: Image.Image | None = None
        self._fonts = discover_system_fonts()
        self._build_ui()
        self.refresh_preview()

    def set_panel_size(self, width: int, height: int) -> None:
        self._panel_width = width
        self._panel_height = height
        self.font_size_spin.setValue(max(8, height - 2))
        self.refresh_preview()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(14, 14, 14, 14)

        # Message input group
        msg_group = QGroupBox("Message && Inline Color Markup")
        msg_layout = QVBoxLayout(msg_group)

        self.text_edit = QLineEdit("<#00FFFF>JRALTD <#FF00FF>COOLLED <#FFFF00>STUDIO")
        self.text_edit.setPlaceholderText("Type your message... Use <#RRGGBB> tags for multi-color words")
        self.text_edit.textChanged.connect(self.refresh_preview)
        msg_layout.addWidget(self.text_edit)

        tag_row = QHBoxLayout()
        tag_lbl = QLabel("Insert Color Tag:")
        tag_lbl.setObjectName("MutedLabel")
        tag_row.addWidget(tag_lbl)
        for name, hex_code in QUICK_PALETTE[:-1]:
            btn = QPushButton(name)
            btn.setFixedHeight(26)
            btn.setStyleSheet(
                f"QPushButton {{ background-color: #161b22; color: {hex_code}; "
                f"border: 1px solid {hex_code}; border-radius: 4px; padding: 2px 8px; }}"
            )
            btn.clicked.connect(lambda _checked=False, c=hex_code: self._insert_color_tag(c))
            tag_row.addWidget(btn)
        tag_row.addStretch()
        msg_layout.addLayout(tag_row)
        layout.addWidget(msg_group)

        # Typography & styling group
        style_group = QGroupBox("Typography, Colors && Motion")
        form = QFormLayout(style_group)

        font_row = QHBoxLayout()
        self.font_combo = QComboBox()
        for label, path in self._fonts:
            self.font_combo.addItem(label, path)
        if len(self._fonts) > 1:
            self.font_combo.setCurrentIndex(1)
        self.font_combo.currentIndexChanged.connect(self.refresh_preview)

        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(6, 64)
        self.font_size_spin.setValue(max(8, self._panel_height - 2))
        self.font_size_spin.setSuffix(" px")
        self.font_size_spin.valueChanged.connect(self.refresh_preview)

        self.bold_chk = QCheckBox("Bold Stroke")
        self.bold_chk.stateChanged.connect(self.refresh_preview)

        font_row.addWidget(self.font_combo, 2)
        font_row.addWidget(self.font_size_spin)
        font_row.addWidget(self.bold_chk)
        form.addRow("Font:", font_row)

        color_row = QHBoxLayout()
        self.fg_btn = QPushButton("Text Color")
        self.fg_btn.clicked.connect(self._pick_fg_color)
        self.bg_btn = QPushButton("Background")
        self.bg_btn.clicked.connect(self._pick_bg_color)
        self.rainbow_chk = QCheckBox("Rainbow Mode")
        self.rainbow_chk.stateChanged.connect(self.refresh_preview)
        self._update_color_buttons()

        color_row.addWidget(self.fg_btn)
        color_row.addWidget(self.bg_btn)
        color_row.addWidget(self.rainbow_chk)
        color_row.addStretch()
        form.addRow("Colors:", color_row)

        align_row = QHBoxLayout()
        self.h_align_combo = QComboBox()
        for ha in HorizontalAlign:
            self.h_align_combo.addItem(ha.value.title(), ha)
        self.h_align_combo.setCurrentIndex(1)
        self.h_align_combo.currentIndexChanged.connect(self.refresh_preview)

        self.v_align_combo = QComboBox()
        for va in VerticalAlign:
            self.v_align_combo.addItem(va.value.title(), va)
        self.v_align_combo.setCurrentIndex(1)
        self.v_align_combo.currentIndexChanged.connect(self.refresh_preview)

        self.mode_combo = QComboBox()
        for mode_id, mode_label in DISPLAY_MODES.items():
            self.mode_combo.addItem(mode_label, mode_id)
        idx_scroll = self.mode_combo.findData(MODE_SCROLL_LEFT)
        if idx_scroll >= 0:
            self.mode_combo.setCurrentIndex(idx_scroll)
        self.mode_combo.currentIndexChanged.connect(self.refresh_preview)

        align_row.addWidget(QLabel("H:"))
        align_row.addWidget(self.h_align_combo)
        align_row.addWidget(QLabel("V:"))
        align_row.addWidget(self.v_align_combo)
        align_row.addWidget(QLabel("Effect:"))
        align_row.addWidget(self.mode_combo, 1)
        form.addRow("Layout & Mode:", align_row)

        speed_row = QHBoxLayout()
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(10, 255)
        self.speed_slider.setValue(180)
        self.speed_slider.valueChanged.connect(self._on_speed_changed)
        self.speed_val_lbl = QLabel("180")
        self.speed_val_lbl.setFixedWidth(36)
        speed_row.addWidget(self.speed_slider, 1)
        speed_row.addWidget(self.speed_val_lbl)
        form.addRow("Scroll Speed:", speed_row)

        layout.addWidget(style_group)

        # Action buttons
        btn_row = QHBoxLayout()
        self.send_btn = QPushButton("Send Text to LED Display")
        self.send_btn.setObjectName("PrimaryButton")
        self.send_btn.setFixedHeight(38)
        self.send_btn.clicked.connect(self._on_send_clicked)

        self.save_preset_btn = QPushButton("Save as Preset")
        self.save_preset_btn.setFixedHeight(38)
        self.save_preset_btn.clicked.connect(self._on_save_preset)

        self.dims_lbl = QLabel("")
        self.dims_lbl.setObjectName("MutedLabel")

        btn_row.addWidget(self.send_btn)
        btn_row.addWidget(self.save_preset_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.dims_lbl)
        layout.addLayout(btn_row)
        layout.addStretch()

    def _insert_color_tag(self, hex_code: str) -> None:
        self.text_edit.insert(f"<{hex_code}>")
        self.text_edit.setFocus()

    def _update_color_buttons(self) -> None:
        self.fg_btn.setStyleSheet(
            f"QPushButton {{ border-left: 14px solid {self._text_color}; padding-left: 10px; }}"
        )
        self.bg_btn.setStyleSheet(
            f"QPushButton {{ border-left: 14px solid {self._bg_color}; padding-left: 10px; }}"
        )

    def _pick_fg_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._text_color), self, "Select Text Color")
        if chosen.isValid():
            self._text_color = chosen.name().upper()
            self._update_color_buttons()
            self.refresh_preview()

    def _pick_bg_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._bg_color), self, "Select Background Color")
        if chosen.isValid():
            self._bg_color = chosen.name().upper()
            self._update_color_buttons()
            self.refresh_preview()

    def _on_speed_changed(self, value: int) -> None:
        self.speed_val_lbl.setText(str(value))
        self.refresh_preview()

    def render_current_image(self) -> Image.Image:
        mode = int(self.mode_combo.currentData() or MODE_SCROLL_LEFT)
        allow_overflow = mode != 1  # Allow wider banner when scrolling
        img = render_text_banner(
            text=self.text_edit.text(),
            panel_width=self._panel_width,
            panel_height=self._panel_height,
            font_path=self.font_combo.currentData() or None,
            font_size=self.font_size_spin.value(),
            color=self._text_color,
            bg_color=self._bg_color,
            rainbow=self.rainbow_chk.isChecked(),
            bold_stroke=1 if self.bold_chk.isChecked() else 0,
            h_align=self.h_align_combo.currentData() or HorizontalAlign.CENTER,
            v_align=self.v_align_combo.currentData() or VerticalAlign.CENTER,
            allow_scroll_overflow=allow_overflow,
        )
        self._current_image = img
        self.dims_lbl.setText(f"Rendered Bitmap: {img.width} x {img.height} px")
        return img

    def refresh_preview(self) -> None:
        img = self.render_current_image()
        mode = int(self.mode_combo.currentData() or MODE_SCROLL_LEFT)
        speed = self.speed_slider.value()
        self.preview_updated.emit(img, mode, speed)

    def load_payload(self, payload: dict) -> None:
        """Populate controls from a saved preset payload."""
        self.text_edit.setText(str(payload.get("text", "")))
        self._text_color = str(payload.get("color", "#00FFFF"))
        self._bg_color = str(payload.get("bg_color", "#000000"))
        self.rainbow_chk.setChecked(bool(payload.get("rainbow", False)))
        self.font_size_spin.setValue(int(payload.get("font_size", max(8, self._panel_height - 2))))
        self.speed_slider.setValue(int(payload.get("speed", 180)))
        mode_idx = self.mode_combo.findData(int(payload.get("mode", MODE_SCROLL_LEFT)))
        if mode_idx >= 0:
            self.mode_combo.setCurrentIndex(mode_idx)
        self._update_color_buttons()
        self.refresh_preview()

    def _on_send_clicked(self) -> None:
        img = self.render_current_image()
        mode = int(self.mode_combo.currentData() or MODE_SCROLL_LEFT)
        speed = self.speed_slider.value()
        self.send_requested.emit(img, mode, speed, max(1, len(self.text_edit.text())))

    def _on_save_preset(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Text Preset", "Preset name:")
        if not ok or not name.strip():
            return
        payload = {
            "text": self.text_edit.text(),
            "color": self._text_color,
            "bg_color": self._bg_color,
            "rainbow": self.rainbow_chk.isChecked(),
            "mode": int(self.mode_combo.currentData() or MODE_SCROLL_LEFT),
            "speed": self.speed_slider.value(),
            "font_size": self.font_size_spin.value(),
        }
        self.save_preset_requested.emit(name.strip(), payload)
