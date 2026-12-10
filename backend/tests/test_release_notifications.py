"""Unit tests for remote release notifications, broadcasts, and ReleaseCheckWorker."""

import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from fastapi import HTTPException

from backend.api.deps import create_app_context
from backend.api.routers.updates import (
    check_for_updates,
    dismiss_announcement,
    get_update_status,
)
from backend.core.config import JobHQConfig
from backend.core.database import DatabaseManager
from backend.repositories.announcement import AnnouncementRepository
from backend.services.release_notifications import (
    ReleaseNotificationService,
    _is_newer_version,
    _parse_version,
)
from backend.workers.release_check import ReleaseCheckWorker


class _FakeHTTPResponse:
    def __init__(self, payload: dict | str) -> None:
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        self._stream = io.BytesIO(raw.encode("utf-8"))

    def read(self) -> bytes:
        return self._stream.read()

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


class ReleaseNotificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = DatabaseManager(":memory:")
        self.db.init_schema()
        self.cfg = JobHQConfig(
            app_version="1.0.0",
            update_manifest_url="https://example.com/releases/manifest.json",
        )

    def test_static_manifest_file_is_valid_json(self) -> None:
        manifest_path = Path(__file__).resolve().parents[2] / "releases" / "manifest.json"
        self.assertTrue(manifest_path.exists())
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(data["latest_version"], "1.0.0")
        self.assertEqual(data["min_required_version"], "1.0.0")
        self.assertEqual(
            data["download_url"],
            "https://github.com/krizzler27/JobHQ/releases/latest",
        )
        self.assertEqual(data["broadcasts"], [])

    def test_version_parsing_and_comparison(self) -> None:
        self.assertEqual(_parse_version("1.0.0"), (1, 0, 0))
        self.assertEqual(_parse_version("v1.10.2"), (1, 10, 2))
        self.assertEqual(_parse_version("2.1.0-beta.1"), (2, 1, 0))
        self.assertEqual(_parse_version("invalid"), ())

        self.assertFalse(_is_newer_version("1.0.0", "1.0.0"))
        self.assertFalse(_is_newer_version("0.9.9", "1.0.0"))
        self.assertTrue(_is_newer_version("1.0.1", "1.0.0"))
        self.assertTrue(_is_newer_version("v1.10.0", "1.2.0"))
        self.assertFalse(_is_newer_version("1.2", "1.2.0"))
        self.assertFalse(_is_newer_version(None, "1.0.0"))

    def test_manifest_fetch_and_broadcast_sync(self) -> None:
        manifest = {
            "latest_version": "1.2.0",
            "min_required_version": "1.0.0",
            "download_url": "https://github.com/krizzler27/JobHQ/releases/tag/v1.2.0",
            "broadcasts": [
                {
                    "id": "b1",
                    "title": "New Release 1.2.0",
                    "message": "Includes faster IMAP sync.",
                    "severity": "info",
                    "link": "https://github.com/krizzler27/JobHQ/releases/tag/v1.2.0",
                    "created_at": "2026-12-01T10:00:00Z",
                }
            ],
        }
        service = ReleaseNotificationService(self.db, config=self.cfg)

        with patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(manifest)):
            status = service.check_for_updates()

        self.assertEqual(status["current_version"], "1.0.0")
        self.assertEqual(status["latest_version"], "1.2.0")
        self.assertEqual(status["min_required_version"], "1.0.0")
        self.assertTrue(status["update_available"])
        self.assertEqual(
            status["download_url"],
            "https://github.com/krizzler27/JobHQ/releases/tag/v1.2.0",
        )
        self.assertIsNotNone(status["last_checked_at"])
        self.assertIsNone(status["last_error"])
        self.assertEqual(len(status["broadcasts"]), 1)
        self.assertEqual(status["broadcasts"][0]["id"], "b1")

        # Cached get_status() returns same metadata without HTTP call
        cached = service.get_status()
        self.assertEqual(cached["latest_version"], "1.2.0")
        self.assertTrue(cached["update_available"])

    def test_upsert_preserves_dismissed_state(self) -> None:
        repo = AnnouncementRepository(self.db)
        repo.upsert_broadcasts(
            [
                {
                    "id": "notice-1",
                    "title": "Initial Title",
                    "message": "Initial message",
                    "severity": "info",
                }
            ]
        )
        self.assertEqual(len(repo.list_active()), 1)

        self.assertTrue(repo.dismiss("notice-1"))
        self.assertEqual(repo.list_active(), [])
        self.assertFalse(repo.dismiss("missing-id"))

        # Re-upserting with updated content must not reset dismissed=True
        repo.upsert_broadcasts(
            [
                {
                    "id": "notice-1",
                    "title": "Updated Title",
                    "message": "Updated message",
                    "severity": "warning",
                    "link": "https://example.com/details",
                },
                {
                    "id": "notice-2",
                    "title": "Second Notice",
                    "message": "Still active",
                    "severity": "info",
                },
            ]
        )
        active = repo.list_active()
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["id"], "notice-2")

    def test_offline_and_malformed_json_resilience(self) -> None:
        service = ReleaseNotificationService(self.db, config=self.cfg)

        # Seed a successful check first
        manifest = {
            "latest_version": "1.1.0",
            "min_required_version": "1.0.0",
            "download_url": "https://github.com/krizzler27/JobHQ/releases/latest",
            "broadcasts": [
                {"id": "b-keep", "title": "Keep Me", "message": "Hello"}
            ],
        }
        with patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(manifest)):
            service.check_for_updates()

        # Now simulate network failure
        with patch("urllib.request.urlopen", side_effect=URLError("offline")):
            status = service.check_for_updates()

        self.assertIsNotNone(status["last_error"])
        self.assertIn("offline", status["last_error"])
        self.assertEqual(status["latest_version"], "1.1.0")
        self.assertTrue(status["update_available"])
        self.assertEqual(len(status["broadcasts"]), 1)

        # Now simulate malformed JSON
        with patch("urllib.request.urlopen", return_value=_FakeHTTPResponse("{not-json")):
            status2 = service.check_for_updates()
        self.assertIsNotNone(status2["last_error"])

    def test_worker_and_router_endpoints(self) -> None:
        ctx = create_app_context(":memory:")
        ctx.db.init_schema()
        ctx.release_service = ReleaseNotificationService(ctx.db, config=self.cfg)

        manifest = {
            "latest_version": "1.3.0",
            "min_required_version": "1.0.0",
            "download_url": "https://github.com/krizzler27/JobHQ/releases/latest",
            "broadcasts": [
                {"id": "b-api", "title": "API Test", "message": "Broadcast body"}
            ],
        }
        with patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(manifest)):
            worker = ReleaseCheckWorker(db=ctx.db, release_service=ctx.release_service)
            self.assertEqual(worker.name, "release_check")
            self.assertEqual(worker.default_interval_minutes, 1440)
            self.assertTrue(worker.is_enabled())
            worker.execute()

        status = get_update_status(ctx=ctx)
        self.assertTrue(status["update_available"])
        self.assertEqual(len(status["broadcasts"]), 1)

        with patch("urllib.request.urlopen", return_value=_FakeHTTPResponse(manifest)):
            checked = check_for_updates(ctx=ctx)
        self.assertEqual(checked["latest_version"], "1.3.0")

        res = dismiss_announcement("b-api", ctx=ctx)
        self.assertEqual(res, {"dismissed": True, "id": "b-api"})
        self.assertEqual(get_update_status(ctx=ctx)["broadcasts"], [])

        with self.assertRaises(HTTPException) as exc_ctx:
            dismiss_announcement("nonexistent", ctx=ctx)
        self.assertEqual(exc_ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
