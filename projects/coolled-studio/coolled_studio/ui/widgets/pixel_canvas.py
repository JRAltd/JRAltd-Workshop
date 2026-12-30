"""Interactive pixel-art drawing canvas widget for CoolLED Studio."""

from __future__ import annotations

from collections import deque

from PIL import Image
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget


class PixelCanvasWidget(QWidget):
    """Zoomable pixel-art editor supporting draw, erase, fill, line, rect, eyedropper, undo/redo."""

    frame_changed = Signal()
    color_picked = Signal(str)

    TOOL_DRAW = "draw"
    TOOL_ERASE = "erase"
    TOOL_FILL = "fill"
    TOOL_LINE = "line"
    TOOL_RECT = "rect"
    TOOL_PICKER = "picker"

    def __init__(self, width: int = 64, height: int = 16, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grid_w = width
        self._grid_h = height
        self._image = Image.new("RGB", (width, height), (0, 0, 0))
        self._onion_image: Image.Image | None = None
        self._tool = self.TOOL_DRAW
        self._color = (0, 255, 255)
        self._show_grid = True
        self._undo_stack: list[Image.Image] = []
        self._redo_stack: list[Image.Image] = []
        self._dragging = False
        self._drag_button = Qt.MouseButton.LeftButton
        self._shape_start: tuple[int, int] | None = None
        self._shape_end: tuple[int, int] | None = None

        self.setMinimumHeight(200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

    def get_image(self) -> Image.Image:
        return self._image.copy()

    def set_image(self, image: Image.Image, reset_history: bool = False) -> None:
        self._image = image.convert("RGB").copy()
        self._grid_w, self._grid_h = self._image.size
        if reset_history:
            self._undo_stack.clear()
            self._redo_stack.clear()
        self.update()
        self.frame_changed.emit()

    def set_onion_skin(self, prev_image: Image.Image | None) -> None:
        self._onion_image = prev_image.convert("RGB").copy() if prev_image is not None else None
        self.update()

    def resize_canvas(self, width: int, height: int) -> None:
        if (width, height) == (self._grid_w, self._grid_h):
            return
        self._push_undo()
        new_img = Image.new("RGB", (width, height), (0, 0, 0))
        new_img.paste(self._image, (0, 0))
        self._image = new_img
        self._grid_w, self._grid_h = width, height
        self.update()
        self.frame_changed.emit()

    def set_tool(self, tool: str) -> None:
        self._tool = tool

    def set_color(self, hex_color: str) -> None:
        q = QColor(hex_color)
        if q.isValid():
            self._color = (q.red(), q.green(), q.blue())

    def set_show_grid(self, show: bool) -> None:
        self._show_grid = show
        self.update()

    def _push_undo(self) -> None:
        self._undo_stack.append(self._image.copy())
        if len(self._undo_stack) > 40:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(self._image.copy())
        self._image = self._undo_stack.pop()
        self._grid_w, self._grid_h = self._image.size
        self.update()
        self.frame_changed.emit()

    def redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(self._image.copy())
        self._image = self._redo_stack.pop()
        self._grid_w, self._grid_h = self._image.size
        self.update()
        self.frame_changed.emit()

    def clear_canvas(self) -> None:
        self._push_undo()
        self._image = Image.new("RGB", (self._grid_w, self._grid_h), (0, 0, 0))
        self.update()
        self.frame_changed.emit()

    def shift(self, dx: int, dy: int) -> None:
        """Cyclically wrap-shift all pixels by (dx, dy) — great for creating animations."""
        self._push_undo()
        src = self._image.load()
        dst_img = Image.new("RGB", (self._grid_w, self._grid_h), (0, 0, 0))
        dst = dst_img.load()
        for y in range(self._grid_h):
            for x in range(self._grid_w):
                dst[(x + dx) % self._grid_w, (y + dy) % self._grid_h] = src[x, y]
        self._image = dst_img
        self.update()
        self.frame_changed.emit()

    def flip_horizontal(self) -> None:
        self._push_undo()
        self._image = self._image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        self.update()
        self.frame_changed.emit()

    def flip_vertical(self) -> None:
        self._push_undo()
        self._image = self._image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        self.update()
        self.frame_changed.emit()

    def _cell_geometry(self) -> tuple[float, float, float]:
        margin = 8
        avail_w = max(1, self.width() - margin * 2)
        avail_h = max(1, self.height() - margin * 2)
        cell = max(3.0, min(avail_w / self._grid_w, avail_h / self._grid_h))
        ox = (self.width() - cell * self._grid_w) / 2.0
        oy = (self.height() - cell * self._grid_h) / 2.0
        return ox, oy, cell

    def _pos_to_cell(self, pos_x: float, pos_y: float) -> tuple[int, int] | None:
        ox, oy, cell = self._cell_geometry()
        gx = int((pos_x - ox) // cell)
        gy = int((pos_y - oy) // cell)
        if 0 <= gx < self._grid_w and 0 <= gy < self._grid_h:
            return gx, gy
        return None

    def _flood_fill(self, start_x: int, start_y: int, target_rgb: tuple[int, int, int]) -> None:
        pixels = self._image.load()
        orig = pixels[start_x, start_y]
        if orig == target_rgb:
            return
        queue = deque([(start_x, start_y)])
        visited = {(start_x, start_y)}
        while queue:
            cx, cy = queue.popleft()
            pixels[cx, cy] = target_rgb
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if (
                    0 <= nx < self._grid_w
                    and 0 <= ny < self._grid_h
                    and (nx, ny) not in visited
                    and pixels[nx, ny] == orig
                ):
                    visited.add((nx, ny))
                    queue.append((nx, ny))

    @staticmethod
    def _bresenham_points(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
        pts: list[tuple[int, int]] = []
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            pts.append((x0, y0))
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy
        return pts

    @staticmethod
    def _rect_points(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
        left, right = min(x0, x1), max(x0, x1)
        top, bottom = min(y0, y1), max(y0, y1)
        pts: list[tuple[int, int]] = []
        for x in range(left, right + 1):
            pts.append((x, top))
            pts.append((x, bottom))
        for y in range(top, bottom + 1):
            pts.append((left, y))
            pts.append((right, y))
        return pts

    def mousePressEvent(self, event: QMouseEvent) -> None:
        cell = self._pos_to_cell(event.position().x(), event.position().y())
        if cell is None:
            return
        gx, gy = cell
        self._drag_button = event.button()

        # Right-click always erases quickly
        if event.button() == Qt.MouseButton.RightButton:
            self._push_undo()
            self._dragging = True
            self._image.putpixel((gx, gy), (0, 0, 0))
            self.update()
            self.frame_changed.emit()
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self._tool == self.TOOL_PICKER:
            r, g, b = self._image.getpixel((gx, gy))
            self._color = (r, g, b)
            self.color_picked.emit(f"#{r:02X}{g:02X}{b:02X}")
            return

        if self._tool == self.TOOL_FILL:
            self._push_undo()
            self._flood_fill(gx, gy, self._color)
            self.update()
            self.frame_changed.emit()
            return

        if self._tool in (self.TOOL_LINE, self.TOOL_RECT):
            self._dragging = True
            self._shape_start = (gx, gy)
            self._shape_end = (gx, gy)
            self.update()
            return

        self._push_undo()
        self._dragging = True
        rgb = (0, 0, 0) if self._tool == self.TOOL_ERASE else self._color
        self._image.putpixel((gx, gy), rgb)
        self.update()
        self.frame_changed.emit()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._dragging:
            return
        cell = self._pos_to_cell(event.position().x(), event.position().y())
        if cell is None:
            return
        gx, gy = cell

        if self._tool in (self.TOOL_LINE, self.TOOL_RECT) and self._drag_button == Qt.MouseButton.LeftButton:
            self._shape_end = (gx, gy)
            self.update()
            return

        rgb = (0, 0, 0) if (self._drag_button == Qt.MouseButton.RightButton or self._tool == self.TOOL_ERASE) else self._color
        if self._image.getpixel((gx, gy)) != rgb:
            self._image.putpixel((gx, gy), rgb)
            self.update()
            self.frame_changed.emit()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        if self._dragging and self._shape_start and self._shape_end:
            self._push_undo()
            pts = (
                self._bresenham_points(*self._shape_start, *self._shape_end)
                if self._tool == self.TOOL_LINE
                else self._rect_points(*self._shape_start, *self._shape_end)
            )
            for px, py in pts:
                if 0 <= px < self._grid_w and 0 <= py < self._grid_h:
                    self._image.putpixel((px, py), self._color)
            self._shape_start = None
            self._shape_end = None
            self.update()
            self.frame_changed.emit()
        self._dragging = False

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#070a0e"))
        ox, oy, cell = self._cell_geometry()

        pixels = self._image.load()
        onion_px = self._onion_image.load() if (
            self._onion_image is not None and self._onion_image.size == (self._grid_w, self._grid_h)
        ) else None

        preview_pts: set[tuple[int, int]] = set()
        if self._shape_start and self._shape_end:
            pts = (
                self._bresenham_points(*self._shape_start, *self._shape_end)
                if self._tool == self.TOOL_LINE
                else self._rect_points(*self._shape_start, *self._shape_end)
            )
            preview_pts = set(pts)

        grid_pen = QPen(QColor("#1e2733"))
        grid_pen.setWidth(1)

        for y in range(self._grid_h):
            for x in range(self._grid_w):
                r, g, b = self._color if (x, y) in preview_pts else pixels[x, y]
                rect_x = int(ox + x * cell)
                rect_y = int(oy + y * cell)
                rect_w = int(ox + (x + 1) * cell) - rect_x
                rect_h = int(oy + (y + 1) * cell) - rect_y

                if r == 0 and g == 0 and b == 0:
                    if onion_px is not None:
                        or_, og, ob = onion_px[x, y]
                        if or_ > 0 or og > 0 or ob > 0:
                            painter.fillRect(rect_x, rect_y, rect_w, rect_h, QColor(or_, og, ob, 60))
                        else:
                            painter.fillRect(rect_x, rect_y, rect_w, rect_h, QColor("#11161f"))
                    else:
                        painter.fillRect(rect_x, rect_y, rect_w, rect_h, QColor("#11161f"))
                else:
                    painter.fillRect(rect_x, rect_y, rect_w, rect_h, QColor(r, g, b))

                if self._show_grid and cell >= 5:
                    painter.setPen(grid_pen)
                    painter.drawRect(rect_x, rect_y, rect_w, rect_h)

        # Outer canvas border
        painter.setPen(QPen(QColor("#00a8c8"), 1))
        painter.drawRect(int(ox), int(oy), int(cell * self._grid_w), int(cell * self._grid_h))
        painter.end()
