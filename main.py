"""Entry point for GMT Studio — Gabon Media Time Production Suite."""

from __future__ import annotations

import os
import sys

from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from core.modules_registry import get_modules
from core.photo_frame_renderer import load_guest_photo
from core.theme import APP_QSS, resource_path
from ui.main_window import MainWindow


def main() -> int:
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)

    if len(sys.argv) >= 4 and sys.argv[1] == "--verify-load":
        img_path, out_txt = sys.argv[2], sys.argv[3]
        try:
            img = load_guest_photo(img_path)
            result = f"OK {img.width}x{img.height} {img.mode}"
            code = 0
        except Exception as exc:
            result = f"ERR {exc}"
            code = 1
        with open(out_txt, "w", encoding="utf-8") as fh:
            fh.write(result + "\n")
        return code

    if len(sys.argv) >= 3 and sys.argv[1] == "--verify-modules":
        out_txt = sys.argv[2]
        try:
            modules = get_modules()
            ids = [m.id for m in modules]
            assert ids == ["synthe", "photo_frame", "photo_retouch"], f"Unexpected modules: {ids}"
            assert all(m.status == "active" for m in modules), "All 3 modules must be active"
            win = MainWindow()
            win.open_module("photo_retouch")
            view = win._module_views.get("photo_retouch")
            assert view is not None, "PhotoRetouchView failed to instantiate"
            win.close()
            result = f"OK {','.join(ids)}"
            code = 0
        except Exception as exc:
            result = f"ERR {exc}"
            code = 1
        with open(out_txt, "w", encoding="utf-8") as fh:
            fh.write(result + "\n")
        return code

    app.setApplicationName("GMT Studio")
    app.setOrganizationName("Gabon Media Time")
    app.setStyle("Fusion")
    app.setStyleSheet(APP_QSS)

    if sys.platform == "darwin":
        icon_candidates = (
            os.path.join("assets", "gmt_studio.icns"),
            os.path.join("assets", "gmt_studio.png"),
        )
    else:
        icon_candidates = (
            os.path.join("assets", "gmt_studio.ico"),
            os.path.join("assets", "gmt_studio.png"),
        )

    for icon_rel in icon_candidates:
        icon_file = resource_path(icon_rel)
        if os.path.isfile(icon_file):
            try:
                icon = QIcon(icon_file)
                if not icon.isNull():
                    app.setWindowIcon(icon)
                    break
            except Exception:
                continue

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
