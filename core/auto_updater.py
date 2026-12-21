"""Full cross-platform self-updater for GMT Studio (GitHub Releases, zero external deps)."""

from __future__ import annotations

import json
import os
import platform
import posixpath
import shlex
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass

from PyQt6.QtCore import QThread, pyqtSignal

from core.version import (
    APP_VERSION,
    RELEASES_PAGE_URL,
    UPDATE_CHECK_URL,
    is_newer_version,
    parse_version,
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
    asset_size: int = 0
    asset_kind: str = "unknown"  # windows_installer | windows_exe | windows_zip | macos_dmg | macos_zip | unknown


def format_bytes_mb(num_bytes: int) -> str:
    """Format a byte count cleanly in French megabytes (e.g. '42,5 Mo')."""
    mb = max(0.0, float(num_bytes) / (1024.0 * 1024.0))
    return f"{mb:.1f} Mo".replace(".", ",")


def get_platform_target() -> tuple[str, str]:
    """Return normalized (os_name, arch) for the current runtime platform."""
    if sys.platform == "win32":
        return ("windows", "x86_64")
    if sys.platform == "darwin":
        machine = platform.machine().lower()
        arch = "arm64" if machine in ("arm64", "aarch64") else "x86_64"
        return ("macos", arch)
    return ("other", platform.machine().lower())


def select_release_asset_info(
    assets: list[dict],
    os_name: str | None = None,
    arch: str | None = None,
) -> tuple[str | None, str | None, int, str]:
    """Select the best matching release asset and return (name, url, size_bytes, kind)."""
    detected_os, detected_arch = get_platform_target()
    target_os = os_name or detected_os
    target_arch = arch or detected_arch

    normalized: list[tuple[str, str, int]] = []
    for asset in assets or []:
        name = str(asset.get("name") or "").strip()
        browser_url = str(asset.get("browser_download_url") or "").strip()
        raw_size = asset.get("size")
        size = int(raw_size) if isinstance(raw_size, (int, float)) and raw_size > 0 else 0
        if name and browser_url:
            normalized.append((name, browser_url, size))

    if target_os == "windows":
        exe_assets = [(n, u, s) for n, u, s in normalized if n.lower().endswith(".exe")]
        for name, url, size in exe_assets:
            low = name.lower()
            if "setup" in low or "installer" in low:
                return (name, url, size, "windows_installer")
        if exe_assets:
            name, url, size = exe_assets[0]
            return (name, url, size, "windows_exe")

        zip_assets = [(n, u, s) for n, u, s in normalized if n.lower().endswith(".zip")]
        for name, url, size in zip_assets:
            low = name.lower()
            if "win" in low or "windows" in low:
                return (name, url, size, "windows_zip")
        for name, url, size in zip_assets:
            low = name.lower()
            if "mac" not in low and "darwin" not in low and "arm64" not in low and "x86_64" not in low:
                return (name, url, size, "windows_zip")
        return (None, None, 0, "unknown")

    if target_os == "macos":
        dmg_assets = [(n, u, s) for n, u, s in normalized if n.lower().endswith(".dmg")]
        expected_name = MACOS_ARM64_DMG if target_arch == "arm64" else MACOS_X86_64_DMG
        for name, url, size in dmg_assets:
            if name.lower() == expected_name.lower():
                return (name, url, size, "macos_dmg")

        tokens = (
            ("arm64", "apple-silicon", "silicon")
            if target_arch == "arm64"
            else ("x86_64", "intel", "amd64")
        )
        for name, url, size in dmg_assets:
            low = name.lower()
            if any(tok in low for tok in tokens):
                return (name, url, size, "macos_dmg")

        zip_assets = [(n, u, s) for n, u, s in normalized if n.lower().endswith(".zip")]
        for name, url, size in zip_assets:
            low = name.lower()
            if any(tok in low for tok in tokens):
                return (name, url, size, "macos_zip")
        for name, url, size in zip_assets:
            low = name.lower()
            if "mac" in low or "darwin" in low:
                return (name, url, size, "macos_zip")
        return (None, None, 0, "unknown")

    return (None, None, 0, "unknown")


def select_release_asset(
    assets: list[dict],
    os_name: str | None = None,
    arch: str | None = None,
) -> tuple[str | None, str | None]:
    """Backwards-compatible helper returning only (asset_name, download_url)."""
    name, url, _, _ = select_release_asset_info(assets, os_name=os_name, arch=arch)
    return (name, url)


def get_update_download_dir(os_name: str | None = None) -> str:
    """Return the system temporary folder reserved for downloaded GMT Studio updates."""
    del os_name
    return os.path.join(tempfile.gettempdir(), "gmt_studio_updates")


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
    chosen_name, chosen_url, chosen_size, chosen_kind = select_release_asset_info(data.get("assets") or [])

    return ReleaseInfo(
        version=version,
        tag_name=tag_name,
        release_notes=release_notes,
        html_url=html_url,
        download_url=chosen_url,
        asset_name=chosen_name,
        asset_size=chosen_size,
        asset_kind=chosen_kind,
    )


def validate_downloaded_package(
    path: str,
    expected_size: int = 0,
    asset_kind: str = "",
) -> None:
    """Verify the downloaded update package is non-empty, intact, and matches expected format."""
    if not path or not os.path.isfile(path):
        raise ValueError("Le fichier téléchargé est introuvable.")

    actual_size = os.path.getsize(path)
    if actual_size <= 0:
        raise ValueError("Le fichier téléchargé est vide ou corrompu.")

    if expected_size > 0 and actual_size != expected_size:
        raise ValueError(
            f"Téléchargement incomplet ({format_bytes_mb(actual_size)} reçus sur "
            f"{format_bytes_mb(expected_size)} attendus)."
        )

    ext = os.path.splitext(path)[1].lower()
    with open(path, "rb") as fh:
        header = fh.read(512)

    low_kind = (asset_kind or "").lower()
    if ext == ".exe" or low_kind in ("windows_installer", "windows_exe"):
        if header[:2] != b"MZ":
            raise ValueError("Le fichier exécutable Windows téléchargé n'est pas valide (en-tête PE absent).")
    elif ext == ".zip" or low_kind in ("windows_zip", "macos_zip"):
        if not zipfile.is_zipfile(path):
            raise ValueError("L'archive ZIP téléchargée est invalide ou corrompue.")
        with zipfile.ZipFile(path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise ValueError(f"L'archive ZIP est corrompue (fichier défectueux : {bad}).")
    elif ext == ".dmg" or low_kind == "macos_dmg":
        stripped = header.lstrip().lower()
        if stripped.startswith((b"<!doctype", b"<html", b"<?xml")):
            raise ValueError("Le fichier .dmg téléchargé semble être une page d'erreur et non une image disque.")


class UpdateCheckWorker(QThread):
    """Background worker querying GitHub Releases for a newer semantic version."""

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
    """Background downloader streaming an update package into a temp folder with integrity checks."""

    progress = pyqtSignal(int)
    progress_bytes = pyqtSignal(int, int, int)  # downloaded_bytes, total_bytes, percent (-1 if unknown)
    finished_download = pyqtSignal(str)
    download_failed = pyqtSignal(str)

    def __init__(
        self,
        download_url: str,
        dest_path: str,
        expected_size: int = 0,
        asset_kind: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.download_url = download_url
        self.dest_path = dest_path
        self.part_path = f"{dest_path}.part"
        self.expected_size = int(expected_size or 0)
        self.asset_kind = asset_kind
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

        self._remove_file(self.part_path)

        try:
            with urllib.request.urlopen(req, timeout=30.0) as resp:
                total_header = resp.headers.get("Content-Length")
                header_size = int(total_header) if total_header and total_header.isdigit() else 0
                total_bytes = header_size if header_size > 0 else self.expected_size
                downloaded = 0

                if total_bytes <= 0:
                    self.progress.emit(-1)
                    self.progress_bytes.emit(0, 0, -1)

                with open(self.part_path, "wb") as out_fh:
                    while not self._cancelled:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_fh.write(chunk)
                        downloaded += len(chunk)
                        if total_bytes > 0:
                            pct = min(100, int(downloaded * 100 / total_bytes))
                            self.progress.emit(pct)
                            self.progress_bytes.emit(downloaded, total_bytes, pct)
                        else:
                            self.progress_bytes.emit(downloaded, 0, -1)

            if self._cancelled:
                self._remove_file(self.part_path)
                self.download_failed.emit("Téléchargement annulé.")
                return

            validate_downloaded_package(
                self.part_path,
                expected_size=self.expected_size or header_size,
                asset_kind=self.asset_kind,
            )

            self._remove_file(self.dest_path)
            os.replace(self.part_path, self.dest_path)
            self.progress.emit(100)
            self.progress_bytes.emit(downloaded, total_bytes or downloaded, 100)
            self.finished_download.emit(self.dest_path)
        except Exception as exc:
            self._remove_file(self.part_path)
            self._remove_file(self.dest_path)
            self.download_failed.emit(str(exc))

    @staticmethod
    def _remove_file(path: str) -> None:
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


def detect_install_target(
    platform_name: str | None = None,
    executable_path: str | None = None,
    frozen: bool | None = None,
) -> tuple[str, str]:
    """Return (target_executable_or_app, install_dir) for the current installation."""
    plat = platform_name or get_platform_target()[0]
    exe = executable_path or sys.executable
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen

    if plat == "windows":
        if is_frozen:
            norm_exe = os.path.abspath(exe)
            return (norm_exe, os.path.dirname(norm_exe))
        local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        default_dir = os.path.join(local_app, "Programs", "GMT Studio")
        return (os.path.join(default_dir, "GMT_Studio.exe"), default_dir)

    if plat == "macos":
        if is_frozen:
            cur = posixpath.normpath(exe)
            while cur and cur != posixpath.dirname(cur):
                if cur.endswith(".app"):
                    return (cur, posixpath.dirname(cur))
                cur = posixpath.dirname(cur)
        return ("/Applications/GMT Studio.app", "/Applications")

    norm_exe = os.path.abspath(exe)
    return (norm_exe, os.path.dirname(norm_exe))


def _escape_batch_value(value: str) -> str:
    return value.replace("%", "%%")


def build_windows_updater_script(
    pid: int,
    downloaded_path: str,
    asset_kind: str,
    target_exe: str,
    install_dir: str,
) -> str:
    """Generate a detached Windows .bat relay script that waits, replaces safely, cleans up, and relaunches."""
    dl = _escape_batch_value(downloaded_path)
    exe = _escape_batch_value(target_exe)
    idir = _escape_batch_value(install_dir)
    backup_exe = _escape_batch_value(f"{target_exe}.old")
    backup_dir = _escape_batch_value(f"{install_dir}.old")
    stage_dir = _escape_batch_value(os.path.join(os.path.dirname(downloaded_path), "gmt_stage_extract"))

    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "setlocal EnableExtensions",
        f"set \"APP_PID={int(pid)}\"",
        f"set \"DOWNLOADED={dl}\"",
        f"set \"TARGET_EXE={exe}\"",
        f"set \"INSTALL_DIR={idir}\"",
        f"set \"BACKUP_EXE={backup_exe}\"",
        f"set \"BACKUP_DIR={backup_dir}\"",
        f"set \"STAGE_DIR={stage_dir}\"",
        "set \"SCRIPT_PATH=%~f0\"",
        "",
        ":wait_pid",
        "tasklist /FI \"PID eq %APP_PID%\" 2>nul | find \"%APP_PID%\" >nul",
        "if not errorlevel 1 (",
        "    timeout /t 1 /nobreak >nul",
        "    goto wait_pid",
        ")",
        "timeout /t 1 /nobreak >nul",
        "",
    ]

    if asset_kind == "windows_installer":
        lines.extend([
            "if not exist \"%DOWNLOADED%\" goto cleanup_fail",
            "\"%DOWNLOADED%\" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /DIR=\"%INSTALL_DIR%\"",
            "if errorlevel 1 goto cleanup_fail",
            "if exist \"%DOWNLOADED%\" del /f /q \"%DOWNLOADED%\"",
            "if exist \"%BACKUP_EXE%\" del /f /q \"%BACKUP_EXE%\"",
            "if exist \"%TARGET_EXE%\" start \"\" \"%TARGET_EXE%\"",
            "goto cleanup_self",
        ])
    elif asset_kind == "windows_exe":
        lines.extend([
            "if not exist \"%DOWNLOADED%\" goto cleanup_fail",
            "if not exist \"%INSTALL_DIR%\" mkdir \"%INSTALL_DIR%\"",
            "if exist \"%BACKUP_EXE%\" del /f /q \"%BACKUP_EXE%\"",
            "if exist \"%TARGET_EXE%\" move /y \"%TARGET_EXE%\" \"%BACKUP_EXE%\" >nul",
            "copy /y \"%DOWNLOADED%\" \"%TARGET_EXE%\" >nul",
            "if errorlevel 1 (",
            "    if exist \"%BACKUP_EXE%\" move /y \"%BACKUP_EXE%\" \"%TARGET_EXE%\" >nul",
            "    goto cleanup_fail",
            ")",
            "if exist \"%BACKUP_EXE%\" del /f /q \"%BACKUP_EXE%\"",
            "if exist \"%DOWNLOADED%\" del /f /q \"%DOWNLOADED%\"",
            "start \"\" \"%TARGET_EXE%\"",
            "goto cleanup_self",
        ])
    else:  # windows_zip
        lines.extend([
            "if not exist \"%DOWNLOADED%\" goto cleanup_fail",
            "if exist \"%STAGE_DIR%\" rmdir /s /q \"%STAGE_DIR%\"",
            "mkdir \"%STAGE_DIR%\"",
            "powershell -NoProfile -ExecutionPolicy Bypass -Command \"Expand-Archive -LiteralPath '%DOWNLOADED%' -DestinationPath '%STAGE_DIR%' -Force\"",
            "if errorlevel 1 goto cleanup_fail",
            "if not exist \"%STAGE_DIR%\\GMT_Studio.exe\" (",
            "    for /r \"%STAGE_DIR%\" %%F in (GMT_Studio.exe) do set \"NEW_EXE=%%~fF\"",
            ") else (",
            "    set \"NEW_EXE=%STAGE_DIR%\\GMT_Studio.exe\"",
            ")",
            "if not defined NEW_EXE goto cleanup_fail",
            "if not exist \"%INSTALL_DIR%\" mkdir \"%INSTALL_DIR%\"",
            "if exist \"%BACKUP_EXE%\" del /f /q \"%BACKUP_EXE%\"",
            "if exist \"%TARGET_EXE%\" move /y \"%TARGET_EXE%\" \"%BACKUP_EXE%\" >nul",
            "copy /y \"%NEW_EXE%\" \"%TARGET_EXE%\" >nul",
            "if errorlevel 1 (",
            "    if exist \"%BACKUP_EXE%\" move /y \"%BACKUP_EXE%\" \"%TARGET_EXE%\" >nul",
            "    goto cleanup_fail",
            ")",
            "if exist \"%BACKUP_EXE%\" del /f /q \"%BACKUP_EXE%\"",
            "if exist \"%STAGE_DIR%\" rmdir /s /q \"%STAGE_DIR%\"",
            "if exist \"%DOWNLOADED%\" del /f /q \"%DOWNLOADED%\"",
            "start \"\" \"%TARGET_EXE%\"",
            "goto cleanup_self",
        ])

    lines.extend([
        "",
        ":cleanup_fail",
        "if exist \"%STAGE_DIR%\" rmdir /s /q \"%STAGE_DIR%\"",
        "if exist \"%TARGET_EXE%\" start \"\" \"%TARGET_EXE%\"",
        "",
        ":cleanup_self",
        "start \"\" /b cmd /c \"ping 127.0.0.1 -n 2 >nul & del /f /q \"\"%SCRIPT_PATH%\"\"\"",
        "exit /b 0",
        "",
    ])
    return "\r\n".join(lines)


def build_macos_updater_script(
    pid: int,
    downloaded_path: str,
    asset_kind: str,
    target_app: str,
) -> str:
    """Generate a detached macOS .sh relay script that waits, swaps .app atomically, cleans up, and relaunches."""
    q_dl = shlex.quote(downloaded_path)
    q_app = shlex.quote(target_app)
    q_parent = shlex.quote(posixpath.dirname(target_app) or "/Applications")
    q_backup = shlex.quote(f"{target_app}.old")

    lines = [
        "#!/bin/bash",
        "set -u",
        f"APP_PID={int(pid)}",
        f"DOWNLOADED={q_dl}",
        f"TARGET_APP={q_app}",
        f"TARGET_PARENT={q_parent}",
        f"BACKUP_APP={q_backup}",
        "WORK_DIR=\"$(mktemp -d -t gmt_studio_update_XXXXXX)\"",
        "MOUNT_POINT=\"$WORK_DIR/mnt\"",
        "STAGE_APP=\"$WORK_DIR/staged.app\"",
        "SCRIPT_PATH=\"$0\"",
        "",
        "cleanup() {",
        "  if [ -d \"$MOUNT_POINT\" ]; then",
        "    hdiutil detach \"$MOUNT_POINT\" -force >/dev/null 2>&1 || true",
        "  fi",
        "  rm -rf \"$WORK_DIR\" >/dev/null 2>&1 || true",
        "  rm -f \"$SCRIPT_PATH\" >/dev/null 2>&1 || true",
        "}",
        "trap cleanup EXIT",
        "",
        "while kill -0 \"$APP_PID\" >/dev/null 2>&1; do",
        "  sleep 1",
        "done",
        "sleep 1",
        "",
        "if [ ! -f \"$DOWNLOADED\" ]; then",
        "  exit 1",
        "fi",
        "",
    ]

    if asset_kind == "macos_dmg":
        lines.extend([
            "mkdir -p \"$MOUNT_POINT\"",
            "hdiutil attach \"$DOWNLOADED\" -nobrowse -readonly -mountpoint \"$MOUNT_POINT\" >/dev/null",
            "SOURCE_APP=\"$(find \"$MOUNT_POINT\" -maxdepth 2 -name '*.app' -type d | head -n 1)\"",
            "if [ -z \"$SOURCE_APP\" ] || [ ! -d \"$SOURCE_APP\" ]; then",
            "  exit 1",
            "fi",
            "ditto \"$SOURCE_APP\" \"$STAGE_APP\"",
            "hdiutil detach \"$MOUNT_POINT\" -force >/dev/null 2>&1 || true",
        ])
    else:  # macos_zip
        lines.extend([
            "EXTRACT_DIR=\"$WORK_DIR/extracted\"",
            "mkdir -p \"$EXTRACT_DIR\"",
            "ditto -xk \"$DOWNLOADED\" \"$EXTRACT_DIR\"",
            "SOURCE_APP=\"$(find \"$EXTRACT_DIR\" -maxdepth 3 -name '*.app' -type d | head -n 1)\"",
            "if [ -z \"$SOURCE_APP\" ] || [ ! -d \"$SOURCE_APP\" ]; then",
            "  exit 1",
            "fi",
            "ditto \"$SOURCE_APP\" \"$STAGE_APP\"",
        ])

    lines.extend([
        "",
        "if [ ! -d \"$STAGE_APP\" ]; then",
        "  exit 1",
        "fi",
        "",
        "mkdir -p \"$TARGET_PARENT\"",
        "rm -rf \"$BACKUP_APP\" >/dev/null 2>&1 || true",
        "if [ -d \"$TARGET_APP\" ]; then",
        "  mv \"$TARGET_APP\" \"$BACKUP_APP\" || exit 1",
        "fi",
        "if ! mv \"$STAGE_APP\" \"$TARGET_APP\"; then",
        "  if [ -d \"$BACKUP_APP\" ]; then",
        "    mv \"$BACKUP_APP\" \"$TARGET_APP\" || true",
        "  fi",
        "  exit 1",
        "fi",
        "",
        "rm -rf \"$BACKUP_APP\" >/dev/null 2>&1 || true",
        "rm -f \"$DOWNLOADED\" >/dev/null 2>&1 || true",
        "open \"$TARGET_APP\" >/dev/null 2>&1 || true",
        "exit 0",
        "",
    ])
    return "\n".join(lines)


def stage_and_launch_update(
    downloaded_path: str,
    info: ReleaseInfo,
    pid: int | None = None,
) -> str:
    """Validate package, write detached relay script (.bat/.sh), launch it, and return script path."""
    validate_downloaded_package(
        downloaded_path,
        expected_size=info.asset_size,
        asset_kind=info.asset_kind,
    )
    current_pid = os.getpid() if pid is None else int(pid)
    plat = get_platform_target()[0]
    update_dir = get_update_download_dir()
    os.makedirs(update_dir, exist_ok=True)
    target_path, install_dir = detect_install_target(plat)

    if plat == "windows":
        script_path = os.path.join(update_dir, f"gmt_update_{current_pid}.bat")
        content = build_windows_updater_script(
            pid=current_pid,
            downloaded_path=downloaded_path,
            asset_kind=info.asset_kind or "windows_installer",
            target_exe=target_path,
            install_dir=install_dir,
        )
        with open(script_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        flags = (
            getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        )
        subprocess.Popen(
            ["cmd.exe", "/c", script_path],
            close_fds=True,
            creationflags=flags,
        )
        return script_path

    if plat == "macos":
        script_path = os.path.join(update_dir, f"gmt_update_{current_pid}.sh")
        content = build_macos_updater_script(
            pid=current_pid,
            downloaded_path=downloaded_path,
            asset_kind=info.asset_kind or "macos_dmg",
            target_app=target_path,
        )
        with open(script_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.chmod(script_path, 0o755)
        subprocess.Popen(
            ["/bin/bash", script_path],
            start_new_session=True,
            close_fds=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return script_path

    raise RuntimeError("La mise à jour automatique en place n'est supportée que sur Windows et macOS.")


def launch_installer(installer_path: str) -> None:
    """Fallback direct opener for Windows installers or macOS disk images."""
    if sys.platform == "win32":
        os.startfile(installer_path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", installer_path])
    else:
        subprocess.Popen(["xdg-open", installer_path])


__all__ = [
    "APP_VERSION",
    "MACOS_ARM64_DMG",
    "MACOS_X86_64_DMG",
    "ReleaseInfo",
    "UpdateCheckWorker",
    "UpdateDownloadWorker",
    "build_macos_updater_script",
    "build_windows_updater_script",
    "detect_install_target",
    "fetch_latest_release",
    "format_bytes_mb",
    "get_platform_target",
    "get_update_download_dir",
    "is_newer_version",
    "launch_installer",
    "parse_version",
    "select_release_asset",
    "select_release_asset_info",
    "stage_and_launch_update",
    "validate_downloaded_package",
]
