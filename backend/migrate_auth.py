"""Transactional, idempotent SQLite migration for student authentication and sessions."""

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

        student_cols = get_table_columns(cursor, "students")
        if "email" not in student_cols:
            cursor.execute("ALTER TABLE students ADD COLUMN email VARCHAR")
        if "password_hash" not in student_cols:
            cursor.execute("ALTER TABLE students ADD COLUMN password_hash VARCHAR")
        if "is_active" not in student_cols:
            cursor.execute(
                "ALTER TABLE students ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1"
            )
        if "created_at" not in student_cols:
            cursor.execute("ALTER TABLE students ADD COLUMN created_at VARCHAR")

        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_students_email
            ON students (lower(email))
            WHERE email IS NOT NULL
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS student_sessions (
                id INTEGER NOT NULL PRIMARY KEY,
                student_id INTEGER NOT NULL REFERENCES students (id) ON DELETE CASCADE,
                token_hash VARCHAR NOT NULL UNIQUE,
                csrf_token VARCHAR NOT NULL,
                created_at VARCHAR NOT NULL,
                expires_at VARCHAR NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_student_sessions_student_id
            ON student_sessions (student_id)
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS ix_student_sessions_token_hash
            ON student_sessions (token_hash)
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
    print("Authentication schema migration completed successfully.")
