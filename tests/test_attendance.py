"""Backend tests for attendance migration, baseline calculation, hourly lab tracking, and duplicate prevention."""

import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.database import Base
from backend.import_attendance_baseline import BASELINE_ATTENDANCE, import_baseline
from backend.main import app
from backend.migrate_attendance import migrate
from backend.models import Attendance, AttendanceRecord, Student, Subject, TimetableEntry
import backend.api.attendance as attendance_api
import backend.api.dashboard as dashboard_api
from backend.dependencies.auth import verify_student_ownership


class AttendanceFeatureTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_campuspilot.db"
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

        app.dependency_overrides[attendance_api.get_db] = override_get_db
        app.dependency_overrides[dashboard_api.get_db] = override_get_db
        app.dependency_overrides[verify_student_ownership] = lambda: None
        self.client = TestClient(app)

        db = self.SessionLocal()
        try:
            student = Student(
                id=4,
                name="Yash",
                university="Jain University",
                course="CSE SE",
                semester=1,
                academic_year="2026-27",
            )
            db.add(student)
            db.flush()

            subject_codes = {
                "Matrix Algebra and Calculus": "MAC",
                "Epistemology Lab": "EL",
                "Applied Physics": "AP",
                "Communication and Critical Writing": "CCW",
                "Introduction to Problem Solving": "IPS",
                "Indian Constitution": "IC",
                "Engineering Graphics and Design": "EGD",
            }
            self.subject_ids = {}
            for name, _, _ in BASELINE_ATTENDANCE:
                subj = Subject(
                    name=name,
                    subject_code=subject_codes[name],
                    credits=1,
                    priority=8,
                    student_id=4,
                )
                db.add(subj)
                db.flush()
                self.subject_ids[name] = subj.id

            # 2-hour lab on Monday + 1-hour theory on Tuesday + split 1-hour labs on Monday
            mac_lab = TimetableEntry(
                title="MAC Lab",
                day_of_week="Monday",
                start_time="08:45",
                end_time="10:45",
                location="302",
                entry_type="lab",
                priority=10,
                student_id=4,
                subject_id=self.subject_ids["Matrix Algebra and Calculus"],
            )
            mac_theory = TimetableEntry(
                title="MAC Theory",
                day_of_week="Tuesday",
                start_time="13:50",
                end_time="14:50",
                location="302",
                entry_type="class",
                priority=8,
                student_id=4,
                subject_id=self.subject_ids["Matrix Algebra and Calculus"],
            )
            el_h1 = TimetableEntry(
                title="EL",
                day_of_week="Monday",
                start_time="11:00",
                end_time="12:00",
                location="315A",
                entry_type="lab",
                priority=8,
                student_id=4,
                subject_id=self.subject_ids["Epistemology Lab"],
            )
            db.add_all([mac_lab, mac_theory, el_h1])
            db.flush()
            self.mac_lab_id = mac_lab.id
            self.mac_theory_id = mac_theory.id

            # Existing historical Dec 1, 2026 record that must be preserved & not double-counted
            db.add(
                AttendanceRecord(
                    student_id=4,
                    subject_id=self.subject_ids["Matrix Algebra and Calculus"],
                    timetable_entry_id=self.mac_theory_id,
                    class_date="2026-12-01",
                    hour_index=1,
                    scheduled_hours=1.0,
                    status="present",
                    notes="Attendance API test",
                )
            )
            db.commit()
        finally:
            db.close()

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.tmpdir.cleanup()

    def test_baseline_import_is_idempotent_and_excludes_pre_baseline_records(self):
        db = self.SessionLocal()
        try:
            first = import_baseline(db, student_id=4, baseline_date="2026-12-04")
            second = import_baseline(db, student_id=4, baseline_date="2026-12-04")
            self.assertEqual(first, {"created": 7, "updated": 0, "unchanged": 0})
            self.assertEqual(second, {"created": 0, "updated": 0, "unchanged": 7})
            self.assertEqual(db.query(Attendance).count(), 7)
            # Dec 1 record is still preserved
            self.assertEqual(db.query(AttendanceRecord).count(), 1)
        finally:
            db.close()

        summary_res = self.client.get("/students/4/attendance/summary")
        self.assertEqual(summary_res.status_code, 200)
        summary = {item["subject_name"]: item for item in summary_res.json()}

        mac = summary["Matrix Algebra and Calculus"]
        self.assertEqual(mac["total_hours"], 49.0)
        self.assertEqual(mac["attended_hours"], 34.0)
        self.assertEqual(mac["absent_hours"], 15.0)
        self.assertAlmostEqual(mac["attendance_percentage"], 69.39, places=2)
        self.assertEqual(mac["status"], "below_required")

        ccw = summary["Communication and Critical Writing"]
        self.assertEqual(ccw["attendance_percentage"], 100.0)
        self.assertEqual(ccw["status"], "safe")

        dash_res = self.client.get("/students/4/dashboard/")
        self.assertEqual(dash_res.status_code, 200)
        dash_summary = {
            item["subject_name"]: item for item in dash_res.json()["attendance_summary"]
        }
        self.assertEqual(summary, dash_summary)

    def test_two_hour_lab_hourly_marking_undo_and_duplicate_prevention(self):
        db = self.SessionLocal()
        try:
            import_baseline(db, student_id=4, baseline_date="2026-12-04")
        finally:
            db.close()

        # Simulate Dec 7, 2026 (Monday after baseline)
        fake_today = date(2026, 12, 7)

        with patch("backend.api.attendance.date") as mock_date:
            mock_date.today.return_value = fake_today
            mock_date.fromisoformat.side_effect = date.fromisoformat

            # Daily endpoint splits 2-hour MAC Lab into 2 slots + 1-hour EL slot = 3 hourly slots
            daily_res = self.client.get("/students/4/attendance/daily?class_date=2026-12-07")
            self.assertEqual(daily_res.status_code, 200)
            daily = daily_res.json()
            self.assertEqual(daily["total_sessions"], 3)
            mac_slots = [s for s in daily["sessions"] if s["title"] == "MAC Lab"]
            self.assertEqual(len(mac_slots), 2)
            self.assertEqual(mac_slots[0]["hour_index"], 1)
            self.assertEqual(mac_slots[0]["start_time"], "08:45")
            self.assertEqual(mac_slots[0]["end_time"], "09:45")
            self.assertEqual(mac_slots[1]["hour_index"], 2)
            self.assertEqual(mac_slots[1]["start_time"], "09:45")
            self.assertEqual(mac_slots[1]["end_time"], "10:45")
            self.assertEqual(mac_slots[0]["attendance_status"], "not_marked")

            # Mark Hour 1 = Present, Hour 2 = Absent
            r1 = self.client.put(
                "/students/4/attendance/daily/mark",
                json={
                    "timetable_entry_id": self.mac_lab_id,
                    "class_date": "2026-12-07",
                    "hour_index": 1,
                    "status": "present",
                },
            )
            self.assertEqual(r1.status_code, 200)
            r2 = self.client.put(
                "/students/4/attendance/daily/mark",
                json={
                    "timetable_entry_id": self.mac_lab_id,
                    "class_date": "2026-12-07",
                    "hour_index": 2,
                    "status": "absent",
                },
            )
            self.assertEqual(r2.status_code, 200)

            # Re-sending same mark is idempotent (no duplicate)
            r1_dup = self.client.put(
                "/students/4/attendance/daily/mark",
                json={
                    "timetable_entry_id": self.mac_lab_id,
                    "class_date": "2026-12-07",
                    "hour_index": 1,
                    "status": "present",
                },
            )
            self.assertEqual(r1_dup.status_code, 200)

            # Legacy POST /records rejects duplicate on same (timetable_entry_id, class_date, hour_index)
            post_dup = self.client.post(
                "/students/4/attendance/records",
                json={
                    "subject_id": self.subject_ids["Matrix Algebra and Calculus"],
                    "timetable_entry_id": self.mac_lab_id,
                    "class_date": "2026-12-07",
                    "hour_index": 1,
                    "scheduled_hours": 1.0,
                    "status": "present",
                },
            )
            self.assertEqual(post_dup.status_code, 409)

            # MAC should now be 49+2 = 51 total, 34+1 = 35 attended, 16 absent
            summary = {
                item["subject_name"]: item
                for item in self.client.get("/students/4/attendance/summary").json()
            }
            mac = summary["Matrix Algebra and Calculus"]
            self.assertEqual(mac["total_hours"], 51.0)
            self.assertEqual(mac["attended_hours"], 35.0)
            self.assertEqual(mac["absent_hours"], 16.0)
            self.assertAlmostEqual(mac["attendance_percentage"], 68.63, places=2)

            # Undo Hour 2 (Not Marked) -> MAC becomes 50 total, 35 attended
            undo = self.client.put(
                "/students/4/attendance/daily/mark",
                json={
                    "timetable_entry_id": self.mac_lab_id,
                    "class_date": "2026-12-07",
                    "hour_index": 2,
                    "status": "not_marked",
                },
            )
            self.assertEqual(undo.status_code, 200)
            self.assertEqual(undo.json()["status"], "not_marked")

            summary_after = {
                item["subject_name"]: item
                for item in self.client.get("/students/4/attendance/summary").json()
            }
            mac_after = summary_after["Matrix Algebra and Calculus"]
            self.assertEqual(mac_after["total_hours"], 50.0)
            self.assertEqual(mac_after["attended_hours"], 35.0)
            self.assertEqual(mac_after["absent_hours"], 15.0)
            self.assertEqual(mac_after["attendance_percentage"], 70.0)

            # Cannot mark on or before baseline_date (2026-12-04)
            blocked = self.client.put(
                "/students/4/attendance/daily/mark",
                json={
                    "timetable_entry_id": self.mac_lab_id,
                    "class_date": "2026-12-04",
                    "hour_index": 1,
                    "status": "present",
                },
            )
            self.assertEqual(blocked.status_code, 400)

    def test_db_unique_constraint_blocks_direct_duplicate_insert(self):
        db = self.SessionLocal()
        try:
            duplicate = AttendanceRecord(
                student_id=4,
                subject_id=self.subject_ids["Matrix Algebra and Calculus"],
                timetable_entry_id=self.mac_theory_id,
                class_date="2026-12-01",
                hour_index=1,
                scheduled_hours=1.0,
                status="absent",
            )
            db.add(duplicate)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()
        finally:
            db.close()

    def test_migration_is_idempotent_on_legacy_sqlite_schema(self):
        legacy_path = Path(self.tmpdir.name) / "legacy.db"
        conn = sqlite3.connect(legacy_path)
        conn.executescript(
            """
            CREATE TABLE students (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, university VARCHAR NOT NULL, course VARCHAR NOT NULL, semester INTEGER NOT NULL);
            CREATE TABLE subjects (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, student_id INTEGER NOT NULL);
            CREATE TABLE timetable_entries (id INTEGER PRIMARY KEY, title VARCHAR NOT NULL, day_of_week VARCHAR NOT NULL, start_time VARCHAR NOT NULL, end_time VARCHAR NOT NULL, student_id INTEGER NOT NULL, subject_id INTEGER);
            CREATE TABLE attendance (id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL, subject_id INTEGER NOT NULL, total_classes INTEGER, attended_classes INTEGER, required_percentage FLOAT);
            CREATE TABLE attendance_records (id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL, subject_id INTEGER NOT NULL, timetable_entry_id INTEGER, class_date VARCHAR NOT NULL, scheduled_hours FLOAT NOT NULL, status VARCHAR NOT NULL, notes VARCHAR);
            INSERT INTO students VALUES (4, 'Yash', 'Jain', 'CSE', 1);
            INSERT INTO subjects VALUES (3, 'MAC', 4);
            INSERT INTO attendance_records VALUES (1, 4, 3, NULL, '2026-12-01', 1.0, 'present', 'old');
            """
        )
        conn.commit()
        conn.close()

        migrate(legacy_path)
        migrate(legacy_path)  # second run must be a no-op

        conn = sqlite3.connect(legacy_path)
        rows = conn.execute("SELECT id, hour_index, status FROM attendance_records").fetchall()
        conn.close()
        self.assertEqual(rows, [(1, 1, "present")])


if __name__ == "__main__":
    unittest.main()
