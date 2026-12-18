"""Interactive module card widget for the GMT Studio Home hub."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from core.modules_registry import ModuleDefinition
from core.theme import ACCENT, BORDER, BORDER_LIGHT, SURFACE, SURFACE_ELEVATED, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY


class _ModulePreviewIcon(QWidget):
    """Minimal vector thumbnail inside each module card."""

    def __init__(self, module_id: str, active: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._module_id = module_id
        self._active = active
        self.setFixedSize(64, 44)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        frame_color = QColor("#222222") if self._active else QColor("#181818")
        border_color = QColor(ACCENT) if self._active else QColor("#2E2E2E")
        painter.setBrush(frame_color)
        painter.setPen(QPen(border_color, 1.5))
        painter.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 7, 7)

        if self._active and self._module_id == "photo_retouch":
            # Split Before/After portrait card with emerald divider handle
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#2F2F2F"))
            painter.drawRoundedRect(6, 5, 26, 34, 4, 4)
            painter.setBrush(QColor("#1A3A31"))
            painter.drawRoundedRect(32, 5, 26, 34, 4, 4)

            painter.setBrush(QColor("#525252"))
            painter.drawEllipse(24, 11, 16, 15)
            painter.drawRoundedRect(18, 27, 28, 10, 4, 4)

            painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
            painter.drawLine(32, 4, 32, 40)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(ACCENT))
            painter.drawEllipse(28, 18, 8, 8)
        elif self._active and self._module_id == "photo_frame":
            # Miniature portrait silhouette + emerald VôVô frame with bottom-right notch
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#383838"))
            painter.drawEllipse(26, 12, 12, 12)
            painter.drawRoundedRect(21, 25, 22, 11, 4, 4)

            painter.setPen(QPen(QColor(ACCENT), 2))
            painter.drawLine(9, 8, 55, 8)
            painter.drawLine(9, 8, 9, 36)
            painter.drawLine(9, 36, 43, 36)
            painter.drawLine(55, 8, 55, 29)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(ACCENT))
            painter.drawRoundedRect(44, 29, 13, 9, 2, 2)
        elif self._active:
            # Miniature lower-third silhouette representing GMT synthé
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(ACCENT))
            painter.drawRect(8, 17, 22, 9)
            painter.setBrush(QColor("#050505"))
            painter.drawRect(13, 24, 42, 11)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRect(16, 28, 30, 2)
        else:
            # Neutral placeholder grid lines for upcoming modules
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#2E2E2E"))
            painter.drawRoundedRect(10, 13, 44, 6, 3, 3)
            painter.drawRoundedRect(10, 24, 30, 6, 3, 3)

        painter.end()


class ModuleCard(QFrame):
    """Selectable card representing a GMT Studio production module."""

    clicked = pyqtSignal(str)

    def __init__(self, module: ModuleDefinition, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.module = module
        self._is_active = module.status == "active"

        self.setObjectName("ModuleCard")
        self.setMinimumHeight(238)
        self.setMaximumWidth(400)

        if self._is_active:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setStyleSheet(
                f"""
                QFrame#ModuleCard {{
                    background-color: {SURFACE};
                    border: 1px solid {BORDER_LIGHT};
                    border-radius: 14px;
                }}
                QFrame#ModuleCard:hover {{
                    background-color: {SURFACE_ELEVATED};
                    border: 1px solid {ACCENT};
                }}
                """
            )
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.setStyleSheet(
                f"""
                QFrame#ModuleCard {{
                    background-color: #171717;
                    border: 1px dashed {BORDER};
                    border-radius: 14px;
                }}
                """
            )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        # Header row: miniature icon + status badge
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.addWidget(_ModulePreviewIcon(module.id, self._is_active, self))
        top_row.addStretch(1)

        badge = QLabel(module.badge.upper())
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if self._is_active:
            badge.setStyleSheet(
                f"""
                background-color: #132B24;
                color: #72E5BE;
                border: 1px solid {ACCENT};
                border-radius: 11px;
                padding: 3px 10px;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.6px;
                """
            )
        else:
            badge.setStyleSheet(
                f"""
                background-color: #202020;
                color: {TEXT_MUTED};
                border: 1px solid {BORDER};
                border-radius: 11px;
                padding: 3px 10px;
                font-size: 11px;
                font-weight: 600;
                letter-spacing: 0.4px;
                """
            )
        top_row.addWidget(badge, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top_row)

        # Title + subtitle
        title_lbl = QLabel(module.title)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet(
            f"color: {TEXT_PRIMARY if self._is_active else TEXT_MUTED}; "
            "font-size: 17px; font-weight: 700; background: transparent;"
        )
        layout.addWidget(title_lbl)

        sub_lbl = QLabel(module.subtitle)
        sub_lbl.setStyleSheet(
            f"color: {ACCENT if self._is_active else '#555555'}; "
            "font-size: 12px; font-weight: 600; background: transparent;"
        )
        layout.addWidget(sub_lbl)

        desc_lbl = QLabel(module.description)
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(
            f"color: {TEXT_SECONDARY if self._is_active else '#5E5E5E'}; "
            "font-size: 13px; line-height: 1.4; background: transparent;"
        )
        layout.addWidget(desc_lbl)
        layout.addStretch(1)

        # Footer action cue
        footer = QLabel("Ouvrir le module →" if self._is_active else "Bientôt disponible")
        footer.setStyleSheet(
            f"color: {'#72E5BE' if self._is_active else TEXT_MUTED}; "
            "font-size: 12px; font-weight: 700; background: transparent;"
        )
        layout.addWidget(footer)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._is_active and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.module.id)
            event.accept()
            return
        super().mousePressEvent(event)
