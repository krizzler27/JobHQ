"""Dedicated candidate job-matching profile and resume extraction routes."""

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.api.deps import AppContext, get_app_context, get_db
from backend.api.schemas.candidate_profile import CandidateProfilePayload
from backend.repositories.candidate_profile import CandidateProfileRepository
from backend.services.alert_scoring import rescore_all_alerts
from backend.services.resume_profile import ResumeProfileService

router = APIRouter()


@router.get("/api/candidate-profile")
def get_candidate_profile(db: Session = Depends(get_db)) -> dict[str, Any]:
    data = CandidateProfileRepository(db).get_or_create().to_dict()
    ai_ready, _ = ResumeProfileService(db).is_local_ai_ready()
    data["ai_available"] = ai_ready
    return data


@router.put("/api/candidate-profile")
def update_candidate_profile(
    payload: CandidateProfilePayload,
    db: Session = Depends(get_db),
    ctx: AppContext = Depends(get_app_context),
) -> dict[str, Any]:
    try:
        updated = (
            CandidateProfileRepository(db)
            .update(payload.model_dump(exclude_unset=True))
            .to_dict()
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    db.commit()
    rescore_all_alerts(ctx.db)
    ai_ready, _ = ResumeProfileService(db).is_local_ai_ready()
    updated["ai_available"] = ai_ready
    return updated


@router.post("/api/candidate-profile/extract-resume")
async def extract_resume_profile(
    file: UploadFile = File(...),
    use_ai: bool = Form(False),
    ctx: AppContext = Depends(get_app_context),
) -> dict[str, Any]:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded resume file is empty.")
    return ctx.resume_extract_jobs.start_extract(
        filename=file.filename or "resume",
        content=content,
        use_ai=use_ai,
    )


@router.get("/api/candidate-profile/extract-status")
def get_resume_extract_status(ctx: AppContext = Depends(get_app_context)) -> dict[str, Any]:
    return ctx.resume_extract_jobs.get_status()


@router.post("/api/candidate-profile/extract-cancel")
def cancel_resume_extract(ctx: AppContext = Depends(get_app_context)) -> dict[str, Any]:
    return ctx.resume_extract_jobs.cancel_extract()
