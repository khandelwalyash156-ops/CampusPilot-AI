"""Comprehensive tests for the time-aware Academic Decision Engine and Assistant routing."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import requests
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import backend.api.assistant as assistant_api
import backend.api.dashboard as dashboard_api
from backend.database import Base
from backend.dependencies.auth import verify_student_ownership
from backend.main import app
from backend.models import (
    AcademicEvent,
    AcademicGoal,
    Attendance,
    AttendanceRecord,
    Student,
    Subject,
    TimetableEntry,
)
from decision_engine.daily_advisor import IST, analyze_daily_decision
from decision_engine.intent import is_decision_query


class DecisionEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_decision.db"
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

        app.dependency_overrides[assistant_api.get_db] = override_get_db
        app.dependency_overrides[dashboard_api.get_db] = override_get_db
        app.dependency_overrides[verify_student_ownership] = lambda: None
        self.client = TestClient(app)

        db = self.SessionLocal()
        try:
            db.add(
                Student(
                    id=4,
                    name="Yash",
                    university="Jain University",
                    course="CSE SE",
                    semester=1,
                )
            )
            db.flush()

            # 1. Below required (MAC: 34/49 = 69.39% < 75%)
            self.mac = Subject(
                name="Matrix Algebra and Calculus",
                subject_code="MAC",
                credits=1,
                priority=8,
                student_id=4,
            )
            # 2. Safely above required (CCW: 23/23 = 100% >= 75%), normal priority
            self.ccw = Subject(
                name="Communication and Critical Writing",
                subject_code="CCW",
                credits=1,
                priority=3,
                student_id=4,
            )
            # 3. Safely above required, high priority (AP: 42/49 = 85.71%), priority=9
            self.ap = Subject(
                name="Applied Physics",
                subject_code="AP",
                credits=1,
                priority=9,
                student_id=4,
            )
            # 4. Missing attendance data (EGD: 0 hours recorded)
            self.egd = Subject(
                name="Engineering Graphics and Design",
                subject_code="EGD",
                credits=1,
                priority=5,
                student_id=4,
            )
            db.add_all([self.mac, self.ccw, self.ap, self.egd])
            db.flush()

            db.add_all([
                Attendance(
                    student_id=4,
                    subject_id=self.mac.id,
                    total_classes=49,
                    attended_classes=34,
                    baseline_total_hours=49.0,
                    baseline_attended_hours=34.0,
                    baseline_date="2026-12-04",
                    required_percentage=75.0,
                ),
                Attendance(
                    student_id=4,
                    subject_id=self.ccw.id,
                    total_classes=23,
                    attended_classes=23,
                    baseline_total_hours=23.0,
                    baseline_attended_hours=23.0,
                    baseline_date="2026-12-04",
                    required_percentage=75.0,
                ),
                Attendance(
                    student_id=4,
                    subject_id=self.ap.id,
                    total_classes=49,
                    attended_classes=42,
                    baseline_total_hours=49.0,
                    baseline_attended_hours=42.0,
                    baseline_date="2026-12-04",
                    required_percentage=75.0,
                ),
            ])

            # Monday schedule (2026-12-07):
            # - 08:45-10:45 MAC Lab (2-hour lab, below 75%)
            # - 11:00-12:00 CCW Theory (1h, 100%, low priority)
            # - 12:50-13:50 AP Theory (1h, 85.71%, high priority)
            # - 13:50-14:50 EGD Theory (1h, missing attendance data)
            db.add_all([
                TimetableEntry(
                    title="MAC Lab",
                    day_of_week="Monday",
                    start_time="08:45",
                    end_time="10:45",
                    location="302",
                    entry_type="lab",
                    priority=10,
                    student_id=4,
                    subject_id=self.mac.id,
                ),
                TimetableEntry(
                    title="CCW Theory",
                    day_of_week="Monday",
                    start_time="11:00",
                    end_time="12:00",
                    location="302",
                    entry_type="class",
                    priority=3,
                    student_id=4,
                    subject_id=self.ccw.id,
                ),
                TimetableEntry(
                    title="AP Theory",
                    day_of_week="Monday",
                    start_time="12:50",
                    end_time="13:50",
                    location="302",
                    entry_type="class",
                    priority=9,
                    student_id=4,
                    subject_id=self.ap.id,
                ),
                TimetableEntry(
                    title="EGD Theory",
                    day_of_week="Monday",
                    start_time="13:50",
                    end_time="14:50",
                    location="302",
                    entry_type="class",
                    priority=5,
                    student_id=4,
                    subject_id=self.egd.id,
                ),
            ])
            db.commit()
            self.mac_id = self.mac.id
            self.ccw_id = self.ccw.id
            self.ap_id = self.ap.id
            self.egd_id = self.egd.id
        finally:
            db.close()

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.tmpdir.cleanup()

    def test_morning_decision_covers_below_safe_high_priority_lab_and_missing_data(self):
        db = self.SessionLocal()
        try:
            morning_ist = datetime(2026, 12, 7, 7, 30, tzinfo=IST)
            decision = analyze_daily_decision(db, 4, now=morning_ist)

            self.assertEqual(decision["date"], "2026-12-07")
            self.assertEqual(decision["weekday"], "Monday")
            self.assertEqual(decision["total_hours_scheduled"], 5)
            self.assertEqual(decision["completed_hours_count"], 0)
            self.assertEqual(decision["remaining_hours_count"], 5)

            sessions = decision["sessions"]
            # MAC Lab Hour 1 & Hour 2 (below 75%)
            mac_h1, mac_h2 = sessions[0], sessions[1]
            self.assertEqual(mac_h1["recommendation_level"], "strongly_recommend_attending")
            self.assertEqual(mac_h2["recommendation_level"], "strongly_recommend_attending")
            self.assertAlmostEqual(mac_h1["current_percentage"], 69.39, places=2)
            # Each 1h slot projected independently: 35/50 = 70.0%, 34/50 = 68.0%
            self.assertEqual(mac_h1["projected_if_attend"], 70.0)
            self.assertEqual(mac_h1["projected_if_absent"], 68.0)

            # Combined 2-hour lab projection without double-counting: 36/51 = 70.59%, 34/51 = 66.67%
            self.assertEqual(len(decision["lab_combined_impacts"]), 1)
            lab_impact = decision["lab_combined_impacts"][0]
            self.assertEqual(lab_impact["remaining_hours"], 2.0)
            self.assertAlmostEqual(lab_impact["projected_if_attend_all"], 70.59, places=2)
            self.assertAlmostEqual(lab_impact["projected_if_miss_all"], 66.67, places=2)

            # CCW Theory (100%, low priority) -> lower_urgency
            ccw_s = sessions[2]
            self.assertEqual(ccw_s["recommendation_level"], "lower_urgency")
            self.assertEqual(ccw_s["current_percentage"], 100.0)

            # AP Theory (85.71%, high priority=9) -> consider_academic_importance
            ap_s = sessions[3]
            self.assertEqual(ap_s["recommendation_level"], "consider_academic_importance")

            # EGD Theory (missing attendance data) -> not treated as 0%
            egd_s = sessions[4]
            self.assertFalse(egd_s["attendance_data_available"])
            self.assertIsNone(egd_s["current_percentage"])
            self.assertEqual(egd_s["attendance_risk"], "missing_data")
            self.assertTrue(any("Engineering Graphics and Design" in n for n in decision["missing_data_notes"]))

            # Data integrity: never modifies attendance_records
            self.assertEqual(db.query(AttendanceRecord).count(), 0)
        finally:
            db.close()

    def test_partial_two_hour_lab_and_completed_vs_upcoming_sessions(self):
        db = self.SessionLocal()
        try:
            # 10:00 IST: MAC Lab Hour 1 (08:45-09:45) is completed, Hour 2 (09:45-10:45) is ongoing
            mid_lab_ist = datetime(2026, 12, 7, 10, 0, tzinfo=IST)
            decision = analyze_daily_decision(db, 4, now=mid_lab_ist)

            self.assertEqual(decision["completed_hours_count"], 1)
            self.assertEqual(decision["remaining_hours_count"], 4)
            self.assertEqual(decision["sessions"][0]["time_status"], "completed")
            self.assertEqual(decision["sessions"][0]["recommendation_level"], "completed")
            self.assertEqual(decision["sessions"][1]["time_status"], "ongoing")
            self.assertEqual(decision["sessions"][1]["recommendation_level"], "strongly_recommend_attending")
            # Partial lab has only 1 remaining hour, so no 2-hour combined miss block
            self.assertEqual(decision["lab_combined_impacts"], [])
            self.assertTrue(
                any("Partial two-hour lab: 1 of 2 hours remaining" in r for r in decision["sessions"][1]["reasons"])
            )
        finally:
            db.close()

    def test_evening_query_marks_all_sessions_completed(self):
        db = self.SessionLocal()
        try:
            evening_ist = datetime(2026, 12, 7, 18, 0, tzinfo=IST)
            decision = analyze_daily_decision(db, 4, now=evening_ist)

            self.assertEqual(decision["day_verdict"], "day_completed")
            self.assertEqual(decision["completed_hours_count"], 5)
            self.assertEqual(decision["remaining_hours_count"], 0)
            self.assertTrue(all(s["time_status"] == "completed" for s in decision["sessions"]))
            self.assertTrue(all(s["recommendation_level"] == "completed" for s in decision["sessions"]))
        finally:
            db.close()

    def test_exam_or_presentation_today_upgrades_safe_subject_and_competing_priorities(self):
        db = self.SessionLocal()
        try:
            db.add(
                AcademicEvent(
                    title="CCW Oral Presentation",
                    event_type="presentation",
                    event_date="2026-12-07",
                    priority=5,
                    completed=0,
                    student_id=4,
                    subject_id=self.ccw_id,
                )
            )
            db.add(
                AcademicGoal(
                    title="Finish AP Unit 5",
                    target_date="2026-12-09",
                    priority=4,
                    completed=0,
                    student_id=4,
                )
            )
            db.commit()

            morning_ist = datetime(2026, 12, 7, 7, 30, tzinfo=IST)
            decision = analyze_daily_decision(db, 4, now=morning_ist)

            self.assertEqual(len(decision["today_events"]), 1)
            ccw_s = decision["sessions"][2]
            self.assertEqual(ccw_s["recommendation_level"], "strongly_recommend_attending")
            self.assertTrue(any("CCW Oral Presentation" in r for r in ccw_s["reasons"]))
            self.assertEqual(len(decision["active_goals"]), 1)
        finally:
            db.close()

    def test_no_classes_on_weekend(self):
        db = self.SessionLocal()
        try:
            sunday_ist = datetime(2026, 12, 6, 9, 0, tzinfo=IST)
            decision = analyze_daily_decision(db, 4, now=sunday_ist)

            self.assertEqual(decision["weekday"], "Sunday")
            self.assertEqual(decision["day_verdict"], "no_classes")
            self.assertEqual(decision["sessions"], [])
        finally:
            db.close()

    def test_asia_kolkata_date_boundary_from_utc(self):
        db = self.SessionLocal()
        try:
            # 2026-12-06 20:00 UTC == 2026-12-07 01:30 IST (Monday)
            utc_late_sunday = datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc)
            decision = analyze_daily_decision(db, 4, now=utc_late_sunday)
            self.assertEqual(decision["date"], "2026-12-07")
            self.assertEqual(decision["weekday"], "Monday")
            self.assertEqual(decision["current_time_ist"], "01:30")
        finally:
            db.close()

    def test_intent_routing_and_assistant_fallback_without_ollama(self):
        self.assertTrue(is_decision_query("Can I bunk college today?"))
        self.assertTrue(is_decision_query("Is today important?"))
        self.assertTrue(is_decision_query("Should I attend all my classes today?"))
        self.assertTrue(is_decision_query("Which classes are important today?"))
        self.assertTrue(is_decision_query("Which classes are most important today?"))

        self.assertFalse(is_decision_query("What is Fermi energy?"))
        self.assertFalse(is_decision_query("What caused the French Revolution?"))
        self.assertFalse(is_decision_query("Explain drift velocity of electrons."))
        self.assertFalse(is_decision_query("Explain eigenvectors in Matrix Algebra."))

        with patch(
            "backend.api.assistant.explain_decision_with_llm",
            side_effect=requests.exceptions.ConnectionError("Ollama down"),
        ), patch(
            "decision_engine.daily_advisor.datetime"
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2026, 12, 7, 8, 0, tzinfo=IST)
            mock_dt.strptime.side_effect = datetime.strptime

            res = self.client.post(
                "/students/4/assistant/ask",
                json={"question": "Can I bunk college today?"},
            )

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["response_type"], "decision")
        self.assertTrue(body["grounded"])
        self.assertEqual(body["sources"], [])
        self.assertIsNotNone(body["decision"])
        self.assertIn("MAC Lab", body["answer"])

    def test_dashboard_daily_decision_endpoint(self):
        res = self.client.get("/students/4/dashboard/daily-decision")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["timezone"], "Asia/Kolkata")
        self.assertIn("day_verdict", body)
        self.assertIn("sessions", body)


if __name__ == "__main__":
    unittest.main()
