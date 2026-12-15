"""SQLAlchemy ORM declarative entities and serialization helpers."""

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from backend.core.constants import DEFAULT_SCAN_SENDER_KEYWORDS, DEFAULT_SCAN_SUBJECT_KEYWORDS
from backend.core.cron import next_cron_run, validate_cron_expression


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Base(DeclarativeBase):
    pass


class SerializerMixin:
    def to_dict(self) -> dict[str, Any]:
        return {col.name: getattr(self, col.name) for col in self.__table__.columns}


class Application(Base, SerializerMixin):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company: Mapped[str] = mapped_column(String(120), nullable=False)
    role_title: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="applied", index=True)
    source_platform: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    applied_date: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    last_update_date: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    thread_id: Mapped[str] = mapped_column(String(128), nullable=False, default="", index=True)
    latest_email_subject: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    latest_email_snippet: Mapped[str] = mapped_column(Text, nullable=False, default="")
    job_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rejection_reason: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    rejection_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso, index=True)


class Interview(Base, SerializerMixin):
    __tablename__ = "interviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("applications.id", ondelete="SET NULL"), nullable=True
    )
    company: Mapped[str] = mapped_column(String(120), nullable=False)
    role_title: Mapped[str] = mapped_column(String(160), nullable=False)
    round_label: Mapped[str] = mapped_column(String(80), nullable=False, default="Interview")
    scheduled_at: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=45)
    timezone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    meeting_link: Mapped[str] = mapped_column(Text, nullable=False, default="")
    job_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    interviewer_names: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="upcoming", index=True)
    source_message_id: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso)


class JobAlert(Base, SerializerMixin):
    __tablename__ = "job_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_title: Mapped[str] = mapped_column(String(160), nullable=False)
    company_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    source_app: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    relevance_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50, index=True)
    relevance_reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="suggested", index=True)
    email_subject: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    job_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    received_at: Mapped[str] = mapped_column(String(32), nullable=False)
    source_message_id: Mapped[str] = mapped_column(String(255), nullable=False, default="", index=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso)


class ProfileSettings(Base, SerializerMixin):
    __tablename__ = "profile_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_subject_keywords: Mapped[str] = mapped_column(Text, nullable=False, default="")
    scan_sender_keywords: Mapped[str] = mapped_column(Text, nullable=False, default="")
    scan_exclude_keywords: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    auto_sync_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    auto_sync_cron: Mapped[str] = mapped_column(String(80), nullable=False, default="0 */4 * * *")
    auto_sync_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    ghost_threshold_days: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    onboarding_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    llm_backend: Mapped[str] = mapped_column(String(40), nullable=False, default="rules")
    llm_endpoint: Mapped[str] = mapped_column(
        String(255), nullable=False, default="http://localhost:8080"
    )
    llm_model_path: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    llm_threads: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    last_sync_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso)

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        try:
            data["scan_exclude_keywords"] = json.loads(data["scan_exclude_keywords"] or "[]")
        except Exception:
            data["scan_exclude_keywords"] = []

        for key, fallback in (
            ("scan_subject_keywords", DEFAULT_SCAN_SUBJECT_KEYWORDS),
            ("scan_sender_keywords", DEFAULT_SCAN_SENDER_KEYWORDS),
        ):
            raw_val = (data.get(key) or "").strip()
            if not raw_val:
                data[key] = list(fallback)
            else:
                try:
                    parsed = json.loads(raw_val)
                    data[key] = parsed if isinstance(parsed, list) else list(fallback)
                except Exception:
                    data[key] = list(fallback)

        enabled = bool(data.get("auto_sync_enabled", 0))
        cron_expr = str(data.get("auto_sync_cron") or "0 */4 * * *").strip()
        ok_cron, _ = validate_cron_expression(cron_expr)
        if not ok_cron:
            cron_expr = "0 */4 * * *"
        data["auto_sync_enabled"] = enabled
        data["auto_sync_cron"] = cron_expr
        data["auto_sync_days"] = max(1, min(int(data.get("auto_sync_days") or 7), 180))
        data["ghost_threshold_days"] = max(1, min(int(data.get("ghost_threshold_days") or 10), 365))
        next_dt = next_cron_run(cron_expr) if enabled else None
        data["next_auto_sync_at"] = next_dt.isoformat() if next_dt else ""

        data["onboarding_completed"] = bool(data.get("onboarding_completed", 0))
        if data.get("llm_backend") not in ("rules", "llama_cpp_python"):
            data["llm_backend"] = "rules"
        data.pop("llm_endpoint", None)
        data.pop("llm_threads", None)
        return data


class CandidateProfile(Base, SerializerMixin):
    __tablename__ = "candidate_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_titles: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    skills: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    keywords: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    excluded_keywords: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    seniority_levels: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    workplace_types: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    preferred_countries: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    preferred_locations: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    years_experience: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    resume_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resume_filename: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    resume_extracted_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso)

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        for key in (
            "target_titles",
            "skills",
            "keywords",
            "excluded_keywords",
            "seniority_levels",
            "workplace_types",
            "preferred_countries",
            "preferred_locations",
        ):
            try:
                parsed = json.loads(data[key] or "[]")
                data[key] = parsed if isinstance(parsed, list) else []
            except Exception:
                data[key] = []
        raw_years = data.get("years_experience")
        if raw_years is not None:
            try:
                data["years_experience"] = max(0, min(int(raw_years), 60))
            except (TypeError, ValueError):
                data["years_experience"] = None
        return data


class ImapConfig(Base, SerializerMixin):
    __tablename__ = "imap_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="gmail")
    host: Mapped[str] = mapped_column(String(160), nullable=False, default="imap.gmail.com")
    port: Mapped[int] = mapped_column(Integer, nullable=False, default=993)
    email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    password: Mapped[str] = mapped_column(Text, nullable=False, default="")
    folder: Mapped[str] = mapped_column(String(80), nullable=False, default="INBOX")
    use_ssl: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso)

    def to_masked_dict(self, source: str = "saved") -> dict[str, Any]:
        return {
            "connected": bool(self.email and self.password and self.host),
            "provider": self.provider,
            "host": self.host,
            "port": self.port,
            "email": self.email,
            "folder": self.folder,
            "use_ssl": bool(self.use_ssl),
            "has_password": bool(self.password),
            "source": source,
        }


class ProcessedEmail(Base, SerializerMixin):
    __tablename__ = "processed_emails"

    message_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    sender: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    received_at: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    processed_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso, index=True)


class WorkerState(Base, SerializerMixin):
    __tablename__ = "worker_states"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_run_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_status: Mapped[str] = mapped_column(String(20), nullable=False, default="never_run")
    last_duration_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    threshold_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False, default=now_iso)


class Announcement(Base, SerializerMixin):
    __tablename__ = "announcements"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="info")
    link: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    dismissed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "message": self.message,
            "severity": self.severity,
            "link": self.link,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "first_seen_at": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "dismissed": bool(self.dismissed),
            "dismissed_at": self.dismissed_at.isoformat() if self.dismissed_at else None,
        }


class TheirStackConfig(Base, SerializerMixin):
    __tablename__ = "theirstack_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    api_key_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    daily_credit_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    max_age_days: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    direct_employer_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_discovered_at: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    seen_job_ids: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    credits_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    last_credits_charged: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    last_sync_at: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso)

    def to_masked_dict(self, api_key_preview: str = "") -> dict[str, Any]:
        return {
            "id": self.id,
            "is_enabled": bool(self.is_enabled),
            "has_api_key": bool(self.api_key_encrypted),
            "api_key_preview": api_key_preview,
            "daily_credit_limit": int(self.daily_credit_limit or 10),
            "max_age_days": int(self.max_age_days or 5),
            "direct_employer_only": bool(self.direct_employer_only),
            "last_discovered_at": self.last_discovered_at or "",
            "credits_remaining": self.credits_remaining,
            "last_credits_charged": self.last_credits_charged,
            "last_sync_at": self.last_sync_at or "",
            "updated_at": self.updated_at or "",
        }


class DiscoveredJob(Base, SerializerMixin):
    __tablename__ = "discovered_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theirstack_job_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)
    job_title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    company_domain: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    short_location: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    country_code: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    workplace_type: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    seniority: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    employment_statuses: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    easy_apply: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    job_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    date_posted: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    discovered_at: Mapped[str] = mapped_column(String(40), nullable=False, default="", index=True)
    technologies: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    relevance_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)
    relevance_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="new", index=True)
    application_id: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False, default=now_iso)

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        for field in ("employment_statuses", "technologies"):
            raw = data.get(field)
            if isinstance(raw, str):
                try:
                    parsed = json.loads(raw)
                    data[field] = parsed if isinstance(parsed, list) else []
                except (ValueError, TypeError):
                    data[field] = []
            elif not isinstance(raw, list):
                data[field] = []
        data["easy_apply"] = bool(data.get("easy_apply"))
        return data
