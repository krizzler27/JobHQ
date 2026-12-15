"""Scheduled background worker for TheirStack job discovery (disabled by default)."""

import logging
from typing import Any

from backend.core.database import DatabaseManager
from backend.repositories.theirstack import TheirStackConfigRepository
from backend.services.theirstack_jobs import TheirStackJobService
from backend.workers.core.base import BaseWorker

logger = logging.getLogger("job_tracker.workers.theirstack_job_sync")


class TheirStackJobSyncWorker(BaseWorker):
    """Optional scheduled trigger for fetching matched jobs from TheirStack."""

    default_interval_minutes: int = 24 * 60
    default_enabled: bool = False

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @property
    def name(self) -> str:
        return "theirstack_job_sync"

    def is_enabled(self, *args: Any, **kwargs: Any) -> bool:
        with self.db.session_scope() as session:
            cfg_repo = TheirStackConfigRepository(session)
            config = cfg_repo.get_or_create()
            return bool(config.is_enabled and config.api_key_encrypted)

    def execute(self, *args: Any, **kwargs: Any) -> None:
        service = TheirStackJobService(self.db)
        result = service.fetch_jobs(require_enabled=True)
        if result.get("skipped"):
            return
        logger.info(
            "[Worker:theirstack_job_sync] Fetched=%d inserted=%d duplicates=%d credits_charged=%s",
            result.get("fetched", 0),
            result.get("inserted", 0),
            result.get("duplicates_skipped", 0),
            result.get("credits_charged"),
        )
