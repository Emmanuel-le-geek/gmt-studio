"""Main application shell with shared top bar and stacked modular views."""

from __future__ import annotations

import os
import sys

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QCloseEvent, QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.modules_registry import ModuleDefinition, get_modules
from core.theme import ACCENT
from core.updater import (
    ReleaseInfo,
    UpdateCheckWorker,
    UpdateDownloadWorker,
    get_update_download_dir,
    launch_installer,
)
from core.version import APP_VERSION
from ui.chatgpt_retouch_panel import release_shared_chatgpt_profile
from ui.home_view import HomeView


class MainWindow(QMainWindow):
    """GMT Studio window hosting the common navigation bar and modular screens."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("GMT Studio — Gabon Media Time")
        self.setMinimumSize(1180, 700)
        self.resize(1360, 820)

        self._modules: dict[str, ModuleDefinition] = {m.id: m for m in get_modules()}
        self._module_views: dict[str, QWidget] = {}
        self._update_worker: UpdateCheckWorker | None = None
        self._download_worker: UpdateDownloadWorker | None = None
        self._latest_release: ReleaseInfo | None = None
        self._startup_update_timer: QTimer | None = None

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Persistent Top Bar ----
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(56)
        tb_layout = QHBoxLayout(topbar)
        tb_layout.setContentsMargins(18, 0, 20, 0)
        tb_layout.setSpacing(14)

        self.home_btn = QPushButton("← Accueil")
        self.home_btn.setObjectName("NavHomeButton")
        self.home_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home_btn.setEnabled(False)
        self.home_btn.clicked.connect(self.go_home)
        tb_layout.addWidget(self.home_btn)

        brand_pill = QLabel("GMT")
        brand_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_pill.setFixedSize(44, 26)
        brand_pill.setStyleSheet(
            f"background-color: {ACCENT}; color: #FFFFFF; border-radius: 5px; "
            "font-weight: 800; font-size: 12px; letter-spacing: 0.8px;"
        )
        tb_layout.addWidget(brand_pill)

        brand_label = QLabel("GMT STUDIO")
        brand_label.setObjectName("TopBarBrand")
        tb_layout.addWidget(brand_label)

        self.breadcrumb_label = QLabel("/  Accueil")
        self.breadcrumb_label.setObjectName("TopBarBreadcrumb")
        tb_layout.addWidget(self.breadcrumb_label)

        tb_layout.addStretch(1)

        self.update_btn = QPushButton("Mises à jour")
        self.update_btn.setObjectName("NavHomeButton")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.setToolTip("Vérifier les mises à jour sur GitHub")
        self.update_btn.clicked.connect(lambda: self.check_for_updates(manual=True))
        tb_layout.addWidget(self.update_btn)

        version_label = QLabel(f"Gabon Media Time • Suite de Production v{APP_VERSION}")
        version_label.setObjectName("TopBarVersion")
        tb_layout.addWidget(version_label)

        root.addWidget(topbar)

        # ---- Stacked Content Area ----
        self.stack = QStackedWidget()
        self.home_view = HomeView(self)
        self.home_view.module_selected.connect(self.open_module)
        self.stack.addWidget(self.home_view)
        root.addWidget(self.stack, 1)

        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self._startup_update_timer = QTimer(self)
            self._startup_update_timer.setSingleShot(True)
            self._startup_update_timer.timeout.connect(lambda: self.check_for_updates(manual=False))
            self._startup_update_timer.start(1500)

    def go_home(self) -> None:
        """Navigate back to the Home hub screen."""
        self.stack.setCurrentWidget(self.home_view)
        self.home_btn.setEnabled(False)
        self.breadcrumb_label.setText("/  Accueil")

    def open_module(self, module_id: str) -> None:
        """Open a registered active module (lazy-instantiated on first visit)."""
        module = self._modules.get(module_id)
        if module is None or module.status != "active" or module.factory is None:
            return

        if module_id not in self._module_views:
            view = module.factory()
            self._module_views[module_id] = view
            self.stack.addWidget(view)

        self.stack.setCurrentWidget(self._module_views[module_id])
        self.home_btn.setEnabled(True)
        self.breadcrumb_label.setText(f"/  {module.title}")

    def check_for_updates(self, manual: bool = False) -> None:
        """Run an asynchronous GitHub Releases update check."""
        if self._update_worker is not None and self._update_worker.isRunning():
            return

        if manual:
            self.update_btn.setEnabled(False)
            self.update_btn.setText("Vérification...")

        worker = UpdateCheckWorker(self)
        worker.update_available.connect(self._on_update_available)
        worker.up_to_date.connect(lambda ver: self._on_up_to_date(ver, manual))
        worker.check_failed.connect(lambda err: self._on_update_check_failed(err, manual))
        worker.finished.connect(self._on_update_check_finished)
        self._update_worker = worker
        worker.start()

    def _on_update_check_finished(self) -> None:
        self.update_btn.setEnabled(True)
        if self._latest_release is not None:
            self.update_btn.setText(f"Mise à jour v{self._latest_release.version}")
        else:
            self.update_btn.setText("Mises à jour")

    def _on_up_to_date(self, current_version: str, manual: bool) -> None:
        if manual:
            QMessageBox.information(
                self,
                "Mises à jour GMT Studio",
                f"GMT Studio est déjà à jour (version v{current_version}).",
            )

    def _on_update_check_failed(self, error_msg: str, manual: bool) -> None:
        if manual:
            QMessageBox.warning(
                self,
                "Vérification impossible",
                f"Impossible de vérifier les mises à jour pour le moment :\n{error_msg}",
            )

    def _on_update_available(self, info: ReleaseInfo) -> None:
        self._latest_release = info
        self.update_btn.setEnabled(True)
        self.update_btn.setText(f"Mise à jour v{info.version}")
        self.update_btn.setObjectName("UpdateAvailableButton")
        self.update_btn.style().unpolish(self.update_btn)
        self.update_btn.style().polish(self.update_btn)

        notes = info.release_notes.strip()
        if len(notes) > 600:
            notes = notes[:600].rstrip() + "..."

        body = (
            f"Une nouvelle version de GMT Studio est disponible !\n\n"
            f"Version installée : v{APP_VERSION}\n"
            f"Nouvelle version : v{info.version}"
        )
        if notes:
            body += f"\n\nNouveautés :\n{notes}"

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setWindowTitle("Mise à jour disponible")
        msg.setText(body)

        download_btn = None
        if info.download_url:
            btn_label = "Télécharger (.dmg)" if sys.platform == "darwin" else "Télécharger et installer"
            download_btn = msg.addButton(btn_label, QMessageBox.ButtonRole.AcceptRole)
        github_btn = msg.addButton("Voir sur GitHub", QMessageBox.ButtonRole.ActionRole)
        msg.addButton("Plus tard", QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(download_btn or github_btn)
        msg.exec()

        clicked = msg.clickedButton()
        if download_btn is not None and clicked == download_btn:
            self._start_update_download(info)
        elif clicked == github_btn:
            QDesktopServices.openUrl(QUrl(info.html_url))

    def _start_update_download(self, info: ReleaseInfo) -> None:
        if not info.download_url:
            return
        if self._download_worker is not None and self._download_worker.isRunning():
            return

        dest_dir = get_update_download_dir()
        default_name = "GMT_Studio-macOS.dmg" if sys.platform == "darwin" else "Setup_GMT_Studio.exe"
        dest_path = os.path.join(dest_dir, info.asset_name or default_name)
        dlg = QProgressDialog(
            f"Téléchargement de {info.asset_name or 'la mise à jour'}...",
            "Annuler",
            0,
            100,
            self,
        )
        dlg.setWindowTitle("Mise à jour GMT Studio")
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)

        worker = UpdateDownloadWorker(info.download_url, dest_path, self)
        dlg.canceled.connect(worker.cancel)

        def on_progress(pct: int) -> None:
            if pct < 0:
                dlg.setRange(0, 0)
            else:
                if dlg.maximum() == 0:
                    dlg.setRange(0, 100)
                dlg.setValue(pct)

        def on_finished(path: str) -> None:
            dlg.close()
            try:
                launch_installer(path)
                if sys.platform == "darwin":
                    QMessageBox.information(
                        self,
                        "Mise à jour prête",
                        f"L'image disque a été enregistrée dans Téléchargements et ouverte :\n{path}\n\n"
                        "Glissez GMT Studio dans votre dossier Applications pour finaliser la mise à jour.",
                    )
                else:
                    QApplication.quit()
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    "Lancement impossible",
                    f"Le téléchargement est terminé, mais le fichier n'a pas pu être ouvert :\n{exc}",
                )

        def on_failed(err: str) -> None:
            was_canceled = dlg.wasCanceled()
            dlg.close()
            if not was_canceled:
                QMessageBox.warning(
                    self,
                    "Échec du téléchargement",
                    f"Le téléchargement de la mise à jour a échoué :\n{err}",
                )

        worker.progress.connect(on_progress)
        worker.finished_download.connect(on_finished)
        worker.download_failed.connect(on_failed)
        self._download_worker = worker
        worker.start()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._startup_update_timer is not None:
            self._startup_update_timer.stop()
        if self._download_worker is not None and self._download_worker.isRunning():
            self._download_worker.cancel()
            self._download_worker.wait(2000)
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.quit()
            self._update_worker.wait(2000)
        for view in self._module_views.values():
            cleanup = getattr(view, "cleanup_webengine", None)
            if callable(cleanup):
                cleanup()
        release_shared_chatgpt_profile()
        super().closeEvent(event)
