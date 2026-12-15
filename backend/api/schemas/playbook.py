"""Pydantic request schemas for Playbook CMS endpoints."""

from typing import Optional

from pydantic import BaseModel, Field


class PlaybookArticleCreatePayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    subtitle: str = Field("", max_length=500)
    category: str = Field("Workflow", max_length=64)
    content: str = Field(..., min_length=1)
    action_tab: str = Field("", max_length=32)
    action_label: str = Field("", max_length=80)
    is_pinned: bool = False
    sort_order: int = Field(100, ge=1, le=9999)
    slug: Optional[str] = Field(None, max_length=160)


class PlaybookArticleUpdatePayload(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    subtitle: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = Field(None, max_length=64)
    content: Optional[str] = Field(None, min_length=1)
    action_tab: Optional[str] = Field(None, max_length=32)
    action_label: Optional[str] = Field(None, max_length=80)
    is_pinned: Optional[bool] = None
    sort_order: Optional[int] = Field(None, ge=1, le=9999)
