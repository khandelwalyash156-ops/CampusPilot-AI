"""Shared attendance calculation and hourly timetable slot helpers."""

from datetime import datetime, timedelta
from sqlalchemy.orm import Session

from backend.models import Attendance, AttendanceRecord, Subject, TimetableEntry


def expand_timetable_entry_hours(entry: TimetableEntry) -> list[dict]:
    """Split a TimetableEntry into individual 1-hour slots (e.g. 2-hour labs become 2 slots)."""
    start = datetime.strptime(entry.start_time, "%H:%M")
    end = datetime.strptime(entry.end_time, "%H:%M")
    total_hours = (end - start).total_seconds() / 3600

    if total_hours <= 0:
        return []

    if total_hours <= 1.0 + 1e-6:
        return [
            {
                "hour_index": 1,
                "start_time": entry.start_time,
                "end_time": entry.end_time,
                "scheduled_hours": round(total_hours, 2),
                "total_entry_hours": round(total_hours, 2),
            }
        ]

    slots = []
    full_hours = int(total_hours + 1e-6)
    remainder = total_hours - full_hours

    for idx in range(full_hours):
        slot_start = start + timedelta(hours=idx)
        slot_end = start + timedelta(hours=idx + 1)
        slots.append(
            {
                "hour_index": idx + 1,
                "start_time": slot_start.strftime("%H:%M"),
                "end_time": slot_end.strftime("%H:%M"),
                "scheduled_hours": 1.0,
                "total_entry_hours": round(total_hours, 2),
            }
        )

    if remainder > 0.01:
        slot_start = start + timedelta(hours=full_hours)
        slots.append(
            {
                "hour_index": full_hours + 1,
                "start_time": slot_start.strftime("%H:%M"),
                "end_time": entry.end_time,
                "scheduled_hours": round(remainder, 2),
                "total_entry_hours": round(total_hours, 2),
            }
        )

    return slots


def calculate_student_attendance_summary(db: Session, student_id: int) -> list[dict]:
    """Compute subject-wise attendance combining baseline totals and post-baseline records."""
    subjects = (
        db.query(Subject)
        .filter(Subject.student_id == student_id)
        .order_by(Subject.id.asc())
        .all()
    )

    records = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.student_id == student_id)
        .all()
    )

    settings = (
        db.query(Attendance)
        .filter(Attendance.student_id == student_id)
        .all()
    )

    records_by_subject: dict[int, list[AttendanceRecord]] = {}
    for record in records:
        records_by_subject.setdefault(record.subject_id, []).append(record)

    settings_by_subject = {setting.subject_id: setting for setting in settings}

    summaries = []
    for subject in subjects:
        subject_records = records_by_subject.get(subject.id, [])
        setting = settings_by_subject.get(subject.id)

        baseline_total = float(setting.baseline_total_hours or 0.0) if setting else 0.0
        baseline_attended = float(setting.baseline_attended_hours or 0.0) if setting else 0.0
        baseline_date = setting.baseline_date if setting else None
        required_percentage = (
            float(setting.required_percentage)
            if setting and setting.required_percentage is not None
            else 75.0
        )

        # Exclude records on or before baseline_date to prevent double-counting.
        post_baseline_records = [
            record
            for record in subject_records
            if baseline_date is None or record.class_date > baseline_date
        ]

        tracked_total = sum(record.scheduled_hours for record in post_baseline_records)
        tracked_attended = sum(
            record.scheduled_hours
            for record in post_baseline_records
            if record.status.lower() == "present"
        )

        total_hours = baseline_total + tracked_total
        attended_hours = baseline_attended + tracked_attended
        absent_hours = max(0.0, total_hours - attended_hours)

        percentage = (attended_hours / total_hours) * 100 if total_hours > 0 else 0.0

        if total_hours == 0:
            status = "not_recorded"
        elif percentage < required_percentage:
            status = "below_required"
        else:
            status = "safe"

        summaries.append(
            {
                "subject_id": subject.id,
                "subject_name": subject.name,
                "subject_code": subject.subject_code,
                "baseline_total_hours": round(baseline_total, 2),
                "baseline_attended_hours": round(baseline_attended, 2),
                "baseline_date": baseline_date,
                "tracked_total_hours": round(tracked_total, 2),
                "tracked_attended_hours": round(tracked_attended, 2),
                "total_hours": round(total_hours, 2),
                "attended_hours": round(attended_hours, 2),
                "absent_hours": round(absent_hours, 2),
                "attendance_percentage": round(percentage, 2),
                "required_percentage": required_percentage,
                "below_required": total_hours > 0 and percentage < required_percentage,
                "attendance_status": status,
                "status": status,
            }
        )

    return summaries
