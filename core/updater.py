"""GitHub Releases update checker and cross-platform installer downloader for GMT Studio."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass

from PyQt6.QtCore import QThread, pyqtSignal

from core.version import (
    APP_VERSION,
    RELEASES_PAGE_URL,
    UPDATE_CHECK_URL,
    is_newer_version,
)

MACOS_ARM64_DMG = "GMT_Studio-macOS-arm64.dmg"
MACOS_X86_64_DMG = "GMT_Studio-macOS-x86_64.dmg"


@dataclass
class ReleaseInfo:
    """Metadata describing the latest published GitHub release."""

    version: str
    tag_name: str
    release_notes: str
    html_url: str
    download_url: str | None
    asset_name: str | None


def get_platform_target() -> tuple[str, str]:
    """Return normalized (os_name, arch) for the current runtime platform."""
    if sys.platform == "win32":
        return ("windows", "x86_64")
    if sys.platform == "darwin":
        machine = platform.machine().lower()
        arch = "arm64" if machine in ("arm64", "aarch64") else "x86_64"
        return ("macos", arch)
    return ("other", platform.machine().lower())


def select_release_asset(
    assets: list[dict],
    os_name: str | None = None,
    arch: str | None = None,
) -> tuple[str | None, str | None]:
    """Select the matching downloadable release asset for the given (or current) OS and architecture."""
    detected_os, detected_arch = get_platform_target()
    target_os = os_name or detected_os
    target_arch = arch or detected_arch

    normalized_assets: list[tuple[str, str]] = []
    for asset in assets or []:
        name = str(asset.get("name") or "").strip()
        browser_url = str(asset.get("browser_download_url") or "").strip()
        if name and browser_url:
            normalized_assets.append((name, browser_url))

    if target_os == "windows":
        exe_assets = [(n, u) for n, u in normalized_assets if n.lower().endswith(".exe")]
        for name, browser_url in exe_assets:
            if "setup" in name.lower():
                return (name, browser_url)
        if exe_assets:
            return exe_assets[0]
        return (None, None)

    if target_os == "macos":
        dmg_assets = [(n, u) for n, u in normalized_assets if n.lower().endswith(".dmg")]
        expected_name = MACOS_ARM64_DMG if target_arch == "arm64" else MACOS_X86_64_DMG
        for name, browser_url in dmg_assets:
            if name.lower() == expected_name.lower():
                return (name, browser_url)

        tokens = (
            ("arm64", "apple-silicon", "silicon")
            if target_arch == "arm64"
            else ("x86_64", "intel", "amd64")
        )
        for name, browser_url in dmg_assets:
            low = name.lower()
            if any(tok in low for tok in tokens):
                return (name, browser_url)
        return (None, None)

    return (None, None)


def get_update_download_dir(os_name: str | None = None) -> str:
    """Return the destination folder where downloaded update packages should be saved."""
    target_os = os_name or get_platform_target()[0]
    if target_os == "macos":
        return os.path.join(os.path.expanduser("~"), "Downloads")
    return tempfile.gettempdir()


def fetch_latest_release(
    url: str = UPDATE_CHECK_URL,
    timeout: float = 8.0,
) -> ReleaseInfo | None:
    """Fetch the latest GitHub release metadata, or None if no release exists yet (404)."""
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"GMT-Studio/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise

    data = json.loads(raw)
    tag_name = str(data.get("tag_name") or "").strip()
    version = tag_name.lstrip("vV").strip()
    if not version:
        return None

    release_notes = str(data.get("body") or "").strip()
    html_url = str(data.get("html_url") or RELEASES_PAGE_URL).strip()
    chosen_name, chosen_url = select_release_asset(data.get("assets") or [])

    return ReleaseInfo(
        version=version,
        tag_name=tag_name,
        release_notes=release_notes,
        html_url=html_url,
        download_url=chosen_url,
        asset_name=chosen_name,
    )


class UpdateCheckWorker(QThread):
    """Background worker querying GitHub Releases for a newer version."""

    update_available = pyqtSignal(object)
    up_to_date = pyqtSignal(str)
    check_failed = pyqtSignal(str)

    def run(self) -> None:
        try:
            info = fetch_latest_release()
        except Exception as exc:
            self.check_failed.emit(str(exc))
            return

        if info is not None and is_newer_version(info.version, APP_VERSION):
            self.update_available.emit(info)
        else:
            self.up_to_date.emit(APP_VERSION)


class UpdateDownloadWorker(QThread):
    """Background downloader for the release installer executable or macOS disk image."""

    progress = pyqtSignal(int)
    finished_download = pyqtSignal(str)
    download_failed = pyqtSignal(str)

    def __init__(self, download_url: str, dest_path: str, parent=None) -> None:
        super().__init__(parent)
        self.download_url = download_url
        self.dest_path = dest_path
        self._cancelled = False

    def cancel(self) -> None:
        """Request cancellation of the active download."""
        self._cancelled = True

    def run(self) -> None:
        req = urllib.request.Request(
            self.download_url,
            headers={"User-Agent": f"GMT-Studio/{APP_VERSION}"},
        )
        parent_dir = os.path.dirname(self.dest_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        try:
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                total_header = resp.headers.get("Content-Length")
                total_bytes = int(total_header) if total_header and total_header.isdigit() else 0
                downloaded = 0
                if total_bytes <= 0:
                    self.progress.emit(-1)

                with open(self.dest_path, "wb") as out_fh:
                    while not self._cancelled:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_fh.write(chunk)
                        downloaded += len(chunk)
                        if total_bytes > 0:
                            pct = min(100, int(downloaded * 100 / total_bytes))
                            self.progress.emit(pct)

            if self._cancelled:
                self._remove_partial_file()
                self.download_failed.emit("Téléchargement annulé.")
                return

            self.progress.emit(100)
            self.finished_download.emit(self.dest_path)
        except Exception as exc:
            self._remove_partial_file()
            self.download_failed.emit(str(exc))

    def _remove_partial_file(self) -> None:
        try:
            if os.path.exists(self.dest_path):
                os.remove(self.dest_path)
        except OSError:
            pass


def launch_installer(installer_path: str) -> None:
    """Launch the downloaded installer (Windows .exe) or mount the macOS disk image (.dmg)."""
    if sys.platform == "win32":
        os.startfile(installer_path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", installer_path])
    else:
        subprocess.Popen(["xdg-open", installer_path])
