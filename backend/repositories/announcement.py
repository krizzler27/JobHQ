"""Repository for remote maintainer broadcast announcements."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from backend.core.database import DatabaseManager
from backend.core.models import Announcement


def _parse_optional_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    raw = str(value).strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class AnnouncementRepository:
    """Data-access layer for maintainer broadcast announcements."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def upsert_broadcasts(self, broadcasts: list[dict[str, Any]]) -> int:
        """Insert new broadcasts or update existing content without resetting dismissal."""
        if not broadcasts:
            return 0

        upserted = 0
        now_utc = datetime.now(timezone.utc)
        with self.db.session_scope() as session:
            for item in broadcasts:
                if not isinstance(item, dict):
                    continue
                announcement_id = str(item.get("id") or "").strip()
                title = str(item.get("title") or "").strip()
                message = str(item.get("message") or "").strip()
                if not announcement_id or not title or not message:
                    continue

                severity = str(item.get("severity") or "info").strip() or "info"
                link_raw = item.get("link")
                link = str(link_raw).strip() if link_raw else None
                created_at = _parse_optional_datetime(item.get("created_at"))

                existing = session.get(Announcement, announcement_id)
                if existing:
                    existing.title = title
                    existing.message = message
                    existing.severity = severity
                    existing.link = link
                    if created_at is not None:
                        existing.created_at = created_at
                else:
                    session.add(
                        Announcement(
                            id=announcement_id,
                            title=title,
                            message=message,
                            severity=severity,
                            link=link,
                            created_at=created_at,
                            first_seen_at=now_utc,
                            dismissed=False,
                            dismissed_at=None,
                        )
                    )
                upserted += 1
        return upserted

    def list_active(self) -> list[dict[str, Any]]:
        """Return undismissed announcements ordered newest-first."""
        with self.db.session_scope() as session:
            stmt = (
                select(Announcement)
                .where(Announcement.dismissed.is_(False))
                .order_by(
                    Announcement.created_at.desc(),
                    Announcement.first_seen_at.desc(),
                )
            )
            rows = session.execute(stmt).scalars().all()
            return [row.to_dict() for row in rows]

    def dismiss(self, announcement_id: str) -> bool:
        """Mark an announcement as dismissed. Returns False if not found."""
        with self.db.session_scope() as session:
            row = session.get(Announcement, announcement_id)
            if not row:
                return False
            row.dismissed = True
            if row.dismissed_at is None:
                row.dismissed_at = datetime.now(timezone.utc)
            return True
