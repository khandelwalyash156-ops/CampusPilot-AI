"""Authentication, session security, CSRF, and cross-student isolation tests."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import backend.api.materials as materials_api
import backend.dependencies.auth as auth_deps
from backend.bootstrap_legacy_student import claim_legacy_student
from backend.database import Base
from backend.main import app
from backend.models import (
    AcademicGoal,
    Attendance,
    AttendanceRecord,
    Student,
    StudentSession,
    StudyMaterial,
    Subject,
    TimetableEntry,
)


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


class AuthAndIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root_dir = Path(self.tmpdir.name)
        self.db_path = self.root_dir / "test_auth.db"
        self.engine = create_engine(
            f"sqlite:///{self.db_path.as_posix()}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(self.engine, "connect")
        def _fk(dbapi_conn, _rec):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        # Override get_db across auth_deps and all routers
        import backend.api.attendance as attendance_api
        import backend.api.dashboard as dashboard_api
        import backend.api.assistant as assistant_api
        import backend.api.subjects as subjects_api
        import backend.api.timetable as timetable_api
        import backend.api.events as events_api
        import backend.api.goal as goal_api
        import backend.api.students as students_api

        self._overridden_modules = [
            auth_deps,
            attendance_api,
            dashboard_api,
            assistant_api,
            materials_api,
            subjects_api,
            timetable_api,
            events_api,
            goal_api,
            students_api,
        ]
        for mod in self._overridden_modules:
            app.dependency_overrides[mod.get_db] = override_get_db

        self.base_dir_patch_mat = patch.object(materials_api, "BASE_DIR", self.root_dir)
        self.base_dir_patch_asst = patch.object(assistant_api, "BASE_DIR", self.root_dir)
        self.base_dir_patch_mat.start()
        self.base_dir_patch_asst.start()

        # Seed legacy Student ID 4 with existing academic data
        db = self.SessionLocal()
        try:
            legacy = Student(
                id=4,
                name="Yash",
                university="Jain University",
                course="CSE SE",
                semester=1,
                academic_year="2026-27",
            )
            db.add(legacy)
            db.flush()

            subj = Subject(
                name="Applied Physics",
                subject_code="AP",
                credits=1,
                priority=8,
                student_id=4,
            )
            db.add(subj)
            db.flush()
            self.legacy_subject_id = subj.id

            db.add(
                Attendance(
                    student_id=4,
                    subject_id=subj.id,
                    total_classes=49,
                    attended_classes=42,
                    baseline_total_hours=49.0,
                    baseline_attended_hours=42.0,
                    baseline_date="2026-12-04",
                    required_percentage=75.0,
                )
            )
            db.add(
                AttendanceRecord(
                    student_id=4,
                    subject_id=subj.id,
                    class_date="2026-12-01",
                    hour_index=1,
                    scheduled_hours=1.0,
                    status="present",
                )
            )
            db.add(
                TimetableEntry(
                    title="AP Theory",
                    day_of_week="Tuesday",
                    start_time="11:00",
                    end_time="12:00",
                    location="302",
                    entry_type="class",
                    priority=8,
                    student_id=4,
                    subject_id=subj.id,
                )
            )
            db.add(
                AcademicGoal(
                    title="Maintain attendance above 75%",
                    description="Maintain attendance above 75%",
                    student_id=4,
                )
            )
            db.commit()
        finally:
            db.close()

        self.client = TestClient(app)

    def tearDown(self):
        self.base_dir_patch_mat.stop()
        self.base_dir_patch_asst.stop()
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.tmpdir.cleanup()

    def test_registration_duplicate_and_validation(self):
        res = self.client.post(
            "/auth/register",
            json={
                "name": "Aarav",
                "email": "aarav@jain.edu",
                "password": "StrongPassword123",
                "university": "Jain University",
                "course": "CSE",
                "semester": 2,
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertNotEqual(body["id"], 4)
        self.assertNotIn("password_hash", body)
        self.assertIn("campuspilot_session", res.cookies)

        # New registration must not inherit legacy Student 4's records
        dash = self.client.get(f"/students/{body['id']}/dashboard/")
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.json()["attendance_summary"], [])

        # Duplicate email rejected
        dup = self.client.post(
            "/auth/register",
            json={
                "name": "Aarav 2",
                "email": "AARAV@jain.edu",
                "password": "AnotherPassword123",
                "university": "Jain University",
                "course": "CSE",
                "semester": 2,
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Weak password rejected
        weak = self.client.post(
            "/auth/register",
            json={
                "name": "Weak",
                "email": "weak@jain.edu",
                "password": "short",
                "university": "Jain University",
                "course": "CSE",
                "semester": 1,
            },
        )
        self.assertEqual(weak.status_code, 422)

    def test_unauthenticated_access_rejected(self):
        for path in [
            "/auth/me",
            "/students/4",
            "/students/4/dashboard/",
            "/students/4/attendance/summary",
            "/students/4/materials/",
            "/students/4/timetable/",
            "/students/4/goals/",
        ]:
            res = self.client.get(path)
            self.assertEqual(res.status_code, 401, f"Expected 401 for {path}")

        asst = self.client.post(
            "/students/4/assistant/ask",
            json={"question": "Can I bunk college today?"},
        )
        self.assertEqual(asst.status_code, 401)

    def test_legacy_bootstrap_login_data_preservation_and_overwrite_protection(self):
        db = self.SessionLocal()
        try:
            claimed = claim_legacy_student(db, 4, "yash.student@jain.edu", "YashSecret#2026")
            self.assertEqual(claimed.id, 4)
            self.assertIsNotNone(claimed.password_hash)
            self.assertNotIn("YashSecret#2026", claimed.password_hash)

            # Cannot overwrite an already-claimed account
            with self.assertRaises(ValueError):
                claim_legacy_student(db, 4, "other@jain.edu", "AnotherSecret#2026")
        finally:
            db.close()

        # Wrong password rejected
        bad_login = self.client.post(
            "/auth/login",
            json={"email": "yash.student@jain.edu", "password": "WrongPassword"},
        )
        self.assertEqual(bad_login.status_code, 401)

        # Correct login succeeds and retains all Student 4 data
        ok_login = self.client.post(
            "/auth/login",
            json={"email": "yash.student@jain.edu", "password": "YashSecret#2026"},
        )
        self.assertEqual(ok_login.status_code, 200)
        self.assertEqual(ok_login.json()["id"], 4)
        csrf = ok_login.json()["csrf_token"]

        dash = self.client.get("/students/4/dashboard/")
        self.assertEqual(dash.status_code, 200)
        att = dash.json()["attendance_summary"]
        self.assertEqual(len(att), 1)
        self.assertEqual(att[0]["attended_hours"], 42.0)
        self.assertEqual(att[0]["total_hours"], 49.0)

        goals = self.client.get("/students/4/goals/")
        self.assertEqual(goals.status_code, 200)
        self.assertEqual(len(goals.json()), 1)

        # State-changing request without CSRF header is rejected (403)
        no_csrf = self.client.post(
            "/students/4/materials/upload",
            data={"subject_id": str(self.legacy_subject_id)},
            files={"file": ("unit5.pdf", _make_pdf_bytes("Fermi energy is in Unit 5."), "application/pdf")},
        )
        self.assertEqual(no_csrf.status_code, 403)

        # Authenticated PDF upload with CSRF succeeds
        with_csrf = self.client.post(
            "/students/4/materials/upload",
            headers={"X-CSRF-Token": csrf},
            data={"subject_id": str(self.legacy_subject_id)},
            files={"file": ("unit5.pdf", _make_pdf_bytes("Fermi energy is in Unit 5."), "application/pdf")},
        )
        self.assertEqual(with_csrf.status_code, 200)
        self.assertEqual(with_csrf.json()["status"], "indexed")

    def test_cross_student_isolation_and_rag_isolation(self):
        db = self.SessionLocal()
        try:
            claim_legacy_student(db, 4, "yash.student@jain.edu", "YashSecret#2026")
        finally:
            db.close()

        # Student 4 logs in and uploads a PDF
        login_4 = self.client.post(
            "/auth/login",
            json={"email": "yash.student@jain.edu", "password": "YashSecret#2026"},
        )
        csrf_4 = login_4.json()["csrf_token"]
        up = self.client.post(
            "/students/4/materials/upload",
            headers={"X-CSRF-Token": csrf_4},
            data={"subject_id": str(self.legacy_subject_id)},
            files={"file": ("secret_physics.pdf", _make_pdf_bytes("Fermi energy in semiconductors."), "application/pdf")},
        )
        self.assertEqual(up.status_code, 200)

        # Student B registers in a fresh client (separate cookie jar)
        client_b = TestClient(app)
        reg_b = client_b.post(
            "/auth/register",
            json={
                "name": "Student B",
                "email": "studentb@jain.edu",
                "password": "StudentBPassword1",
                "university": "Jain University",
                "course": "ECE",
                "semester": 1,
            },
        )
        self.assertEqual(reg_b.status_code, 200)
        b_id = reg_b.json()["id"]
        csrf_b = reg_b.json()["csrf_token"]

        # Student B cannot access Student 4's data (403)
        for path in [
            "/students/4",
            "/students/4/dashboard/",
            "/students/4/attendance/summary",
            "/students/4/materials/",
            "/students/4/timetable/",
            "/students/4/goals/",
        ]:
            self.assertEqual(client_b.get(path).status_code, 403)

        # Student B cannot retrieve Student 4's uploaded PDF via RAG
        rag_b = client_b.post(
            f"/students/{b_id}/assistant/ask",
            headers={"X-CSRF-Token": csrf_b},
            json={"question": "What is Fermi energy?"},
        )
        self.assertEqual(rag_b.status_code, 200)
        self.assertFalse(rag_b.json()["grounded"])
        self.assertEqual(rag_b.json()["sources"], [])

    def test_logout_and_expired_session_behavior(self):
        reg = self.client.post(
            "/auth/register",
            json={
                "name": "Session Tester",
                "email": "session@jain.edu",
                "password": "SessionPassword1",
                "university": "Jain University",
                "course": "CSE",
                "semester": 1,
            },
        )
        self.assertEqual(reg.status_code, 200)
        csrf = reg.json()["csrf_token"]

        me_ok = self.client.get("/auth/me")
        self.assertEqual(me_ok.status_code, 200)

        # Logout revokes session and clears cookies
        logout_res = self.client.post("/auth/logout", headers={"X-CSRF-Token": csrf})
        self.assertEqual(logout_res.status_code, 200)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)

        # Login again, then expire the session in DB
        login_res = self.client.post(
            "/auth/login",
            json={"email": "session@jain.edu", "password": "SessionPassword1"},
        )
        self.assertEqual(login_res.status_code, 200)

        db = self.SessionLocal()
        try:
            sess = db.query(StudentSession).order_by(StudentSession.id.desc()).first()
            sess.expires_at = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
            db.commit()
        finally:
            db.close()

        self.assertEqual(self.client.get("/auth/me").status_code, 401)


if __name__ == "__main__":
    unittest.main()
