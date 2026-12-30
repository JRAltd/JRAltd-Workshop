"""Image, Animated GIF, and CoolLED1248 .jt File Uploader tab."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...media.converter import FitMode, HorizontalAlign, VerticalAlign, prepare_image_for_panel
from ...media.gif_loader import load_media_file
from ...media.jt_format import load_jt_file, save_jt_file
from ...protocol.constants import DISPLAY_MODES, MODE_STATIC


class MediaTab(QWidget):
    """Upload, tune, preview, and convert PNG/JPG/GIF/APNG/.jt files for the LED panel."""

    preview_image_updated = Signal(object, int, int)    # PIL Image, mode, speed
    preview_anim_updated = Signal(list, int)            # frames, delay_ms
    send_image_requested = Signal(object, int, int)     # PIL Image, mode, speed
    send_anim_requested = Signal(list, int)             # frames, delay_ms
    open_in_canvas_requested = Signal(list, int)        # frames, delay_ms

    def __init__(self, panel_width: int = 64, panel_height: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._panel_width = panel_width
        self._panel_height = panel_height
        self._source_path: Path | None = None
        self._frames: list[Image.Image] = []
        self._delay_ms: int = 120
        self.setAcceptDrops(True)
        self._build_ui()

    def set_panel_size(self, width: int, height: int) -> None:
        self._panel_width = width
        self._panel_height = height
        if self._source_path is not None:
            self._reload_source()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(14, 14, 14, 14)

        file_group = QGroupBox("Load Image, Animated GIF, or .jt File (Drag && Drop Supported)")
        file_layout = QVBoxLayout(file_group)

        pick_row = QHBoxLayout()
        self.browse_btn = QPushButton("Open Image / GIF / .jt ...")
        self.browse_btn.setObjectName("PrimaryButton")
        self.browse_btn.clicked.connect(self._browse_file)

        self.file_lbl = QLabel("No file loaded — drop a .png, .jpg, .gif, or .jt file here")
        self.file_lbl.setObjectName("MutedLabel")

        pick_row.addWidget(self.browse_btn)
        pick_row.addWidget(self.file_lbl, 1)
        file_layout.addLayout(pick_row)
        layout.addWidget(file_group)

        # Adjustment controls
        adj_group = QGroupBox("Scaling, Alignment && Color Tuning")
        form = QFormLayout(adj_group)

        fit_row = QHBoxLayout()
        self.fit_combo = QComboBox()
        for fm in FitMode:
            self.fit_combo.addItem(fm.value.title(), fm)
        self.fit_combo.currentIndexChanged.connect(self._reload_source)

        self.h_align_combo = QComboBox()
        for ha in HorizontalAlign:
            self.h_align_combo.addItem(ha.value.title(), ha)
        self.h_align_combo.setCurrentIndex(1)
        self.h_align_combo.currentIndexChanged.connect(self._reload_source)

        self.v_align_combo = QComboBox()
        for va in VerticalAlign:
            self.v_align_combo.addItem(va.value.title(), va)
        self.v_align_combo.setCurrentIndex(1)
        self.v_align_combo.currentIndexChanged.connect(self._reload_source)

        fit_row.addWidget(QLabel("Fit:"))
        fit_row.addWidget(self.fit_combo)
        fit_row.addWidget(QLabel("H:"))
        fit_row.addWidget(self.h_align_combo)
        fit_row.addWidget(QLabel("V:"))
        fit_row.addWidget(self.v_align_combo)
        form.addRow("Placement:", fit_row)

        bright_row = QHBoxLayout()
        self.bright_slider = QSlider(Qt.Orientation.Horizontal)
        self.bright_slider.setRange(20, 250)
        self.bright_slider.setValue(100)
        self.bright_slider.valueChanged.connect(self._on_adjust_changed)
        self.bright_lbl = QLabel("100%")
        self.bright_lbl.setFixedWidth(44)
        bright_row.addWidget(self.bright_slider, 1)
        bright_row.addWidget(self.bright_lbl)
        form.addRow("Brightness:", bright_row)

        contrast_row = QHBoxLayout()
        self.contrast_slider = QSlider(Qt.Orientation.Horizontal)
        self.contrast_slider.setRange(20, 250)
        self.contrast_slider.setValue(100)
        self.contrast_slider.valueChanged.connect(self._on_adjust_changed)
        self.contrast_lbl = QLabel("100%")
        self.contrast_lbl.setFixedWidth(44)
        contrast_row.addWidget(self.contrast_slider, 1)
        contrast_row.addWidget(self.contrast_lbl)
        form.addRow("Contrast:", contrast_row)

        anim_row = QHBoxLayout()
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(25, 2000)
        self.delay_spin.setValue(120)
        self.delay_spin.setSuffix(" ms/frame")
        self.delay_spin.valueChanged.connect(self._on_delay_changed)

        self.static_mode_combo = QComboBox()
        for mid, label in DISPLAY_MODES.items():
            self.static_mode_combo.addItem(label, mid)
        self.static_mode_combo.currentIndexChanged.connect(self._emit_preview)

        self.invert_chk = QCheckBox("Invert Colors")
        self.invert_chk.stateChanged.connect(self._reload_source)

        anim_row.addWidget(QLabel("GIF Speed:"))
        anim_row.addWidget(self.delay_spin)
        anim_row.addWidget(QLabel("Static Effect:"))
        anim_row.addWidget(self.static_mode_combo)
        anim_row.addWidget(self.invert_chk)
        anim_row.addStretch()
        form.addRow("Playback:", anim_row)

        layout.addWidget(adj_group)

        # Action bar
        actions = QHBoxLayout()
        self.send_btn = QPushButton("Send Media to LED Display")
        self.send_btn.setObjectName("PrimaryButton")
        self.send_btn.setFixedHeight(38)
        self.send_btn.setEnabled(False)
        self.send_btn.clicked.connect(self._on_send_clicked)

        self.edit_canvas_btn = QPushButton("Edit Frames in Pixel Canvas")
        self.edit_canvas_btn.setFixedHeight(38)
        self.edit_canvas_btn.setEnabled(False)
        self.edit_canvas_btn.clicked.connect(self._on_open_in_canvas)

        self.export_jt_btn = QPushButton("Export as .jt")
        self.export_jt_btn.setFixedHeight(38)
        self.export_jt_btn.setEnabled(False)
        self.export_jt_btn.clicked.connect(self._on_export_jt)

        actions.addWidget(self.send_btn)
        actions.addWidget(self.edit_canvas_btn)
        actions.addWidget(self.export_jt_btn)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addStretch()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if urls:
            local = urls[0].toLocalFile()
            if local:
                self.load_file(Path(local))

    def _browse_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Image, GIF, or CoolLED .jt File",
            "",
            "LED Media (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.jt);;All Files (*)",
        )
        if path:
            self.load_file(Path(path))

    def load_file(self, path: Path) -> None:
        self._source_path = path
        self._reload_source()

    def _on_adjust_changed(self) -> None:
        self.bright_lbl.setText(f"{self.bright_slider.value()}%")
        self.contrast_lbl.setText(f"{self.contrast_slider.value()}%")
        self._reload_source()

    def _on_delay_changed(self, value: int) -> None:
        self._delay_ms = value
        self._emit_preview()

    def _reload_source(self) -> None:
        if self._source_path is None or not self._source_path.exists():
            return
        try:
            brightness = self.bright_slider.value() / 100.0
            contrast = self.contrast_slider.value() / 100.0
            fit_mode = self.fit_combo.currentData() or FitMode.CONTAIN
            h_align = self.h_align_combo.currentData() or HorizontalAlign.CENTER
            v_align = self.v_align_combo.currentData() or VerticalAlign.CENTER
            invert = self.invert_chk.isChecked()

            if self._source_path.suffix.lower() == ".jt":
                jt = load_jt_file(self._source_path)
                self._frames = [
                    prepare_image_for_panel(
                        f,
                        self._panel_width,
                        self._panel_height,
                        fit_mode=fit_mode,
                        h_align=h_align,
                        v_align=v_align,
                        brightness=brightness,
                        contrast=contrast,
                        invert=invert,
                    )
                    for f in jt.frames
                ]
                self._delay_ms = jt.delay_ms
                self.delay_spin.blockSignals(True)
                self.delay_spin.setValue(jt.delay_ms)
                self.delay_spin.blockSignals(False)
                self.file_lbl.setText(
                    f"Loaded .jt: {self._source_path.name} "
                    f"({jt.width}x{jt.height}, {len(self._frames)} frame(s))"
                )
            else:
                loaded = load_media_file(
                    self._source_path,
                    panel_width=self._panel_width,
                    panel_height=self._panel_height,
                    fit_mode=fit_mode,
                    h_align=h_align,
                    v_align=v_align,
                    brightness=brightness,
                    contrast=contrast,
                    invert=invert,
                )
                self._frames = loaded.frames
                self._delay_ms = loaded.delay_ms
                self.delay_spin.blockSignals(True)
                self.delay_spin.setValue(loaded.delay_ms)
                self.delay_spin.blockSignals(False)
                note = ""
                if loaded.original_frame_count > len(loaded.frames):
                    note = f" — subsampled from {loaded.original_frame_count} for firmware safety"
                self.file_lbl.setText(
                    f"Loaded: {loaded.source_name} ({len(self._frames)} frame(s), {self._delay_ms}ms{note})"
                )

            has_frames = bool(self._frames)
            self.send_btn.setEnabled(has_frames)
            self.edit_canvas_btn.setEnabled(has_frames)
            self.export_jt_btn.setEnabled(has_frames)
            self._emit_preview()
        except Exception as exc:
            QMessageBox.warning(self, "Media Load Error", f"Could not load file:\n{exc}")

    def _emit_preview(self) -> None:
        if not self._frames:
            return
        if len(self._frames) > 1:
            self.preview_anim_updated.emit(self._frames, self._delay_ms)
        else:
            mode = int(self.static_mode_combo.currentData() or MODE_STATIC)
            self.preview_image_updated.emit(self._frames[0], mode, 160)

    def _on_send_clicked(self) -> None:
        if not self._frames:
            return
        if len(self._frames) > 1:
            self.send_anim_requested.emit(self._frames, self._delay_ms)
        else:
            mode = int(self.static_mode_combo.currentData() or MODE_STATIC)
            self.send_image_requested.emit(self._frames[0], mode, 160)

    def _on_open_in_canvas(self) -> None:
        if self._frames:
            self.open_in_canvas_requested.emit([f.copy() for f in self._frames], self._delay_ms)

    def _on_export_jt(self) -> None:
        if not self._frames:
            return
        out, _ = QFileDialog.getSaveFileName(
            self,
            "Export CoolLED .jt File",
            f"{self._source_path.stem if self._source_path else 'animation'}.jt",
            "CoolLED JT Files (*.jt)",
        )
        if out:
            save_jt_file(self._frames, out, delay_ms=self._delay_ms)
            QMessageBox.information(self, "Exported", f"Saved .jt file to:\n{out}")
