"""Background runner for resume text + AI extraction with monotonic progress tracking."""

import logging
import os
import threading
from typing import Any

from backend.core.database import DatabaseManager
from backend.core.models import now_iso
from backend.services.resume_profile import ResumeProfileService

logger = logging.getLogger("job_tracker.resume")


class ResumeExtractJobManager:
    """Runs resume extraction in a background daemon thread so API requests never block."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db = db_manager
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._state: dict[str, Any] = self._empty_state()

    @staticmethod
    def _empty_state() -> dict[str, Any]:
        return {
            "status": "idle",
            "phase": "idle",
            "percent": 0,
            "message": "",
            "filename": "",
            "use_ai": False,
            "result": None,
            "error": "",
            "started_at": "",
            "finished_at": "",
        }

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def start_extract(self, filename: str, content: bytes, use_ai: bool = False) -> dict[str, Any]:
        safe_name = os.path.basename(filename or "resume")
        with self._lock:
            if self._state["status"] == "running":
                return dict(self._state)
            self._cancel_event.clear()
            self._state = {
                **self._empty_state(),
                "status": "running",
                "phase": "reading_file",
                "percent": 5 if use_ai else 20,
                "message": "Reading your resume...",
                "filename": safe_name,
                "use_ai": bool(use_ai),
                "started_at": now_iso(),
            }

        thread = threading.Thread(
            target=self._run_worker,
            args=(safe_name, content, bool(use_ai)),
            daemon=True,
        )
        thread.start()
        return self.get_status()

    def cancel_extract(self) -> dict[str, Any]:
        with self._lock:
            if self._state["status"] == "running":
                self._cancel_event.set()
                self._state["phase"] = "cancelling"
                self._state["message"] = "Stopping AI step and using built-in parser..."
                logger.info("[resume] Cancel requested by user.")
            return dict(self._state)

    def _on_progress(self, patch: dict[str, Any]) -> None:
        with self._lock:
            if "phase" in patch:
                self._state["phase"] = patch["phase"]
            if "percent" in patch:
                # Strictly monotonic progress
                self._state["percent"] = max(int(self._state["percent"]), int(patch["percent"]))
            if "message" in patch:
                self._state["message"] = str(patch["message"])

    def _run_worker(self, filename: str, content: bytes, use_ai: bool) -> None:
        try:
            with self._db.session_scope() as session:
                result = ResumeProfileService(session).extract_draft(
                    filename=filename,
                    content=content,
                    use_ai=use_ai,
                    progress_cb=self._on_progress,
                    cancel_event=self._cancel_event,
                )
            with self._lock:
                self._state["status"] = "completed"
                self._state["phase"] = "done"
                self._state["percent"] = 100
                self._state["message"] = f"Extracted profile from {filename}."
                self._state["result"] = result
                self._state["finished_at"] = now_iso()
        except ValueError as err:
            logger.warning("[resume] Extraction validation error for '%s': %s", filename, err)
            with self._lock:
                self._state["status"] = "error"
                self._state["phase"] = "error"
                self._state["percent"] = 100
                self._state["error"] = str(err)
                self._state["message"] = str(err)
                self._state["finished_at"] = now_iso()
        except Exception as exc:
            logger.exception("[resume] Unexpected extraction error for '%s': %s", filename, exc)
            with self._lock:
                self._state["status"] = "error"
                self._state["phase"] = "error"
                self._state["percent"] = 100
                self._state["error"] = f"Resume extraction failed: {exc}"
                self._state["message"] = self._state["error"]
                self._state["finished_at"] = now_iso()
