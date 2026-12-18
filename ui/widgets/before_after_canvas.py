"""Interactive Before/After split-comparison canvas for GMT Studio Module 3."""

from __future__ import annotations

import os

from PIL import Image
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import QWidget

from core.theme import ACCENT, BG_DARK, BORDER_LIGHT, TEXT_MUTED, TEXT_PRIMARY

SUPPORTED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def _pil_to_pixmap(pil_img: Image.Image) -> QPixmap:
    rgba = pil_img.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimg = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888).copy()
    return QPixmap.fromImage(qimg)


class BeforeAfterCanvas(QWidget):
    """Canvas displaying original photo and optional Before/After split comparison."""

    file_dropped = pyqtSignal(str)
    split_changed = pyqtSignal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumSize(340, 340)

        self._original_pixmap: QPixmap | None = None
        self._retouched_pixmap: QPixmap | None = None
        self._split_ratio: float = 0.5
        self._show_original: bool = False
        self._dragging: bool = False

    def has_image(self) -> bool:
        """Return True if at least an original image is loaded."""
        return self._original_pixmap is not None

    def has_retouched(self) -> bool:
        """Return True if a retouched image is loaded alongside the original."""
        return self._original_pixmap is not None and self._retouched_pixmap is not None

    def set_original_only(self, original_pil: Image.Image) -> None:
        """Display the loaded original image cleanly before any retouch is applied."""
        self._original_pixmap = _pil_to_pixmap(original_pil)
        self._retouched_pixmap = None
        self._show_original = False
        self._dragging = False
        self.unsetCursor()
        self.update()

    def set_images(self, original_pil: Image.Image, retouched_pil: Image.Image) -> None:
        """Set both original and retouched preview images."""
        self._original_pixmap = _pil_to_pixmap(original_pil)
        self._retouched_pixmap = _pil_to_pixmap(retouched_pil)
        self.update()

    def update_retouched(self, retouched_pil: Image.Image) -> None:
        """Update only the retouched side without resetting the split divider."""
        self._retouched_pixmap = _pil_to_pixmap(retouched_pil)
        self.update()

    def set_split_ratio(self, ratio: float) -> None:
        """Programmatically move the Before/After divider (0.0 .. 1.0)."""
        clamped = max(0.02, min(0.98, float(ratio)))
        if abs(clamped - self._split_ratio) > 1e-4:
            self._split_ratio = clamped
            self.split_changed.emit(self._split_ratio)
            self.update()

    def set_show_original(self, enabled: bool) -> None:
        """Temporarily show the full unedited original image while held."""
        if self._show_original != bool(enabled):
            self._show_original = bool(enabled)
            self.update()

    def _compute_image_rect(self) -> QRectF:
        if self._original_pixmap is None or self._original_pixmap.isNull():
            return QRectF()
        pw = self._original_pixmap.width()
        ph = self._original_pixmap.height()
        if pw <= 0 or ph <= 0:
            return QRectF()

        pad = 16.0
        avail_w = max(40.0, self.width() - 2.0 * pad)
        avail_h = max(40.0, self.height() - 2.0 * pad)
        scale = min(avail_w / pw, avail_h / ph)
        draw_w = pw * scale
        draw_h = ph * scale
        x = (self.width() - draw_w) / 2.0
        y = (self.height() - draw_h) / 2.0
        return QRectF(x, y, draw_w, draw_h)

    def _update_split_from_x(self, mouse_x: float) -> None:
        rect = self._compute_image_rect()
        if rect.width() <= 1.0:
            return
        ratio = (mouse_x - rect.left()) / rect.width()
        self.set_split_ratio(ratio)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        mime = event.mimeData()
        if mime and mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    ext = os.path.splitext(url.toLocalFile())[1].lower()
                    if ext in SUPPORTED_IMAGE_EXTS:
                        event.acceptProposedAction()
                        return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        mime = event.mimeData()
        if mime and mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile():
                    local_path = url.toLocalFile()
                    if os.path.splitext(local_path)[1].lower() in SUPPORTED_IMAGE_EXTS:
                        self.file_dropped.emit(local_path)
                        event.acceptProposedAction()
                        return
        event.ignore()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.has_retouched() and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self.setCursor(Qt.CursorShape.SplitHCursor)
            self._update_split_from_x(event.position().x())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.has_retouched():
            rect = self._compute_image_rect()
            if self._dragging:
                self._update_split_from_x(event.position().x())
                event.accept()
                return
            if rect.contains(event.position()):
                self.setCursor(Qt.CursorShape.SplitHCursor)
            else:
                self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    @staticmethod
    def _draw_pill_label(painter: QPainter, x: float, y: float, text: str, accent: bool = False) -> None:
        font = QFont(painter.font().family(), 9, QFont.Weight.Bold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        pill_w = tw + 18
        pill_h = th + 8
        pill_rect = QRectF(x, y, pill_w, pill_h)

        painter.setPen(QPen(QColor(ACCENT) if accent else QColor("#4A4A4A"), 1))
        painter.setBrush(QColor(19, 43, 36, 225) if accent else QColor(18, 18, 18, 210))
        painter.drawRoundedRect(pill_rect, 6, 6)

        painter.setPen(QColor("#9EEAD3") if accent else QColor(TEXT_PRIMARY))
        painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, text)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        painter.fillRect(self.rect(), QColor(BG_DARK))

        if self._original_pixmap is None:
            box_w = min(400, max(240, self.width() - 48))
            box_h = min(220, max(160, self.height() - 60))
            box = QRectF(
                (self.width() - box_w) / 2.0,
                (self.height() - box_h) / 2.0,
                box_w,
                box_h,
            )
            pen = QPen(QColor(BORDER_LIGHT), 1.5, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(QColor("#181818"))
            painter.drawRoundedRect(box, 12, 12)

            base_family = painter.font().family()
            painter.setPen(QColor(TEXT_PRIMARY))
            painter.setFont(QFont(base_family, 11, QFont.Weight.Bold))
            painter.drawText(
                QRectF(box.left(), box.center().y() - 38, box.width(), 28),
                Qt.AlignmentFlag.AlignCenter,
                "Aperçu Photo & Avant / Après",
            )
            painter.setPen(QColor(TEXT_MUTED))
            painter.setFont(QFont(base_family, 9))
            painter.drawText(
                QRectF(box.left() + 18, box.center().y() - 4, box.width() - 36, 54),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Importez une photo (JPG, PNG, WEBP) ou glissez-la ici\n"
                "puis comparez avec le rendu ChatGPT ou les réglages locaux.",
            )
            painter.end()
            return

        img_rect = self._compute_image_rect()
        target_rect = img_rect.toRect()

        painter.setPen(QPen(QColor("#2A2A2A"), 1))
        painter.setBrush(QColor("#0D0D0D"))
        painter.drawRect(target_rect.adjusted(-1, -1, 1, 1))

        if self._retouched_pixmap is None:
            painter.drawPixmap(target_rect, self._original_pixmap)
            self._draw_pill_label(painter, img_rect.left() + 12, img_rect.top() + 12, "ORIGINAL", accent=False)
            painter.end()
            return

        if self._show_original:
            painter.drawPixmap(target_rect, self._original_pixmap)
            self._draw_pill_label(painter, img_rect.left() + 12, img_rect.top() + 12, "ORIGINAL (BRUT)", accent=False)
            painter.end()
            return

        # Right side: retouched result (scaled into target_rect even if ChatGPT returned a slightly different size)
        painter.drawPixmap(target_rect, self._retouched_pixmap)

        # Left side: clipped original image
        split_x = img_rect.left() + img_rect.width() * self._split_ratio
        left_clip = QRect(
            target_rect.left(),
            target_rect.top(),
            max(0, int(round(split_x - target_rect.left()))),
            target_rect.height(),
        )
        painter.save()
        painter.setClipRect(left_clip)
        painter.drawPixmap(target_rect, self._original_pixmap)
        painter.restore()

        # Vertical divider + emerald handle
        painter.setPen(QPen(QColor(255, 255, 255, 230), 2))
        painter.drawLine(QPointF(split_x, img_rect.top()), QPointF(split_x, img_rect.bottom()))

        handle_y = img_rect.center().y()
        handle_r = 15.0
        painter.setPen(QPen(QColor("#FFFFFF"), 2))
        painter.setBrush(QColor(ACCENT))
        painter.drawEllipse(QPointF(split_x, handle_y), handle_r, handle_r)

        painter.setPen(QColor("#FFFFFF"))
        painter.setFont(QFont(painter.font().family(), 8, QFont.Weight.Bold))
        painter.drawText(
            QRectF(split_x - handle_r, handle_y - handle_r, handle_r * 2, handle_r * 2),
            Qt.AlignmentFlag.AlignCenter,
            "◀ ▶",
        )

        if split_x - img_rect.left() > 82:
            self._draw_pill_label(painter, img_rect.left() + 12, img_rect.top() + 12, "AVANT", accent=False)
        if img_rect.right() - split_x > 82:
            self._draw_pill_label(painter, img_rect.right() - 74, img_rect.top() + 12, "APRÈS", accent=True)

        painter.end()
