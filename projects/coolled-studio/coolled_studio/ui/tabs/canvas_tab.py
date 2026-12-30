"""Built-in Pixel-Art & Multi-Frame Animation Editor tab."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...media.gif_loader import save_frames_as_gif
from ...media.jt_format import load_jt_file, save_jt_file
from ...protocol.constants import MODE_STATIC, QUICK_PALETTE, SAFE_MAX_ANIMATION_FRAMES
from ..widgets.pixel_canvas import PixelCanvasWidget


class CanvasTab(QWidget):
    """Multi-frame pixel-art studio with tools, palette, onion skinning, and .jt/GIF export."""

    preview_image_updated = Signal(object, int, int)
    preview_anim_updated = Signal(list, int)
    send_image_requested = Signal(object, int, int)
    send_anim_requested = Signal(list, int)

    def __init__(self, panel_width: int = 64, panel_height: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._panel_width = panel_width
        self._panel_height = panel_height
        self._frames: list[Image.Image] = [Image.new("RGB", (panel_width, panel_height), (0, 0, 0))]
        self._current_idx = 0
        self._current_color = "#00FFFF"
        self._tool_buttons: dict[str, QPushButton] = {}
        self._build_ui()
        self._refresh_frame_list()

    def set_panel_size(self, width: int, height: int) -> None:
        self._panel_width = width
        self._panel_height = height
        resized: list[Image.Image] = []
        for frame in self._frames:
            canvas = Image.new("RGB", (width, height), (0, 0, 0))
            canvas.paste(frame, (0, 0))
            resized.append(canvas)
        self._frames = resized
        self.canvas.set_image(self._frames[self._current_idx], reset_history=True)
        self._update_onion_skin()

    def load_frames(self, frames: list[Image.Image], delay_ms: int = 120) -> None:
        if not frames:
            return
        self._frames = [f.convert("RGB").copy() for f in frames[:SAFE_MAX_ANIMATION_FRAMES]]
        self._current_idx = 0
        self.delay_spin.setValue(max(25, int(delay_ms)))
        self.canvas.set_image(self._frames[0], reset_history=True)
        self._refresh_frame_list()
        self._update_onion_skin()
        self._emit_preview()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(14, 14, 14, 14)

        # Tool & color palette toolbar
        tool_row = QHBoxLayout()
        tools = [
            ("Draw", PixelCanvasWidget.TOOL_DRAW),
            ("Erase", PixelCanvasWidget.TOOL_ERASE),
            ("Fill", PixelCanvasWidget.TOOL_FILL),
            ("Line", PixelCanvasWidget.TOOL_LINE),
            ("Rect", PixelCanvasWidget.TOOL_RECT),
            ("Pick", PixelCanvasWidget.TOOL_PICKER),
        ]
        for label, tool_id in tools:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setFixedHeight(30)
            btn.clicked.connect(lambda _c=False, tid=tool_id: self._select_tool(tid))
            self._tool_buttons[tool_id] = btn
            tool_row.addWidget(btn)
        self._select_tool(PixelCanvasWidget.TOOL_DRAW)

        tool_row.addSpacing(8)
        for text, slot in [
            ("Undo", lambda: self.canvas.undo()),
            ("Redo", lambda: self.canvas.redo()),
            ("←", lambda: self.canvas.shift(-1, 0)),
            ("→", lambda: self.canvas.shift(1, 0)),
            ("↑", lambda: self.canvas.shift(0, -1)),
            ("↓", lambda: self.canvas.shift(0, 1)),
            ("Flip H", lambda: self.canvas.flip_horizontal()),
            ("Clear", lambda: self.canvas.clear_canvas()),
        ]:
            b = QPushButton(text)
            b.setFixedHeight(30)
            b.clicked.connect(slot)
            tool_row.addWidget(b)
        tool_row.addStretch()
        layout.addLayout(tool_row)

        # Palette row
        pal_row = QHBoxLayout()
        for name, hex_code in QUICK_PALETTE:
            btn = QPushButton("" if name != "Off" else "Off")
            btn.setToolTip(f"{name} ({hex_code})")
            btn.setFixedSize(28, 26)
            fg = "#888" if hex_code == "#000000" else "#000"
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_code}; color: {fg}; "
                f"border: 2px solid #30363d; border-radius: 5px; font-size: 10px; }}"
                f"QPushButton:hover {{ border-color: #00e5ff; }}"
            )
            btn.clicked.connect(lambda _c=False, h=hex_code: self._set_color(h))
            pal_row.addWidget(btn)

        self.custom_color_btn = QPushButton("Custom Color...")
        self.custom_color_btn.setFixedHeight(26)
        self.custom_color_btn.clicked.connect(self._pick_custom_color)
        pal_row.addWidget(self.custom_color_btn)

        self.grid_chk = QCheckBox("Grid")
        self.grid_chk.setChecked(True)
        self.grid_chk.stateChanged.connect(lambda: self.canvas.set_show_grid(self.grid_chk.isChecked()))

        self.onion_chk = QCheckBox("Onion Skin")
        self.onion_chk.setChecked(True)
        self.onion_chk.stateChanged.connect(self._update_onion_skin)

        pal_row.addSpacing(12)
        pal_row.addWidget(self.grid_chk)
        pal_row.addWidget(self.onion_chk)
        pal_row.addStretch()
        layout.addLayout(pal_row)

        # Main workspace: pixel canvas + right frame timeline panel
        body = QHBoxLayout()

        self.canvas = PixelCanvasWidget(self._panel_width, self._panel_height)
        self.canvas.set_color(self._current_color)
        self.canvas.frame_changed.connect(self._on_canvas_edited)
        self.canvas.color_picked.connect(self._set_color)
        body.addWidget(self.canvas, 4)

        timeline_col = QVBoxLayout()
        timeline_col.addWidget(QLabel("Animation Frames"))
        self.frame_list = QListWidget()
        self.frame_list.setFixedWidth(180)
        self.frame_list.currentRowChanged.connect(self._on_frame_selected)
        timeline_col.addWidget(self.frame_list, 1)

        fbtn1 = QHBoxLayout()
        add_btn = QPushButton("+ New")
        add_btn.clicked.connect(self._add_frame)
        dup_btn = QPushButton("Duplicate")
        dup_btn.clicked.connect(self._duplicate_frame)
        fbtn1.addWidget(add_btn)
        fbtn1.addWidget(dup_btn)
        timeline_col.addLayout(fbtn1)

        fbtn2 = QHBoxLayout()
        del_btn = QPushButton("Delete")
        del_btn.setObjectName("DangerButton")
        del_btn.clicked.connect(self._delete_frame)
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(25, 2000)
        self.delay_spin.setValue(120)
        self.delay_spin.setSuffix(" ms")
        self.delay_spin.valueChanged.connect(self._emit_preview)
        fbtn2.addWidget(del_btn)
        fbtn2.addWidget(self.delay_spin)
        timeline_col.addLayout(fbtn2)

        body.addLayout(timeline_col, 1)
        layout.addLayout(body, 1)

        # Bottom actions
        bottom = QHBoxLayout()
        self.send_btn = QPushButton("Send Canvas to LED Display")
        self.send_btn.setObjectName("PrimaryButton")
        self.send_btn.setFixedHeight(36)
        self.send_btn.clicked.connect(self._on_send_clicked)

        self.preview_anim_btn = QPushButton("Play Animation in Preview")
        self.preview_anim_btn.setFixedHeight(36)
        self.preview_anim_btn.clicked.connect(self._emit_preview)

        import_jt_btn = QPushButton("Import .jt")
        import_jt_btn.setFixedHeight(36)
        import_jt_btn.clicked.connect(self._import_jt)

        export_jt_btn = QPushButton("Export .jt")
        export_jt_btn.setFixedHeight(36)
        export_jt_btn.clicked.connect(self._export_jt)

        export_gif_btn = QPushButton("Export GIF")
        export_gif_btn.setFixedHeight(36)
        export_gif_btn.clicked.connect(self._export_gif)

        bottom.addWidget(self.send_btn)
        bottom.addWidget(self.preview_anim_btn)
        bottom.addStretch()
        bottom.addWidget(import_jt_btn)
        bottom.addWidget(export_jt_btn)
        bottom.addWidget(export_gif_btn)
        layout.addLayout(bottom)

    def _select_tool(self, tool_id: str) -> None:
        for tid, btn in self._tool_buttons.items():
            btn.setChecked(tid == tool_id)
        if hasattr(self, "canvas"):
            self.canvas.set_tool(tool_id)

    def _set_color(self, hex_color: str) -> None:
        self._current_color = hex_color.upper()
        self.canvas.set_color(self._current_color)
        self.custom_color_btn.setStyleSheet(
            f"QPushButton {{ border-left: 12px solid {self._current_color}; padding-left: 8px; }}"
        )

    def _pick_custom_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._current_color), self, "Pick Pixel Color")
        if chosen.isValid():
            self._set_color(chosen.name())

    def _on_canvas_edited(self) -> None:
        if 0 <= self._current_idx < len(self._frames):
            self._frames[self._current_idx] = self.canvas.get_image()
            self.preview_image_updated.emit(self._frames[self._current_idx], MODE_STATIC, 120)

    def _refresh_frame_list(self) -> None:
        self.frame_list.blockSignals(True)
        self.frame_list.clear()
        for idx in range(len(self._frames)):
            self.frame_list.addItem(f"Frame {idx + 1}")
        self.frame_list.setCurrentRow(self._current_idx)
        self.frame_list.blockSignals(False)

    def _update_onion_skin(self) -> None:
        if self.onion_chk.isChecked() and self._current_idx > 0:
            self.canvas.set_onion_skin(self._frames[self._current_idx - 1])
        else:
            self.canvas.set_onion_skin(None)

    def _on_frame_selected(self, row: int) -> None:
        if 0 <= row < len(self._frames):
            self._current_idx = row
            self.canvas.set_image(self._frames[row], reset_history=True)
            self._update_onion_skin()

    def _add_frame(self) -> None:
        if len(self._frames) >= SAFE_MAX_ANIMATION_FRAMES:
            QMessageBox.information(
                self,
                "Frame Limit",
                f"Maximum {SAFE_MAX_ANIMATION_FRAMES} frames reached for CoolLED1248 firmware safety.",
            )
            return
        blank = Image.new("RGB", (self._panel_width, self._panel_height), (0, 0, 0))
        self._frames.insert(self._current_idx + 1, blank)
        self._current_idx += 1
        self.canvas.set_image(blank, reset_history=True)
        self._refresh_frame_list()
        self._update_onion_skin()

    def _duplicate_frame(self) -> None:
        if len(self._frames) >= SAFE_MAX_ANIMATION_FRAMES:
            return
        copy = self._frames[self._current_idx].copy()
        self._frames.insert(self._current_idx + 1, copy)
        self._current_idx += 1
        self.canvas.set_image(copy, reset_history=True)
        self._refresh_frame_list()
        self._update_onion_skin()

    def _delete_frame(self) -> None:
        if len(self._frames) <= 1:
            self.canvas.clear_canvas()
            return
        self._frames.pop(self._current_idx)
        self._current_idx = max(0, min(self._current_idx, len(self._frames) - 1))
        self.canvas.set_image(self._frames[self._current_idx], reset_history=True)
        self._refresh_frame_list()
        self._update_onion_skin()

    def _emit_preview(self) -> None:
        if len(self._frames) > 1:
            self.preview_anim_updated.emit(self._frames, self.delay_spin.value())
        else:
            self.preview_image_updated.emit(self._frames[0], MODE_STATIC, 120)

    def _on_send_clicked(self) -> None:
        if len(self._frames) > 1:
            self.send_anim_requested.emit(self._frames, self.delay_spin.value())
        else:
            self.send_image_requested.emit(self._frames[0], MODE_STATIC, 120)

    def _import_jt(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import .jt File", "", "CoolLED JT Files (*.jt)")
        if not path:
            return
        try:
            doc = load_jt_file(path)
            self.load_frames(doc.frames, doc.delay_ms)
        except Exception as exc:
            QMessageBox.warning(self, "Import Error", f"Failed to import .jt file:\n{exc}")

    def _export_jt(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export .jt File", "pixel_art.jt", "CoolLED JT Files (*.jt)")
        if path:
            save_jt_file(self._frames, path, delay_ms=self.delay_spin.value())
            QMessageBox.information(self, "Exported", f"Saved .jt file:\n{path}")

    def _export_gif(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Animated GIF", "pixel_art.gif", "GIF Files (*.gif)")
        if path:
            save_frames_as_gif(self._frames, path, delay_ms=self.delay_spin.value(), scale=8)
            QMessageBox.information(self, "Exported", f"Saved animated GIF:\n{path}")
