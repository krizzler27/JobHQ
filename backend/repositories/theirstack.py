"""Repositories for TheirStack configuration and discovered jobs."""

import json
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.core.constants import VALID_DISCOVERED_JOB_STATUSES
from backend.core.crypto import SecretCipher
from backend.core.models import DiscoveredJob, TheirStackConfig, now_iso


def _mask_api_key(plain: str) -> str:
    cleaned = (plain or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 8:
        return "*" * len(cleaned)
    return f"{cleaned[:4]}...{cleaned[-4:]}"


class TheirStackConfigRepository:
    """Pure ORM repository for the singleton TheirStackConfig row."""

    def __init__(self, session: Session, cipher: SecretCipher | None = None) -> None:
        self.session = session
        self.cipher = cipher or SecretCipher()

    def get_or_create(self) -> TheirStackConfig:
        row = self.session.get(TheirStackConfig, 1)
        if not row:
            row = TheirStackConfig(id=1, updated_at=now_iso())
            self.session.add(row)
            self.session.flush()
        return row

    def get_decrypted_api_key(self) -> str:
        row = self.get_or_create()
        if not row.api_key_encrypted:
            return ""
        return self.cipher.decrypt(row.api_key_encrypted).strip()

    def to_masked_dict(self) -> dict[str, Any]:
        row = self.get_or_create()
        preview = _mask_api_key(self.get_decrypted_api_key()) if row.api_key_encrypted else ""
        return row.to_masked_dict(api_key_preview=preview)

    def get_seen_entries(self) -> list[dict[str, Any]]:
        row = self.get_or_create()
        try:
            parsed = json.loads(row.seen_job_ids or "[]")
            if isinstance(parsed, list):
                return [item for item in parsed if isinstance(item, dict) and "id" in item]
        except (ValueError, TypeError):
            pass
        return []

    def update_config(
        self,
        *,
        is_enabled: bool | None = None,
        api_key: str | None = None,
        clear_api_key: bool = False,
        daily_credit_limit: int | None = None,
        max_age_days: int | None = None,
        direct_employer_only: bool | None = None,
    ) -> TheirStackConfig:
        row = self.get_or_create()
        if is_enabled is not None:
            row.is_enabled = bool(is_enabled)
        if clear_api_key:
            row.api_key_encrypted = ""
        elif api_key is not None:
            cleaned = api_key.strip()
            if cleaned:
                row.api_key_encrypted = self.cipher.encrypt(cleaned)
        if daily_credit_limit is not None:
            row.daily_credit_limit = max(1, min(int(daily_credit_limit), 200))
        if max_age_days is not None:
            row.max_age_days = max(1, min(int(max_age_days), 30))
        if direct_employer_only is not None:
            row.direct_employer_only = bool(direct_employer_only)
        row.updated_at = now_iso()
        self.session.flush()
        return row

    def update_credits(self, credits_remaining: int | None) -> TheirStackConfig:
        row = self.get_or_create()
        if credits_remaining is not None:
            row.credits_remaining = max(0, int(credits_remaining))
        row.updated_at = now_iso()
        self.session.flush()
        return row

    def reset_cursor(self) -> TheirStackConfig:
        row = self.get_or_create()
        row.last_discovered_at = ""
        row.updated_at = now_iso()
        self.session.flush()
        return row

    def record_sync_result(
        self,
        *,
        credits_remaining: int | None = None,
        credits_charged: int | None = None,
        last_discovered_at: str | None = None,
        seen_entries: list[dict[str, Any]] | None = None,
    ) -> TheirStackConfig:
        row = self.get_or_create()
        if credits_remaining is not None:
            row.credits_remaining = max(0, int(credits_remaining))
        if credits_charged is not None:
            row.last_credits_charged = max(0, int(credits_charged))
        if last_discovered_at:
            row.last_discovered_at = last_discovered_at
        if seen_entries is not None:
            row.seen_job_ids = json.dumps(seen_entries)
        now = now_iso()
        row.last_sync_at = now
        row.updated_at = now
        self.session.flush()
        return row


class DiscoveredJobRepository:
    """Pure ORM repository for TheirStack discovered jobs."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, job_id: int) -> DiscoveredJob | None:
        return self.session.get(DiscoveredJob, job_id)

    def existing_theirstack_ids(self, ids: list[int]) -> set[int]:
        if not ids:
            return set()
        stmt = select(DiscoveredJob.theirstack_job_id).where(DiscoveredJob.theirstack_job_id.in_(ids))
        return set(self.session.scalars(stmt).all())

    def existing_dedup_keys(self) -> tuple[set[str], set[tuple[str, str]]]:
        stmt = select(DiscoveredJob.job_url, DiscoveredJob.company, DiscoveredJob.job_title)
        urls: set[str] = set()
        pairs: set[tuple[str, str]] = set()
        for url, company, title in self.session.execute(stmt).all():
            if url:
                urls.add(url.strip().rstrip("/").lower())
            if company and title:
                pairs.add((company.strip().lower(), title.strip().lower()))
        return urls, pairs

    def list_jobs(
        self,
        *,
        status: str | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[DiscoveredJob]:
        stmt = select(DiscoveredJob)
        if status and status in VALID_DISCOVERED_JOB_STATUSES:
            stmt = stmt.where(DiscoveredJob.status == status)
        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    DiscoveredJob.job_title.ilike(term),
                    DiscoveredJob.company.ilike(term),
                    DiscoveredJob.location.ilike(term),
                    DiscoveredJob.technologies.ilike(term),
                )
            )
        stmt = (
            stmt.order_by(DiscoveredJob.relevance_score.desc(), DiscoveredJob.discovered_at.desc(), DiscoveredJob.id.desc())
            .limit(max(1, min(limit, 500)))
            .offset(max(0, offset))
        )
        return list(self.session.scalars(stmt).all())

    def status_counts(self) -> dict[str, int]:
        stmt = select(DiscoveredJob.status, func.count(DiscoveredJob.id)).group_by(DiscoveredJob.status)
        counts = {status: 0 for status in VALID_DISCOVERED_JOB_STATUSES}
        for status, count in self.session.execute(stmt).all():
            if status in counts:
                counts[status] = int(count)
        counts["all"] = sum(counts.values())
        return counts

    def create_many(self, records: list[dict[str, Any]]) -> list[DiscoveredJob]:
        created: list[DiscoveredJob] = []
        for rec in records:
            job = DiscoveredJob(
                theirstack_job_id=int(rec["theirstack_job_id"]),
                job_title=str(rec.get("job_title") or "Untitled Role")[:255],
                company=str(rec.get("company") or "Unknown Company")[:255],
                company_domain=str(rec.get("company_domain") or "")[:255],
                location=str(rec.get("location") or "")[:255],
                short_location=str(rec.get("short_location") or "")[:120],
                country_code=str(rec.get("country_code") or "")[:8],
                workplace_type=str(rec.get("workplace_type") or "")[:32],
                seniority=str(rec.get("seniority") or "")[:32],
                employment_statuses=json.dumps(rec.get("employment_statuses") or []),
                easy_apply=bool(rec.get("easy_apply")),
                job_url=str(rec.get("job_url") or ""),
                source_url=str(rec.get("source_url") or ""),
                date_posted=str(rec.get("date_posted") or "")[:32],
                discovered_at=str(rec.get("discovered_at") or "")[:40],
                technologies=json.dumps(rec.get("technologies") or []),
                relevance_score=int(rec.get("relevance_score") or 0),
                relevance_reason=str(rec.get("relevance_reason") or ""),
                status=str(rec.get("status") or "new"),
                created_at=now_iso(),
            )
            self.session.add(job)
            created.append(job)
        self.session.flush()
        return created

    def update_status(
        self,
        job_id: int,
        *,
        status: str,
        application_id: int | None = None,
    ) -> DiscoveredJob | None:
        if status not in VALID_DISCOVERED_JOB_STATUSES:
            raise ValueError(f"Invalid discovered job status: {status}")
        row = self.session.get(DiscoveredJob, job_id)
        if not row:
            return None
        row.status = status
        if application_id is not None:
            row.application_id = application_id
        self.session.flush()
        return row

    def delete(self, job_id: int) -> bool:
        row = self.session.get(DiscoveredJob, job_id)
        if not row:
            return False
        self.session.delete(row)
        self.session.flush()
        return True
