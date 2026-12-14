"""Service layer for resume text extraction, deterministic parsing, and optional AI enhancement."""

import logging
import os
import re
import threading
import time
from typing import Any, Callable

from sqlalchemy.orm import Session

from backend.core.constants import VALID_SENIORITY_LEVELS, VALID_WORKPLACE_TYPES
from backend.core.models import now_iso
from backend.llm.downloader import resolve_model_path
from backend.llm.runtime import LlamaCppPythonAdapter, is_llama_cpp_installed
from backend.parsing.resume_parser import (
    extract_profile_from_resume_text,
    extract_text_from_resume,
)
from backend.repositories.profile import ProfileRepository

logger = logging.getLogger("job_tracker.resume")

_ISO_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")


def _merge_lists(primary: list[Any], secondary: list[Any], limit: int | None = None) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for item in [*primary, *secondary]:
        val = str(item).strip()
        if val and val.lower() not in seen:
            seen.add(val.lower())
            merged.append(val)
            if limit is not None and len(merged) >= limit:
                break
    return merged


class ResumeProfileService:
    """Extracts a non-destructive CandidateProfile draft from an uploaded resume."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def is_local_ai_ready(self) -> tuple[bool, str]:
        profile = ProfileRepository(self.session).get_or_create()
        if profile.llm_backend != "llama_cpp_python" or not is_llama_cpp_installed():
            return False, ""
        resolved = resolve_model_path(profile.llm_model_path or "")
        if not resolved or not os.path.isfile(resolved):
            return False, ""
        return True, resolved

    def extract_draft(
        self,
        filename: str,
        content: bytes,
        use_ai: bool = False,
        progress_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        safe_name = os.path.basename(filename or "resume")
        logger.info(
            "[resume] Starting extraction for '%s' (%d bytes, use_ai=%s)",
            safe_name,
            len(content),
            use_ai,
        )

        if progress_cb:
            progress_cb(
                {
                    "phase": "extracting_text",
                    "percent": 12 if use_ai else 50,
                    "message": "Extracting text and layout...",
                }
            )
        raw_text = extract_text_from_resume(safe_name, content)
        logger.info("[resume] Extracted %d characters from '%s'", len(raw_text), safe_name)

        if progress_cb:
            progress_cb(
                {
                    "phase": "parsing_rules",
                    "percent": 20 if use_ai else 85,
                    "message": "Identifying core skills and roles...",
                }
            )
        baseline = extract_profile_from_resume_text(raw_text)
        logger.info(
            "[resume] Rule parser found %d title(s), %d skill(s), years=%s",
            len(baseline.get("target_titles", [])),
            len(baseline.get("skills", [])),
            baseline.get("years_experience"),
        )

        ai_ready, model_path = self.is_local_ai_ready()
        ai_used = False
        warnings: list[str] = []
        draft = dict(baseline)

        if use_ai:
            if not ai_ready:
                logger.info("[resume] Local AI requested but not configured; keeping built-in parser output.")
                warnings.append(
                    "Local AI model is not configured in Settings -> Scan Filters & AI; "
                    "used built-in resume parser."
                )
            else:
                if progress_cb:
                    progress_cb(
                        {
                            "phase": "ai_extracting",
                            "percent": 28,
                            "message": "Preparing local AI model...",
                        }
                    )
                adapter = LlamaCppPythonAdapter(model_path=model_path)
                ai_data = adapter.extract_resume_profile(
                    raw_text,
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                )
                if cancel_event is not None and cancel_event.is_set():
                    warnings.append("Local AI extraction was cancelled; used built-in resume parser.")
                elif isinstance(ai_data, dict):
                    ai_used = True
                    draft = self._merge_ai_draft(baseline, ai_data)
                    logger.info(
                        "[resume] Local AI merged: %d title(s), %d skill(s)",
                        len(draft.get("target_titles", [])),
                        len(draft.get("skills", [])),
                    )
                else:
                    logger.warning("[resume] Local AI returned empty/invalid JSON; using built-in parser output.")
                    warnings.append(
                        "Local AI returned an empty or invalid response; used built-in resume parser."
                    )

        if not draft.get("target_titles") and not draft.get("skills"):
            warnings.append(
                "Few role titles or skills were detected automatically. Review and add terms manually."
            )

        logger.info(
            "[resume] Extraction complete for '%s' in %.2fs (mode=%s)",
            safe_name,
            time.monotonic() - t0,
            "llama_cpp_python" if ai_used else "rules",
        )
        return {
            "filename": safe_name,
            "extracted_at": now_iso(),
            "parser_mode": "llama_cpp_python" if ai_used else "rules",
            "ai_used": ai_used,
            "ai_available": ai_ready,
            "char_count": len(raw_text),
            "draft": draft,
            "warnings": warnings,
        }

    @staticmethod
    def _merge_ai_draft(baseline: dict[str, Any], ai_data: dict[str, Any]) -> dict[str, Any]:
        ai_titles = ai_data.get("target_titles") if isinstance(ai_data.get("target_titles"), list) else []
        ai_skills = ai_data.get("skills") if isinstance(ai_data.get("skills"), list) else []
        ai_locs = (
            ai_data.get("preferred_locations")
            if isinstance(ai_data.get("preferred_locations"), list)
            else []
        )
        ai_seniority = (
            [
                str(x).strip().lower()
                for x in ai_data.get("seniority_levels", [])
                if str(x).strip().lower() in VALID_SENIORITY_LEVELS
            ]
            if isinstance(ai_data.get("seniority_levels"), list)
            else []
        )
        ai_workplace = (
            [
                str(x).strip().lower()
                for x in ai_data.get("workplace_types", [])
                if str(x).strip().lower() in VALID_WORKPLACE_TYPES
            ]
            if isinstance(ai_data.get("workplace_types"), list)
            else []
        )
        ai_countries = (
            [
                str(x).strip().upper()
                for x in ai_data.get("preferred_countries", [])
                if _ISO_COUNTRY_RE.match(str(x).strip().upper())
            ]
            if isinstance(ai_data.get("preferred_countries"), list)
            else []
        )

        years_val = baseline.get("years_experience")
        raw_ai_years = ai_data.get("years_experience")
        if raw_ai_years is not None and raw_ai_years != "":
            try:
                years_val = max(0, min(int(raw_ai_years), 60))
            except (TypeError, ValueError):
                pass

        ai_summary = str(ai_data.get("resume_summary") or "").strip()
        summary = ai_summary[:360] if len(ai_summary) >= 25 else baseline.get("resume_summary", "")

        merged_skills = _merge_lists(ai_skills, baseline.get("skills", []), limit=30)
        return {
            "target_titles": _merge_lists(ai_titles, baseline.get("target_titles", []), limit=8),
            "skills": merged_skills,
            "keywords": _merge_lists(baseline.get("keywords", []), merged_skills, limit=10),
            "seniority_levels": _merge_lists(ai_seniority, baseline.get("seniority_levels", [])),
            "workplace_types": _merge_lists(ai_workplace, baseline.get("workplace_types", [])),
            "preferred_countries": _merge_lists(ai_countries, baseline.get("preferred_countries", []), limit=6),
            "preferred_locations": _merge_lists(ai_locs, baseline.get("preferred_locations", []), limit=8),
            "years_experience": years_val,
            "resume_summary": summary,
        }
