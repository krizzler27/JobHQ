"""Unit tests for TheirStack job discovery, quota guard, deduplication, and worker defaults."""

import unittest

from fastapi import HTTPException

from backend.api.routers.theirstack_jobs import (
    fetch_theirstack_jobs,
    get_theirstack_config,
    list_discovered_jobs,
    reset_theirstack_cursor,
    update_theirstack_config,
)
from backend.api.routers.workers import list_workers
from backend.api.schemas.theirstack_jobs import (
    TheirStackConfigUpdatePayload,
    TheirStackFetchPayload,
)
from backend.core.database import DatabaseManager
from backend.api.deps import create_app_context
from backend.repositories.applications import ApplicationRepository
from backend.repositories.candidate_profile import CandidateProfileRepository
from backend.repositories.theirstack import DiscoveredJobRepository, TheirStackConfigRepository
from backend.services.backup import BackupRestoreService
from backend.services.theirstack_client import CreditBalanceResult, SearchJobsResult, TheirStackClient
from backend.services.theirstack_jobs import TheirStackJobService, _score_job_against_profile
from backend.workers.theirstack_job_sync import TheirStackJobSyncWorker


class _FakeTheirStackClient:
    def __init__(self) -> None:
        self.last_search_payload: dict | None = None
        self.last_count_payload: dict | None = None
        self.search_jobs_data: list[dict] = []
        self.credits_remaining: int = 190
        self.credits_charged: int = 2
        self.count_value: int = 42

    def get_credit_balance(self, _api_key: str) -> CreditBalanceResult:
        return CreditBalanceResult(credits_remaining=self.credits_remaining, plan_name="free", raw={})

    def count_jobs(self, _api_key: str, payload: dict) -> int:
        self.last_count_payload = payload
        return self.count_value

    def search_jobs(self, _api_key: str, payload: dict) -> SearchJobsResult:
        self.last_search_payload = payload
        limit = int(payload.get("limit") or len(self.search_jobs_data))
        return SearchJobsResult(
            jobs=self.search_jobs_data[:limit],
            credits_charged=self.credits_charged,
            credits_remaining=self.credits_remaining,
        )


class TheirStackJobsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.db = DatabaseManager(":memory:")
        self.db.init_schema()

    def test_config_masks_encrypted_api_key_and_worker_defaults_off(self) -> None:
        with self.db.session_scope() as session:
            updated = update_theirstack_config(
                TheirStackConfigUpdatePayload(
                    is_enabled=True,
                    api_key="ts_secret_1234567890abcd",
                    daily_credit_limit=15,
                    max_age_days=7,
                    direct_employer_only=False,
                ),
                db=session,
            )
            self.assertTrue(updated["is_enabled"])
            self.assertTrue(updated["has_api_key"])
            self.assertEqual(updated["api_key_preview"], "ts_s...abcd")
            self.assertNotIn("api_key_encrypted", updated)

            fetched = get_theirstack_config(db=session)
            self.assertTrue(fetched["has_api_key"])
            self.assertEqual(TheirStackConfigRepository(session).get_decrypted_api_key(), "ts_secret_1234567890abcd")

            workers = list_workers(db=session)
            ts_worker = next(w for w in workers if w["name"] == "theirstack_job_sync")
            self.assertFalse(ts_worker["is_enabled"])

        worker = TheirStackJobSyncWorker(self.db)
        self.assertFalse(worker.default_enabled)
        self.assertTrue(worker.is_enabled())

    def test_quota_cap_payload_mapping_and_three_layer_deduplication(self) -> None:
        with self.db.session_scope() as session:
            CandidateProfileRepository(session).update(
                {
                    "target_titles": ["Backend Engineer"],
                    "skills": ["Python", "FastAPI"],
                    "excluded_keywords": ["Intern"],
                    "seniority_levels": ["senior"],
                    "workplace_types": ["remote"],
                    "preferred_countries": ["IN", "US"],
                }
            )
            TheirStackConfigRepository(session).update_config(
                is_enabled=True,
                api_key="ts_live_key_abcdef1234",
                daily_credit_limit=5,
                max_age_days=5,
                direct_employer_only=False,
            )
            # Pre-existing tracked application to test cross-tracker deduplication
            ApplicationRepository(session).create(
                {
                    "company": "ExistingCorp",
                    "role_title": "Backend Engineer",
                    "status": "applied",
                    "job_url": "https://jobs.example.com/roles/already-tracked",
                }
            )

        fake_client = _FakeTheirStackClient()
        fake_client.credits_remaining = 3
        fake_client.credits_charged = 2
        fake_client.search_jobs_data = [
            {
                "id": 1001,
                "job_title": "Senior Backend Engineer",
                "company": "Acme AI",
                "final_url": "https://acme.ai/jobs/1001",
                "workplace_type": "remote",
                "seniority": "senior",
                "country_code": "US",
                "technology_slugs": ["python", "fastapi"],
                "discovered_at": "2026-12-14T10:00:00Z",
                "date_posted": "2026-12-13",
            },
            {
                "id": 1002,
                "job_title": "Backend Engineer",
                "company": "ExistingCorp",
                "final_url": "https://jobs.example.com/roles/already-tracked?utm_source=ts",
                "discovered_at": "2026-12-14T10:05:00Z",
            },
            {
                "id": 1003,
                "job_title": "Staff Python Engineer",
                "company": "BetaSystems",
                "final_url": "https://betasystems.io/careers/1003",
                "discovered_at": "2026-12-14T10:10:00Z",
            },
        ]

        service = TheirStackJobService(self.db, client=fake_client)
        balance = service.check_balance()
        self.assertEqual(balance["credits_remaining"], 3)

        preview = service.preview_count()
        self.assertEqual(preview["matching_count"], 42)
        self.assertEqual(preview["recommended_fetch"], 3)
        self.assertEqual(fake_client.last_count_payload["job_title_or"], ["Backend Engineer"])
        self.assertEqual(fake_client.last_count_payload["job_country_code_or"], ["IN", "US"])
        self.assertEqual(fake_client.last_count_payload["job_description_contains_or"], ["Python", "FastAPI"])
        self.assertNotIn("job_technology_slug_or", fake_client.last_count_payload)

        # Request 10 -> capped to min(10, daily=5, remaining=3) == 3
        res = service.fetch_jobs(requested_n=10, require_enabled=True)
        self.assertFalse(res["skipped"])
        self.assertEqual(fake_client.last_search_payload["limit"], 3)
        self.assertFalse(fake_client.last_search_payload["include_total_results"])
        self.assertEqual(res["fetched"], 3)
        self.assertEqual(res["inserted"], 2)  # 1002 skipped because it matches ExistingCorp application
        self.assertEqual(res["duplicates_skipped"], 1)
        self.assertEqual(res["credits_charged"], 2)

        with self.db.session_scope() as session:
            listed = list_discovered_jobs(status="new", search=None, limit=50, offset=0, db=session)
            self.assertEqual(listed["counts"]["new"], 2)
            first_id = listed["jobs"][0]["id"]

        conv = service.convert_to_application(first_id, app_status="applied")
        self.assertFalse(conv["already_tracked"])
        self.assertEqual(conv["job"]["status"], "applied")

        conv_again = service.convert_to_application(first_id, app_status="applied")
        self.assertTrue(conv_again["already_tracked"])

    def test_disabled_integration_skips_fetch(self) -> None:
        ctx = create_app_context(":memory:")
        ctx.db.init_schema()
        with ctx.db.session_scope():
            res = fetch_theirstack_jobs(TheirStackFetchPayload(n=5), ctx=ctx)
            self.assertTrue(res["skipped"])
            self.assertEqual(res["inserted"], 0)

    def test_enabling_without_api_key_is_rejected(self) -> None:
        with self.db.session_scope() as session:
            with self.assertRaises(HTTPException) as ctx_err:
                update_theirstack_config(
                    TheirStackConfigUpdatePayload(is_enabled=True),
                    db=session,
                )
            self.assertEqual(ctx_err.exception.status_code, 400)

    def test_credit_balance_parses_api_credits_minus_used(self) -> None:
        client = TheirStackClient()
        client._request_json = lambda *_args, **_kwargs: (  # type: ignore[method-assign]
            {"api_credits": 200, "used_api_credits": 15, "plan_name": "free"},
            {},
        )
        res = client.get_credit_balance("ts_key")
        self.assertEqual(res.credits_remaining, 185)
        self.assertEqual(res.plan_name, "free")

    def test_count_jobs_parses_nested_metadata_and_maps_executive(self) -> None:
        client = TheirStackClient()
        client._request_json = lambda *_args, **_kwargs: (  # type: ignore[method-assign]
            {"metadata": {"total_results": 27}},
            {},
        )
        self.assertEqual(client.count_jobs("ts_key", {}), 27)
        payload = TheirStackJobService.build_search_payload(
            {
                "seniority_levels": ["senior", "executive"],
                "preferred_locations": ["Bengaluru", "Remote", "San Francisco"],
            },
            max_age_days=5,
            direct_employer_only=False,
        )
        self.assertEqual(payload["job_seniority_or"], ["senior", "c_level"])
        self.assertEqual(payload["job_location_pattern_or"], ["Bengaluru", "San\\ Francisco"])

    def test_round_two_moves_target_titles_to_description_when_round_one_empty(self) -> None:
        with self.db.session_scope() as session:
            CandidateProfileRepository(session).update(
                {
                    "target_titles": ["Python Developer"],
                    "skills": ["FastAPI"],
                }
            )
            TheirStackConfigRepository(session).update_config(
                is_enabled=True,
                api_key="ts_live_key_abcdef1234",
                daily_credit_limit=5,
            )

        class _RoundTwoClient(_FakeTheirStackClient):
            def __init__(self) -> None:
                super().__init__()
                self.payloads: list[dict] = []

            def count_jobs(self, _api_key: str, payload: dict) -> int:
                self.payloads.append(payload)
                return 0 if "job_title_or" in payload else 5

            def search_jobs(self, _api_key: str, payload: dict) -> SearchJobsResult:
                self.payloads.append(payload)
                if "job_title_or" in payload:
                    return SearchJobsResult(jobs=[], credits_charged=0, credits_remaining=190)
                return SearchJobsResult(
                    jobs=[
                        {
                            "id": 2001,
                            "job_title": "Software Engineer II",
                            "company": "Acme",
                            "final_url": "https://acme.ai/jobs/2001",
                            "discovered_at": "2026-12-15T10:00:00Z",
                        }
                    ],
                    credits_charged=1,
                    credits_remaining=189,
                )

        client = _RoundTwoClient()
        service = TheirStackJobService(self.db, client=client)

        preview = service.preview_count()
        self.assertEqual(preview["matching_count"], 5)
        self.assertTrue(preview["used_title_fallback"])

        res = service.fetch_jobs(requested_n=3, require_enabled=True)
        self.assertEqual(res["inserted"], 1)
        last_payload = client.payloads[-1]
        self.assertNotIn("job_title_or", last_payload)
        self.assertEqual(last_payload["job_description_contains_or"], ["Python Developer", "FastAPI"])

    def test_reset_cursor_experience_scoring_and_backup_roundtrip(self) -> None:
        # 1. Experience scoring
        fit_score, fit_reason = _score_job_against_profile(
            {"job_title": "Backend Engineer", "description": "Requires 3+ years of Python experience."},
            {"target_titles": ["Backend Engineer"], "skills": ["Python"], "years_experience": 4},
        )
        miss_score, miss_reason = _score_job_against_profile(
            {"job_title": "Backend Engineer", "description": "Requires 8+ years of Python experience."},
            {"target_titles": ["Backend Engineer"], "skills": ["Python"], "years_experience": 4},
        )
        self.assertGreater(fit_score, miss_score)
        self.assertIn("Experience fit", fit_reason)
        self.assertIn("Asks 8+ yrs", miss_reason)

        # 2. Reset cursor keeps seen_job_ids while clearing last_discovered_at
        with self.db.session_scope() as session:
            cfg_repo = TheirStackConfigRepository(session)
            cfg_repo.record_sync_result(
                last_discovered_at="2026-12-15T10:00:00Z",
                seen_entries=[{"id": 999, "ts": "2026-12-15T10:00:00Z"}],
            )
            reset_res = reset_theirstack_cursor(db=session)
            self.assertEqual(reset_res["last_discovered_at"], "")
            self.assertEqual(len(cfg_repo.get_seen_entries()), 1)

            # 3. Backup export/import roundtrip for discovered_jobs (secret-free)
            DiscoveredJobRepository(session).create_many(
                [
                    {
                        "theirstack_job_id": 5555,
                        "job_title": "Platform Engineer",
                        "company": "CloudCo",
                        "job_url": "https://cloudco.example/jobs/5555",
                        "relevance_score": 82,
                        "status": "saved",
                    }
                ]
            )
            exported = BackupRestoreService(session).export_json()
            self.assertEqual(exported["counts"]["discovered_jobs"], 1)
            self.assertNotIn("api_key_encrypted", exported["data"]["theirstack_config"])

            merge_res = BackupRestoreService(session).import_json(exported, mode="merge")
            self.assertEqual(merge_res["skipped"]["discovered_jobs"], 1)

            replace_res = BackupRestoreService(session).import_json(exported, mode="replace")
            self.assertEqual(replace_res["added"]["discovered_jobs"], 1)
