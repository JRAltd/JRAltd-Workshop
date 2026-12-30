"""Hardware-accurate glowing LED dot-matrix live preview widget."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from ...media.converter import simulate_hardware_quantization
from ...protocol.constants import (
    MODE_SCROLL_DOWN,
    MODE_SCROLL_LEFT,
    MODE_SCROLL_RIGHT,
    MODE_SCROLL_UP,
    MODE_STATIC,
)
from ...protocol.device_type import ColorMode


class LedMatrixPreview(QWidget):
    """Renders an LED matrix bezel with glowing diodes, scrolling, and frame playback."""

    def __init__(self, panel_width: int = 64, panel_height: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._panel_width = panel_width
        self._panel_height = panel_height
        self._frames: list[Image.Image] = [Image.new("RGB", (panel_width, panel_height), (0, 0, 0))]
        self._frame_idx = 0
        self._scroll_mode = MODE_STATIC
        self._scroll_offset_x = 0
        self._scroll_offset_y = 0
        self._brightness = 1.0
        self._power_on = True
        self._mirrored = False
        self._color_mode = ColorMode.RGB_3PLANE
        self._quantize_preview = True
        self._round_leds = True
        self._delay_ms = 120
        self._speed = 160

        self.setMinimumHeight(136)
        self.setMaximumHeight(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start(60)

    def set_panel_size(self, width: int, height: int) -> None:
        self._panel_width = max(8, int(width))
        self._panel_height = max(8, int(height))
        self.update()

    def set_color_mode(self, mode: ColorMode) -> None:
        self._color_mode = mode
        self.update()

    def set_quantize_preview(self, enabled: bool) -> None:
        self._quantize_preview = enabled
        self.update()

    def set_power(self, on: bool) -> None:
        self._power_on = on
        self.update()

    def set_brightness(self, brightness_0_255: int) -> None:
        self._brightness = max(0.15, min(1.0, brightness_0_255 / 255.0))
        self.update()

    def set_mirrored(self, mirrored: bool) -> None:
        self._mirrored = mirrored
        self.update()

    def set_image(
        self,
        image: Image.Image,
        mode: int = MODE_STATIC,
        speed: int = 160,
    ) -> None:
        self._frames = [image.convert("RGB")]
        self._frame_idx = 0
        self._scroll_mode = mode
        self._speed = max(1, min(255, int(speed)))
        self._scroll_offset_x = 0
        self._scroll_offset_y = 0
        self._update_timer_interval()
        self.update()

    def set_animation(self, frames: list[Image.Image], delay_ms: int = 120) -> None:
        if not frames:
            return
        self._frames = [f.convert("RGB") for f in frames]
        self._frame_idx = 0
        self._scroll_mode = MODE_STATIC
        self._delay_ms = max(25, int(delay_ms))
        self._scroll_offset_x = 0
        self._scroll_offset_y = 0
        self._update_timer_interval()
        self.update()

    def _update_timer_interval(self) -> None:
        if len(self._frames) > 1:
            self._anim_timer.setInterval(max(30, self._delay_ms))
        else:
            # Map speed 0..255 to ~160ms..25ms scroll tick
            interval = max(25, int(165 - (self._speed / 255.0) * 140))
            self._anim_timer.setInterval(interval)

    def _tick(self) -> None:
        if not self._power_on or not self._frames:
            return

        if len(self._frames) > 1:
            self._frame_idx = (self._frame_idx + 1) % len(self._frames)
            self.update()
            return

        src = self._frames[0]
        if self._scroll_mode == MODE_SCROLL_LEFT:
            self._scroll_offset_x = (self._scroll_offset_x + 1) % max(1, src.width)
            self.update()
        elif self._scroll_mode == MODE_SCROLL_RIGHT:
            self._scroll_offset_x = (self._scroll_offset_x - 1) % max(1, src.width)
            self.update()
        elif self._scroll_mode == MODE_SCROLL_UP:
            self._scroll_offset_y = (self._scroll_offset_y + 1) % max(1, src.height)
            self.update()
        elif self._scroll_mode == MODE_SCROLL_DOWN:
            self._scroll_offset_y = (self._scroll_offset_y - 1) % max(1, src.height)
            self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w_px = self.width()
        h_px = self.height()
        # Outer dark hardware bezel
        painter.fillRect(0, 0, w_px, h_px, QColor("#05070a"))

        margin = 10
        avail_w = max(1, w_px - margin * 2)
        avail_h = max(1, h_px - margin * 2)

        cols = self._panel_width
        rows = self._panel_height
        pitch = min(avail_w / cols, avail_h / rows)
        pitch = max(2.0, pitch)

        grid_w = pitch * cols
        grid_h = pitch * rows
        origin_x = (w_px - grid_w) / 2.0
        origin_y = (h_px - grid_h) / 2.0

        # Matrix housing frame
        painter.setPen(QColor("#1f2937"))
        painter.setBrush(QColor("#080a0f"))
        painter.drawRoundedRect(
            int(origin_x - 5),
            int(origin_y - 5),
            int(grid_w + 10),
            int(grid_h + 10),
            6,
            6,
        )

        frame = self._frames[self._frame_idx % len(self._frames)]
        if self._quantize_preview:
            frame = simulate_hardware_quantization(frame, self._color_mode)

        src_w, src_h = frame.size
        pixels = frame.load()
        led_size = max(1.5, pitch * 0.74)
        led_inset = (pitch - led_size) / 2.0

        off_color = QColor("#141922")
        painter.setPen(Qt.PenStyle.NoPen)

        for y in range(rows):
            src_y = (y + self._scroll_offset_y) % src_h if src_h > 0 else 0
            for x in range(cols):
                draw_x_idx = (cols - 1 - x) if self._mirrored else x
                if src_w > cols and self._scroll_mode in (MODE_SCROLL_LEFT, MODE_SCROLL_RIGHT):
                    src_x = (x + self._scroll_offset_x) % src_w
                elif self._scroll_mode in (MODE_SCROLL_LEFT, MODE_SCROLL_RIGHT):
                    src_x = (x + self._scroll_offset_x) % max(1, src_w)
                else:
                    src_x = x

                if self._power_on and 0 <= src_x < src_w and 0 <= src_y < src_h:
                    r, g, b = pixels[src_x, src_y]
                    r = int(r * self._brightness)
                    g = int(g * self._brightness)
                    b = int(b * self._brightness)
                else:
                    r, g, b = 0, 0, 0

                px_x = origin_x + draw_x_idx * pitch + led_inset
                px_y = origin_y + y * pitch + led_inset

                if r > 8 or g > 8 or b > 8:
                    # Subtle glow halo for lit LEDs
                    if pitch >= 5.0:
                        glow = QColor(r, g, b, 55)
                        painter.setBrush(glow)
                        painter.drawEllipse(
                            int(px_x - 1),
                            int(px_y - 1),
                            int(led_size + 2),
                            int(led_size + 2),
                        )
                    painter.setBrush(QColor(r, g, b))
                else:
                    painter.setBrush(off_color)

                if self._round_leds and pitch >= 4.0:
                    painter.drawEllipse(int(px_x), int(px_y), int(led_size), int(led_size))
                else:
                    painter.drawRect(int(px_x), int(px_y), int(led_size), int(led_size))

        painter.end()
