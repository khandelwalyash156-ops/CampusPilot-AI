
from backend.database import SessionLocal
from backend.models import Student, Subject, TimetableEntry


STUDENT_ID = 4

# Format:
# title, day, start, end, subject_code, entry_type, priority, location

SCHEDULE = [
    # MONDAY
    ("MAC Lab", "Monday", "08:45", "10:45", "MAC", "lab", 10, "302"),
    ("EL", "Monday", "11:00", "12:00", "EL", "lab", 8, "315A"),
    ("EL", "Monday", "12:50", "13:50", "EL", "lab", 8, "315A"),
    ("IPS Lab", "Monday", "13:50", "15:50", "IPS", "lab", 10, "216 A"),

    # TUESDAY
    ("IC", "Tuesday", "08:45", "09:45", "IC", "class", 5, "302"),
    ("IPS Theory", "Tuesday", "09:45", "10:45", "IPS", "class", 8, "302"),
    ("AP Theory", "Tuesday", "11:00", "12:00", "AP", "class", 8, "302"),
    ("CCW Theory", "Tuesday", "12:50", "13:50", "CCW", "class", 8, "302"),
    ("MAC Theory", "Tuesday", "13:50", "14:50", "MAC", "class", 8, "302"),
    ("Mentoring", "Tuesday", "14:50", "15:50", None, "activity", 5, "302"),

    # WEDNESDAY
    ("EL", "Wednesday", "08:45", "10:45", "EL", "lab", 8, "315A"),
    ("AP Lab", "Wednesday", "11:00", "12:00", "AP", "lab", 10, "302"),
    ("AP Lab", "Wednesday", "12:50", "13:50", "AP", "lab", 10, "302"),
    ("EGD Theory", "Wednesday", "13:50", "14:50", "EGD", "class", 8, "302"),
    ("Library", "Wednesday", "14:50", "15:50", None, "activity", 5, "302"),

    # THURSDAY
    ("AP Theory", "Thursday", "08:45", "09:45", "AP", "class", 8, "302"),
    ("IPS Theory", "Thursday", "09:45", "10:45", "IPS", "class", 8, "302"),
    ("IC", "Thursday", "11:00", "12:00", "IC", "class", 5, "302"),
    ("MAC Theory", "Thursday", "12:50", "13:50", "MAC", "class", 8, "302"),
    ("Experiential Learning", "Thursday", "13:50", "15:50", None, "activity", 5, "302"),

    # FRIDAY
    ("EGD Lab", "Friday", "08:45", "10:45", "EGD", "lab", 10, "302"),
    ("CCW Lab", "Friday", "11:00", "12:00", "CCW", "lab", 8, "302"),
    ("CCW Lab", "Friday", "12:50", "13:50", "CCW", "lab", 8, "302"),
    ("Experiential Learning", "Friday", "13:50", "15:50", None, "activity", 5, "302"),
]


def main():
    db = SessionLocal()

    try:
        student = db.query(Student).filter(
            Student.id == STUDENT_ID
        ).first()

        if student is None:
            raise ValueError("Student profile not found.")

        subjects = {
            subject.subject_code: subject
            for subject in db.query(Subject).filter(
                Subject.student_id == STUDENT_ID
            ).all()
        }

        # Validate all subject codes before making changes.
        for item in SCHEDULE:
            subject_code = item[4]

            if subject_code and subject_code not in subjects:
                raise ValueError(
                    f"Subject code {subject_code} is missing."
                )

        created = 0
        updated = 0
        unchanged = 0

        for item in SCHEDULE:
            (
                title, day, start, end,
                subject_code, entry_type, priority, location
            ) = item

            subject = subjects.get(subject_code)
            subject_id = subject.id if subject else None

            existing = db.query(TimetableEntry).filter(
                TimetableEntry.student_id == STUDENT_ID,
                TimetableEntry.day_of_week == day,
                TimetableEntry.start_time == start
            ).first()

            if existing:
                if existing.end_time != end:
                    raise ValueError(
                        f"Time conflict on {day} at {start}: "
                        f"{existing.title}"
                    )

                # Update the existing matching session.
                existing.title = title
                existing.subject_id = subject_id
                existing.entry_type = entry_type
                existing.priority = priority
                existing.location = location
                existing.notes = None

                updated += 1
                continue

            # Check for overlapping sessions.
            day_entries = db.query(TimetableEntry).filter(
                TimetableEntry.student_id == STUDENT_ID,
                TimetableEntry.day_of_week == day
            ).all()

            for other in day_entries:
                if start < other.end_time and end > other.start_time:
                    raise ValueError(
                        f"Overlap on {day}: {title} conflicts "
                        f"with {other.title}"
                    )

            entry = TimetableEntry(
                title=title,
                day_of_week=day,
                start_time=start,
                end_time=end,
                location=location,
                entry_type=entry_type,
                priority=priority,
                notes=None,
                student_id=STUDENT_ID,
                subject_id=subject_id
            )

            db.add(entry)
            created += 1

        db.commit()

        print("TIMETABLE IMPORT COMPLETED")
        print(f"Created: {created}")
        print(f"Updated: {updated}")
        print(f"Unchanged: {unchanged}")
        print(f"Total scheduled entries: {len(SCHEDULE)}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
