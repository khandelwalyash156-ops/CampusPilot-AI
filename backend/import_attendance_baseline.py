"""Idempotent import for the December 4, 2026 university attendance baseline."""

from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import Attendance, Student, Subject

STUDENT_ID = 4
BASELINE_DATE = "2026-12-04"
DEFAULT_REQUIRED_PERCENTAGE = 75.0

BASELINE_ATTENDANCE = [
    ("Matrix Algebra and Calculus", 49, 34),
    ("Epistemology Lab", 46, 38),
    ("Applied Physics", 49, 42),
    ("Communication and Critical Writing", 23, 23),
    ("Introduction to Problem Solving", 33, 28),
    ("Indian Constitution", 6, 5),
    ("Engineering Graphics and Design", 31, 24),
]


def import_baseline(
    db: Session,
    student_id: int = STUDENT_ID,
    baseline_date: str = BASELINE_DATE,
    entries: list[tuple[str, int, int]] = BASELINE_ATTENDANCE,
    required_percentage: float = DEFAULT_REQUIRED_PERCENTAGE,
) -> dict[str, int]:
    student = db.query(Student).filter(Student.id == student_id).first()
    if student is None:
        raise ValueError(f"Student {student_id} not found.")

    subjects_by_name = {
        subject.name: subject
        for subject in db.query(Subject).filter(Subject.student_id == student_id).all()
    }

    missing = [name for name, _, _ in entries if name not in subjects_by_name]
    if missing:
        raise ValueError(f"Missing subjects for student {student_id}: {missing}")

    created = 0
    updated = 0
    unchanged = 0

    for subject_name, total_hours, attended_hours in entries:
        if attended_hours > total_hours:
            raise ValueError(
                f"Attended hours ({attended_hours}) exceed total hours ({total_hours}) for {subject_name}"
            )

        subject = subjects_by_name[subject_name]
        existing = (
            db.query(Attendance)
            .filter(
                Attendance.student_id == student_id,
                Attendance.subject_id == subject.id,
            )
            .first()
        )

        if existing is None:
            record = Attendance(
                student_id=student_id,
                subject_id=subject.id,
                total_classes=total_hours,
                attended_classes=attended_hours,
                baseline_total_hours=float(total_hours),
                baseline_attended_hours=float(attended_hours),
                baseline_date=baseline_date,
                required_percentage=required_percentage,
            )
            db.add(record)
            created += 1
        else:
            changed = (
                existing.baseline_total_hours != float(total_hours)
                or existing.baseline_attended_hours != float(attended_hours)
                or existing.baseline_date != baseline_date
                or existing.total_classes != total_hours
                or existing.attended_classes != attended_hours
            )
            if changed:
                existing.total_classes = total_hours
                existing.attended_classes = attended_hours
                existing.baseline_total_hours = float(total_hours)
                existing.baseline_attended_hours = float(attended_hours)
                existing.baseline_date = baseline_date
                if existing.required_percentage is None:
                    existing.required_percentage = required_percentage
                updated += 1
            else:
                unchanged += 1

    db.commit()
    return {"created": created, "updated": updated, "unchanged": unchanged}


def main() -> None:
    db = SessionLocal()
    try:
        result = import_baseline(db)
        print("ATTENDANCE BASELINE IMPORT COMPLETED")
        print(
            f"Created: {result['created']}, Updated: {result['updated']}, Unchanged: {result['unchanged']}"
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
