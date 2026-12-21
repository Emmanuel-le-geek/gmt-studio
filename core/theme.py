"""Theme tokens, resource resolution, and global Qt stylesheet for GMT Studio."""

from __future__ import annotations

import os
import subprocess
import sys

BG_DARK = "#121212"
SURFACE = "#1E1E1E"
SURFACE_ELEVATED = "#252525"
TOPBAR_BG = "#181818"
BORDER = "#2C2C2C"
BORDER_LIGHT = "#3A3A3A"
ACCENT = "#0E8A68"
ACCENT_HOVER = "#12A67E"
ACCENT_PRESSED = "#0A6D52"
TEXT_PRIMARY = "#FFFFFF"
TEXT_SECONDARY = "#B3B3B3"
TEXT_MUTED = "#6E6E6E"
SYNTHE_BLACK = "#050505"


def resource_path(relative_path: str) -> str:
    """Resolve a bundled asset path in development, Windows EXE, and macOS .app modes."""
    base_dir = getattr(sys, "_MEIPASS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    candidate = os.path.join(base_dir, relative_path)
    if os.path.exists(candidate):
        return candidate
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        for fallback_root in (os.path.normpath(os.path.join(exe_dir, "..", "Resources")), exe_dir):
            fallback = os.path.join(fallback_root, relative_path)
            if os.path.exists(fallback):
                return fallback
    return candidate


def user_app_data_dir() -> str:
    """Return the per-user writable GMTStudio application support/config directory."""
    if sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    elif sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "GMTStudio")


def open_path_in_file_manager(path: str) -> None:
    """Open a local file or directory in the OS native file manager."""
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


APP_QSS = f"""
QMainWindow, QWidget {{
    background-color: {BG_DARK};
    color: {TEXT_PRIMARY};
    font-family: "Segoe UI", "SF Pro Text", "Helvetica Neue", "Calibri", sans-serif;
    font-size: 13px;
}}

QFrame#TopBar {{
    background-color: {TOPBAR_BG};
    border-bottom: 1px solid {BORDER};
}}

QLabel#TopBarBrand {{
    color: {TEXT_PRIMARY};
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.6px;
    background: transparent;
}}

QLabel#TopBarBreadcrumb {{
    color: {TEXT_SECONDARY};
    font-size: 13px;
    font-weight: 500;
    background: transparent;
}}

QLabel#TopBarVersion {{
    color: {TEXT_MUTED};
    font-size: 12px;
    background: transparent;
}}

QLabel#HeroTitle {{
    color: {TEXT_PRIMARY};
    font-size: 28px;
    font-weight: 700;
    letter-spacing: 0.4px;
    background: transparent;
}}

QLabel#HeroSubtitle {{
    color: {TEXT_SECONDARY};
    font-size: 14px;
    background: transparent;
}}

QLabel#SectionTitle {{
    color: {TEXT_PRIMARY};
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.5px;
    background: transparent;
}}

QLabel#FieldLabel {{
    color: {TEXT_SECONDARY};
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}}

QLabel#MutedLabel {{
    color: {TEXT_MUTED};
    font-size: 12px;
    background: transparent;
}}

QFrame#ControlPanel {{
    background-color: {SURFACE};
    border-right: 1px solid {BORDER};
}}

QFrame#SectionCard {{
    background-color: {SURFACE_ELEVATED};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}

QFrame#PreviewToolbar {{
    background-color: {TOPBAR_BG};
    border-bottom: 1px solid {BORDER};
}}

QLabel#PreviewBadge {{
    background-color: {SURFACE_ELEVATED};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel#StatusBanner {{
    background-color: #132B24;
    color: #9EEAD3;
    border: 1px solid {ACCENT};
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 12px;
}}

QLabel#StatusBannerMuted {{
    background-color: {SURFACE};
    color: {TEXT_MUTED};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 12px;
}}

QPushButton {{
    background-color: {SURFACE_ELEVATED};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: #2E2E2E;
    border-color: #4A4A4A;
}}

QPushButton:pressed {{
    background-color: #1F1F1F;
}}

QPushButton:disabled {{
    background-color: #191919;
    color: {TEXT_MUTED};
    border-color: {BORDER};
}}

QPushButton#PrimaryButton {{
    background-color: {ACCENT};
    color: {TEXT_PRIMARY};
    border: 1px solid {ACCENT};
    border-radius: 8px;
    padding: 11px 16px;
    font-size: 13px;
    font-weight: 700;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}

QPushButton#PrimaryButton:pressed {{
    background-color: {ACCENT_PRESSED};
    border-color: {ACCENT_PRESSED};
}}

QPushButton#NavHomeButton {{
    background-color: {SURFACE_ELEVATED};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 7px;
    padding: 6px 14px;
    font-weight: 600;
}}

QPushButton#NavHomeButton:hover {{
    background-color: {ACCENT};
    border-color: {ACCENT};
}}

QPushButton#NavHomeButton:disabled {{
    background-color: transparent;
    color: {TEXT_MUTED};
    border-color: {BORDER};
}}

QPushButton#UpdateAvailableButton {{
    background-color: {ACCENT};
    color: {TEXT_PRIMARY};
    border: 1px solid {ACCENT};
    border-radius: 6px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 700;
}}

QPushButton#UpdateAvailableButton:hover {{
    background-color: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}

QPushButton#StepperButton {{
    background-color: {SURFACE};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 6px;
    padding: 0px;
    font-size: 15px;
    font-weight: 700;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
}}

QPushButton#StepperButton:hover {{
    background-color: {ACCENT};
    border-color: {ACCENT};
}}

QLineEdit, QPlainTextEdit, QComboBox {{
    background-color: {BG_DARK};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 7px;
    padding: 7px 10px;
    selection-background-color: {ACCENT};
}}

QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border-color: {ACCENT};
}}

QComboBox::drop-down {{
    border: none;
    width: 26px;
}}

QComboBox QAbstractItemView {{
    background-color: {SURFACE_ELEVATED};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_LIGHT};
    selection-background-color: {ACCENT};
    selection-color: {TEXT_PRIMARY};
    outline: none;
}}

QSlider::groove:horizontal {{
    border: none;
    height: 6px;
    background: {BG_DARK};
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: {TEXT_PRIMARY};
    border: 2px solid {ACCENT};
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 9px;
}}

QSlider::handle:horizontal:hover {{
    background: {ACCENT_HOVER};
    border-color: {TEXT_PRIMARY};
}}

QCheckBox {{
    spacing: 8px;
    color: {TEXT_PRIMARY};
    background: transparent;
}}

QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid {BORDER_LIGHT};
    background-color: {BG_DARK};
}}

QCheckBox::indicator:checked {{
    background-color: {ACCENT};
    border-color: {ACCENT};
}}

QScrollArea {{
    border: none;
    background: transparent;
}}

QScrollBar:vertical {{
    background: {SURFACE};
    width: 8px;
    margin: 0px;
}}

QScrollBar::handle:vertical {{
    background: {BORDER_LIGHT};
    min-height: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {TEXT_MUTED};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QSplitter::handle {{
    background-color: {BORDER};
    width: 2px;
    height: 2px;
}}

QSplitter::handle:hover {{
    background-color: {ACCENT};
}}

QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: 8px;
    background-color: {SURFACE};
    top: -1px;
}}

QTabBar::tab {{
    background-color: {TOPBAR_BG};
    color: {TEXT_SECONDARY};
    border: 1px solid {BORDER};
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 7px 12px;
    margin-right: 4px;
    font-size: 12px;
    font-weight: 600;
}}

QTabBar::tab:selected {{
    background-color: {SURFACE_ELEVATED};
    color: {TEXT_PRIMARY};
    border-color: {ACCENT};
}}

QTabBar::tab:hover:!selected {{
    background-color: {SURFACE};
    color: {TEXT_PRIMARY};
}}

QProgressBar {{
    background-color: {BG_DARK};
    border: 1px solid {BORDER};
    border-radius: 6px;
    height: 16px;
    text-align: center;
    color: {TEXT_PRIMARY};
    font-size: 11px;
    font-weight: 700;
}}

QProgressBar::chunk {{
    background-color: {ACCENT};
    border-radius: 5px;
}}
"""
