"""Local-only interactive bootstrap to assign login credentials to legacy Student ID 4."""

import getpass
import sys
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import Student
from backend.services.auth import (
    hash_password,
    validate_email_format,
    validate_password_strength,
)

LEGACY_STUDENT_ID = 4


def claim_legacy_student(
    db: Session,
    student_id: int,
    email: str,
    password: str,
) -> Student:
    student = db.query(Student).filter(Student.id == student_id).first()
    if student is None:
        raise ValueError(f"Student ID {student_id} not found.")

    if student.email is not None or student.password_hash is not None:
        raise ValueError(
            f"Student ID {student_id} already has credentials configured and cannot be overwritten."
        )

    normalized_email = validate_email_format(email)
    duplicate = (
        db.query(Student)
        .filter(Student.email == normalized_email, Student.id != student_id)
        .first()
    )
    if duplicate is not None:
        raise ValueError("This email address is already assigned to another student account.")

    validate_password_strength(password)
    student.email = normalized_email
    student.password_hash = hash_password(password)
    student.is_active = 1
    if student.created_at is None:
        student.created_at = datetime.now(timezone.utc).isoformat()

    db.commit()
    db.refresh(student)
    return student


def main() -> int:
    db = SessionLocal()
    try:
        student = db.query(Student).filter(Student.id == LEGACY_STUDENT_ID).first()
        if student is None:
            print(f"Error: Student ID {LEGACY_STUDENT_ID} not found.", file=sys.stderr)
            return 1

        if student.email is not None or student.password_hash is not None:
            print(
                f"Error: Student ID {LEGACY_STUDENT_ID} ({student.name}) is already claimed.",
                file=sys.stderr,
            )
            return 1

        print(f"Configuring credentials for existing student: {student.name} (ID {student.id})")
        email = input("Enter email address: ").strip()
        password = getpass.getpass("Enter password (min 8 chars): ")
        confirm = getpass.getpass("Confirm password: ")

        if password != confirm:
            print("Error: Passwords do not match.", file=sys.stderr)
            return 1

        claimed = claim_legacy_student(db, LEGACY_STUDENT_ID, email, password)
        print(f"Credentials configured for Student ID {claimed.id} ({claimed.email}).")
        return 0
    except ValueError as exc:
        db.rollback()
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
