"""REST API router for remote release notifications and maintainer announcements."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import AppContext, get_app_context

router = APIRouter(prefix="/api/updates", tags=["updates"])


@router.get("")
def get_update_status(ctx: AppContext = Depends(get_app_context)) -> dict[str, Any]:
    """Return cached release version status and active maintainer announcements."""
    return ctx.release_service.get_status()


@router.post("/check")
def check_for_updates(ctx: AppContext = Depends(get_app_context)) -> dict[str, Any]:
    """Fetch remote release manifest now and return updated status."""
    return ctx.release_service.check_for_updates()


@router.post("/announcements/{announcement_id}/dismiss")
def dismiss_announcement(
    announcement_id: str,
    ctx: AppContext = Depends(get_app_context),
) -> dict[str, Any]:
    """Dismiss an active announcement by ID."""
    dismissed = ctx.release_service.dismiss_announcement(announcement_id)
    if not dismissed:
        raise HTTPException(status_code=404, detail="Announcement not found.")
    return {"dismissed": True, "id": announcement_id}
