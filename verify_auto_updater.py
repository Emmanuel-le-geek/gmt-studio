"""Unit and offscreen UI verification suite for GMT Studio's auto-updater."""

from __future__ import annotations

import os
import sys
import tempfile
import zipfile

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from core.auto_updater import (
    MACOS_ARM64_DMG,
    MACOS_X86_64_DMG,
    ReleaseInfo,
    build_macos_updater_script,
    build_windows_updater_script,
    detect_install_target,
    format_bytes_mb,
    is_newer_version,
    parse_version,
    select_release_asset,
    select_release_asset_info,
    validate_downloaded_package,
)
from ui.main_window import MainWindow
from ui.widgets.update_dialog import UpdateDialog


def main() -> int:
    # 1. Semantic version comparisons
    assert parse_version("v1.1.0") == (1, 1, 0)
    assert parse_version("V2.0") == (2, 0)
    assert is_newer_version("v1.1.0", "v1.0.0") is True
    assert is_newer_version("1.2.0", "1.1.0") is True
    assert is_newer_version("v2.0", "1.9.9") is True
    assert is_newer_version("v1.1.0", "1.1.0") is False
    assert is_newer_version("1.0.9", "1.1.0") is False

    # 2. Asset selection per OS and architecture
    sample_assets = [
        {"name": "Setup_GMT_Studio.exe", "browser_download_url": "https://example/Setup.exe", "size": 266_407_618},
        {"name": MACOS_ARM64_DMG, "browser_download_url": "https://example/arm64.dmg", "size": 246_215_088},
        {"name": MACOS_X86_64_DMG, "browser_download_url": "https://example/x64.dmg", "size": 293_704_267},
    ]
    assert select_release_asset_info(sample_assets, "windows", "x86_64") == (
        "Setup_GMT_Studio.exe",
        "https://example/Setup.exe",
        266_407_618,
        "windows_installer",
    )
    assert select_release_asset_info(sample_assets, "macos", "arm64")[3] == "macos_dmg"
    assert select_release_asset_info(sample_assets, "macos", "arm64")[0] == MACOS_ARM64_DMG
    assert select_release_asset_info(sample_assets, "macos", "x86_64")[0] == MACOS_X86_64_DMG
    assert select_release_asset(sample_assets, "macos", "arm64") == (MACOS_ARM64_DMG, "https://example/arm64.dmg")

    # Standalone .exe and .zip fallbacks
    win_standalone = [{"name": "GMT_Studio.exe", "browser_download_url": "https://example/app.exe", "size": 100}]
    assert select_release_asset_info(win_standalone, "windows", "x86_64")[3] == "windows_exe"
    win_zip = [{"name": "GMT_Studio-Windows.zip", "browser_download_url": "https://example/win.zip", "size": 200}]
    assert select_release_asset_info(win_zip, "windows", "x86_64")[3] == "windows_zip"
    mac_zip = [{"name": "GMT_Studio-macOS-arm64.zip", "browser_download_url": "https://example/mac.zip", "size": 300}]
    assert select_release_asset_info(mac_zip, "macos", "arm64")[3] == "macos_zip"
    assert select_release_asset_info(win_standalone, "macos", "arm64") == (None, None, 0, "unknown")

    # 3. Package validation checks
    with tempfile.TemporaryDirectory() as tmpdir:
        good_exe = os.path.join(tmpdir, "Setup_GMT_Studio.exe")
        with open(good_exe, "wb") as fh:
            fh.write(b"MZ" + b"\x00" * 1024)
        validate_downloaded_package(good_exe, expected_size=1026, asset_kind="windows_installer")

        bad_exe = os.path.join(tmpdir, "bad.exe")
        with open(bad_exe, "wb") as fh:
            fh.write(b"NOT_PE")
        try:
            validate_downloaded_package(bad_exe, asset_kind="windows_exe")
            raise AssertionError("Expected ValueError for non-PE exe")
        except ValueError:
            pass

        try:
            validate_downloaded_package(good_exe, expected_size=2048, asset_kind="windows_installer")
            raise AssertionError("Expected ValueError for truncated size")
        except ValueError:
            pass

        good_zip = os.path.join(tmpdir, "GMT_Studio-Windows.zip")
        with zipfile.ZipFile(good_zip, "w") as zf:
            zf.writestr("GMT_Studio.exe", b"MZtest")
        validate_downloaded_package(good_zip, asset_kind="windows_zip")

        bad_zip = os.path.join(tmpdir, "corrupt.zip")
        with open(bad_zip, "wb") as fh:
            fh.write(b"broken")
        try:
            validate_downloaded_package(bad_zip, asset_kind="windows_zip")
            raise AssertionError("Expected ValueError for corrupt zip")
        except ValueError:
            pass

        good_dmg = os.path.join(tmpdir, MACOS_ARM64_DMG)
        with open(good_dmg, "wb") as fh:
            fh.write(b"DMG_PAYLOAD" * 64)
        validate_downloaded_package(good_dmg, asset_kind="macos_dmg")

        bad_dmg = os.path.join(tmpdir, "error.dmg")
        with open(bad_dmg, "wb") as fh:
            fh.write(b"<html>404 Not Found</html>")
        try:
            validate_downloaded_package(bad_dmg, asset_kind="macos_dmg")
            raise AssertionError("Expected ValueError for HTML error dmg")
        except ValueError:
            pass

    # 4. Install target detection & relay script generation
    win_target, win_dir = detect_install_target("windows", r"C:\Apps\GMT Studio\GMT_Studio.exe", frozen=True)
    assert win_target.endswith("GMT_Studio.exe") and "GMT Studio" in win_dir
    mac_target, mac_dir = detect_install_target("macos", "/Applications/GMT Studio.app/Contents/MacOS/GMT Studio", frozen=True)
    assert mac_target == "/Applications/GMT Studio.app" and mac_dir == "/Applications"

    bat_inst = build_windows_updater_script(
        pid=12345,
        downloaded_path=r"C:\Temp\Setup_GMT_Studio.exe",
        asset_kind="windows_installer",
        target_exe=r"C:\Users\Test\AppData\Local\Programs\GMT Studio\GMT_Studio.exe",
        install_dir=r"C:\Users\Test\AppData\Local\Programs\GMT Studio",
    )
    assert "tasklist /FI" in bat_inst
    assert "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS" in bat_inst
    assert "del /f /q" in bat_inst
    assert "start \"\" \"%TARGET_EXE%\"" in bat_inst

    bat_exe = build_windows_updater_script(
        pid=12345,
        downloaded_path=r"C:\Temp\GMT_Studio.exe",
        asset_kind="windows_exe",
        target_exe=r"C:\Apps\GMT_Studio.exe",
        install_dir=r"C:\Apps",
    )
    assert "BACKUP_EXE" in bat_exe and "copy /y" in bat_exe and "move /y" in bat_exe

    bat_zip = build_windows_updater_script(
        pid=12345,
        downloaded_path=r"C:\Temp\GMT_Studio-Windows.zip",
        asset_kind="windows_zip",
        target_exe=r"C:\Apps\GMT_Studio.exe",
        install_dir=r"C:\Apps",
    )
    assert "Expand-Archive" in bat_zip and "BACKUP_EXE" in bat_zip

    sh_dmg = build_macos_updater_script(
        pid=54321,
        downloaded_path="/tmp/GMT_Studio-macOS-arm64.dmg",
        asset_kind="macos_dmg",
        target_app="/Applications/GMT Studio.app",
    )
    assert sh_dmg.startswith("#!/bin/bash")
    assert "kill -0" in sh_dmg
    assert "hdiutil attach" in sh_dmg and "hdiutil detach" in sh_dmg
    assert "ditto" in sh_dmg
    assert "open \"$TARGET_APP\"" in sh_dmg
    assert "'/Applications/GMT Studio.app'" in sh_dmg

    sh_zip = build_macos_updater_script(
        pid=54321,
        downloaded_path="/tmp/GMT_Studio-macOS-arm64.zip",
        asset_kind="macos_zip",
        target_app="/Applications/GMT Studio.app",
    )
    assert "ditto -xk" in sh_zip and "rm -rf \"$BACKUP_APP\"" in sh_zip

    # 5. Offscreen PyQt6 UpdateDialog & MainWindow integration
    app = QApplication.instance() or QApplication([])
    assert format_bytes_mb(5 * 1024 * 1024) == "5,0 Mo"

    fake_info = ReleaseInfo(
        version="1.2.0",
        tag_name="v1.2.0",
        release_notes="Nouvelles fonctionnalités et corrections.",
        html_url="https://github.com/Emmanuel-le-geek/gmt-studio/releases/tag/v1.2.0",
        download_url="https://example/Setup_GMT_Studio.exe",
        asset_name="Setup_GMT_Studio.exe",
        asset_size=100 * 1024 * 1024,
        asset_kind="windows_installer",
    )
    dlg = UpdateDialog(fake_info)
    assert dlg.update_now_btn.text() == "Mettre à jour maintenant"
    assert dlg.later_btn.text() == "Plus tard"
    dlg.update_progress_display(42 * 1024 * 1024, 100 * 1024 * 1024, 42)
    assert dlg.progress_bar.value() == 42
    assert "42,0 Mo / 100,0 Mo (42 %)" == dlg.progress_label.text()
    dlg.close()

    win = MainWindow()
    assert win.update_btn.text() == "Mises à jour"
    win._latest_release = fake_info
    assert win._startup_update_timer is None  # disabled in offscreen
    win.close()

    print("Auto-updater unit, script generation, integrity, and UI checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
