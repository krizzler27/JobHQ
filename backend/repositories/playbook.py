"""Repository for Playbook CMS articles."""

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.core.models import PlaybookArticle, now_iso


class PlaybookRepository:
    """Pure ORM repository for PlaybookArticle records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_articles(
        self,
        category: str = "",
        search: str = "",
    ) -> list[PlaybookArticle]:
        stmt = select(PlaybookArticle)
        cleaned_category = (category or "").strip()
        if cleaned_category and cleaned_category.lower() != "all":
            stmt = stmt.where(PlaybookArticle.category == cleaned_category)
        cleaned_search = (search or "").strip().lower()
        if cleaned_search:
            pattern = f"%{cleaned_search}%"
            stmt = stmt.where(
                or_(
                    PlaybookArticle.title.ilike(pattern),
                    PlaybookArticle.subtitle.ilike(pattern),
                    PlaybookArticle.content.ilike(pattern),
                    PlaybookArticle.category.ilike(pattern),
                )
            )
        stmt = stmt.order_by(
            PlaybookArticle.is_pinned.desc(),
            PlaybookArticle.sort_order.asc(),
            PlaybookArticle.id.asc(),
        )
        return list(self.session.execute(stmt).scalars().all())

    def get_by_id(self, article_id: int) -> PlaybookArticle | None:
        return self.session.get(PlaybookArticle, article_id)

    def get_by_slug(self, slug: str) -> PlaybookArticle | None:
        stmt = select(PlaybookArticle).where(PlaybookArticle.slug == slug)
        return self.session.execute(stmt).scalar_one_or_none()

    def has_any(self) -> bool:
        stmt = select(PlaybookArticle.id).limit(1)
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def create(self, payload: dict[str, Any]) -> PlaybookArticle:
        now = now_iso()
        article = PlaybookArticle(
            slug=payload["slug"],
            title=payload["title"],
            subtitle=payload.get("subtitle", ""),
            category=payload.get("category", "Workflow"),
            content=payload.get("content", ""),
            action_tab=payload.get("action_tab", ""),
            action_label=payload.get("action_label", ""),
            read_minutes=int(payload.get("read_minutes", 1) or 1),
            is_pinned=bool(payload.get("is_pinned", False)),
            is_builtin=bool(payload.get("is_builtin", False)),
            sort_order=int(payload.get("sort_order", 100) or 100),
            created_at=payload.get("created_at") or now,
            updated_at=payload.get("updated_at") or now,
        )
        self.session.add(article)
        self.session.flush()
        return article

    def update(self, article: PlaybookArticle, updates: dict[str, Any]) -> PlaybookArticle:
        for field in (
            "slug",
            "title",
            "subtitle",
            "category",
            "content",
            "action_tab",
            "action_label",
            "read_minutes",
            "is_pinned",
            "sort_order",
        ):
            if field in updates and updates[field] is not None:
                setattr(article, field, updates[field])
        article.updated_at = now_iso()
        self.session.flush()
        return article

    def delete(self, article: PlaybookArticle) -> None:
        self.session.delete(article)
        self.session.flush()
