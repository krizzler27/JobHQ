"""Service for checking remote release manifests and managing maintainer broadcasts."""

import json
import logging
import re
import threading
import urllib.request
from datetime import datetime, timezone
from typing import Any

from backend.core.config import JobHQConfig, config as default_config
from backend.core.database import DatabaseManager
from backend.repositories.announcement import AnnouncementRepository

logger = logging.getLogger("job_tracker.services.release_notifications")


def _parse_version(version: str | None) -> tuple[int, ...]:
    """Parse a semantic version string (e.g. 'v1.2.3') into a comparable int tuple."""
    if not version:
        return ()
    cleaned = str(version).strip().lstrip("vV")
    if not cleaned:
        return ()
    core = re.split(r"[-+]", cleaned, maxsplit=1)[0]
    parts: list[int] = []
    for segment in core.split("."):
        match = re.match(r"^\d+", segment.strip())
        if not match:
            return ()
        parts.append(int(match.group(0)))
    return tuple(parts)


def _is_newer_version(latest: str | None, current: str | None) -> bool:
    """Return True if latest is strictly newer than current."""
    latest_parts = _parse_version(latest)
    current_parts = _parse_version(current)
    if not latest_parts or not current_parts:
        return False
    max_len = max(len(latest_parts), len(current_parts))
    padded_latest = latest_parts + (0,) * (max_len - len(latest_parts))
    padded_current = current_parts + (0,) * (max_len - len(current_parts))
    return padded_latest > padded_current


class ReleaseNotificationService:
    """Checks remote release manifest for updates and syncs broadcast announcements."""

    def __init__(
        self,
        db: DatabaseManager,
        config: JobHQConfig | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.db = db
        self.config = config or default_config
        self.timeout_seconds = timeout_seconds
        self.repo = AnnouncementRepository(db)
        self._lock = threading.Lock()
        self._latest_version: str | None = None
        self._min_required_version: str | None = None
        self._download_url: str | None = None
        self._last_checked_at: str | None = None
        self._last_error: str | None = None

    def _fetch_manifest(self, url: str) -> dict[str, Any]:
        if not url.startswith(("https://", "http://")):
            raise ValueError(f"Unsupported manifest URL scheme: {url}")
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": f"JobHQ/{self.config.app_version}",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Manifest payload must be a JSON object.")
        return data

    def check_for_updates(self) -> dict[str, Any]:
        """Fetch remote manifest, sync broadcasts, update cache, and return status."""
        checked_at = datetime.now(timezone.utc).isoformat()
        try:
            manifest = self._fetch_manifest(self.config.update_manifest_url)
            latest_version = str(manifest.get("latest_version") or "").strip() or None
            min_required_version = str(manifest.get("min_required_version") or "").strip() or None
            download_url = str(manifest.get("download_url") or "").strip() or None
            broadcasts = manifest.get("broadcasts")
            if isinstance(broadcasts, list):
                self.repo.upsert_broadcasts(broadcasts)

            with self._lock:
                self._latest_version = latest_version
                self._min_required_version = min_required_version
                self._download_url = download_url
                self._last_checked_at = checked_at
                self._last_error = None
        except Exception as exc:
            logger.warning("Release manifest check failed: %s", exc)
            with self._lock:
                self._last_checked_at = checked_at
                self._last_error = str(exc)

        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        """Return cached release update metadata and active announcements."""
        with self._lock:
            latest_version = self._latest_version
            min_required_version = self._min_required_version
            download_url = self._download_url
            last_checked_at = self._last_checked_at
            last_error = self._last_error

        current_version = self.config.app_version
        return {
            "current_version": current_version,
            "latest_version": latest_version,
            "min_required_version": min_required_version,
            "update_available": _is_newer_version(latest_version, current_version),
            "download_url": download_url,
            "broadcasts": self.repo.list_active(),
            "last_checked_at": last_checked_at,
            "last_error": last_error,
        }

    def dismiss_announcement(self, announcement_id: str) -> bool:
        """Dismiss an active announcement by ID."""
        return self.repo.dismiss(announcement_id)
