"""Repository for dedicated CandidateProfile job-matching and resume metadata."""

import json
import re

from sqlalchemy.orm import Session

from backend.core.constants import VALID_SENIORITY_LEVELS, VALID_WORKPLACE_TYPES
from backend.core.models import CandidateProfile, now_iso

_ISO_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")


def _clean_unique_list(raw_items: list) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        val = str(item).strip()
        if val and val.lower() not in seen:
            seen.add(val.lower())
            cleaned.append(val)
    return cleaned


class CandidateProfileRepository:
    """Data access layer for the singleton CandidateProfile record."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_or_create(self) -> CandidateProfile:
        candidate = self.session.get(CandidateProfile, 1)
        if candidate:
            return candidate

        candidate = CandidateProfile(id=1, updated_at=now_iso())
        self.session.add(candidate)
        self.session.flush()
        return candidate

    def update(self, payload: dict) -> CandidateProfile:
        candidate = self.get_or_create()

        for key in (
            "target_titles",
            "skills",
            "keywords",
            "excluded_keywords",
            "preferred_locations",
        ):
            if key in payload and isinstance(payload[key], list):
                setattr(candidate, key, json.dumps(_clean_unique_list(payload[key])))

        if "seniority_levels" in payload and isinstance(payload["seniority_levels"], list):
            valid_levels = [
                lvl
                for lvl in _clean_unique_list(
                    [str(x).strip().lower() for x in payload["seniority_levels"]]
                )
                if lvl in VALID_SENIORITY_LEVELS
            ]
            candidate.seniority_levels = json.dumps(valid_levels)

        if "workplace_types" in payload and isinstance(payload["workplace_types"], list):
            valid_types = [
                wt
                for wt in _clean_unique_list(
                    [str(x).strip().lower() for x in payload["workplace_types"]]
                )
                if wt in VALID_WORKPLACE_TYPES
            ]
            candidate.workplace_types = json.dumps(valid_types)

        if "preferred_countries" in payload and isinstance(payload["preferred_countries"], list):
            countries: list[str] = []
            seen_codes: set[str] = set()
            for item in payload["preferred_countries"]:
                code = str(item).strip().upper()
                if _ISO_COUNTRY_RE.match(code) and code not in seen_codes:
                    seen_codes.add(code)
                    countries.append(code)
            candidate.preferred_countries = json.dumps(countries)

        if "years_experience" in payload:
            raw_years = payload["years_experience"]
            if raw_years is None or raw_years == "":
                candidate.years_experience = None
            else:
                candidate.years_experience = max(0, min(int(raw_years), 60))

        for str_key in ("resume_summary", "resume_filename", "resume_extracted_at"):
            if str_key in payload and payload[str_key] is not None:
                val = str(payload[str_key]).strip()
                if str_key == "resume_filename":
                    val = val[:255]
                elif str_key == "resume_extracted_at":
                    val = val[:32]
                setattr(candidate, str_key, val)

        candidate.updated_at = now_iso()
        self.session.flush()
        return candidate
