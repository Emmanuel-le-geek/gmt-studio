"""Persistent user configuration for GMT Studio."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass

from core.theme import user_app_data_dir


def _default_config_path() -> str:
    return os.path.join(user_app_data_dir(), "config.json")


def default_quick_export_dir() -> str:
    """Return a clean default folder for quick PNG exports."""
    pictures = os.path.join(os.path.expanduser("~"), "Pictures", "GMT Studio")
    return pictures


@dataclass
class AppConfig:
    """User preferences persisted across sessions."""

    quick_export_dir: str = ""
    last_resolution: str = "1920x1080"
    last_accent_color: str = "#0E8A68"
    show_safe_guides: bool = False

    def __post_init__(self) -> None:
        if not self.quick_export_dir:
            self.quick_export_dir = default_quick_export_dir()


def load_config(path: str | None = None) -> AppConfig:
    """Load configuration from disk, returning defaults if missing or invalid."""
    cfg_path = path or _default_config_path()
    if not os.path.exists(cfg_path):
        return AppConfig()
    try:
        with open(cfg_path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return AppConfig(
            quick_export_dir=str(raw.get("quick_export_dir") or default_quick_export_dir()),
            last_resolution=str(raw.get("last_resolution") or "1920x1080"),
            last_accent_color=str(raw.get("last_accent_color") or "#0E8A68"),
            show_safe_guides=bool(raw.get("show_safe_guides", False)),
        )
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig, path: str | None = None) -> None:
    """Persist configuration to disk."""
    cfg_path = path or _default_config_path()
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump(asdict(cfg), fh, indent=2, ensure_ascii=False)
