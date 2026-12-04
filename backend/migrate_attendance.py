"""Transactional, idempotent SQLite migration for attendance baseline and hourly tracking."""

import sqlite3
from pathlib import Path

from backend.database import DATABASE_PATH


def get_table_columns(cursor: sqlite3.Cursor, table_name: str) -> set[str]:
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row[1] for row in cursor.fetchall()}


def migrate(db_path: Path = DATABASE_PATH) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        attendance_cols = get_table_columns(cursor, "attendance")
        if "baseline_total_hours" not in attendance_cols:
            cursor.execute(
                "ALTER TABLE attendance ADD COLUMN baseline_total_hours FLOAT NOT NULL DEFAULT 0.0"
            )
        if "baseline_attended_hours" not in attendance_cols:
            cursor.execute(
                "ALTER TABLE attendance ADD COLUMN baseline_attended_hours FLOAT NOT NULL DEFAULT 0.0"
            )
        if "baseline_date" not in attendance_cols:
            cursor.execute(
                "ALTER TABLE attendance ADD COLUMN baseline_date VARCHAR"
            )

        record_cols = get_table_columns(cursor, "attendance_records")
        if "hour_index" not in record_cols:
            cursor.execute(
                "ALTER TABLE attendance_records ADD COLUMN hour_index INTEGER NOT NULL DEFAULT 1"
            )

        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_student_subject
            ON attendance (student_id, subject_id)
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_record_timetable_hour
            ON attendance_records (student_id, timetable_entry_id, class_date, hour_index)
            WHERE timetable_entry_id IS NOT NULL
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_record_manual_hour
            ON attendance_records (student_id, subject_id, class_date, hour_index)
            WHERE timetable_entry_id IS NULL
            """
        )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
    print("Attendance schema migration completed successfully.")
