"""Read-only REST API router for official Playbook guides."""

from typing import Any, Optional

from fastapi import APIRouter, Query

from backend.services.playbook import PlaybookService

router = APIRouter(prefix="/api/playbook", tags=["playbook"])


@router.get("")
def list_playbook_articles(
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
) -> dict[str, Any]:
    service = PlaybookService()
    articles = service.list_articles(category=category or "", search=search or "")
    return {"articles": articles}
