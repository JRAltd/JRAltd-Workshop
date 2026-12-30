"""Premade CoolLED1248-style LED Design Gallery tab."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...media.jt_format import save_jt_file
from ...media.premade_gallery import PREMADE_DESIGNS, PremadeDesignInfo, render_premade_design


def _pil_to_pixmap(img: Image.Image, target_w: int = 192, target_h: int = 48) -> QPixmap:
    rgb = img.convert("RGB")
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888)
    pix = QPixmap.fromImage(qimg.copy())
    return pix.scaled(
        target_w,
        target_h,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )


class GalleryTab(QWidget):
    """Browse, preview, customize, export, and send built-in premade LED animations."""

    preview_anim_updated = Signal(list, int)       # frames, delay_ms
    send_anim_requested = Signal(list, int)        # frames, delay_ms
    open_in_canvas_requested = Signal(list, int)   # frames, delay_ms

    def __init__(self, panel_width: int = 64, panel_height: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._panel_width = panel_width
        self._panel_height = panel_height
        self._selected: PremadeDesignInfo = PREMADE_DESIGNS[0]
        self._current_frames: list[Image.Image] = []
        self._active_category = "All"
        self._category_buttons: dict[str, QPushButton] = {}
        self._card_frames: dict[str, QFrame] = {}
        self._build_ui()
        self._rebuild_cards()
        self._select_design(PREMADE_DESIGNS[0], emit_preview=False)

    def set_panel_size(self, width: int, height: int) -> None:
        self._panel_width = width
        self._panel_height = height
        self._rebuild_cards()
        self._select_design(self._selected, emit_preview=False)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(14, 14, 14, 14)

        # Category filter strip
        filter_row = QHBoxLayout()
        categories = ["All", "Eyes & Faces", "Effects", "Retro & Fun", "Signs & Badges"]
        for cat in categories:
            btn = QPushButton(cat.replace("&", "&&"))
            btn.setCheckable(True)
            btn.setChecked(cat == "All")
            btn.setFixedHeight(30)
            btn.clicked.connect(lambda _c=False, c=cat: self._set_category(c))
            self._category_buttons[cat] = btn
            filter_row.addWidget(btn)
        filter_row.addStretch()
        layout.addLayout(filter_row)

        # Scrollable grid of design cards
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.grid_host = QWidget()
        self.grid_layout = QGridLayout(self.grid_host)
        self.grid_layout.setSpacing(10)
        self.scroll.setWidget(self.grid_host)
        layout.addWidget(self.scroll, 1)

        # Selected design detail & action footer
        footer = QHBoxLayout()
        self.detail_lbl = QLabel("")
        self.detail_lbl.setWordWrap(True)

        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(30, 1000)
        self.delay_spin.setValue(120)
        self.delay_spin.setSuffix(" ms")
        self.delay_spin.valueChanged.connect(self._on_delay_changed)

        self.send_btn = QPushButton("Send Design to LED Display")
        self.send_btn.setObjectName("PrimaryButton")
        self.send_btn.setFixedHeight(36)
        self.send_btn.clicked.connect(self._on_send_clicked)

        self.edit_btn = QPushButton("Customize in Pixel Canvas")
        self.edit_btn.setFixedHeight(36)
        self.edit_btn.clicked.connect(self._on_edit_in_canvas)

        self.export_jt_btn = QPushButton("Export .jt")
        self.export_jt_btn.setFixedHeight(36)
        self.export_jt_btn.clicked.connect(self._on_export_jt)

        footer.addWidget(self.detail_lbl, 2)
        footer.addWidget(QLabel("Speed:"))
        footer.addWidget(self.delay_spin)
        footer.addWidget(self.send_btn)
        footer.addWidget(self.edit_btn)
        footer.addWidget(self.export_jt_btn)
        layout.addLayout(footer)

    def _set_category(self, cat: str) -> None:
        self._active_category = cat
        for key, btn in self._category_buttons.items():
            btn.setChecked(key == cat)
        self._rebuild_cards()

    def _rebuild_cards(self) -> None:
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._card_frames.clear()

        visible = [
            d for d in PREMADE_DESIGNS
            if self._active_category == "All" or d.category == self._active_category
        ]
        cols = 3
        for idx, design in enumerate(visible):
            _, frames = render_premade_design(design.id, self._panel_width, self._panel_height)
            thumb_frame = frames[min(2, len(frames) - 1)]

            card = QFrame()
            card.setObjectName("GalleryCard")
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setProperty("design_id", design.id)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 10, 10, 10)
            card_layout.setSpacing(6)

            thumb_lbl = QLabel()
            thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb_lbl.setFixedHeight(56)
            thumb_lbl.setStyleSheet("background-color: #05070a; border: none; border-radius: 6px; padding: 4px;")
            thumb_lbl.setPixmap(_pil_to_pixmap(thumb_frame, 210, 48))

            title_lbl = QLabel(design.name)
            title_lbl.setStyleSheet("font-weight: 700; color: #e6edf3; background: transparent; border: none;")
            sub_lbl = QLabel(f"{design.category}  •  {len(frames)} frames")
            sub_lbl.setObjectName("MutedLabel")
            sub_lbl.setStyleSheet("background: transparent; border: none;")

            btn_row = QHBoxLayout()
            prev_btn = QPushButton("Preview")
            prev_btn.setFixedHeight(26)
            prev_btn.clicked.connect(lambda _c=False, d=design: self._select_design(d, emit_preview=True))
            send_quick = QPushButton("Send")
            send_quick.setObjectName("PrimaryButton")
            send_quick.setFixedHeight(26)
            send_quick.clicked.connect(lambda _c=False, d=design: self._quick_send(d))
            btn_row.addWidget(prev_btn)
            btn_row.addWidget(send_quick)

            card_layout.addWidget(thumb_lbl)
            card_layout.addWidget(title_lbl)
            card_layout.addWidget(sub_lbl)
            card_layout.addLayout(btn_row)

            self._card_frames[design.id] = card
            self.grid_layout.addWidget(card, idx // cols, idx % cols)

        self._highlight_selected_card()

    def _highlight_selected_card(self) -> None:
        for did, card in self._card_frames.items():
            if did == self._selected.id:
                card.setStyleSheet(
                    "QFrame#GalleryCard { background-color: #192432; border: 2px solid #00e5ff; border-radius: 10px; }"
                )
            else:
                card.setStyleSheet(
                    "QFrame#GalleryCard { background-color: #161b22; border: 1px solid #263040; border-radius: 10px; }"
                )

    def _select_design(self, design: PremadeDesignInfo, emit_preview: bool = True) -> None:
        self._selected = design
        _, self._current_frames = render_premade_design(
            design.id, self._panel_width, self._panel_height
        )
        self.delay_spin.blockSignals(True)
        self.delay_spin.setValue(design.delay_ms)
        self.delay_spin.blockSignals(False)
        self.detail_lbl.setText(
            f"<b>{design.name}</b> ({len(self._current_frames)} frames) — {design.description}"
        )
        self._highlight_selected_card()
        if emit_preview:
            self.preview_anim_updated.emit(self._current_frames, self.delay_spin.value())

    def _on_delay_changed(self, value: int) -> None:
        if self._current_frames:
            self.preview_anim_updated.emit(self._current_frames, value)

    def _quick_send(self, design: PremadeDesignInfo) -> None:
        self._select_design(design, emit_preview=True)
        self._on_send_clicked()

    def _on_send_clicked(self) -> None:
        if self._current_frames:
            self.send_anim_requested.emit(self._current_frames, self.delay_spin.value())

    def _on_edit_in_canvas(self) -> None:
        if self._current_frames:
            self.open_in_canvas_requested.emit(
                [f.copy() for f in self._current_frames], self.delay_spin.value()
            )

    def _on_export_jt(self) -> None:
        if not self._current_frames:
            return
        out, _ = QFileDialog.getSaveFileName(
            self,
            "Export Premade Design as .jt",
            f"{self._selected.id}.jt",
            "CoolLED JT Files (*.jt)",
        )
        if out:
            save_jt_file(self._current_frames, out, delay_ms=self.delay_spin.value())
            QMessageBox.information(self, "Exported", f"Saved .jt file to:\n{out}")
