"""Application version metadata and GitHub release comparison helpers for GMT Studio."""

from __future__ import annotations

import re

APP_NAME = "GMT Studio"
APP_VERSION = "1.1.0"
UPDATE_CHECK_URL = "https://api.github.com/repos/Emmanuel-le-geek/gmt-studio/releases/latest"
RELEASES_PAGE_URL = "https://github.com/Emmanuel-le-geek/gmt-studio/releases"


def parse_version(version_str: str) -> tuple[int, ...]:
    """Parse a semantic version string (e.g. 'v1.2.3') into a comparable int tuple."""
    cleaned = version_str.strip().lstrip("vV")
    parts = [int(token) for token in re.findall(r"\d+", cleaned)]
    return tuple(parts) if parts else (0,)


def is_newer_version(remote_version: str, current_version: str = APP_VERSION) -> bool:
    """Return True when remote_version is strictly greater than current_version."""
    remote_parts = list(parse_version(remote_version))
    current_parts = list(parse_version(current_version))
    max_len = max(len(remote_parts), len(current_parts))
    remote_parts.extend([0] * (max_len - len(remote_parts)))
    current_parts.extend([0] * (max_len - len(current_parts)))
    return tuple(remote_parts) > tuple(current_parts)
