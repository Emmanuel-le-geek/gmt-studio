"""Interactive drag-and-zoom canvas for Module 2: Habillage Photo Invités."""

from __future__ import annotations

import os

from PIL import Image
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap, QWheelEvent
from PyQt6.QtWidgets import QWidget

from core.photo_frame_renderer import compute_photo_rect, load_guest_photo
from core.theme import ACCENT, BG_DARK, BORDER_LIGHT, TEXT_SECONDARY


def _pil_to_qpixmap(image: Image.Image) -> QPixmap:
    rgba = image.convert("RGBA")
    raw_bytes = rgba.tobytes("raw", "RGBA")
    qimage = QImage(
        raw_bytes,
        rgba.width,
        rgba.height,
        rgba.width * 4,
        QImage.Format.Format_RGBA8888,
    ).copy()
    return QPixmap.fromImage(qimage)


class InteractiveFrameCanvas(QWidget):
    """Displays guest photo behind a transparent PNG frame with mouse drag & wheel zoom."""

    offset_changed = pyqtSignal(float, float)
    zoom_changed = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(480, 340)
        self.setMouseTracking(True)

        self._frame_pixmap: QPixmap | None = None
        self._frame_size: tuple[int, int] = (1694, 1284)

        self._photo_pixmap: QPixmap | None = None
        self._photo_size: tuple[int, int] = (0, 0)

        self._zoom: float = 1.0
        self._offset_x: float = 0.0
        self._offset_y: float = 0.0

        self._dragging: bool = False
        self._drag_last_pos: QPointF = QPointF()

    def set_frame(self, frame_path: str) -> tuple[int, int]:
        """Load the transparent PNG frame overlay and return its native (width, height)."""
        if os.path.isfile(frame_path):
            with Image.open(frame_path) as img:
                rgba = img.convert("RGBA")
                self._frame_size = rgba.size
                self._frame_pixmap = _pil_to_qpixmap(rgba)
        else:
            self._frame_pixmap = None
        self.update()
        return self._frame_size

    def set_photo(self, photo_path: str | None) -> tuple[int, int]:
        """Load the guest photo (with EXIF orientation applied) and return its (width, height)."""
        if photo_path and os.path.isfile(photo_path):
            rgba = load_guest_photo(photo_path)
            self._photo_size = rgba.size
            self._photo_pixmap = _pil_to_qpixmap(rgba)
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self._photo_pixmap = None
            self._photo_size = (0, 0)
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()
        return self._photo_size

    def set_transform_params(self, zoom_percent: int, offset_x: float, offset_y: float) -> None:
        """Update zoom (%) and frame-space offsets, triggering an immediate repaint."""
        self._zoom = max(0.20, min(3.00, zoom_percent / 100.0))
        self._offset_x = float(offset_x)
        self._offset_y = float(offset_y)
        self.update()

    def _compute_viewport(self) -> QRect:
        pad = 24
        avail_w = max(160, self.width() - 2 * pad)
        avail_h = max(120, self.height() - 2 * pad)

        fw, fh = self._frame_size
        aspect = fw / max(1, fh)

        target_w = avail_w
        target_h = int(round(target_w / aspect))
        if target_h > avail_h:
            target_h = avail_h
            target_w = int(round(target_h * aspect))

        x = (self.width() - target_w) // 2
        y = (self.height() - target_h) // 2
        return QRect(x, y, target_w, target_h)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor(BG_DARK))

        viewport = self._compute_viewport()
        painter.save()
        painter.setClipRect(viewport)

        # Photoshop-style checkerboard behind transparent regions
        tile = 14
        light = QColor("#666666")
        dark = QColor("#505050")
        painter.fillRect(viewport, dark)
        y = viewport.top()
        row = 0
        while y <= viewport.bottom():
            x = viewport.left()
            col = 0
            while x <= viewport.right():
                if (row + col) % 2 == 0:
                    painter.fillRect(x, y, tile, tile, light)
                col += 1
                x += tile
            row += 1
            y += tile

        fw, fh = self._frame_size
        view_scale = viewport.width() / max(1, fw)

        # Layer 1: Guest photo positioned behind the frame
        if self._photo_pixmap is not None and not self._photo_pixmap.isNull():
            pw, ph = self._photo_size
            px, py, scaled_w, scaled_h = compute_photo_rect(
                fw,
                fh,
                pw,
                ph,
                zoom=self._zoom,
                offset_x=self._offset_x,
                offset_y=self._offset_y,
            )
            dest_rect = QRectF(
                viewport.left() + px * view_scale,
                viewport.top() + py * view_scale,
                scaled_w * view_scale,
                scaled_h * view_scale,
            )
            source_rect = QRectF(0, 0, self._photo_pixmap.width(), self._photo_pixmap.height())
            painter.drawPixmap(dest_rect, self._photo_pixmap, source_rect)
        else:
            painter.setPen(QColor(TEXT_SECONDARY))
            painter.drawText(
                viewport,
                Qt.AlignmentFlag.AlignCenter,
                "Importez la photo de l'invité\npuis glissez / zoomez directement ici",
            )

        # Layer 2: Transparent PNG frame on top
        if self._frame_pixmap is not None and not self._frame_pixmap.isNull():
            dest_frame = QRectF(viewport)
            src_frame = QRectF(0, 0, self._frame_pixmap.width(), self._frame_pixmap.height())
            painter.drawPixmap(dest_frame, self._frame_pixmap, src_frame)

        painter.restore()

        # Frame border highlight
        border_color = QColor(ACCENT) if self._dragging else QColor(BORDER_LIGHT)
        painter.setPen(QPen(border_color, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(viewport.adjusted(0, 0, -1, -1))
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._photo_pixmap is not None:
            viewport = self._compute_viewport()
            if viewport.contains(event.position().toPoint()):
                self._dragging = True
                self._drag_last_pos = event.position()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.update()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and self._photo_pixmap is not None:
            viewport = self._compute_viewport()
            fw, _ = self._frame_size
            view_scale = viewport.width() / max(1, fw)
            delta = event.position() - self._drag_last_pos
            self._drag_last_pos = event.position()

            self._offset_x += delta.x() / max(1e-4, view_scale)
            self._offset_y += delta.y() / max(1e-4, view_scale)
            self.offset_changed.emit(self._offset_x, self._offset_y)
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if self._photo_pixmap is not None else Qt.CursorShape.ArrowCursor
            )
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._photo_pixmap is not None:
            delta_y = event.angleDelta().y()
            if delta_y != 0:
                step = 8 if delta_y > 0 else -8
                current_pct = int(round(self._zoom * 100))
                new_pct = max(20, min(300, current_pct + step))
                if new_pct != current_pct:
                    self._zoom = new_pct / 100.0
                    self.zoom_changed.emit(new_pct)
                    self.update()
                event.accept()
                return
        super().wheelEvent(event)
