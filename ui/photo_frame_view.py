"""Module 2: Guest Photo Framing & Overlay View (Habillage Photo Invités)."""

from __future__ import annotations

import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.config import AppConfig, load_config
from core.theme import BG_DARK, BORDER, SURFACE, open_path_in_file_manager
from ui.chatgpt_retouch_panel import ChatGPTRetouchPanel
from core.photo_frame_renderer import (
    PhotoFrameConfig,
    build_photo_export_filename,
    export_photo_frame,
    get_frame_size,
    import_frame_file,
    list_available_frames,
    user_cadres_dir,
)
from ui.widgets.frame_canvas import InteractiveFrameCanvas


class PhotoFrameView(QWidget):
    """Control panel + interactive drag/zoom preview for guest photo overlays."""

    _NUDGE_STEP = 15.0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_config: AppConfig = load_config()
        self._photo_path: str | None = None
        self._frame_path: str = ""
        self._frame_size: tuple[int, int] = (1694, 1284)
        self._offset_x: float = 0.0
        self._offset_y: float = 0.0
        self._syncing_ui: bool = False

        self._build_ui()
        self.refresh_frames()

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

        controls = QWidget()
        controls.setStyleSheet(f"background-color: {SURFACE};")
        controls.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        scroll.setWidget(controls)

        col = QVBoxLayout(controls)
        col.setContentsMargins(18, 18, 18, 22)
        col.setSpacing(14)

        # 1. Guest Photo Import Card
        photo_card = self._make_section_card("1. PHOTO DE L'INVITÉ")
        photo_layout = photo_card.layout()

        self.import_photo_btn = QPushButton("Importer la photo de l'invité")
        self.import_photo_btn.setObjectName("PrimaryButton")
        self.import_photo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_photo_btn.clicked.connect(self._choose_guest_photo)
        photo_layout.addWidget(self.import_photo_btn)

        self.photo_info_lbl = QLabel("Aucune photo importée (JPG, PNG, WEBP, BMP)")
        self.photo_info_lbl.setObjectName("MutedLabel")
        self.photo_info_lbl.setWordWrap(True)
        photo_layout.addWidget(self.photo_info_lbl)

        ai_actions = QHBoxLayout()
        ai_actions.setSpacing(8)
        self.chatgpt_toggle_btn = QPushButton("Retoucher la photo (ChatGPT)")
        self.chatgpt_toggle_btn.setCheckable(True)
        self.chatgpt_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chatgpt_toggle_btn.setToolTip("Ouvrir le panneau ChatGPT pour retoucher la photo")
        self.chatgpt_toggle_btn.toggled.connect(self.toggle_chatgpt_panel)
        ai_actions.addWidget(self.chatgpt_toggle_btn, 1)

        self.open_photo_dir_btn = QPushButton("Dossier photo")
        self.open_photo_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_photo_dir_btn.setToolTip("Ouvrir le dossier de la photo d'invité")
        self.open_photo_dir_btn.setEnabled(False)
        self.open_photo_dir_btn.clicked.connect(self._open_photo_folder)
        ai_actions.addWidget(self.open_photo_dir_btn)
        photo_layout.addLayout(ai_actions)
        col.addWidget(photo_card)

        # 2. Frame Template Selector Card (assets/cadres/)
        frame_card = self._make_section_card("2. MODÈLE D'HABILLAGE (PNG TRANSPARENT)")
        frame_layout = frame_card.layout()

        frame_layout.addWidget(self._field_label("Modèle d'habillage"))
        self.frame_combo = QComboBox()
        self.frame_combo.setMinimumWidth(0)
        self.frame_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.frame_combo.currentIndexChanged.connect(self._on_frame_selected)
        frame_layout.addWidget(self.frame_combo)

        frame_actions = QHBoxLayout()
        frame_actions.setSpacing(8)

        self.add_frame_btn = QPushButton("+ Ajouter un cadre (.PNG)")
        self.add_frame_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_frame_btn.clicked.connect(self._add_custom_frame)
        frame_actions.addWidget(self.add_frame_btn, 1)

        self.refresh_frames_btn = QPushButton("Actualiser")
        self.refresh_frames_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_frames_btn.clicked.connect(self.refresh_frames)
        frame_actions.addWidget(self.refresh_frames_btn)

        self.open_cadres_btn = QPushButton("Dossier")
        self.open_cadres_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_cadres_btn.setToolTip("Ouvrir le dossier des cadres")
        self.open_cadres_btn.clicked.connect(self._open_cadres_folder)
        frame_actions.addWidget(self.open_cadres_btn)
        frame_layout.addLayout(frame_actions)

        self.frame_res_lbl = QLabel("Résolution de sortie : 1694 × 1284 px")
        self.frame_res_lbl.setObjectName("FieldLabel")
        frame_layout.addWidget(self.frame_res_lbl)
        col.addWidget(frame_card)

        # 3. Framing Controls Card (Zoom + Position)
        crop_card = self._make_section_card("3. CADRAGE & POSITION DE LA PHOTO")
        crop_layout = crop_card.layout()

        crop_layout.addWidget(self._field_label("Zoom de la photo (20 % à 300 %)"))
        zoom_row = QHBoxLayout()
        zoom_row.setSpacing(8)

        self.zoom_minus_btn = QPushButton("−")
        self.zoom_minus_btn.setObjectName("StepperButton")
        self.zoom_minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.zoom_minus_btn.clicked.connect(lambda: self.zoom_slider.setValue(self.zoom_slider.value() - 5))

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(20, 300)
        self.zoom_slider.setValue(100)
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider_changed)

        self.zoom_plus_btn = QPushButton("+")
        self.zoom_plus_btn.setObjectName("StepperButton")
        self.zoom_plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.zoom_plus_btn.clicked.connect(lambda: self.zoom_slider.setValue(self.zoom_slider.value() + 5))

        self.zoom_lbl = QLabel("100 %")
        self.zoom_lbl.setFixedWidth(48)
        self.zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.zoom_lbl.setStyleSheet("color: #FFFFFF; font-weight: 700; background: transparent;")

        zoom_row.addWidget(self.zoom_minus_btn)
        zoom_row.addWidget(self.zoom_slider, 1)
        zoom_row.addWidget(self.zoom_plus_btn)
        zoom_row.addWidget(self.zoom_lbl)
        crop_layout.addLayout(zoom_row)

        crop_layout.addWidget(self._field_label("Déplacement fin derrière le cadre"))
        nudge_grid = QGridLayout()
        nudge_grid.setSpacing(6)

        self.btn_up = QPushButton("▲ Haut")
        self.btn_down = QPushButton("▼ Bas")
        self.btn_left = QPushButton("◄ Gauche")
        self.btn_right = QPushButton("Droite ►")
        self.btn_center = QPushButton("Centrer la photo")

        for btn in (self.btn_up, self.btn_down, self.btn_left, self.btn_right, self.btn_center):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.btn_up.clicked.connect(lambda: self.nudge_photo(0.0, -self._NUDGE_STEP))
        self.btn_down.clicked.connect(lambda: self.nudge_photo(0.0, self._NUDGE_STEP))
        self.btn_left.clicked.connect(lambda: self.nudge_photo(-self._NUDGE_STEP, 0.0))
        self.btn_right.clicked.connect(lambda: self.nudge_photo(self._NUDGE_STEP, 0.0))
        self.btn_center.clicked.connect(self.center_photo)

        nudge_grid.addWidget(self.btn_up, 0, 1)
        nudge_grid.addWidget(self.btn_left, 1, 0)
        nudge_grid.addWidget(self.btn_center, 1, 1)
        nudge_grid.addWidget(self.btn_right, 1, 2)
        nudge_grid.addWidget(self.btn_down, 2, 1)
        crop_layout.addLayout(nudge_grid)

        hint_lbl = QLabel("Astuce : glissez la photo dans l'aperçu à droite et utilisez la molette pour zoomer.")
        hint_lbl.setObjectName("MutedLabel")
        hint_lbl.setWordWrap(True)
        crop_layout.addWidget(hint_lbl)
        col.addWidget(crop_card)

        # 4. Export Card
        exp_card = self._make_section_card("4. EXPORTATION PLEINE RÉSOLUTION")
        exp_layout = exp_card.layout()

        self.export_btn = QPushButton("Exporter le visuel (.JPG / .PNG)")
        self.export_btn.setObjectName("PrimaryButton")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.clicked.connect(self.export_visual_dialog)
        exp_layout.addWidget(self.export_btn)

        self.status_label = QLabel("Prêt — Importez une photo d'invité pour commencer.")
        self.status_label.setObjectName("StatusBannerMuted")
        self.status_label.setWordWrap(True)
        exp_layout.addWidget(self.status_label)
        col.addWidget(exp_card)

        col.addStretch(1)
        root.addWidget(panel)

        # ---- Right Interactive Preview ----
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

        tb_title = QLabel("APERÇU INTERACTIF — HABILLAGE PHOTO")
        tb_title.setStyleSheet(
            "color: #B3B3B3; font-size: 12px; font-weight: 700; letter-spacing: 0.8px; background: transparent;"
        )
        tb_layout.addWidget(tb_title)

        self.preview_badge = QLabel("1694 × 1284 px • Zoom 100 %")
        self.preview_badge.setObjectName("PreviewBadge")
        tb_layout.addWidget(self.preview_badge)

        tb_layout.addStretch(1)

        quick_center_btn = QPushButton("Centrer")
        quick_center_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quick_center_btn.clicked.connect(self.center_photo)
        tb_layout.addWidget(quick_center_btn)

        right_layout.addWidget(toolbar)

        self.canvas = InteractiveFrameCanvas(self)
        self.canvas.offset_changed.connect(self._on_canvas_offset_changed)
        self.canvas.zoom_changed.connect(self._on_canvas_zoom_changed)
        right_layout.addWidget(self.canvas, 1)

        self.main_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(3)
        self.main_splitter.addWidget(right_panel)

        self.chatgpt_panel = ChatGPTRetouchPanel(
            show_prompt_bar=True,
            closable=True,
            lazy_load=True,
            apply_button_text="Appliquer le résultat au cadre",
            download_question_template=(
                "L'image « {filename} » a été téléchargée.\n\n"
                "Voulez-vous l'appliquer directement derrière le cadre PNG "
                "(en conservant votre réglage de cadrage) ?"
            ),
            parent=self,
        )
        self.chatgpt_panel.setMinimumWidth(360)
        self.chatgpt_panel.setStyleSheet(f"border-left: 1px solid {BORDER}; background-color: {BG_DARK};")
        self.chatgpt_panel.setVisible(False)
        self.chatgpt_panel.close_requested.connect(lambda: self.toggle_chatgpt_panel(False))
        self.chatgpt_panel.status_message.connect(self._set_status)
        self.chatgpt_panel.image_ready.connect(self.apply_retouched_photo_file)
        self.main_splitter.addWidget(self.chatgpt_panel)
        self.main_splitter.setStretchFactor(0, 3)
        self.main_splitter.setStretchFactor(1, 2)

        root.addWidget(self.main_splitter, 1)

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

    def refresh_frames(self, select_path: str | None = None) -> None:
        """Scan assets/cadres/ and populate the frame selector combo box."""
        previous_path = select_path or self._frame_path
        frames = list_available_frames()

        self._syncing_ui = True
        try:
            self.frame_combo.clear()
            selected_idx = 0
            for idx, (label, path) in enumerate(frames):
                self.frame_combo.addItem(label, path)
                if previous_path and os.path.normcase(path) == os.path.normcase(previous_path):
                    selected_idx = idx
            if self.frame_combo.count() > 0:
                self.frame_combo.setCurrentIndex(selected_idx)
                self._load_selected_frame(self.frame_combo.currentData())
        finally:
            self._syncing_ui = False

    def _load_selected_frame(self, frame_path: str) -> None:
        if not frame_path or not os.path.isfile(frame_path):
            return
        self._frame_path = frame_path
        self._frame_size = self.canvas.set_frame(frame_path)
        w, h = self._frame_size
        self.frame_res_lbl.setText(f"Résolution de sortie : {w} × {h} px")
        self._update_preview_badge()

    def _on_frame_selected(self, _index: int) -> None:
        if self._syncing_ui:
            return
        frame_path = self.frame_combo.currentData()
        if frame_path:
            self._load_selected_frame(str(frame_path))

    def _add_custom_frame(self) -> None:
        start_dir = user_cadres_dir()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Ajouter un cadre d'habillage (.PNG transparent)",
            start_dir,
            "Images PNG (*.png)",
        )
        if not path:
            return
        try:
            imported = import_frame_file(path)
            self.refresh_frames(select_path=imported)
            self._set_status(f"Cadre ajouté : {os.path.basename(imported)}", success=True)
        except Exception as exc:
            QMessageBox.critical(self, "Cadre invalide", f"Impossible d'importer ce fichier PNG :\n{exc}")

    def _open_cadres_folder(self) -> None:
        target = user_cadres_dir()
        os.makedirs(target, exist_ok=True)
        try:
            open_path_in_file_manager(target)
        except Exception as exc:
            QMessageBox.warning(self, "Ouverture impossible", f"Impossible d'ouvrir le dossier :\n{exc}")

    def _choose_guest_photo(self) -> None:
        start_dir = os.path.expanduser("~/Pictures")
        if not os.path.isdir(start_dir):
            start_dir = os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importer la photo de l'invité",
            start_dir,
            "Images (*.jpg *.jpeg *.png *.webp *.bmp *.gif *.tif *.tiff);;Tous les fichiers (*.*)",
        )
        if not path:
            return
        self.load_photo_file(path)

    def toggle_chatgpt_panel(self, visible: bool) -> None:
        """Show or hide the embedded ChatGPT retouching sidebar on the right."""
        want = bool(visible)
        self.chatgpt_toggle_btn.blockSignals(True)
        try:
            self.chatgpt_toggle_btn.setChecked(want)
        finally:
            self.chatgpt_toggle_btn.blockSignals(False)

        if want:
            self.chatgpt_panel.ensure_browser_loaded()
            self.chatgpt_panel.setVisible(True)
            self.main_splitter.setSizes([560, 440])
            self._set_status(
                "ChatGPT Studio ouvert — Ajoutez la photo, cliquez sur « Insérer dans ChatGPT » puis appliquez.",
                success=True,
            )
        else:
            self.chatgpt_panel.setVisible(False)

    def _open_photo_folder(self) -> None:
        if not self._photo_path:
            return
        folder = os.path.dirname(os.path.abspath(self._photo_path))
        if not os.path.isdir(folder):
            return
        try:
            open_path_in_file_manager(folder)
        except Exception as exc:
            QMessageBox.warning(self, "Ouverture impossible", f"Impossible d'ouvrir le dossier :\n{exc}")

    def apply_retouched_photo_file(self, path: str) -> None:
        """Apply a ChatGPT-retouched photo behind the active PNG frame while preserving framing."""
        self.load_photo_file(path, preserve_framing=True)

    def load_photo_file(self, path: str, preserve_framing: bool = False) -> None:
        """Load a guest photo behind the frame, optionally keeping existing zoom/offset."""
        try:
            pw, ph = self.canvas.set_photo(path)
            self._photo_path = path
            self.open_photo_dir_btn.setEnabled(True)
            if preserve_framing:
                self.canvas.set_transform_params(self.zoom_slider.value(), self._offset_x, self._offset_y)
                status_msg = "Photo retouchée appliquée derrière le cadre (cadrage conservé)."
            else:
                self._offset_x = 0.0
                self._offset_y = 0.0
                self._syncing_ui = True
                try:
                    self.zoom_slider.setValue(100)
                    self.zoom_lbl.setText("100 %")
                finally:
                    self._syncing_ui = False
                self.canvas.set_transform_params(100, 0.0, 0.0)
                status_msg = "Photo chargée — Glissez ou zoomez pour ajuster le cadrage."
            self.photo_info_lbl.setText(f"{os.path.basename(path)} ({pw} × {ph} px)")
            self._update_preview_badge()
            self._set_status(status_msg, success=True)
        except Exception as exc:
            QMessageBox.critical(self, "Import impossible", f"Impossible de charger la photo :\n{exc}")

    def _on_zoom_slider_changed(self, value: int) -> None:
        self.zoom_lbl.setText(f"{value} %")
        self._update_preview_badge()
        if not self._syncing_ui:
            self.canvas.set_transform_params(value, self._offset_x, self._offset_y)

    def _on_canvas_zoom_changed(self, new_zoom: int) -> None:
        self._syncing_ui = True
        try:
            self.zoom_slider.setValue(new_zoom)
            self.zoom_lbl.setText(f"{new_zoom} %")
        finally:
            self._syncing_ui = False
        self._update_preview_badge()

    def _on_canvas_offset_changed(self, offset_x: float, offset_y: float) -> None:
        self._offset_x = offset_x
        self._offset_y = offset_y

    def nudge_photo(self, dx: float, dy: float) -> None:
        """Move the photo by (dx, dy) in frame pixel coordinates."""
        self._offset_x += dx
        self._offset_y += dy
        self.canvas.set_transform_params(self.zoom_slider.value(), self._offset_x, self._offset_y)

    def center_photo(self) -> None:
        """Reset photo offsets to center (and keep current zoom)."""
        self._offset_x = 0.0
        self._offset_y = 0.0
        self.canvas.set_transform_params(self.zoom_slider.value(), 0.0, 0.0)

    def _update_preview_badge(self) -> None:
        w, h = self._frame_size
        self.preview_badge.setText(f"{w} × {h} px • Zoom {self.zoom_slider.value()} %")

    def current_config(self) -> PhotoFrameConfig:
        """Build a PhotoFrameConfig snapshot from current UI controls."""
        return PhotoFrameConfig(
            frame_path=self._frame_path,
            photo_path=self._photo_path,
            zoom=self.zoom_slider.value() / 100.0,
            offset_x=self._offset_x,
            offset_y=self._offset_y,
        )

    def _set_status(self, message: str, success: bool = True) -> None:
        self.status_label.setObjectName("StatusBanner" if success else "StatusBannerMuted")
        self.status_label.setText(message)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def export_visual_dialog(self) -> str | None:
        """Open a Save dialog and export the composed full-resolution JPG or PNG."""
        if not self._frame_path or not os.path.isfile(self._frame_path):
            QMessageBox.warning(self, "Cadre manquant", "Aucun modèle de cadre n'est sélectionné.")
            return None
        if not self._photo_path:
            QMessageBox.warning(self, "Photo manquante", "Veuillez d'abord importer la photo de l'invité.")
            return None

        export_dir = self._app_config.quick_export_dir
        os.makedirs(export_dir, exist_ok=True)
        suggested_name = build_photo_export_filename(
            self.frame_combo.currentText(),
            self._photo_path,
            ext=".jpg",
        )
        suggested_path = os.path.join(export_dir, suggested_name)

        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Exporter le visuel final",
            suggested_path,
            "Image JPEG (*.jpg *.jpeg);;Image PNG (*.png)",
        )
        if not path:
            return None

        ext = os.path.splitext(path)[1].lower()
        if not ext:
            path += ".png" if "PNG" in selected_filter else ".jpg"

        return self.export_to_path(path)

    def export_to_path(self, output_path: str) -> str | None:
        """Render and save the framed guest photo to output_path."""
        try:
            cfg = self.current_config()
            w, h = export_photo_frame(cfg, output_path)
            self._set_status(f"Exporté : {os.path.basename(output_path)} ({w}×{h} px)", success=True)
            return output_path
        except Exception as exc:
            QMessageBox.critical(self, "Erreur d'export", f"Impossible d'exporter le visuel :\n{exc}")
            self._set_status("Échec de l'exportation.", success=False)
            return None

    def cleanup_webengine(self) -> None:
        """Clean up the embedded ChatGPT browser page cleanly."""
        self.chatgpt_panel.cleanup_webengine()
