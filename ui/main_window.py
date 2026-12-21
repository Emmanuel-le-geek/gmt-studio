"""Main application shell with shared top bar and stacked modular views."""

from __future__ import annotations

import os

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.auto_updater import ReleaseInfo, UpdateCheckWorker
from core.modules_registry import ModuleDefinition, get_modules
from core.theme import ACCENT
from core.version import APP_VERSION
from ui.chatgpt_retouch_panel import release_shared_chatgpt_profile
from ui.home_view import HomeView
from ui.widgets.update_dialog import UpdateDialog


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
        self._active_update_dialog: UpdateDialog | None = None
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
        self.update_btn.clicked.connect(self._on_update_button_clicked)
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

    def _on_update_button_clicked(self) -> None:
        if self._latest_release is not None:
            self.show_update_dialog(self._latest_release)
            return
        self.check_for_updates(manual=True)

    def _on_update_check_finished(self) -> None:
        self.update_btn.setEnabled(True)
        if self._latest_release is not None:
            self.update_btn.setText(f"Mise à jour v{self._latest_release.version}")
        else:
            self.update_btn.setText("Mises à jour")

    def _on_up_to_date(self, current_version: str, manual: bool) -> None:
        if manual:
            self.update_btn.setText(f"À jour (v{current_version})")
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
        self.show_update_dialog(info)

    def show_update_dialog(self, info: ReleaseInfo) -> None:
        """Open the dark GMT Studio update dialog for downloading and applying info."""
        if self._active_update_dialog is not None and self._active_update_dialog.isVisible():
            self._active_update_dialog.raise_()
            self._active_update_dialog.activateWindow()
            return

        dlg = UpdateDialog(info, self)
        dlg.ready_to_restart.connect(self._on_update_ready_to_restart)
        self._active_update_dialog = dlg
        dlg.exec()
        self._active_update_dialog = None

    def _on_update_ready_to_restart(self) -> None:
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._startup_update_timer is not None:
            self._startup_update_timer.stop()
        if self._active_update_dialog is not None:
            self._active_update_dialog.close()
            self._active_update_dialog = None
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.quit()
            self._update_worker.wait(2000)
        for view in self._module_views.values():
            cleanup = getattr(view, "cleanup_webengine", None)
            if callable(cleanup):
                cleanup()
        release_shared_chatgpt_profile()
        super().closeEvent(event)
