"""Module 1: TV Lower-Third (Synthé) Generator view."""

from __future__ import annotations

import os
from functools import partial

from PIL import Image
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.config import AppConfig, load_config, save_config
from core.theme import open_path_in_file_manager
from core.synthe_renderer import (
    PRESET_COLORS,
    RESOLUTION_OPTIONS,
    SYNTHE_TEMPLATES,
    SyntheConfig,
    build_export_filename,
    render_synthe,
    render_synthe_with_meta,
)
from core.theme import ACCENT, BG_DARK, BORDER, BORDER_LIGHT, SURFACE
from ui.widgets.preview_canvas import PreviewCanvas


class SyntheView(QWidget):
    """Control panel + live 16:9 RGBA preview for TV synthé generation."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_config: AppConfig = load_config()
        self._syncing_ui: bool = False
        self._accent_color: str = self._app_config.last_accent_color or ACCENT
        self._last_rendered_image: Image.Image | None = None

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(15)
        self._render_timer.timeout.connect(self._render_preview_now)

        self._build_ui()
        self._apply_template("reportage", preserve_color=False)
        self._restore_saved_preferences()
        self._render_preview_now()

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Left Control Panel ----
        panel = QFrame()
        panel.setObjectName("ControlPanel")
        panel.setFixedWidth(460)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        panel_layout.addWidget(scroll)

        controls_container = QWidget()
        controls_container.setStyleSheet(f"background-color: {SURFACE};")
        controls_container.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        scroll.setWidget(controls_container)

        col = QVBoxLayout(controls_container)
        col.setContentsMargins(18, 18, 18, 22)
        col.setSpacing(14)

        # 1. Template & Resolution Card
        tpl_card = self._make_section_card("MODÈLE & FORMAT 16:9")
        tpl_layout = tpl_card.layout()

        tpl_layout.addWidget(self._field_label("Modèle de synthé"))
        self.template_combo = QComboBox()
        self.template_combo.setMinimumWidth(0)
        self.template_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for tpl_id, tpl in SYNTHE_TEMPLATES.items():
            self.template_combo.addItem(tpl.label, tpl_id)
        self.template_combo.currentIndexChanged.connect(self._on_template_changed)
        tpl_layout.addWidget(self.template_combo)

        tpl_layout.addWidget(self._field_label("Résolution de sortie (RGBA Transparent)"))
        self.resolution_combo = QComboBox()
        self.resolution_combo.setMinimumWidth(0)
        self.resolution_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for label, w, h in RESOLUTION_OPTIONS:
            self.resolution_combo.addItem(label, (w, h))
        self.resolution_combo.currentIndexChanged.connect(self._on_resolution_changed)
        tpl_layout.addWidget(self.resolution_combo)
        col.addWidget(tpl_card)

        # 2. Line 1 Card (Top Colored Block / Micro Trottoir Logo + Bar Color)
        l1_card = self._make_section_card("BLOC SUPÉRIEUR — ÉTIQUETTE / LIGNE 1")
        l1_layout = l1_card.layout()

        self.line1_text_group = QWidget()
        self.line1_text_group.setStyleSheet("background: transparent;")
        l1_text_col = QVBoxLayout(self.line1_text_group)
        l1_text_col.setContentsMargins(0, 0, 0, 0)
        l1_text_col.setSpacing(8)

        l1_text_col.addWidget(self._field_label("Texte ligne 1 (majuscules condensées)"))
        self.line1_edit = QLineEdit()
        self.line1_edit.setPlaceholderText("Ex : GABON")
        self.line1_edit.textChanged.connect(self._schedule_render)
        l1_text_col.addWidget(self.line1_edit)

        l1_text_col.addWidget(self._field_label("Taille de police"))
        l1_size_row, self.line1_minus_btn, self.line1_slider, self.line1_plus_btn, self.line1_size_lbl = (
            self._build_size_controls(24, 90, 66)
        )
        self.line1_slider.valueChanged.connect(self._on_line1_size_changed)
        self.line1_minus_btn.clicked.connect(lambda: self.line1_slider.setValue(self.line1_slider.value() - 2))
        self.line1_plus_btn.clicked.connect(lambda: self.line1_slider.setValue(self.line1_slider.value() + 2))
        l1_text_col.addLayout(l1_size_row)
        l1_layout.addWidget(self.line1_text_group)

        self.micro_logo_hint = QLabel("Logo officiel « Micro Trottoir » GMT TV intégré automatiquement.")
        self.micro_logo_hint.setWordWrap(True)
        self.micro_logo_hint.setStyleSheet(
            "color: #9EEAD3; background-color: #132B24; border: 1px solid #0E8A68; "
            "border-radius: 7px; padding: 8px 10px; font-size: 12px;"
        )
        self.micro_logo_hint.setVisible(False)
        l1_layout.addWidget(self.micro_logo_hint)

        l1_layout.addWidget(self._field_label("Couleur du bandeau"))
        color_row = QHBoxLayout()
        color_row.setSpacing(8)

        self.color_picker_btn = QPushButton(ACCENT)
        self.color_picker_btn.setMinimumWidth(0)
        self.color_picker_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.color_picker_btn.clicked.connect(self._choose_custom_color)
        color_row.addWidget(self.color_picker_btn, 1)

        self._swatch_buttons: list[QPushButton] = []
        for name, hex_code in PRESET_COLORS:
            sw = QPushButton()
            sw.setFixedSize(28, 28)
            sw.setToolTip(f"{name} ({hex_code})")
            sw.setCursor(Qt.CursorShape.PointingHandCursor)
            sw.setStyleSheet(
                f"background-color: {hex_code}; border: 1px solid #444444; border-radius: 6px; padding: 0px;"
            )
            sw.clicked.connect(partial(self._set_accent_color, hex_code))
            color_row.addWidget(sw)
            self._swatch_buttons.append(sw)

        l1_layout.addLayout(color_row)
        col.addWidget(l1_card)

        # 3. Line 2 Card (Bottom Black Block)
        l2_card = self._make_section_card("BLOC INFÉRIEUR — SUJET / LIGNE 2")
        l2_layout = l2_card.layout()

        self.line2_field_label = self._field_label("Texte ligne 2 (1 ligne dans bandeau fixe)")
        l2_layout.addWidget(self.line2_field_label)
        self.line2_edit = QPlainTextEdit()
        self.line2_edit.setPlaceholderText("Saisissez le sujet ou la fonction...")
        self.line2_edit.setFixedHeight(78)
        self.line2_edit.textChanged.connect(self._schedule_render)
        l2_layout.addWidget(self.line2_edit)

        l2_layout.addWidget(self._field_label("Taille de police"))
        l2_size_row, self.line2_minus_btn, self.line2_slider, self.line2_plus_btn, self.line2_size_lbl = (
            self._build_size_controls(16, 76, 51)
        )
        self.line2_slider.valueChanged.connect(self._on_line2_size_changed)
        self.line2_minus_btn.clicked.connect(lambda: self.line2_slider.setValue(self.line2_slider.value() - 2))
        self.line2_plus_btn.clicked.connect(lambda: self.line2_slider.setValue(self.line2_slider.value() + 2))
        l2_layout.addLayout(l2_size_row)

        self.auto_shrink_check = QCheckBox("Auto-réduction de la police (1 ligne fixe)")
        self.auto_shrink_check.setChecked(True)
        self.auto_shrink_check.setToolTip(
            "Le bandeau noir garde toujours sa largeur fixe (85 %). "
            "Si le texte dépasse, la police est réduite automatiquement jusqu'à 18 px."
        )
        self.auto_shrink_check.toggled.connect(self._schedule_render)
        l2_layout.addWidget(self.auto_shrink_check)
        col.addWidget(l2_card)

        # 4. Export Card
        exp_card = self._make_section_card("EXPORTATION .PNG TRANSPARENT")
        exp_layout = exp_card.layout()

        self.export_btn = QPushButton("Exporter en .PNG (Transparent)")
        self.export_btn.setObjectName("PrimaryButton")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.clicked.connect(self.export_png_dialog)
        exp_layout.addWidget(self.export_btn)

        self.quick_export_btn = QPushButton("⚡ Export rapide (Dossier favori)")
        self.quick_export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quick_export_btn.clicked.connect(self.quick_export_png)
        exp_layout.addWidget(self.quick_export_btn)

        exp_layout.addWidget(self._field_label("Dossier favori configuré"))
        folder_row = QHBoxLayout()
        folder_row.setSpacing(6)

        self.fav_dir_edit = QLineEdit(self._app_config.quick_export_dir)
        self.fav_dir_edit.setReadOnly(True)
        folder_row.addWidget(self.fav_dir_edit, 1)

        self.browse_dir_btn = QPushButton("Choisir...")
        self.browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_dir_btn.clicked.connect(self._choose_favorite_dir)
        folder_row.addWidget(self.browse_dir_btn)

        self.open_dir_btn = QPushButton("Ouvrir")
        self.open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_dir_btn.clicked.connect(self._open_favorite_dir)
        folder_row.addWidget(self.open_dir_btn)
        exp_layout.addLayout(folder_row)

        self.status_label = QLabel("Prêt — Aperçu RGBA mis à jour en temps réel.")
        self.status_label.setObjectName("StatusBannerMuted")
        self.status_label.setWordWrap(True)
        exp_layout.addWidget(self.status_label)

        col.addWidget(exp_card)
        col.addStretch(1)

        root.addWidget(panel)

        # ---- Right Live Preview Area ----
        right_panel = QWidget()
        right_panel.setStyleSheet(f"background-color: {BG_DARK};")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        toolbar = QFrame()
        toolbar.setObjectName("PreviewToolbar")
        toolbar.setFixedHeight(46)
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(18, 0, 18, 0)
        tb_layout.setSpacing(12)

        tb_title = QLabel("APERÇU TEMPS RÉEL 16:9")
        tb_title.setStyleSheet("color: #B3B3B3; font-size: 12px; font-weight: 700; letter-spacing: 0.8px; background: transparent;")
        tb_layout.addWidget(tb_title)

        self.preview_badge = QLabel("1920 × 1080 • RGBA Transparent")
        self.preview_badge.setObjectName("PreviewBadge")
        tb_layout.addWidget(self.preview_badge)

        tb_layout.addStretch(1)

        self.safe_guides_check = QCheckBox("Repères Safe Zone TV")
        self.safe_guides_check.toggled.connect(self._on_safe_guides_toggled)
        tb_layout.addWidget(self.safe_guides_check)

        right_layout.addWidget(toolbar)

        self.preview_canvas = PreviewCanvas(self)
        right_layout.addWidget(self.preview_canvas, 1)

        root.addWidget(right_panel, 1)

    @staticmethod
    def _make_section_card(title: str) -> QFrame:
        card = QFrame()
        card.setObjectName("SectionCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setObjectName("SectionTitle")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        return card

    @staticmethod
    def _field_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("FieldLabel")
        lbl.setWordWrap(True)
        return lbl

    @staticmethod
    def _build_size_controls(
        min_val: int,
        max_val: int,
        initial: int,
    ) -> tuple[QHBoxLayout, QPushButton, QSlider, QPushButton, QLabel]:
        row = QHBoxLayout()
        row.setSpacing(8)

        minus_btn = QPushButton("−")
        minus_btn.setObjectName("StepperButton")
        minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(min_val, max_val)
        slider.setValue(initial)

        plus_btn = QPushButton("+")
        plus_btn.setObjectName("StepperButton")
        plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        value_lbl = QLabel(f"{initial} px")
        value_lbl.setFixedWidth(48)
        value_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        value_lbl.setStyleSheet("color: #FFFFFF; font-weight: 700; background: transparent;")

        row.addWidget(minus_btn)
        row.addWidget(slider, 1)
        row.addWidget(plus_btn)
        row.addWidget(value_lbl)
        return row, minus_btn, slider, plus_btn, value_lbl

    def _restore_saved_preferences(self) -> None:
        self._syncing_ui = True
        try:
            saved_res = self._app_config.last_resolution
            for idx in range(self.resolution_combo.count()):
                w, h = self.resolution_combo.itemData(idx)
                if f"{w}x{h}" == saved_res:
                    self.resolution_combo.setCurrentIndex(idx)
                    break
            self.safe_guides_check.setChecked(self._app_config.show_safe_guides)
            self.preview_canvas.set_show_safe_guides(self._app_config.show_safe_guides)
            self._update_color_button_style()
        finally:
            self._syncing_ui = False

    def _apply_template(self, template_id: str, preserve_color: bool = True) -> None:
        tpl = SYNTHE_TEMPLATES[template_id]
        is_micro = tpl.layout == "micro_trottoir"
        is_grand = tpl.layout == "grand_reportage"
        self._syncing_ui = True
        try:
            self.line1_text_group.setVisible(not is_micro)
            if is_micro:
                self.micro_logo_hint.setText("Logo officiel « Micro Trottoir » GMT TV intégré automatiquement.")
                self.micro_logo_hint.setVisible(True)
            elif is_grand:
                self.micro_logo_hint.setText("Logo officiel « Le Grand Reportage » GMT TV intégré à gauche.")
                self.micro_logo_hint.setVisible(True)
            else:
                self.micro_logo_hint.setVisible(False)

            self.line2_field_label.setText(
                "Question Micro Trottoir (1 ligne dans bandeau vert)"
                if is_micro
                else "Texte ligne 2 (1 ligne dans bandeau fixe)"
            )

            self.line1_edit.setText(tpl.line1_default)
            self.line1_slider.setValue(tpl.line1_size)
            self.line1_size_lbl.setText(f"{tpl.line1_size} px")

            self.line2_edit.setPlainText(tpl.line2_default)
            self.line2_slider.setValue(tpl.line2_size)
            self.line2_size_lbl.setText(f"{tpl.line2_size} px")

            if not preserve_color:
                self._accent_color = self._app_config.last_accent_color or tpl.accent_color
                self._update_color_button_style()
        finally:
            self._syncing_ui = False
        self._render_preview_now()

    def _on_template_changed(self, _index: int) -> None:
        if self._syncing_ui:
            return
        tpl_id = self.template_combo.currentData()
        if tpl_id in SYNTHE_TEMPLATES:
            self._apply_template(tpl_id, preserve_color=True)

    def _on_resolution_changed(self, _index: int) -> None:
        w, h = self.resolution_combo.currentData()
        self.preview_badge.setText(f"{w} × {h} • RGBA Transparent")
        if not self._syncing_ui:
            self._app_config.last_resolution = f"{w}x{h}"
            save_config(self._app_config)
        self._schedule_render()

    def _on_line1_size_changed(self, value: int) -> None:
        self.line1_size_lbl.setText(f"{value} px")
        self._schedule_render()

    def _on_line2_size_changed(self, value: int) -> None:
        self.line2_size_lbl.setText(f"{value} px")
        self._schedule_render()

    def _on_safe_guides_toggled(self, checked: bool) -> None:
        self.preview_canvas.set_show_safe_guides(checked)
        if not self._syncing_ui:
            self._app_config.show_safe_guides = checked
            save_config(self._app_config)

    def _set_accent_color(self, hex_color: str) -> None:
        self._accent_color = hex_color.upper()
        self._update_color_button_style()
        self._app_config.last_accent_color = self._accent_color
        save_config(self._app_config)
        self._render_preview_now()

    def _choose_custom_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._accent_color), self, "Couleur du bandeau")
        if chosen.isValid():
            self._set_accent_color(chosen.name().upper())

    def _update_color_button_style(self) -> None:
        color = QColor(self._accent_color)
        luminance = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
        text_color = "#121212" if luminance > 165 else "#FFFFFF"
        self.color_picker_btn.setText(f"Couleur : {self._accent_color}")
        self.color_picker_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {self._accent_color};
                color: {text_color};
                border: 1px solid {BORDER_LIGHT};
                border-radius: 7px;
                padding: 6px 12px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                border-color: #FFFFFF;
            }}
            """
        )

    def _schedule_render(self) -> None:
        if self._syncing_ui:
            return
        self._render_timer.start()

    def current_synthe_config(self) -> SyntheConfig:
        """Build a SyntheConfig snapshot from the current UI controls."""
        w, h = self.resolution_combo.currentData()
        return SyntheConfig(
            template_id=str(self.template_combo.currentData() or "reportage"),
            width=int(w),
            height=int(h),
            line1_text=self.line1_edit.text(),
            line1_font_size=int(self.line1_slider.value()),
            line1_bg_color=self._accent_color,
            line2_text=self.line2_edit.toPlainText(),
            line2_font_size=int(self.line2_slider.value()),
            auto_shrink_font=self.auto_shrink_check.isChecked(),
            uppercase=True,
        )

    def _render_preview_now(self) -> None:
        cfg = self.current_synthe_config()
        self.preview_badge.setText(f"{cfg.width} × {cfg.height} • RGBA Transparent")
        result = render_synthe_with_meta(cfg)
        if result.effective_line2_size < cfg.line2_font_size:
            self.line2_size_lbl.setText(f"{result.effective_line2_size} px*")
            self.line2_size_lbl.setToolTip(
                f"Réduit automatiquement depuis {cfg.line2_font_size} px pour tenir sur une ligne"
            )
        else:
            self.line2_size_lbl.setText(f"{cfg.line2_font_size} px")
            self.line2_size_lbl.setToolTip("")
        self._last_rendered_image = result.image
        self.preview_canvas.set_pil_image(result.image)

    def _set_status(self, message: str, success: bool = True) -> None:
        self.status_label.setObjectName("StatusBanner" if success else "StatusBannerMuted")
        self.status_label.setText(message)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _choose_favorite_dir(self) -> None:
        start_dir = self._app_config.quick_export_dir
        if not os.path.isdir(start_dir):
            start_dir = os.path.expanduser("~")
        selected = QFileDialog.getExistingDirectory(self, "Choisir le dossier d'export rapide", start_dir)
        if selected:
            self._app_config.quick_export_dir = selected
            self.fav_dir_edit.setText(selected)
            save_config(self._app_config)
            self._set_status(f"Dossier favori mis à jour : {selected}", success=True)

    def _open_favorite_dir(self) -> None:
        target = self._app_config.quick_export_dir
        os.makedirs(target, exist_ok=True)
        try:
            open_path_in_file_manager(target)
        except Exception as exc:
            QMessageBox.warning(self, "Ouverture impossible", f"Impossible d'ouvrir le dossier :\n{exc}")

    def export_png_dialog(self) -> str | None:
        """Open a Save As dialog and export the transparent 16:9 PNG."""
        cfg = self.current_synthe_config()
        os.makedirs(self._app_config.quick_export_dir, exist_ok=True)
        suggested_name = build_export_filename(cfg.line1_text, cfg.width, cfg.height, cfg.template_id)
        suggested_path = os.path.join(self._app_config.quick_export_dir, suggested_name)

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exporter le synthé en PNG transparent",
            suggested_path,
            "Images PNG (*.png)",
        )
        if not path:
            return None
        if not path.lower().endswith(".png"):
            path += ".png"
        return self._save_rendered_png(path, cfg)

    def quick_export_png(self) -> str | None:
        """Save the rendered transparent PNG directly into the configured favorite folder."""
        cfg = self.current_synthe_config()
        target_dir = self._app_config.quick_export_dir
        os.makedirs(target_dir, exist_ok=True)
        filename = build_export_filename(cfg.line1_text, cfg.width, cfg.height, cfg.template_id)
        target_path = os.path.join(target_dir, filename)
        return self._save_rendered_png(target_path, cfg)

    def _save_rendered_png(self, path: str, cfg: SyntheConfig) -> str | None:
        try:
            image = render_synthe(cfg)
            image.save(path, format="PNG", optimize=True)
            filename = os.path.basename(path)
            self._set_status(f"Exporté : {filename} ({cfg.width}×{cfg.height} RGBA)", success=True)
            return path
        except Exception as exc:
            QMessageBox.critical(self, "Erreur d'export", f"Impossible d'enregistrer le fichier PNG :\n{exc}")
            self._set_status("Échec de l'export PNG.", success=False)
            return None
