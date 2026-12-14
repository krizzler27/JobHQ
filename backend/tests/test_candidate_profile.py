"""Unit tests for dedicated CandidateProfile, resume extraction (.pdf, .docx, .txt), and optional AI merge."""

import asyncio
import io
import time
import unittest
import zipfile
from unittest.mock import patch

from fastapi import UploadFile

from backend.api.deps import create_app_context
from backend.api.routers.candidate_profile import (
    extract_resume_profile,
    get_candidate_profile,
    get_resume_extract_status,
    update_candidate_profile,
)
from backend.api.schemas.candidate_profile import CandidateProfilePayload
from backend.core.database import DatabaseManager
from backend.main import create_app
from backend.parsing.resume_parser import (
    extract_profile_from_resume_text,
    extract_text_from_resume,
)
from backend.repositories.candidate_profile import CandidateProfileRepository
from backend.repositories.profile import ProfileRepository
from backend.services.backup import BackupRestoreService
from backend.services.resume_profile import ResumeProfileService


def _build_minimal_pdf_bytes(text: str) -> bytes:
    """Builds a minimal valid single-page text PDF without external test fixtures."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 11 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
        ),
        (
            f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1")
            + stream
            + b"\nendstream endobj\n"
        ),
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.write(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode(
            "latin-1"
        )
    )
    return buf.getvalue()


def _build_minimal_docx_bytes(lines: list[str]) -> bytes:
    body_xml = "".join(
        f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in lines
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


class CandidateProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = DatabaseManager(":memory:")
        self.db.init_schema()

    def tearDown(self) -> None:
        self.db.engine.dispose()

    def test_profile_settings_excludes_legacy_candidate_columns_and_migrates_old_backups(self) -> None:
        with self.db.session_scope() as session:
            profile = ProfileRepository(session).get_or_create().to_dict()
            for removed_key in (
                "target_titles",
                "keywords",
                "excluded_keywords",
                "preferred_locations",
            ):
                self.assertNotIn(removed_key, profile)

            legacy_backup = {
                "data": {
                    "applications": [],
                    "interviews": [],
                    "job_alerts": [],
                    "profile_settings": {
                        "target_titles": ["Backend Engineer"],
                        "keywords": ["Python", "FastAPI"],
                        "excluded_keywords": ["Intern"],
                        "preferred_locations": ["Bengaluru"],
                        "ghost_threshold_days": 14,
                    },
                }
            }
            BackupRestoreService(session).import_json(
                legacy_backup, mode="merge", include_profile=True
            )
            candidate = CandidateProfileRepository(session).get_or_create().to_dict()
            self.assertEqual(candidate["target_titles"], ["Backend Engineer"])
            self.assertEqual(candidate["keywords"], ["Python", "FastAPI"])
            self.assertEqual(candidate["excluded_keywords"], ["Intern"])
            self.assertEqual(candidate["preferred_locations"], ["Bengaluru"])
            refreshed_profile = ProfileRepository(session).get_or_create().to_dict()
            self.assertEqual(refreshed_profile["ghost_threshold_days"], 14)

    def test_repository_validation_and_normalization(self) -> None:
        with self.db.session_scope() as session:
            updated = (
                CandidateProfileRepository(session)
                .update(
                    {
                        "target_titles": ["Backend Engineer", "backend engineer", "API Developer"],
                        "skills": ["Python", "FastAPI", "python", "PostgreSQL"],
                        "seniority_levels": ["MID_LEVEL", "senior", "invalid_level"],
                        "workplace_types": ["Remote", "hybrid", "mars"],
                        "preferred_countries": ["in", "US", "india", "12"],
                        "years_experience": 4,
                        "resume_filename": "resume.pdf",
                        "resume_summary": "Backend engineer building FastAPI services.",
                    }
                )
                .to_dict()
            )
            self.assertEqual(updated["target_titles"], ["Backend Engineer", "API Developer"])
            self.assertEqual(updated["skills"], ["Python", "FastAPI", "PostgreSQL"])
            self.assertEqual(updated["seniority_levels"], ["mid_level", "senior"])
            self.assertEqual(updated["workplace_types"], ["remote", "hybrid"])
            self.assertEqual(updated["preferred_countries"], ["IN", "US"])
            self.assertEqual(updated["years_experience"], 4)

    def test_extract_txt_docx_and_pdf_resumes(self) -> None:
        sample_txt = (
            "Senior Backend Engineer\n"
            "Bengaluru, India · Open to Remote and Hybrid\n"
            "Summary\n"
            "Backend engineer with 4+ years of experience building Python and FastAPI APIs.\n"
            "Skills\n"
            "Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS, Redis\n"
        )
        parsed_txt = extract_text_from_resume("resume.txt", sample_txt.encode("utf-8"))
        extracted = extract_profile_from_resume_text(parsed_txt)
        self.assertIn("Senior Backend Engineer", extracted["target_titles"])
        self.assertIn("Python", extracted["skills"])
        self.assertIn("FastAPI", extracted["skills"])
        self.assertIn("PostgreSQL", extracted["skills"])
        self.assertEqual(extracted["years_experience"], 4)
        self.assertIn("senior", extracted["seniority_levels"])
        self.assertIn("remote", extracted["workplace_types"])
        self.assertIn("hybrid", extracted["workplace_types"])
        self.assertIn("IN", extracted["preferred_countries"])

        docx_bytes = _build_minimal_docx_bytes(
            [
                "Python Developer",
                "Hyderabad, India | Hybrid",
                "Skills: Python, Django, SQL, Docker, Git",
                "2021 - 2025 Software Engineer",
            ]
        )
        docx_text = extract_text_from_resume("cv.docx", docx_bytes)
        docx_extracted = extract_profile_from_resume_text(docx_text)
        self.assertIn("Python Developer", docx_extracted["target_titles"])
        self.assertIn("Django", docx_extracted["skills"])
        self.assertIn("IN", docx_extracted["preferred_countries"])

        pdf_bytes = _build_minimal_pdf_bytes(
            "Backend Engineer in Bengaluru India using Python FastAPI PostgreSQL"
        )
        pdf_text = extract_text_from_resume("profile.pdf", pdf_bytes)
        self.assertIn("Backend Engineer", pdf_text)
        pdf_extracted = extract_profile_from_resume_text(pdf_text)
        self.assertIn("Python", pdf_extracted["skills"])
        self.assertIn("FastAPI", pdf_extracted["skills"])

    def test_unsupported_and_empty_resume_errors(self) -> None:
        with self.assertRaises(ValueError):
            extract_text_from_resume("resume.exe", b"hello")
        with self.assertRaises(ValueError):
            extract_text_from_resume("empty.txt", b"   ")

    def test_optional_ai_merge_and_fallback(self) -> None:
        sample = b"Backend Engineer with Python, FastAPI, PostgreSQL in Bengaluru, India. 4 years of experience."
        with self.db.session_scope() as session:
            svc = ResumeProfileService(session)
            # Without AI configured, use_ai=True falls back gracefully with warning
            res_fallback = svc.extract_draft("resume.txt", sample, use_ai=True)
            self.assertEqual(res_fallback["parser_mode"], "rules")
            self.assertFalse(res_fallback["ai_used"])
            self.assertTrue(len(res_fallback["warnings"]) >= 1)

            # With mocked local AI ready, AI output merges cleanly with rule hits
            with (
                patch.object(svc, "is_local_ai_ready", return_value=(True, "/tmp/model.gguf")),
                patch(
                    "backend.services.resume_profile.LlamaCppPythonAdapter.extract_resume_profile",
                    return_value={
                        "target_titles": ["API Platform Engineer"],
                        "skills": ["GraphQL", "Python"],
                        "seniority_levels": ["mid_level"],
                        "workplace_types": ["remote"],
                        "preferred_countries": ["IN"],
                        "preferred_locations": ["Bengaluru"],
                        "years_experience": 5,
                        "resume_summary": "Backend and API Platform Engineer specializing in Python and FastAPI.",
                    },
                ),
            ):
                res_ai = svc.extract_draft("resume.txt", sample, use_ai=True)
                self.assertEqual(res_ai["parser_mode"], "llama_cpp_python")
                self.assertTrue(res_ai["ai_used"])
                self.assertIn("API Platform Engineer", res_ai["draft"]["target_titles"])
                self.assertIn("Backend Engineer", res_ai["draft"]["target_titles"])
                self.assertIn("GraphQL", res_ai["draft"]["skills"])
                self.assertIn("FastAPI", res_ai["draft"]["skills"])
                self.assertEqual(res_ai["draft"]["years_experience"], 5)

    def test_router_handlers_and_backup_roundtrip(self) -> None:
        ctx = create_app_context(db_path=":memory:")
        ctx.db.init_schema()
        try:
            app = create_app(context=ctx)
            paths = set(app.openapi()["paths"].keys())
            self.assertIn("/api/candidate-profile", paths)
            self.assertIn("/api/candidate-profile/extract-resume", paths)
            self.assertIn("/api/candidate-profile/extract-status", paths)

            with ctx.db.session_scope() as session:
                initial = get_candidate_profile(db=session)
                self.assertFalse(initial["ai_available"])

                saved = update_candidate_profile(
                    payload=CandidateProfilePayload(
                        target_titles=["Backend Engineer"],
                        skills=["Python", "FastAPI"],
                        seniority_levels=["mid_level"],
                        workplace_types=["remote"],
                        preferred_countries=["IN"],
                        years_experience=3,
                    ),
                    db=session,
                    ctx=ctx,
                )
                self.assertEqual(saved["skills"], ["Python", "FastAPI"])
                self.assertEqual(saved["preferred_countries"], ["IN"])

                upload = UploadFile(
                    filename="cv.txt",
                    file=io.BytesIO(b"Full Stack Engineer working with React TypeScript Python AWS"),
                )
                started = asyncio.run(
                    extract_resume_profile(file=upload, use_ai=False, ctx=ctx)
                )
                self.assertIn(started["status"], ("running", "completed"))
                for _ in range(40):
                    status = get_resume_extract_status(ctx=ctx)
                    if status["status"] == "completed":
                        break
                    time.sleep(0.05)
                self.assertEqual(status["status"], "completed")
                self.assertEqual(status["percent"], 100)
                self.assertIn("React", status["result"]["draft"]["skills"])
                exported = BackupRestoreService(session).export_json()
                self.assertIn("candidate_profile", exported["data"])

            db_restore = DatabaseManager(":memory:")
            db_restore.init_schema()
            try:
                with db_restore.session_scope() as session2:
                    BackupRestoreService(session2).import_json(exported, mode="replace", include_profile=True)
                    restored = CandidateProfileRepository(session2).get_or_create().to_dict()
                    self.assertEqual(restored["skills"], ["Python", "FastAPI"])
                    self.assertEqual(restored["preferred_countries"], ["IN"])
            finally:
                db_restore.engine.dispose()
        finally:
            ctx.db.engine.dispose()


if __name__ == "__main__":
    unittest.main()
