"""REST API router for TheirStack job discovery, quota checks, and conversion."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.api.deps import AppContext, get_app_context, get_db
from backend.api.schemas.theirstack_jobs import (
    DiscoveredJobConvertPayload,
    DiscoveredJobStatusPayload,
    TheirStackConfigUpdatePayload,
    TheirStackFetchPayload,
)
from backend.core.constants import VALID_DISCOVERED_JOB_STATUSES
from backend.repositories.theirstack import DiscoveredJobRepository, TheirStackConfigRepository
from backend.services.theirstack_client import TheirStackApiError
from backend.services.theirstack_jobs import TheirStackJobService

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("")
def list_discovered_jobs(
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job_repo = DiscoveredJobRepository(db)
    cfg_repo = TheirStackConfigRepository(db)
    items = job_repo.list_jobs(status=status, search=search, limit=limit, offset=offset)
    return {
        "jobs": [item.to_dict() for item in items],
        "counts": job_repo.status_counts(),
        "config": cfg_repo.to_masked_dict(),
    }


@router.get("/config")
def get_theirstack_config(db: Session = Depends(get_db)) -> dict[str, Any]:
    return TheirStackConfigRepository(db).to_masked_dict()


@router.put("/config")
def update_theirstack_config(
    payload: TheirStackConfigUpdatePayload,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    repo = TheirStackConfigRepository(db)
    existing = repo.get_or_create()
    next_enabled = payload.is_enabled if payload.is_enabled is not None else bool(existing.is_enabled)
    has_next_key = (not payload.clear_api_key) and bool(
        (payload.api_key and payload.api_key.strip()) or existing.api_key_encrypted
    )
    if next_enabled and not has_next_key:
        raise HTTPException(
            status_code=400,
            detail="Add your TheirStack API key before enabling TheirStack Jobs.",
        )

    repo.update_config(
        is_enabled=payload.is_enabled,
        api_key=payload.api_key,
        clear_api_key=payload.clear_api_key,
        daily_credit_limit=payload.daily_credit_limit,
        max_age_days=payload.max_age_days,
        direct_employer_only=payload.direct_employer_only,
    )
    db.commit()
    return repo.to_masked_dict()


@router.post("/balance")
def sync_theirstack_balance(ctx: AppContext = Depends(get_app_context)) -> dict[str, Any]:
    try:
        return TheirStackJobService(ctx.db).check_balance()
    except TheirStackApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/reset-cursor")
def reset_theirstack_cursor(db: Session = Depends(get_db)) -> dict[str, Any]:
    repo = TheirStackConfigRepository(db)
    repo.reset_cursor()
    db.commit()
    return repo.to_masked_dict()


@router.post("/preview-count")
def preview_theirstack_count(ctx: AppContext = Depends(get_app_context)) -> dict[str, Any]:
    try:
        return TheirStackJobService(ctx.db).preview_count()
    except TheirStackApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/fetch")
def fetch_theirstack_jobs(
    payload: TheirStackFetchPayload,
    ctx: AppContext = Depends(get_app_context),
) -> dict[str, Any]:
    try:
        return TheirStackJobService(ctx.db).fetch_jobs(
            requested_n=payload.n,
            require_enabled=True,
        )
    except TheirStackApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.patch("/{job_id}")
def update_discovered_job_status(
    job_id: int,
    payload: DiscoveredJobStatusPayload,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.status not in VALID_DISCOVERED_JOB_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status '{payload.status}'. Must be one of {', '.join(VALID_DISCOVERED_JOB_STATUSES)}.",
        )
    repo = DiscoveredJobRepository(db)
    updated = repo.update_status(job_id, status=payload.status)
    if not updated:
        raise HTTPException(status_code=404, detail="Discovered job not found.")
    db.commit()
    return updated.to_dict()


@router.post("/{job_id}/convert")
def convert_discovered_job(
    job_id: int,
    payload: DiscoveredJobConvertPayload,
    ctx: AppContext = Depends(get_app_context),
) -> dict[str, Any]:
    try:
        return TheirStackJobService(ctx.db).convert_to_application(
            job_id,
            app_status=payload.status,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{job_id}")
def delete_discovered_job(job_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    repo = DiscoveredJobRepository(db)
    deleted = repo.delete(job_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Discovered job not found.")
    db.commit()
    return {"deleted": True, "id": job_id}
