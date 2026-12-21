"""Modern dark-theme auto-update dialog with real-time MB/% download progress."""

from __future__ import annotations

import os

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QDesktopServices
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.auto_updater import (
    ReleaseInfo,
    UpdateDownloadWorker,
    format_bytes_mb,
    get_update_download_dir,
    stage_and_launch_update,
)
from core.theme import ACCENT, BG_DARK, BORDER, SURFACE, SURFACE_ELEVATED, TEXT_PRIMARY, TEXT_SECONDARY
from core.version import APP_VERSION


class UpdateDialog(QDialog):
    """Dark GMT Studio dialog displaying release notes, real-time progress, and safe self-update."""

    ready_to_restart = pyqtSignal()

    def __init__(self, info: ReleaseInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.info = info
        self._download_worker: UpdateDownloadWorker | None = None
        self._is_downloading = False
        self._launched_update = False

        self.setWindowTitle(f"Mise à jour disponible — GMT Studio v{info.version}")
        self.setMinimumWidth(520)
        self.setModal(True)
        self.setStyleSheet(f"background-color: {BG_DARK}; color: {TEXT_PRIMARY};")

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 18)
        root.setSpacing(14)

        # Header card
        header = QFrame()
        header.setStyleSheet(
            f"background-color: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px;"
        )
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(16, 14, 16, 14)
        h_layout.setSpacing(12)

        pill = QLabel("MAJ")
        pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pill.setFixedSize(46, 32)
        pill.setStyleSheet(
            f"background-color: {ACCENT}; color: #FFFFFF; border-radius: 6px; "
            "font-weight: 800; font-size: 12px;"
        )
        h_layout.addWidget(pill)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        title = QLabel(f"Nouvelle version disponible : v{self.info.version}")
        title.setStyleSheet(
            f"color: {TEXT_PRIMARY}; font-size: 16px; font-weight: 700; background: transparent; border: none;"
        )
        text_col.addWidget(title)

        size_hint = f" • {format_bytes_mb(self.info.asset_size)}" if self.info.asset_size > 0 else ""
        asset_txt = self.info.asset_name or "Paquet GitHub Releases"
        sub = QLabel(f"Version actuelle : v{APP_VERSION}  →  v{self.info.version}  ({asset_txt}{size_hint})")
        sub.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 12px; background: transparent; border: none;"
        )
        text_col.addWidget(sub)
        h_layout.addLayout(text_col, 1)
        root.addWidget(header)

        # Release notes
        notes_lbl = QLabel("NOTES DE VERSION")
        notes_lbl.setObjectName("SectionTitle")
        root.addWidget(notes_lbl)

        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setReadOnly(True)
        self.notes_edit.setMinimumHeight(140)
        self.notes_edit.setStyleSheet(
            f"background-color: {SURFACE_ELEVATED}; color: {TEXT_PRIMARY}; "
            f"border: 1px solid {BORDER}; border-radius: 8px; padding: 10px;"
        )
        self.notes_edit.setPlainText(
            self.info.release_notes.strip() or "Améliorations générales et corrections de bugs."
        )
        root.addWidget(self.notes_edit, 1)

        # Progress container (hidden until user clicks update)
        self.progress_card = QFrame()
        self.progress_card.setObjectName("SectionCard")
        self.progress_card.setVisible(False)
        p_layout = QVBoxLayout(self.progress_card)
        p_layout.setContentsMargins(14, 12, 14, 12)
        p_layout.setSpacing(8)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        p_layout.addWidget(self.progress_bar)

        self.progress_label = QLabel("Préparation du téléchargement...")
        self.progress_label.setObjectName("FieldLabel")
        p_layout.addWidget(self.progress_label)
        root.addWidget(self.progress_card)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("StatusBannerMuted")
        self.status_label.setVisible(False)
        root.addWidget(self.status_label)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch(1)

        self.later_btn = QPushButton("Plus tard")
        self.later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.later_btn.clicked.connect(self._on_later_or_cancel)
        btn_row.addWidget(self.later_btn)

        if self.info.download_url:
            self.update_now_btn = QPushButton("Mettre à jour maintenant")
            self.update_now_btn.setObjectName("PrimaryButton")
            self.update_now_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.update_now_btn.clicked.connect(self.start_download)
            btn_row.addWidget(self.update_now_btn)
        else:
            self.update_now_btn = QPushButton("Ouvrir la page GitHub")
            self.update_now_btn.setObjectName("PrimaryButton")
            self.update_now_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.update_now_btn.clicked.connect(self._open_release_page)
            btn_row.addWidget(self.update_now_btn)

        root.addLayout(btn_row)

    def _open_release_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self.info.html_url))
        self.reject()

    def _set_status(self, text: str, ok: bool = True) -> None:
        self.status_label.setVisible(True)
        self.status_label.setObjectName("StatusBanner" if ok else "StatusBannerMuted")
        self.status_label.setText(text)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def start_download(self) -> None:
        """Begin downloading the release asset in the background via QThread."""
        if not self.info.download_url or self._is_downloading:
            return

        self._is_downloading = True
        self.progress_card.setVisible(True)
        self.status_label.setVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Connexion à GitHub Releases...")
        self.update_now_btn.setEnabled(False)
        self.later_btn.setText("Annuler")

        dest_dir = get_update_download_dir()
        filename = self.info.asset_name or "GMT_Studio_Update"
        dest_path = os.path.join(dest_dir, filename)

        worker = UpdateDownloadWorker(
            download_url=self.info.download_url,
            dest_path=dest_path,
            expected_size=self.info.asset_size,
            asset_kind=self.info.asset_kind,
            parent=self,
        )
        worker.progress_bytes.connect(self.update_progress_display)
        worker.finished_download.connect(self._on_download_finished)
        worker.download_failed.connect(self._on_download_failed)
        self._download_worker = worker
        worker.start()

    def update_progress_display(self, downloaded_bytes: int, total_bytes: int, percent: int) -> None:
        """Update progress bar and real-time MB / percentage label."""
        if total_bytes > 0 and percent >= 0:
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(percent)
            self.progress_label.setText(
                f"{format_bytes_mb(downloaded_bytes)} / {format_bytes_mb(total_bytes)} ({percent} %)"
            )
        else:
            self.progress_bar.setRange(0, 0)
            self.progress_label.setText(f"{format_bytes_mb(downloaded_bytes)} téléchargés...")

    def _on_download_finished(self, downloaded_path: str) -> None:
        self._is_downloading = False
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.progress_label.setText("Vérification et lancement de la mise à jour...")
        try:
            stage_and_launch_update(downloaded_path, self.info)
            self._launched_update = True
            self.ready_to_restart.emit()
            self.accept()
        except Exception as exc:
            self.update_now_btn.setEnabled(True)
            self.later_btn.setText("Fermer")
            self._set_status(f"Impossible d'appliquer la mise à jour : {exc}", ok=False)

    def _on_download_failed(self, error_msg: str) -> None:
        self._is_downloading = False
        self.update_now_btn.setEnabled(True)
        self.later_btn.setText("Plus tard")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_status(f"Échec du téléchargement : {error_msg}", ok=False)

    def _on_later_or_cancel(self) -> None:
        if self._is_downloading and self._download_worker is not None and self._download_worker.isRunning():
            self.later_btn.setEnabled(False)
            self.progress_label.setText("Annulation en cours...")
            self._download_worker.cancel()
            self._download_worker.wait(2000)
            self.later_btn.setEnabled(True)
            return
        self.reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._download_worker is not None and self._download_worker.isRunning() and not self._launched_update:
            self._download_worker.cancel()
            self._download_worker.wait(2000)
        super().closeEvent(event)
