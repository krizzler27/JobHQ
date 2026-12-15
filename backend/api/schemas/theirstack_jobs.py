"""Pydantic schemas for TheirStack job discovery and configuration."""

from typing import Optional

from pydantic import BaseModel, Field


class TheirStackConfigUpdatePayload(BaseModel):
    is_enabled: Optional[bool] = None
    api_key: Optional[str] = None
    clear_api_key: bool = False
    daily_credit_limit: Optional[int] = Field(None, ge=1, le=200)
    max_age_days: Optional[int] = Field(None, ge=1, le=30)
    direct_employer_only: Optional[bool] = None


class TheirStackFetchPayload(BaseModel):
    n: Optional[int] = Field(None, ge=1, le=200)


class DiscoveredJobStatusPayload(BaseModel):
    status: str = Field(..., min_length=1, max_length=24)


class DiscoveredJobConvertPayload(BaseModel):
    status: str = Field("applied", min_length=1, max_length=24)
