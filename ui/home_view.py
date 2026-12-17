"""Home Hub screen displaying GMT Studio production modules."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from core.modules_registry import get_modules
from core.theme import ACCENT, BG_DARK, TEXT_SECONDARY
from ui.widgets.module_card import ModuleCard


class HomeView(QWidget):
    """Main landing hub with module selection cards."""

    module_selected = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        container = QWidget()
        container.setStyleSheet(f"background-color: {BG_DARK};")
        scroll.setWidget(container)

        root = QVBoxLayout(container)
        root.setContentsMargins(48, 40, 48, 40)
        root.setSpacing(28)

        # Hero header
        header_row = QHBoxLayout()
        header_row.setSpacing(16)

        accent_bar = QFrame()
        accent_bar.setFixedWidth(5)
        accent_bar.setMinimumHeight(58)
        accent_bar.setStyleSheet(f"background-color: {ACCENT}; border-radius: 2px;")
        header_row.addWidget(accent_bar)

        header_text = QVBoxLayout()
        header_text.setSpacing(6)

        title = QLabel("GMT STUDIO — Suite de Production Gabon Media Time")
        title.setObjectName("HeroTitle")
        title.setWordWrap(True)
        header_text.addWidget(title)

        subtitle = QLabel(
            "Sélectionnez un module de production audiovisuelle. "
            "Architecture modulaire prête pour les outils de rédaction, habillage et montage."
        )
        subtitle.setObjectName("HeroSubtitle")
        subtitle.setWordWrap(True)
        header_text.addWidget(subtitle)

        header_row.addLayout(header_text, 1)
        root.addLayout(header_row)

        # Divider
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: #242424;")
        root.addWidget(divider)

        section_lbl = QLabel("MODULES DISPONIBLES")
        section_lbl.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 12px; font-weight: 700; "
            "letter-spacing: 1.2px; background: transparent;"
        )
        root.addWidget(section_lbl)

        # 3-column module card grid
        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(22)

        modules = get_modules()
        for idx, mod in enumerate(modules):
            card = ModuleCard(mod, self)
            card.clicked.connect(self.module_selected.emit)
            row = idx // 3
            col = idx % 3
            grid.addWidget(card, row, col)

        for col in range(3):
            grid.setColumnStretch(col, 1)

        root.addLayout(grid)
        root.addStretch(1)
