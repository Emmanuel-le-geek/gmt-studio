"""Live 16:9 transparency checkerboard preview widget."""

from __future__ import annotations

from PIL import Image
from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPaintEvent, QPen, QPixmap
from PyQt6.QtWidgets import QWidget

from core.theme import ACCENT, BG_DARK, BORDER_LIGHT


class PreviewCanvas(QWidget):
    """Displays a 16:9 RGBA image over a Photoshop-style transparency checkerboard."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._show_safe_guides: bool = False
        self.setMinimumSize(480, 270)

    def set_pil_image(self, image: Image.Image) -> None:
        """Convert a Pillow RGBA image into an owned QPixmap and repaint."""
        rgba = image.convert("RGBA")
        raw_bytes = rgba.tobytes("raw", "RGBA")
        qimage = QImage(
            raw_bytes,
            rgba.width,
            rgba.height,
            rgba.width * 4,
            QImage.Format.Format_RGBA8888,
        ).copy()
        self._pixmap = QPixmap.fromImage(qimage)
        self.update()

    def set_show_safe_guides(self, enabled: bool) -> None:
        """Toggle broadcast 5% action-safe and 10% title-safe overlays."""
        self._show_safe_guides = bool(enabled)
        self.update()

    def _compute_16_9_rect(self) -> QRect:
        pad = 24
        avail_w = max(160, self.width() - 2 * pad)
        avail_h = max(90, self.height() - 2 * pad)

        target_w = avail_w
        target_h = int(round(target_w * 9.0 / 16.0))
        if target_h > avail_h:
            target_h = avail_h
            target_w = int(round(target_h * 16.0 / 9.0))

        x = (self.width() - target_w) // 2
        y = (self.height() - target_h) // 2
        return QRect(x, y, target_w, target_h)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        painter.fillRect(self.rect(), QColor(BG_DARK))

        viewport = self._compute_16_9_rect()
        painter.save()
        painter.setClipRect(viewport)

        # Draw transparency checkerboard inside the 16:9 viewport
        tile = 14
        light = QColor("#666666")
        dark = QColor("#505050")
        painter.fillRect(viewport, dark)

        start_x = viewport.left()
        start_y = viewport.top()
        end_x = viewport.right() + 1
        end_y = viewport.bottom() + 1

        row = 0
        y = start_y
        while y < end_y:
            col = 0
            x = start_x
            while x < end_x:
                if (row + col) % 2 == 0:
                    painter.fillRect(x, y, tile, tile, light)
                col += 1
                x += tile
            row += 1
            y += tile

        if self._pixmap is not None and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                viewport.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(viewport.topLeft(), scaled)

        if self._show_safe_guides:
            # 5% Action Safe (emerald dashed)
            action_pen = QPen(QColor(ACCENT), 1, Qt.PenStyle.DashLine)
            painter.setPen(action_pen)
            ax_m = int(round(viewport.width() * 0.05))
            ay_m = int(round(viewport.height() * 0.05))
            painter.drawRect(
                viewport.left() + ax_m,
                viewport.top() + ay_m,
                viewport.width() - 2 * ax_m,
                viewport.height() - 2 * ay_m,
            )
            # 12% Bottom Margin / Title Safe reference (amber dashed)
            title_pen = QPen(QColor("#F59E0B"), 1, Qt.PenStyle.DotLine)
            painter.setPen(title_pen)
            tx_m = int(round(viewport.width() * 0.05))
            ty_top = int(round(viewport.height() * 0.10))
            ty_bot = int(round(viewport.height() * 0.12))
            painter.drawRect(
                viewport.left() + tx_m,
                viewport.top() + ty_top,
                viewport.width() - 2 * tx_m,
                viewport.height() - ty_top - ty_bot,
            )

        painter.restore()

        # Crisp frame border around 16:9 canvas
        painter.setPen(QPen(QColor(BORDER_LIGHT), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(viewport.adjusted(0, 0, -1, -1))
        painter.end()
