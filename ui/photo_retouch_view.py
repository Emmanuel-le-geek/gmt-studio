"""Module 3: Retouche Photo Pro — Shared ChatGPT studio + 100% local OpenCV retoucher."""

from __future__ import annotations

import os
from functools import partial

from PIL import Image
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.config import AppConfig, load_config
from core.photo_retouch_engine import (
    RETOUCH_PRESETS,
    RetouchSettings,
    apply_retouch,
    build_retouch_export_filename,
    export_retouched_photo,
    get_preset_settings,
    load_retouch_source,
    make_preview_image,
)
from core.theme import BG_DARK, BORDER, SURFACE, open_path_in_file_manager
from ui.chatgpt_retouch_panel import (
    CHATGPT_URL,
    DEFAULT_CHATGPT_RETOUCH_PROMPT,
    GMT_PROMPT_KEY_PHRASES,
    GMT_PROMPT_MASK_LABEL,
    WEBENGINE_AVAILABLE,
    ChatGPTRetouchPanel,
    _is_image_download,
    _unique_download_filename,
    build_chatgpt_inject_js,
    build_chatgpt_prompt_guard_js,
    create_locked_prompt_edit,
    get_chatgpt_downloads_dir,
    get_chatgpt_webengine_storage_dir,
)
from ui.widgets.before_after_canvas import BeforeAfterCanvas

_SLIDER_SPECS: list[tuple[str, str, int, int, str]] = [
    ("auto_white_balance", "Balance des blancs auto", 0, 100, " %"),
    ("exposure", "Exposition", -100, 100, ""),
    ("shadows", "Ombres / Éclairage visage", -100, 100, ""),
    ("highlights", "Hautes lumières", -100, 100, ""),
    ("temperature", "Chaleur / Teint", -100, 100, ""),
    ("contrast", "Contraste & Clarté", -100, 100, ""),
    ("vibrance", "Vibrance", -100, 100, ""),
    ("skin_smooth", "Lissage peau", 0, 100, " %"),
    ("denoise", "Réduction du bruit", 0, 100, " %"),
    ("sharpness", "Netteté (Yeux / Détails)", 0, 100, " %"),
]


class PhotoRetouchView(QWidget):
    """Module 3 view: 3-zone Before/After comparator, ChatGPT prompt & actions, shared ChatGPT panel."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_config: AppConfig = load_config()
        self._export_dir: str = self._app_config.quick_export_dir
        self._source_path: str | None = None
        self._full_image: Image.Image | None = None
        self._preview_source: Image.Image | None = None
        self._external_result_path: str | None = None
        self._external_result_image: Image.Image | None = None
        self._result_mode: str = "none"  # "none" | "external" | "local"
        self._settings: RetouchSettings = RetouchSettings()
        self._syncing_ui: bool = False

        self._sliders: dict[str, QSlider] = {}
        self._value_labels: dict[str, QLabel] = {}
        self._slider_meta: dict[str, tuple[int, str]] = {
            key: (min_val, suffix) for key, _, min_val, _, suffix in _SLIDER_SPECS
        }
        self._preset_buttons: dict[str, QPushButton] = {}

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(35)
        self._preview_timer.timeout.connect(self.render_preview_now)

        self._build_ui()
        self._sync_sliders_from_settings()

    @property
    def _web_page(self):
        return self.chatgpt_panel._web_page

    @_web_page.setter
    def _web_page(self, value) -> None:
        self.chatgpt_panel._web_page = value

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(3)
        root.addWidget(splitter, 1)

        # ZONE 1 (LEFT): Original Preview + Before/After Split Comparator
        left_zone = QWidget()
        left_zone.setStyleSheet(f"background-color: {BG_DARK};")
        left_layout = QVBoxLayout(left_zone)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)

        left_tb = QFrame()
        left_tb.setObjectName("PreviewToolbar")
        left_tb.setFixedHeight(48)
        ltb_layout = QHBoxLayout(left_tb)
        ltb_layout.setContentsMargins(12, 0, 12, 0)
        ltb_layout.setSpacing(8)

        preview_title = QLabel("APERÇU AVANT / APRÈS")
        preview_title.setObjectName("PreviewBadge")
        ltb_layout.addWidget(preview_title)

        self.res_badge = QLabel("Aucune photo")
        self.res_badge.setObjectName("PreviewBadge")
        ltb_layout.addWidget(self.res_badge)

        ltb_layout.addStretch(1)

        self.hold_original_btn = QPushButton("Voir l'original")
        self.hold_original_btn.setObjectName("NavHomeButton")
        self.hold_original_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hold_original_btn.setToolTip("Maintenir appuyé pour afficher uniquement l'original")
        self.hold_original_btn.setEnabled(False)
        self.hold_original_btn.pressed.connect(lambda: self.canvas.set_show_original(True))
        self.hold_original_btn.released.connect(lambda: self.canvas.set_show_original(False))
        ltb_layout.addWidget(self.hold_original_btn)

        self.center_split_btn = QPushButton("50 %")
        self.center_split_btn.setObjectName("NavHomeButton")
        self.center_split_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.center_split_btn.setToolTip("Recentrer la barre Avant / Après à 50 %")
        self.center_split_btn.setEnabled(False)
        self.center_split_btn.clicked.connect(lambda: self.canvas.set_split_ratio(0.5))
        ltb_layout.addWidget(self.center_split_btn)

        left_layout.addWidget(left_tb)

        self.canvas = BeforeAfterCanvas(self)
        self.canvas.file_dropped.connect(self.load_photo_file)
        left_layout.addWidget(self.canvas, 1)
        splitter.addWidget(left_zone)

        # ZONE 2 (CENTER): ChatGPT Prompt + Quick Actions + Local OpenCV Tab
        center_panel = QFrame()
        center_panel.setObjectName("ControlPanel")
        center_panel.setMinimumWidth(355)
        center_panel.setMaximumWidth(500)
        center_panel.setStyleSheet(
            f"QFrame#ControlPanel {{ background-color: {SURFACE}; "
            f"border-left: 1px solid {BORDER}; border-right: 1px solid {BORDER}; }}"
        )
        center_layout = QVBoxLayout(center_panel)
        center_layout.setContentsMargins(10, 10, 10, 10)
        center_layout.setSpacing(8)

        self.mode_tabs = QTabWidget(center_panel)
        center_layout.addWidget(self.mode_tabs, 1)

        self.mode_tabs.addTab(self._build_chatgpt_controls_tab(), "Assistant ChatGPT")
        self.mode_tabs.addTab(self._build_local_opencv_tab(), "Réglages locaux (OpenCV)")
        splitter.addWidget(center_panel)

        # ZONE 3 (RIGHT): Shared Embedded ChatGPT Browser
        self.chatgpt_panel = ChatGPTRetouchPanel(
            show_prompt_bar=False,
            closable=False,
            lazy_load=False,
            download_question_template=(
                "L'image « {filename} » a été téléchargée.\n\n"
                "Voulez-vous la charger immédiatement dans le comparateur Avant / Après ?"
            ),
            parent=self,
        )
        self.chatgpt_panel.setMinimumWidth(360)
        self.chatgpt_panel.image_ready.connect(self.load_retouched_result_file)
        self.chatgpt_panel.status_message.connect(self._set_status)
        splitter.addWidget(self.chatgpt_panel)

        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 3)
        splitter.setStretchFactor(2, 5)
        splitter.setSizes([440, 400, 500])

    def _build_chatgpt_controls_tab(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        body = QWidget()
        body.setStyleSheet(f"background-color: {SURFACE};")
        body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        scroll.setWidget(body)

        col = QVBoxLayout(body)
        col.setContentsMargins(10, 12, 10, 16)
        col.setSpacing(12)

        # 1. Source & Retouched Import + Quick Actions
        src_card = self._make_section_card("1. PHOTO SOURCE & RÉSULTAT")
        src_layout = src_card.layout()

        self.import_btn = QPushButton("Importer une photo")
        self.import_btn.setObjectName("PrimaryButton")
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.clicked.connect(self._choose_photo)
        src_layout.addWidget(self.import_btn)

        self.photo_info_lbl = QLabel("Aucune photo chargée (JPG, PNG, WEBP) — glissez-la à gauche.")
        self.photo_info_lbl.setObjectName("MutedLabel")
        self.photo_info_lbl.setWordWrap(True)
        src_layout.addWidget(self.photo_info_lbl)

        self.open_photo_dir_btn = QPushButton("Ouvrir le dossier de la photo")
        self.open_photo_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_photo_dir_btn.setEnabled(False)
        self.open_photo_dir_btn.clicked.connect(self._open_photo_folder)
        src_layout.addWidget(self.open_photo_dir_btn)

        self.import_retouched_btn = QPushButton("Importer le résultat retouché")
        self.import_retouched_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_retouched_btn.clicked.connect(self._choose_retouched_result)
        src_layout.addWidget(self.import_retouched_btn)

        self.retouched_info_lbl = QLabel("Aucun résultat retouché chargé.")
        self.retouched_info_lbl.setObjectName("MutedLabel")
        self.retouched_info_lbl.setWordWrap(True)
        src_layout.addWidget(self.retouched_info_lbl)
        col.addWidget(src_card)

        # 2. Locked Professional GMT Retouch Prompt
        prompt_card = self._make_section_card("2. PROMPT DE RETOUCHE PRO GMT")
        prompt_layout = prompt_card.layout()

        prompt_hint = QLabel(
            "1) Ajoutez votre photo dans ChatGPT à droite  "
            "2) Cliquez sur « Insérer dans ChatGPT »  "
            "3) Envoyez puis téléchargez l'image retouchée."
        )
        prompt_hint.setObjectName("MutedLabel")
        prompt_hint.setWordWrap(True)
        prompt_layout.addWidget(prompt_hint)

        self.prompt_edit = create_locked_prompt_edit(height=175)
        prompt_layout.addWidget(self.prompt_edit)

        self.insert_prompt_btn = QPushButton("Insérer dans ChatGPT")
        self.insert_prompt_btn.setObjectName("PrimaryButton")
        self.insert_prompt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.insert_prompt_btn.clicked.connect(self.insert_prompt_into_chatgpt)
        prompt_layout.addWidget(self.insert_prompt_btn)
        col.addWidget(prompt_card)

        # 3. Full-Resolution Export
        export_card = self._make_section_card("3. EXPORTATION PLEIN FORMAT")
        export_layout = export_card.layout()

        export_layout.addWidget(self._field_label("Format d'export"))
        self.format_combo = QComboBox()
        self.format_combo.addItem("JPG haute qualité (95 %)", ".jpg")
        self.format_combo.addItem("PNG sans perte (pleine résolution)", ".png")
        export_layout.addWidget(self.format_combo)

        export_layout.addWidget(self._field_label("Dossier d'exportation"))
        dir_row = QHBoxLayout()
        dir_row.setSpacing(6)
        self.export_dir_edit = QLineEdit(self._export_dir)
        self.export_dir_edit.setReadOnly(True)
        dir_row.addWidget(self.export_dir_edit, 1)

        self.choose_dir_btn = QPushButton("Choisir")
        self.choose_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.choose_dir_btn.clicked.connect(self._choose_export_dir)
        dir_row.addWidget(self.choose_dir_btn)

        self.open_dir_btn = QPushButton("Ouvrir")
        self.open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_dir_btn.setToolTip("Ouvrir le dossier d'export")
        self.open_dir_btn.clicked.connect(self._open_export_dir)
        dir_row.addWidget(self.open_dir_btn)
        export_layout.addLayout(dir_row)

        self.export_btn = QPushButton("Exporter JPG/PNG (plein format)")
        self.export_btn.setObjectName("PrimaryButton")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.export_dialog)
        export_layout.addWidget(self.export_btn)

        self.status_label = QLabel("Prêt — Importez une photo ou utilisez ChatGPT à droite.")
        self.status_label.setObjectName("StatusBannerMuted")
        self.status_label.setWordWrap(True)
        export_layout.addWidget(self.status_label)
        col.addWidget(export_card)

        col.addStretch(1)
        return scroll

    def _build_local_opencv_tab(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        body = QWidget()
        body.setStyleSheet(f"background-color: {SURFACE};")
        body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        scroll.setWidget(body)

        col = QVBoxLayout(body)
        col.setContentsMargins(10, 12, 10, 16)
        col.setSpacing(12)

        info_lbl = QLabel(
            "Mode 100 % hors ligne (OpenCV) : ajustez directement votre photo sans connexion Internet."
        )
        info_lbl.setObjectName("MutedLabel")
        info_lbl.setWordWrap(True)
        col.addWidget(info_lbl)

        preset_card = self._make_section_card("PRÉRÉGLAGES LOCAUX (1 CLIC)")
        preset_layout = preset_card.layout()

        preset_grid = QGridLayout()
        preset_grid.setSpacing(8)
        for idx, preset_id in enumerate(["auto_studio_gmt", "reportage_exterieur", "portrait_doux", "reset"]):
            label, _ = RETOUCH_PRESETS[preset_id]
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(partial(self.apply_preset, preset_id))
            preset_grid.addWidget(btn, idx // 2, idx % 2)
            self._preset_buttons[preset_id] = btn
        preset_layout.addLayout(preset_grid)
        col.addWidget(preset_card)

        adjust_card = self._make_section_card("RÉGLAGES FINS (TEMPS RÉEL)")
        adjust_layout = adjust_card.layout()

        for key, label, min_val, max_val, suffix in _SLIDER_SPECS:
            header_row = QHBoxLayout()
            header_row.setContentsMargins(0, 2, 0, 0)
            name_lbl = self._field_label(label)
            val_lbl = QLabel("0")
            val_lbl.setObjectName("FieldLabel")
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            val_lbl.setFixedWidth(54)
            header_row.addWidget(name_lbl, 1)
            header_row.addWidget(val_lbl)
            adjust_layout.addLayout(header_row)

            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(min_val, max_val)
            slider.setValue(0)
            slider.valueChanged.connect(partial(self._on_slider_changed, key))
            adjust_layout.addWidget(slider)

            self._sliders[key] = slider
            self._value_labels[key] = val_lbl

        col.addWidget(adjust_card)
        col.addStretch(1)
        return scroll

    @staticmethod
    def _make_section_card(title: str) -> QFrame:
        card = QFrame()
        card.setObjectName("SectionCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setObjectName("SectionTitle")
        layout.addWidget(heading)
        return card

    @staticmethod
    def _field_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("FieldLabel")
        return lbl

    def _format_slider_value(self, key: str, value: int) -> str:
        min_val, suffix = self._slider_meta[key]
        if min_val < 0 and value > 0:
            return f"+{value}{suffix}"
        return f"{value}{suffix}"

    def _sync_sliders_from_settings(self) -> None:
        self._syncing_ui = True
        try:
            for key, slider in self._sliders.items():
                val = int(round(getattr(self._settings, key)))
                slider.setValue(val)
                self._value_labels[key].setText(self._format_slider_value(key, val))
        finally:
            self._syncing_ui = False

    def _set_status(self, message: str, success: bool = True) -> None:
        self.status_label.setObjectName("StatusBanner" if success else "StatusBannerMuted")
        self.status_label.setText(message)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def insert_prompt_into_chatgpt(self) -> None:
        """Delegate direct ChatGPT prompt injection to the shared ChatGPT panel."""
        self.chatgpt_panel.insert_prompt_into_chatgpt()

    def _choose_photo(self) -> None:
        start_dir = os.path.expanduser("~/Pictures")
        if not os.path.isdir(start_dir):
            start_dir = os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importer une photo originale",
            start_dir,
            "Images (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff);;Tous les fichiers (*.*)",
        )
        if not path:
            return
        self.load_photo_file(path)

    def load_photo_file(self, path: str) -> None:
        """Load the original photo into Zone 1 cleanly while awaiting a retouched version."""
        try:
            loaded = load_retouch_source(path)
        except Exception as exc:
            QMessageBox.critical(self, "Import impossible", f"Impossible de charger cette image :\n{exc}")
            return

        self._source_path = path
        self._full_image = loaded
        self._preview_source = make_preview_image(loaded, max_side=1400)
        self._external_result_path = None
        self._external_result_image = None
        self._result_mode = "none"
        self._settings = RetouchSettings()
        self._sync_sliders_from_settings()

        self.canvas.set_original_only(self._preview_source)
        self.hold_original_btn.setEnabled(False)
        self.center_split_btn.setEnabled(False)
        self.open_photo_dir_btn.setEnabled(True)
        self.export_btn.setEnabled(True)

        w, h = loaded.size
        self.photo_info_lbl.setText(f"{os.path.basename(path)} ({w} × {h} px)")
        self.retouched_info_lbl.setText("En attente d'un résultat ChatGPT ou d'un réglage OpenCV.")
        self.res_badge.setText(f"{w} × {h} px • Original chargé")
        self._set_status(
            "Photo chargée — Cliquez sur « Insérer dans ChatGPT » ou utilisez l'onglet Réglages locaux.",
            success=True,
        )

    def _choose_retouched_result(self) -> None:
        downloads_dir = get_chatgpt_downloads_dir()
        if os.path.isdir(downloads_dir) and any(os.scandir(downloads_dir)):
            start_dir = downloads_dir
        elif self._source_path and os.path.isdir(os.path.dirname(self._source_path)):
            start_dir = os.path.dirname(self._source_path)
        else:
            start_dir = os.path.expanduser("~/Downloads")
            if not os.path.isdir(start_dir):
                start_dir = os.path.expanduser("~")

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importer le résultat retouché (ChatGPT)",
            start_dir,
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff);;Tous les fichiers (*.*)",
        )
        if not path:
            return
        self.load_retouched_result_file(path)

    def load_retouched_result_file(self, path: str) -> None:
        """Load an external retouched image (e.g. from ChatGPT) into the Before/After comparator."""
        try:
            retouched_full = load_retouch_source(path)
        except Exception as exc:
            QMessageBox.critical(self, "Import impossible", f"Impossible de charger le résultat :\n{exc}")
            return

        self._external_result_path = path
        self._external_result_image = retouched_full
        self._result_mode = "external"

        retouched_preview = make_preview_image(retouched_full, max_side=1400)
        if self._preview_source is not None:
            self.canvas.set_images(self._preview_source, retouched_preview)
        else:
            self.canvas.set_images(retouched_preview, retouched_preview)

        self.canvas.set_show_original(False)
        self.canvas.set_split_ratio(0.5)
        self.hold_original_btn.setEnabled(True)
        self.center_split_btn.setEnabled(True)
        self.export_btn.setEnabled(True)

        rw, rh = retouched_full.size
        self.retouched_info_lbl.setText(f"Résultat ChatGPT : {os.path.basename(path)} ({rw} × {rh} px)")
        self.res_badge.setText(f"{rw} × {rh} px • Comparateur Avant / Après")
        self._set_status("Comparateur Avant / Après prêt — Glissez la barre verticale.", success=True)

    def _open_photo_folder(self) -> None:
        if not self._source_path:
            return
        folder = os.path.dirname(os.path.abspath(self._source_path))
        if not os.path.isdir(folder):
            return
        try:
            open_path_in_file_manager(folder)
        except Exception as exc:
            QMessageBox.warning(self, "Ouverture impossible", f"Impossible d'ouvrir le dossier :\n{exc}")

    def apply_preset(self, preset_id: str) -> None:
        """Apply a named one-click local OpenCV preset and switch preview to local mode."""
        label, _ = RETOUCH_PRESETS[preset_id]
        self._settings = get_preset_settings(preset_id)
        self._sync_sliders_from_settings()
        if self._preview_source is not None:
            self._result_mode = "local"
            self.render_preview_now()
            self._set_status(f"Préréglage local appliqué : {label}", success=True)

    def _on_slider_changed(self, key: str, value: int) -> None:
        self._value_labels[key].setText(self._format_slider_value(key, value))
        if self._syncing_ui:
            return
        setattr(self._settings, key, float(value))
        if self._preview_source is not None:
            self._result_mode = "local"
            self._preview_timer.start()

    def render_preview_now(self) -> None:
        """Re-render the resized preview copy immediately using local OpenCV settings."""
        if self._preview_source is None:
            return
        self._result_mode = "local"
        retouched = apply_retouch(self._preview_source, self._settings)
        self.canvas.set_images(self._preview_source, retouched)
        self.hold_original_btn.setEnabled(True)
        self.center_split_btn.setEnabled(True)
        self.export_btn.setEnabled(True)
        w, h = self._full_image.size if self._full_image is not None else self._preview_source.size
        self.retouched_info_lbl.setText("Rendu actif : réglages locaux OpenCV (hors ligne)")
        self.res_badge.setText(f"{w} × {h} px • Comparateur Avant / Après")

    def _choose_export_dir(self) -> None:
        start_dir = self._export_dir if os.path.isdir(self._export_dir) else os.path.expanduser("~")
        selected = QFileDialog.getExistingDirectory(self, "Choisir le dossier d'export", start_dir)
        if selected:
            self._export_dir = selected
            self.export_dir_edit.setText(selected)
            self._set_status(f"Dossier d'export : {selected}", success=True)

    def _open_export_dir(self) -> None:
        target = self._export_dir
        os.makedirs(target, exist_ok=True)
        try:
            open_path_in_file_manager(target)
        except Exception as exc:
            QMessageBox.warning(self, "Ouverture impossible", f"Impossible d'ouvrir le dossier :\n{exc}")

    def export_to_path(self, output_path: str) -> str | None:
        """Save the active result (ChatGPT full-res or local OpenCV pipeline) to PNG/JPG."""
        if self._result_mode == "external" and self._external_result_image is not None:
            try:
                export_retouched_photo(
                    self._external_result_image,
                    RetouchSettings(),
                    output_path,
                    jpg_quality=95,
                )
            except Exception as exc:
                QMessageBox.critical(self, "Erreur d'exportation", f"Impossible d'enregistrer l'image :\n{exc}")
                return None
        elif self._full_image is not None:
            try:
                export_retouched_photo(self._full_image, self._settings, output_path, jpg_quality=95)
            except Exception as exc:
                QMessageBox.critical(self, "Erreur d'exportation", f"Impossible d'enregistrer l'image :\n{exc}")
                return None
        else:
            QMessageBox.information(
                self,
                "Aucune photo",
                "Importez d'abord une photo ou un résultat retouché avant d'exporter.",
            )
            return None

        self._export_dir = os.path.dirname(output_path) or self._export_dir
        self.export_dir_edit.setText(self._export_dir)
        self._set_status(f"Export réussi : {os.path.basename(output_path)}", success=True)
        return output_path

    def export_dialog(self) -> str | None:
        """Open Save As dialog pre-filled with destination directory and chosen format."""
        if self._full_image is None and self._external_result_image is None:
            QMessageBox.information(
                self,
                "Aucune photo",
                "Importez d'abord une photo ou un résultat retouché avant d'exporter.",
            )
            return None

        os.makedirs(self._export_dir, exist_ok=True)
        ext = str(self.format_combo.currentData() or ".jpg")
        ref_path = self._external_result_path if self._result_mode == "external" else self._source_path
        suggested_name = build_retouch_export_filename(ref_path, ext)
        suggested_path = os.path.join(self._export_dir, suggested_name)

        if ext == ".png":
            filters = "Image PNG (*.png);;Image JPEG (*.jpg *.jpeg)"
        else:
            filters = "Image JPEG (*.jpg *.jpeg);;Image PNG (*.png)"

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exporter la photo retouchée (plein format)",
            suggested_path,
            filters,
        )
        if not path:
            return None
        if os.path.splitext(path)[1].lower() not in (".jpg", ".jpeg", ".png"):
            path += ext
        return self.export_to_path(path)

    def cleanup_webengine(self) -> None:
        """Delegate WebEngine page cleanup to the shared ChatGPT panel."""
        self._preview_timer.stop()
        self.chatgpt_panel.cleanup_webengine()
