"""Pydantic schemas for dedicated candidate matching profile endpoints."""

from pydantic import BaseModel


class CandidateProfilePayload(BaseModel):
    target_titles: list[str] | None = None
    skills: list[str] | None = None
    keywords: list[str] | None = None
    excluded_keywords: list[str] | None = None
    seniority_levels: list[str] | None = None
    workplace_types: list[str] | None = None
    preferred_countries: list[str] | None = None
    preferred_locations: list[str] | None = None
    years_experience: int | None = None
    resume_summary: str | None = None
    resume_filename: str | None = None
    resume_extracted_at: str | None = None
