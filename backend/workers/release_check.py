"""Worker that periodically checks the remote release manifest for updates and broadcasts."""

import logging
from typing import Any, Optional

from backend.core.database import DatabaseManager
from backend.services.release_notifications import ReleaseNotificationService
from backend.workers.core.base import BaseWorker

logger = logging.getLogger("job_tracker.workers.release_check")


class ReleaseCheckWorker(BaseWorker):
    """Checks remote release manifest daily for new versions and maintainer broadcasts."""

    default_interval_minutes: int = 1440  # 24 hours

    def __init__(
        self,
        db: DatabaseManager,
        release_service: Optional[ReleaseNotificationService] = None,
    ) -> None:
        self.db = db
        self.release_service = release_service

    @property
    def name(self) -> str:
        return "release_check"

    def is_enabled(self, *args: Any, **kwargs: Any) -> bool:
        return True

    def execute(self, *args: Any, **kwargs: Any) -> None:
        service = self.release_service or ReleaseNotificationService(self.db)
        status = service.check_for_updates()
        if status.get("last_error"):
            logger.warning(
                "[Worker:release_check] Manifest check failed: %s",
                status["last_error"],
            )
        elif status.get("update_available"):
            logger.info(
                "[Worker:release_check] Update available: v%s (current v%s)",
                status.get("latest_version"),
                status.get("current_version"),
            )
