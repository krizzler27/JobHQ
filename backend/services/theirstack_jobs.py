"""Domain service for quota-safe, deduplicated TheirStack job discovery."""

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.core.constants import VALID_APP_STATUSES
from backend.core.database import DatabaseManager
from backend.core.models import now_iso
from backend.core.normalizers import (
    clean_http_url,
    normalize_company,
    normalize_match_text,
    normalize_url_key,
)
from backend.repositories.applications import ApplicationRepository
from backend.repositories.candidate_profile import CandidateProfileRepository
from backend.repositories.theirstack import DiscoveredJobRepository, TheirStackConfigRepository
from backend.services.theirstack_client import TheirStackApiError, TheirStackClient


_SLUG_SPLIT_RE = re.compile(r"[^a-z0-9+.#-]+")
_EXP_RANGE_RE = re.compile(
    r"(?:minimum|min|at\s+least)?\s*(\d{1,2})\s*(?:(?:-|–|to)\s*(\d{1,2}))?\s*\+?\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)
_KNOWN_TECH_SLUGS = {
    "c++": "c-plus-plus",
    "c#": "c-sharp",
    ".net": "dot-net",
    "node.js": "nodejs",
    "next.js": "nextjs",
    "vue.js": "vuejs",
    "react.js": "react",
}


def _to_technology_slug(skill: str) -> str:
    cleaned = (skill or "").strip().lower()
    if not cleaned:
        return ""
    if cleaned in _KNOWN_TECH_SLUGS:
        return _KNOWN_TECH_SLUGS[cleaned]
    slug = _SLUG_SPLIT_RE.sub("-", cleaned).strip("-")
    return slug


def _prune_seen_entries(entries: list[dict[str, Any]], max_age_days: int) -> list[dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, max_age_days))
    kept: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for item in entries:
        try:
            jid = int(item["id"])
        except (KeyError, TypeError, ValueError):
            continue
        if jid in seen_ids:
            continue
        ts_raw = str(item.get("ts") or "")
        keep = True
        if ts_raw:
            try:
                dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt < cutoff:
                    keep = False
            except ValueError:
                pass
        if keep:
            seen_ids.add(jid)
            kept.append({"id": jid, "ts": ts_raw or now_iso()})
    return kept[-2000:]


def _score_job_against_profile(job: dict[str, Any], profile: dict[str, Any]) -> tuple[int, str]:
    score = 45
    reasons: list[str] = []

    title_lower = str(job.get("job_title") or "").lower()
    target_titles = [str(t).strip().lower() for t in profile.get("target_titles", []) if str(t).strip()]
    matched_titles = [t for t in target_titles if t in title_lower]
    if matched_titles:
        score += 25
        reasons.append(f"Title match: {matched_titles[0]}")

    job_techs = {
        str((t.get("slug") or t.get("name")) if isinstance(t, dict) else t).strip().lower()
        for t in (job.get("technology_slugs") or job.get("technologies") or [])
        if t
    }
    desc_lower = str(job.get("description") or "").lower()
    skills = [str(s).strip() for s in profile.get("skills", []) if str(s).strip()]
    matched_skills = [
        s for s in skills if _to_technology_slug(s) in job_techs or s.lower() in desc_lower or s.lower() in title_lower
    ]
    if matched_skills:
        score += min(20, len(matched_skills) * 5)
        reasons.append(f"Skills: {', '.join(matched_skills[:4])}")

    workplace = str(job.get("workplace_type") or "").strip().lower()
    pref_workplace = [str(w).strip().lower() for w in profile.get("workplace_types", []) if str(w).strip()]
    if workplace and pref_workplace and workplace in pref_workplace:
        score += 5
        reasons.append(f"Workplace: {workplace}")

    seniority = str(job.get("seniority") or "").strip().lower()
    pref_seniority = [str(s).strip().lower() for s in profile.get("seniority_levels", []) if str(s).strip()]
    if seniority and pref_seniority and seniority in pref_seniority:
        score += 5
        reasons.append(f"Seniority: {seniority}")

    country = str(job.get("country_code") or "").strip().upper()
    pref_countries = [str(c).strip().upper() for c in profile.get("preferred_countries", []) if str(c).strip()]
    if country and pref_countries and country in pref_countries:
        score += 5
        reasons.append(f"Country: {country}")

    user_yrs = profile.get("years_experience")
    if isinstance(user_yrs, int) and desc_lower:
        exp_matches = _EXP_RANGE_RE.findall(desc_lower)
        if exp_matches:
            parsed_mins: list[tuple[int, int | None]] = []
            for min_raw, max_raw in exp_matches:
                try:
                    min_val = int(min_raw)
                    max_val = int(max_raw) if max_raw else None
                    if 0 <= min_val <= 30:
                        parsed_mins.append((min_val, max_val))
                except ValueError:
                    continue
            if parsed_mins:
                req_min, req_max = parsed_mins[0]
                if user_yrs >= req_min and (req_max is None or user_yrs <= req_max + 2):
                    score += 5
                    reasons.append(f"Experience fit ({req_min}+ yrs)")
                elif req_min > user_yrs + 1:
                    score -= 10
                    reasons.append(f"Asks {req_min}+ yrs (you have {user_yrs})")

    bounded = max(1, min(100, score))
    reason_text = "; ".join(reasons) if reasons else "Matched TheirStack filters"
    return bounded, reason_text


class TheirStackJobService:
    """Coordinates candidate filter mapping, quota checks, deduplication, and storage."""

    def __init__(self, db: DatabaseManager, client: TheirStackClient | None = None) -> None:
        self.db = db
        self.client = client or TheirStackClient()

    @staticmethod
    def build_search_payload(
        profile: dict[str, Any],
        *,
        max_age_days: int,
        direct_employer_only: bool,
        limit: int | None = None,
        last_discovered_at: str = "",
        seen_ids: list[int] | None = None,
        for_count: bool = False,
        title_in_description: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "posted_at_max_age_days": max(1, min(int(max_age_days), 30)),
            "is_closed": False,
        }
        if not for_count:
            payload["limit"] = max(1, min(int(limit or 10), 100))
            payload["page"] = 0
            payload["include_total_results"] = False

        if direct_employer_only:
            payload["company_type"] = "direct_employer"

        if last_discovered_at:
            payload["discovered_at_gte"] = last_discovered_at

        if seen_ids:
            payload["job_id_not"] = seen_ids[:1000]

        titles = [str(t).strip() for t in profile.get("target_titles", []) if str(t).strip()]
        if titles and not title_in_description:
            payload["job_title_or"] = titles[:15]

        excluded = [str(k).strip() for k in profile.get("excluded_keywords", []) if str(k).strip()]
        if excluded:
            payload["job_title_not"] = excluded[:15]
            payload["job_description_contains_not"] = excluded[:15]

        skills = [str(s).strip() for s in profile.get("skills", []) if str(s).strip()]
        keywords = [str(k).strip() for k in profile.get("keywords", []) if str(k).strip()]
        desc_source = [*titles, *skills, *keywords] if title_in_description else [*skills, *keywords]
        description_terms = list(dict.fromkeys(desc_source))[:25]
        if description_terms:
            payload["job_description_contains_or"] = description_terms

        seniority_map = {"executive": "c_level"}
        seniority = [
            seniority_map.get(str(s).strip().lower(), str(s).strip().lower())
            for s in profile.get("seniority_levels", [])
            if str(s).strip()
        ]
        if seniority:
            payload["job_seniority_or"] = list(dict.fromkeys(seniority))

        workplace = [str(w).strip().lower() for w in profile.get("workplace_types", []) if str(w).strip()]
        if workplace:
            payload["workplace_types_or"] = workplace

        countries = [
            str(c).strip().upper()
            for c in profile.get("preferred_countries", [])
            if len(str(c).strip()) == 2
        ]
        if countries:
            payload["job_country_code_or"] = countries[:15]

        workplace_skip = {"remote", "hybrid", "on-site", "on_site", "onsite"}
        cities = [
            re.escape(str(loc).strip())
            for loc in profile.get("preferred_locations", [])
            if str(loc).strip() and str(loc).strip().lower() not in workplace_skip
        ]
        if cities:
            payload["job_location_pattern_or"] = list(dict.fromkeys(cities))[:15]

        return payload

    @staticmethod
    def _has_profile_signals(profile: dict[str, Any]) -> bool:
        return any(
            bool(profile.get(field))
            for field in (
                "target_titles",
                "skills",
                "keywords",
                "seniority_levels",
                "workplace_types",
                "preferred_countries",
            )
        )

    def check_balance(self) -> dict[str, Any]:
        with self.db.session_scope() as session:
            cfg_repo = TheirStackConfigRepository(session)
            api_key = cfg_repo.get_decrypted_api_key()
            if not api_key:
                raise TheirStackApiError("Save your TheirStack API key first.", status_code=400)

        balance = self.client.get_credit_balance(api_key)

        with self.db.session_scope() as session:
            cfg_repo = TheirStackConfigRepository(session)
            cfg_repo.update_credits(balance.credits_remaining)
            return {
                "credits_remaining": balance.credits_remaining,
                "plan_name": balance.plan_name,
                "config": cfg_repo.to_masked_dict(),
            }

    def preview_count(self) -> dict[str, Any]:
        with self.db.session_scope() as session:
            cfg_repo = TheirStackConfigRepository(session)
            api_key = cfg_repo.get_decrypted_api_key()
            if not api_key:
                raise TheirStackApiError("Save your TheirStack API key first.", status_code=400)
            config = cfg_repo.get_or_create()
            profile = CandidateProfileRepository(session).get_or_create().to_dict()
            if not self._has_profile_signals(profile):
                raise TheirStackApiError(
                    "Add at least one target role, skill, or country in Settings → Job Preferences first.",
                    status_code=400,
                )
            seen_entries = _prune_seen_entries(cfg_repo.get_seen_entries(), config.max_age_days)
            seen_ids = [int(item["id"]) for item in seen_entries]
            payload = self.build_search_payload(
                profile,
                max_age_days=config.max_age_days,
                direct_employer_only=bool(config.direct_employer_only),
                last_discovered_at=config.last_discovered_at,
                seen_ids=seen_ids,
                for_count=True,
            )
            fallback_payload = (
                self.build_search_payload(
                    profile,
                    max_age_days=config.max_age_days,
                    direct_employer_only=bool(config.direct_employer_only),
                    last_discovered_at=config.last_discovered_at,
                    seen_ids=seen_ids,
                    for_count=True,
                    title_in_description=True,
                )
                if profile.get("target_titles")
                else None
            )
            daily_limit = int(config.daily_credit_limit or 10)
            known_remaining = config.credits_remaining

        matching_count = self.client.count_jobs(api_key, payload)
        used_title_fallback = False
        if matching_count == 0 and fallback_payload is not None:
            matching_count = self.client.count_jobs(api_key, fallback_payload)
            used_title_fallback = matching_count > 0
        cap = daily_limit if known_remaining is None else min(daily_limit, max(0, known_remaining))
        return {
            "matching_count": matching_count,
            "recommended_fetch": min(matching_count, cap),
            "credits_remaining": known_remaining,
            "daily_credit_limit": daily_limit,
            "used_title_fallback": used_title_fallback,
        }

    def fetch_jobs(
        self,
        requested_n: int | None = None,
        *,
        require_enabled: bool = True,
    ) -> dict[str, Any]:
        with self.db.session_scope() as session:
            cfg_repo = TheirStackConfigRepository(session)
            config = cfg_repo.get_or_create()
            if require_enabled and not config.is_enabled:
                return {
                    "skipped": True,
                    "reason": "TheirStack integration is disabled.",
                    "fetched": 0,
                    "inserted": 0,
                    "duplicates_skipped": 0,
                    "credits_charged": 0,
                    "credits_remaining": config.credits_remaining,
                    "config": cfg_repo.to_masked_dict(),
                }
            api_key = cfg_repo.get_decrypted_api_key()
            if not api_key:
                raise TheirStackApiError("Save your TheirStack API key first.", status_code=400)

            profile = CandidateProfileRepository(session).get_or_create().to_dict()
            if not self._has_profile_signals(profile):
                raise TheirStackApiError(
                    "Add at least one target role, skill, or country in Settings → Job Preferences first.",
                    status_code=400,
                )

            daily_limit = max(1, int(config.daily_credit_limit or 10))
            target_n = int(requested_n) if requested_n is not None else daily_limit
            target_n = max(1, min(target_n, daily_limit))
            if config.credits_remaining is not None:
                if config.credits_remaining <= 0:
                    raise TheirStackApiError(
                        "No TheirStack API credits remaining for this billing period.",
                        status_code=402,
                    )
                target_n = min(target_n, int(config.credits_remaining))

            max_age_days = int(config.max_age_days or 5)
            seen_entries = _prune_seen_entries(cfg_repo.get_seen_entries(), max_age_days)
            seen_ids = [int(item["id"]) for item in seen_entries]
            payload = self.build_search_payload(
                profile,
                max_age_days=max_age_days,
                direct_employer_only=bool(config.direct_employer_only),
                limit=target_n,
                last_discovered_at=config.last_discovered_at,
                seen_ids=seen_ids,
                for_count=False,
            )
            fallback_payload = (
                self.build_search_payload(
                    profile,
                    max_age_days=max_age_days,
                    direct_employer_only=bool(config.direct_employer_only),
                    limit=target_n,
                    last_discovered_at=config.last_discovered_at,
                    seen_ids=seen_ids,
                    for_count=False,
                    title_in_description=True,
                )
                if profile.get("target_titles")
                else None
            )

        result = self.client.search_jobs(api_key, payload)
        if not result.jobs and fallback_payload is not None:
            result = self.client.search_jobs(api_key, fallback_payload)

        with self.db.session_scope() as session:
            cfg_repo = TheirStackConfigRepository(session)
            job_repo = DiscoveredJobRepository(session)
            app_repo = ApplicationRepository(session)
            config = cfg_repo.get_or_create()
            profile = CandidateProfileRepository(session).get_or_create().to_dict()

            existing_ts_ids = job_repo.existing_theirstack_ids(
                [int(j["id"]) for j in result.jobs if j.get("id") is not None]
            )
            existing_urls, existing_pairs = job_repo.existing_dedup_keys()
            app_urls: set[str] = set()
            app_pairs: set[tuple[str, str]] = set()
            for app in app_repo.list_filtered():
                u_key = normalize_url_key(app.job_url)
                if u_key:
                    app_urls.add(u_key)
                c_key = normalize_company(app.company)
                r_key = normalize_match_text(app.role_title)
                if c_key and r_key:
                    app_pairs.add((c_key, r_key))

            seen_entries = _prune_seen_entries(cfg_repo.get_seen_entries(), int(config.max_age_days or 5))
            seen_id_set = {int(item["id"]) for item in seen_entries}
            latest_discovered = config.last_discovered_at or ""
            to_insert: list[dict[str, Any]] = []
            duplicates_skipped = 0
            now = now_iso()

            for raw in result.jobs:
                raw_id = raw.get("id")
                if raw_id is None:
                    continue
                ts_id = int(raw_id)
                if ts_id not in seen_id_set:
                    seen_id_set.add(ts_id)
                    seen_entries.append({"id": ts_id, "ts": str(raw.get("discovered_at") or now)})

                disc_ts = str(raw.get("discovered_at") or "")
                if disc_ts and disc_ts > latest_discovered:
                    latest_discovered = disc_ts

                job_url = clean_http_url(raw.get("final_url") or raw.get("url") or "")
                source_url = clean_http_url(raw.get("source_url") or "")
                title = str(raw.get("job_title") or "").strip()
                company_obj = raw.get("company_object") if isinstance(raw.get("company_object"), dict) else {}
                company = str(raw.get("company") or company_obj.get("name") or "").strip()
                company_domain = str(raw.get("company_domain") or company_obj.get("domain") or "").strip()

                url_key = normalize_url_key(job_url) or (job_url.rstrip("/").lower() if job_url else "")
                simple_url_key = job_url.strip().rstrip("/").lower() if job_url else ""
                pair_norm = (normalize_company(company), normalize_match_text(title))
                pair_simple = (company.lower(), title.lower())

                is_dup = (
                    ts_id in existing_ts_ids
                    or (simple_url_key and simple_url_key in existing_urls)
                    or (url_key and url_key in app_urls)
                    or (pair_simple[0] and pair_simple[1] and pair_simple in existing_pairs)
                    or (pair_norm[0] and pair_norm[1] and pair_norm in app_pairs)
                )
                if is_dup:
                    duplicates_skipped += 1
                    continue

                existing_ts_ids.add(ts_id)
                if simple_url_key:
                    existing_urls.add(simple_url_key)
                if pair_simple[0] and pair_simple[1]:
                    existing_pairs.add(pair_simple)

                score, reason = _score_job_against_profile(raw, profile)
                techs = [
                    str(t).strip()
                    for t in (raw.get("technology_slugs") or raw.get("technologies") or [])
                    if str(t).strip()
                ][:12]
                statuses = [
                    str(s).strip()
                    for s in (raw.get("employment_statuses") or [])
                    if str(s).strip()
                ][:5]

                to_insert.append(
                    {
                        "theirstack_job_id": ts_id,
                        "job_title": title or "Untitled Role",
                        "company": company or "Unknown Company",
                        "company_domain": company_domain,
                        "location": str(raw.get("location") or ""),
                        "short_location": str(raw.get("short_location") or ""),
                        "country_code": str(raw.get("country_code") or "").upper()[:8],
                        "workplace_type": str(raw.get("workplace_type") or ""),
                        "seniority": str(raw.get("seniority") or ""),
                        "employment_statuses": statuses,
                        "easy_apply": bool(raw.get("easy_apply")),
                        "job_url": job_url,
                        "source_url": source_url,
                        "date_posted": str(raw.get("date_posted") or "")[:32],
                        "discovered_at": disc_ts[:40],
                        "technologies": techs,
                        "relevance_score": score,
                        "relevance_reason": reason,
                        "status": "new",
                    }
                )

            created = job_repo.create_many(to_insert)
            cfg_repo.record_sync_result(
                credits_remaining=result.credits_remaining,
                credits_charged=result.credits_charged if result.credits_charged is not None else len(result.jobs),
                last_discovered_at=latest_discovered,
                seen_entries=_prune_seen_entries(seen_entries, int(config.max_age_days or 5)),
            )

            return {
                "skipped": False,
                "fetched": len(result.jobs),
                "inserted": len(created),
                "duplicates_skipped": duplicates_skipped,
                "credits_charged": result.credits_charged if result.credits_charged is not None else len(result.jobs),
                "credits_remaining": result.credits_remaining,
                "jobs": [row.to_dict() for row in created],
                "config": cfg_repo.to_masked_dict(),
            }

    def convert_to_application(
        self,
        discovered_job_id: int,
        *,
        app_status: str = "applied",
    ) -> dict[str, Any]:
        if app_status not in VALID_APP_STATUSES:
            app_status = "applied"

        with self.db.session_scope() as session:
            job_repo = DiscoveredJobRepository(session)
            app_repo = ApplicationRepository(session)
            job = job_repo.get_by_id(discovered_job_id)
            if not job:
                raise KeyError("Discovered job not found")

            if job.application_id:
                existing_app = app_repo.get(job.application_id)
                if existing_app:
                    return {
                        "already_tracked": True,
                        "job": job.to_dict(),
                        "application": existing_app.to_dict(),
                    }

            dups = app_repo.find_duplicates(
                company=job.company,
                role_title=job.job_title,
                job_url=job.job_url,
            )
            if dups:
                existing_id = int(dups[0]["id"])
                job_repo.update_status(job.id, status="applied", application_id=existing_id)
                return {
                    "already_tracked": True,
                    "job": job.to_dict(),
                    "application": dups[0],
                }

            today = now_iso()[:10]
            created_app = app_repo.create(
                {
                    "company": job.company,
                    "role_title": job.job_title,
                    "status": app_status,
                    "source_platform": "TheirStack",
                    "applied_date": today,
                    "last_update_date": today,
                    "location": job.short_location or job.location,
                    "job_url": job.job_url or job.source_url,
                    "notes": f"Discovered via TheirStack ({job.relevance_reason})" if job.relevance_reason else "Discovered via TheirStack",
                }
            )
            job_repo.update_status(job.id, status="applied", application_id=created_app.id)
            return {
                "already_tracked": False,
                "job": job.to_dict(),
                "application": created_app.to_dict(),
            }
