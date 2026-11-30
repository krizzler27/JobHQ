"""Unit tests for the generic worker runner and EmailJobSyncWorker."""

import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from backend.core.database import DatabaseManager
from backend.repositories.alerts import JobAlertRepository
from backend.repositories.applications import ApplicationRepository
from backend.repositories.imap_config import ImapConfigRepository
from backend.repositories.interviews import InterviewRepository
from backend.core.models import ProcessedEmail
from backend.repositories.processed_emails import ProcessedEmailRepository
from backend.repositories.profile import ProfileRepository
from backend.repositories.worker_state import WorkerStateRepository
from backend.workers.alert_cleanup import AlertCleanupWorker
from backend.workers.auto_backup import AutoBackupWorker
from backend.workers.auto_ghost import AutoGhostWorker
from backend.workers.core.base import BaseWorker
from backend.workers.core.runner import WorkerRunner
from backend.workers.db_maintenance import DbMaintenanceWorker
from backend.workers.email_audit_prune import EmailAuditPruneWorker
from backend.workers.email_job_sync import EmailJobSyncWorker
from backend.workers.interview_lifecycle import InterviewLifecycleWorker


class DummyTestWorker(BaseWorker):
    def __init__(
        self,
        name: str = "dummy",
        cron: str = "* * * * *",
        enabled: bool = True,
        fail_in: str = "",  # "enabled", "cron", "execute"
    ) -> None:
        self._name = name
        self._cron = cron
        self._enabled = enabled
        self._fail_in = fail_in
        self.executed_count = 0

    @property
    def name(self) -> str:
        return self._name

    def is_enabled(self, *args, **kwargs) -> bool:
        if self._fail_in == "enabled":
            raise RuntimeError("Failure in is_enabled")
        return self._enabled

    def get_cron(self, *args, **kwargs) -> str:
        if self._fail_in == "cron":
            raise RuntimeError("Failure in get_cron")
        return self._cron

    def execute(self, *args, **kwargs) -> None:
        self.executed_count += 1
        if self._fail_in == "execute":
            raise RuntimeError("Failure in execute")


class WorkerSubsystemTests(unittest.TestCase):
    def test_runner_tick_cron_matching_and_deduplication(self) -> None:
        matching_worker = DummyTestWorker(name="matching", cron="* * * * *", enabled=True)
        never_worker = DummyTestWorker(name="never", cron="0 0 1 1 *", enabled=True)
        disabled_worker = DummyTestWorker(name="disabled", cron="* * * * *", enabled=False)

        workers = [matching_worker, never_worker, disabled_worker]
        runner = WorkerRunner(workers=workers, tick_interval_seconds=1.0)

        # Minute 1
        dt1 = datetime(2026, 11, 15, 12, 30, tzinfo=timezone.utc)
        triggered = runner.run_tick(now_dt=dt1)

        self.assertIn("matching", triggered)
        self.assertNotIn("never", triggered)
        self.assertNotIn("disabled", triggered)

        # Same minute deduplication
        triggered_again = runner.run_tick(now_dt=dt1)
        self.assertEqual(triggered_again, [])

        # Next minute
        dt2 = datetime(2026, 11, 15, 12, 31, tzinfo=timezone.utc)
        triggered_next = runner.run_tick(now_dt=dt2)
        self.assertIn("matching", triggered_next)

    def test_runner_bulletproof_exception_containment(self) -> None:
        # Worker 1 fails in is_enabled
        w_enabled_fail = DummyTestWorker(name="fail_enabled", fail_in="enabled")
        # Worker 2 fails in get_cron
        w_cron_fail = DummyTestWorker(name="fail_cron", fail_in="cron")
        # Worker 3 fails in execute
        w_exec_fail = DummyTestWorker(name="fail_execute", fail_in="execute")
        # Worker 4 is healthy and must succeed despite other workers failing!
        w_healthy = DummyTestWorker(name="healthy", cron="* * * * *", enabled=True)

        runner = WorkerRunner(workers=[w_enabled_fail, w_cron_fail, w_exec_fail, w_healthy])
        dt = datetime(2026, 11, 15, 14, 0, tzinfo=timezone.utc)

        # Tick should NOT crash
        triggered = runner.run_tick(now_dt=dt)

        # Healthy and exec_fail were triggered; broken enabled/cron skipped cleanly
        self.assertIn("healthy", triggered)
        self.assertIn("fail_execute", triggered)
        self.assertNotIn("fail_enabled", triggered)
        self.assertNotIn("fail_cron", triggered)

        time.sleep(0.1)

        # Healthy completed
        healthy_meta = runner.get_meta("healthy")
        self.assertIsNotNone(healthy_meta)
        self.assertEqual(healthy_meta.last_status, "success")

        # Failing execute recorded error without bringing down the runner
        exec_meta = runner.get_meta("fail_execute")
        self.assertIsNotNone(exec_meta)
        self.assertEqual(exec_meta.last_status, "error")
        self.assertIn("Failure in execute", exec_meta.last_error or "")

    def test_email_job_sync_worker_evaluation_and_execution(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        mock_sync_jobs = MagicMock()
        mock_sync_jobs.get_status.return_value = {"status": "idle"}

        worker = EmailJobSyncWorker(db=db, sync_jobs=mock_sync_jobs)
        self.assertEqual(worker.name, "email_job_sync")

        # Initially disabled and no credentials
        self.assertFalse(worker.is_enabled())

        # Enable auto-sync in profile and save mock IMAP credentials
        with db.session_scope() as session:
            prof_repo = ProfileRepository(session)
            prof_repo.update({"auto_sync_enabled": True, "auto_sync_days": 14})

            imap_repo = ImapConfigRepository(session)
            imap_repo.save_config({
                "host": "imap.gmail.com",
                "port": 993,
                "email": "test@gmail.com",
                "password": "secret_password",
                "folder": "INBOX",
                "use_ssl": True,
            })

        # Worker is now enabled
        self.assertTrue(worker.is_enabled())
        self.assertEqual(worker.get_cron(), "0 */4 * * *")

        # Execute worker
        worker.execute()

        # Verify start_sync called with days=14
        mock_sync_jobs.start_sync.assert_called_once_with(days=14, force_rescan=False)

        # If sync is already running, worker skips execution
        mock_sync_jobs.reset_mock()
        mock_sync_jobs.get_status.return_value = {"status": "running"}
        worker.execute()
        mock_sync_jobs.start_sync.assert_not_called()

    def test_interview_lifecycle_worker(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        # Create past interview and future interview
        with db.session_scope() as session:
            repo = InterviewRepository(session)
            iv_past = repo.create({
                "company": "Past Corp",
                "role_title": "Backend Dev",
                "scheduled_at": "2020-01-01T10:00",
                "duration_minutes": 45,
                "status": "upcoming",
            })
            iv_future = repo.create({
                "company": "Future Corp",
                "role_title": "Lead Architect",
                "scheduled_at": "2099-01-01T14:00",
                "duration_minutes": 60,
                "status": "upcoming",
            })
            past_id = iv_past.id
            future_id = iv_future.id

        worker = InterviewLifecycleWorker(db=db)
        self.assertEqual(worker.name, "interview_lifecycle")
        self.assertTrue(worker.is_enabled())
        self.assertEqual(worker.get_cron(), "0 * * * *")

        # Execute worker
        worker.execute()

        # Verify statuses
        with db.session_scope() as session:
            repo = InterviewRepository(session)
            updated_past = repo.get(past_id)
            updated_future = repo.get(future_id)

            self.assertIsNotNone(updated_past)
            self.assertEqual(updated_past.status, "completed")

            self.assertIsNotNone(updated_future)
            self.assertEqual(updated_future.status, "upcoming")

    def test_auto_ghost_worker(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        # Create stale application and fresh application using relative dates
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        stale_date = (now - timedelta(days=20)).strftime("%Y-%m-%d")
        fresh_date = (now - timedelta(days=2)).strftime("%Y-%m-%d")

        with db.session_scope() as session:
            repo = ApplicationRepository(session)
            app_stale = repo.create({
                "company": "Ghost Inc",
                "role_title": "Python Dev",
                "status": "applied",
                "applied_date": stale_date,
                "last_update_date": stale_date,
            })
            app_fresh = repo.create({
                "company": "Active Inc",
                "role_title": "Fullstack Dev",
                "status": "applied",
                "applied_date": fresh_date,
                "last_update_date": fresh_date,
            })
            stale_id = app_stale.id
            fresh_id = app_fresh.id

        worker = AutoGhostWorker(db=db, days_threshold=10)
        self.assertEqual(worker.name, "auto_ghost")
        self.assertTrue(worker.is_enabled())
        self.assertEqual(worker.get_cron(), "0 0 * * *")

        # Execute worker
        worker.execute()

        # Verify statuses
        with db.session_scope() as session:
            repo = ApplicationRepository(session)
            updated_stale = repo.get(stale_id)
            updated_fresh = repo.get(fresh_id)

            self.assertIsNotNone(updated_stale)
            self.assertEqual(updated_stale.status, "ghosted")

            self.assertIsNotNone(updated_fresh)
            self.assertEqual(updated_fresh.status, "applied")

    def test_dynamic_auto_ghost_threshold(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        from datetime import datetime, timedelta, timezone
        from backend.services.job_hq_lifecycle import JobHQLifecycleService

        now = datetime.now(timezone.utc)
        seven_days_ago = (now - timedelta(days=7)).strftime("%Y-%m-%d")
        two_days_ago = (now - timedelta(days=2)).strftime("%Y-%m-%d")

        with db.session_scope() as session:
            ws_repo = WorkerStateRepository(session)
            ws_repo.update_config("auto_ghost", threshold_days=5)
            self.assertEqual(ws_repo.get_threshold_days("auto_ghost"), 5)

            repo = ApplicationRepository(session)
            mid_app = repo.create({
                "company": "Dynamic Ghost Co",
                "role_title": "Engineer",
                "status": "applied",
                "applied_date": seven_days_ago,
                "last_update_date": seven_days_ago,
            })
            fresh_app = repo.create({
                "company": "Fresh Co",
                "role_title": "Engineer",
                "status": "applied",
                "applied_date": two_days_ago,
                "last_update_date": two_days_ago,
            })
            mid_id = mid_app.id
            fresh_id = fresh_app.id

        moved = JobHQLifecycleService(db).ghost_stale_applications()
        self.assertEqual(moved, 1)

        with db.session_scope() as session:
            repo = ApplicationRepository(session)
            self.assertEqual(repo.get(mid_id).status, "ghosted")
            self.assertEqual(repo.get(fresh_id).status, "applied")

    def test_worker_state_repository_interval_checks(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        now = datetime(2026, 11, 17, 12, 0, tzinfo=timezone.utc)

        with db.session_scope() as session:
            repo = WorkerStateRepository(session)
            # Never run before -> is_due should be True
            self.assertTrue(repo.is_due("auto_backup", default_interval_minutes=10080, now_dt=now))

            # Record success
            repo.record_success("auto_backup", duration_seconds=1.5, now_dt=now)

            # Check 1 hour later (elapsed 60m < 10080m) -> is_due should be False
            one_hour_later = now + timedelta(hours=1)
            self.assertFalse(repo.is_due("auto_backup", default_interval_minutes=10080, now_dt=one_hour_later))

            # Check 8 days later (elapsed > 10080m) -> is_due should be True
            eight_days_later = now + timedelta(days=8)
            self.assertTrue(repo.is_due("auto_backup", default_interval_minutes=10080, now_dt=eight_days_later))

    def test_runner_desktop_elapsed_interval_execution(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        w = DummyTestWorker(name="test_interval", enabled=True)
        w.default_interval_minutes = 60

        runner = WorkerRunner(workers=[w], db=db)
        dt_start = datetime(2026, 11, 17, 10, 0, tzinfo=timezone.utc)

        # 1st run (never run before) -> triggers!
        triggered1 = runner.run_tick(now_dt=dt_start)
        self.assertIn("test_interval", triggered1)

        # Wait for thread execution to finish and record in DB
        for _ in range(20):
            meta = runner.get_meta("test_interval")
            if meta and meta.last_status == "success":
                break
            time.sleep(0.05)

        # 2nd run 15 mins later (app closed and reopened) -> skipped!
        dt_15m = dt_start + timedelta(minutes=15)
        triggered2 = runner.run_tick(now_dt=dt_15m)
        self.assertEqual(triggered2, [])

        # 3rd run 65 mins later -> triggers again!
        dt_65m = dt_start + timedelta(minutes=65)
        triggered3 = runner.run_tick(now_dt=dt_65m)
        self.assertIn("test_interval", triggered3)

    def test_auto_backup_worker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = os.path.join(tmp_dir, "test.db")
            backup_dir = os.path.join(tmp_dir, "backups")

            db = DatabaseManager(db_path)
            db.init_schema()

            worker = AutoBackupWorker(db=db, backup_dir=backup_dir)
            self.assertEqual(worker.name, "auto_backup")
            self.assertTrue(worker.is_enabled())
            self.assertEqual(worker.default_interval_minutes, 10080)

            # Execute backup
            worker.execute()

            # Verify backup file created
            latest_backup = os.path.join(backup_dir, "jobhq_latest.db")
            self.assertTrue(os.path.isfile(latest_backup))
            self.assertGreater(os.path.getsize(latest_backup), 0)

            # Run a second time to verify .bak rotation
            worker.execute()
            bak_file = os.path.join(backup_dir, "jobhq_latest.db.bak")
            self.assertTrue(os.path.isfile(bak_file))

            # Dispose engine so SQLite lock is released on Windows
            db.engine.dispose()

    def test_alert_cleanup_worker(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        # Seed alerts:
        # 1. 10 days old suggested (should be deleted)
        # 2. 10 days old dismissed (should be deleted)
        # 3. 10 days old applied (MUST BE PRESERVED!)
        # 4. 2 days old suggested (should be kept)
        with db.session_scope() as session:
            repo = JobAlertRepository(session)
            a_old_sugg = repo.create({
                "job_title": "Old Sugg",
                "source_app": "LinkedIn",
                "received_at": "2026-11-01T10:00:00Z",
                "status": "suggested",
            })
            a_old_dism = repo.create({
                "job_title": "Old Dism",
                "source_app": "Indeed",
                "received_at": "2026-11-01T10:00:00Z",
                "status": "dismissed",
            })
            a_old_app = repo.create({
                "job_title": "Old Applied",
                "source_app": "Otta",
                "received_at": "2026-11-01T10:00:00Z",
                "status": "applied",
            })
            a_fresh = repo.create({
                "job_title": "Fresh Sugg",
                "source_app": "Wellfound",
                "received_at": datetime.now(timezone.utc).isoformat(),
                "status": "suggested",
            })
            old_sugg_id = a_old_sugg.id
            old_dism_id = a_old_dism.id
            old_app_id = a_old_app.id
            fresh_id = a_fresh.id

        worker = AlertCleanupWorker(db=db, days_threshold=5)
        self.assertEqual(worker.name, "alert_cleanup")
        self.assertTrue(worker.is_enabled())
        self.assertEqual(worker.default_interval_minutes, 7200)

        # Execute alert cleanup
        worker.execute()

        # Verify results
        with db.session_scope() as session:
            repo = JobAlertRepository(session)
            self.assertIsNone(repo.get(old_sugg_id))
            self.assertIsNone(repo.get(old_dism_id))

            # Applied and fresh must remain!
            self.assertIsNotNone(repo.get(old_app_id))
            self.assertIsNotNone(repo.get(fresh_id))

    def test_email_audit_prune_worker(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        with db.session_scope() as session:
            repo = ProcessedEmailRepository(session)
            # Old log (>7 days ago)
            repo.upsert(
                message_id="msg-old",
                thread_id="th-old",
                category="interview",
                subject="Old Subject",
                sender="recruiter@old.com",
                received_at="2026-11-01T10:00:00Z",
            )
            # Backdate processed_at to 10 days ago
            old_item = session.get(ProcessedEmail, "msg-old")
            assert old_item is not None
            old_item.processed_at = "2026-11-01T10:00:00Z"

            # Fresh log (<7 days ago)
            repo.upsert(
                message_id="msg-fresh",
                thread_id="th-fresh",
                category="interview",
                subject="Fresh Subject",
                sender="recruiter@fresh.com",
                received_at="2026-11-16T10:00:00Z",
            )
            session.flush()

        worker = EmailAuditPruneWorker(db=db, days_threshold=7)
        self.assertEqual(worker.name, "email_audit_prune")
        self.assertTrue(worker.is_enabled())
        self.assertEqual(worker.default_interval_minutes, 10080)

        worker.execute()

        with db.session_scope() as session:
            repo = ProcessedEmailRepository(session)
            # Both IDs still exist (deduplication intact!)
            self.assertTrue(repo.is_processed("msg-old"))
            self.assertTrue(repo.is_processed("msg-fresh"))

            # Old row had metadata pruned
            recent = {r.message_id: r for r in repo.list_recent(limit=10)}
            self.assertEqual(recent["msg-old"].subject, "")
            self.assertEqual(recent["msg-old"].sender, "")
            # Fresh row retains metadata
            self.assertEqual(recent["msg-fresh"].subject, "Fresh Subject")

    def test_db_maintenance_worker(self) -> None:
        db = DatabaseManager(":memory:")
        db.init_schema()

        worker = DbMaintenanceWorker(db=db)
        self.assertEqual(worker.name, "db_maintenance")
        self.assertTrue(worker.is_enabled())
        self.assertEqual(worker.default_interval_minutes, 10080)

        # Runs safely without exceptions
        worker.execute()


if __name__ == "__main__":
    unittest.main()
