from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.dependencies.auth import verify_student_ownership
from backend.models import (
    Student,
    Subject,
    Attendance,
    AttendanceRecord,
    TimetableEntry
)
from backend.schemas.attendance import (
    AttendanceBaselineUpdate,
    AttendanceCreate,
    AttendanceResponse,
    AttendanceRecordCreate,
    AttendanceRecordResponse,
    HourlyAttendanceMark,
)
from backend.services.attendance import (
    calculate_student_attendance_summary,
    expand_timetable_entry_hours,
)


router = APIRouter(
    prefix="/students/{student_id}/attendance",
    tags=["Attendance"],
    dependencies=[Depends(verify_student_ownership)],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _get_student_or_404(db: Session, student_id: int) -> Student:
    student = db.query(Student).filter(Student.id == student_id).first()
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


def _get_subject_or_404(db: Session, student_id: int, subject_id: int) -> Subject:
    subject = db.query(Subject).filter(
        Subject.id == subject_id,
        Subject.student_id == student_id
    ).first()
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found for this student")
    return subject


# Create aggregate / baseline attendance
@router.post("/", response_model=AttendanceResponse)
def create_attendance(
    student_id: int,
    attendance_data: AttendanceCreate,
    db: Session = Depends(get_db)
):
    _get_student_or_404(db, student_id)
    _get_subject_or_404(db, student_id, attendance_data.subject_id)

    if attendance_data.attended_classes > attendance_data.total_classes:
        raise HTTPException(
            status_code=400,
            detail="Attended classes cannot exceed total classes"
        )

    if attendance_data.baseline_attended_hours > attendance_data.baseline_total_hours:
        raise HTTPException(
            status_code=400,
            detail="Baseline attended hours cannot exceed baseline total hours"
        )

    existing = db.query(Attendance).filter(
        Attendance.student_id == student_id,
        Attendance.subject_id == attendance_data.subject_id
    ).first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="Attendance record already exists for this subject"
        )

    attendance = Attendance(
        student_id=student_id,
        subject_id=attendance_data.subject_id,
        total_classes=attendance_data.total_classes,
        attended_classes=attendance_data.attended_classes,
        baseline_total_hours=attendance_data.baseline_total_hours,
        baseline_attended_hours=attendance_data.baseline_attended_hours,
        baseline_date=attendance_data.baseline_date,
        required_percentage=attendance_data.required_percentage
    )

    db.add(attendance)
    db.commit()
    db.refresh(attendance)

    return attendance


# Upsert / configure baseline and required percentage for a subject
@router.put("/subjects/{subject_id}", response_model=AttendanceResponse)
def upsert_subject_attendance_settings(
    student_id: int,
    subject_id: int,
    payload: AttendanceBaselineUpdate,
    db: Session = Depends(get_db)
):
    _get_student_or_404(db, student_id)
    _get_subject_or_404(db, student_id, subject_id)

    attendance = db.query(Attendance).filter(
        Attendance.student_id == student_id,
        Attendance.subject_id == subject_id
    ).first()

    if attendance is None:
        baseline_total = payload.baseline_total_hours or 0.0
        baseline_attended = payload.baseline_attended_hours or 0.0
        if baseline_attended > baseline_total:
            raise HTTPException(
                status_code=400,
                detail="Baseline attended hours cannot exceed baseline total hours"
            )
        attendance = Attendance(
            student_id=student_id,
            subject_id=subject_id,
            total_classes=int(round(baseline_total)),
            attended_classes=int(round(baseline_attended)),
            baseline_total_hours=baseline_total,
            baseline_attended_hours=baseline_attended,
            baseline_date=payload.baseline_date,
            required_percentage=(
                payload.required_percentage
                if payload.required_percentage is not None
                else 75.0
            ),
        )
        db.add(attendance)
    else:
        new_total = (
            payload.baseline_total_hours
            if payload.baseline_total_hours is not None
            else attendance.baseline_total_hours
        )
        new_attended = (
            payload.baseline_attended_hours
            if payload.baseline_attended_hours is not None
            else attendance.baseline_attended_hours
        )
        if new_attended > new_total:
            raise HTTPException(
                status_code=400,
                detail="Baseline attended hours cannot exceed baseline total hours"
            )
        attendance.baseline_total_hours = new_total
        attendance.baseline_attended_hours = new_attended
        if payload.baseline_date is not None:
            attendance.baseline_date = payload.baseline_date
        if payload.required_percentage is not None:
            attendance.required_percentage = payload.required_percentage

    db.commit()
    db.refresh(attendance)
    return attendance


# Get aggregate attendance
@router.get("/", response_model=list[AttendanceResponse])
def get_attendance(
    student_id: int,
    db: Session = Depends(get_db)
):
    _get_student_or_404(db, student_id)

    return db.query(Attendance).filter(
        Attendance.student_id == student_id
    ).all()


# Create individual session attendance
@router.post(
    "/records",
    response_model=AttendanceRecordResponse
)
def create_attendance_record(
    student_id: int,
    record_data: AttendanceRecordCreate,
    db: Session = Depends(get_db)
):
    class_date = date.fromisoformat(record_data.class_date)

    if class_date > date.today():
        raise HTTPException(
            status_code=400,
            detail="Cannot record attendance for a future session"
        )

    _get_student_or_404(db, student_id)
    _get_subject_or_404(db, student_id, record_data.subject_id)

    setting = db.query(Attendance).filter(
        Attendance.student_id == student_id,
        Attendance.subject_id == record_data.subject_id
    ).first()

    if setting and setting.baseline_date and record_data.class_date <= setting.baseline_date:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot record attendance on or before baseline date ({setting.baseline_date})"
        )

    if record_data.timetable_entry_id is not None:
        timetable_entry = db.query(TimetableEntry).filter(
            TimetableEntry.id == record_data.timetable_entry_id,
            TimetableEntry.student_id == student_id
        ).first()

        if timetable_entry is None:
            raise HTTPException(
                status_code=404,
                detail="Timetable entry not found"
            )

        if timetable_entry.subject_id != record_data.subject_id:
            raise HTTPException(
                status_code=400,
                detail="Timetable entry does not belong to this subject"
            )

        if timetable_entry.day_of_week != class_date.strftime("%A"):
            raise HTTPException(
                status_code=400,
                detail="Timetable entry does not match the selected date"
            )

        slots = expand_timetable_entry_hours(timetable_entry)
        slot_by_index = {slot["hour_index"]: slot for slot in slots}
        if record_data.hour_index not in slot_by_index:
            raise HTTPException(
                status_code=400,
                detail=f"hour_index must be between 1 and {len(slots)} for this timetable entry"
            )

        expected_hours = slot_by_index[record_data.hour_index]["scheduled_hours"]
        if abs(record_data.scheduled_hours - expected_hours) > 0.001:
            raise HTTPException(
                status_code=400,
                detail=f"Scheduled hours must be {expected_hours}"
            )

    if record_data.timetable_entry_id is not None:
        existing = db.query(AttendanceRecord).filter(
            AttendanceRecord.student_id == student_id,
            AttendanceRecord.timetable_entry_id == record_data.timetable_entry_id,
            AttendanceRecord.class_date == record_data.class_date,
            AttendanceRecord.hour_index == record_data.hour_index,
        ).first()
    else:
        existing = db.query(AttendanceRecord).filter(
            AttendanceRecord.student_id == student_id,
            AttendanceRecord.subject_id == record_data.subject_id,
            AttendanceRecord.class_date == record_data.class_date,
            AttendanceRecord.hour_index == record_data.hour_index,
            AttendanceRecord.timetable_entry_id.is_(None),
        ).first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="Attendance has already been recorded for this session hour"
        )

    attendance_record = AttendanceRecord(
        student_id=student_id,
        subject_id=record_data.subject_id,
        timetable_entry_id=record_data.timetable_entry_id,
        class_date=record_data.class_date,
        hour_index=record_data.hour_index,
        scheduled_hours=record_data.scheduled_hours,
        status=record_data.status,
        notes=record_data.notes
    )

    db.add(attendance_record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Attendance has already been recorded for this session hour"
        )
    db.refresh(attendance_record)

    return attendance_record


# Get individual attendance records
@router.get(
    "/records",
    response_model=list[AttendanceRecordResponse]
)
def get_attendance_records(
    student_id: int,
    db: Session = Depends(get_db)
):
    _get_student_or_404(db, student_id)

    return db.query(AttendanceRecord).filter(
        AttendanceRecord.student_id == student_id
    ).order_by(
        AttendanceRecord.class_date,
        AttendanceRecord.hour_index
    ).all()


# Calculate subject-wise attendance summary (shared with dashboard)
@router.get("/summary")
def get_attendance_summary(
    student_id: int,
    db: Session = Depends(get_db)
):
    _get_student_or_404(db, student_id)
    return calculate_student_attendance_summary(db, student_id)


# Get daily hourly attendance based on timetable
@router.get("/daily")
def get_daily_attendance(
    student_id: int,
    class_date: date,
    db: Session = Depends(get_db)
):
    _get_student_or_404(db, student_id)

    day_name = class_date.strftime("%A")
    class_date_str = class_date.isoformat()
    is_future_date = class_date > date.today()

    timetable_entries = db.query(TimetableEntry).filter(
        TimetableEntry.student_id == student_id,
        TimetableEntry.day_of_week == day_name,
        TimetableEntry.subject_id.isnot(None)
    ).order_by(
        TimetableEntry.start_time
    ).all()

    subjects = {
        s.id: s
        for s in db.query(Subject).filter(Subject.student_id == student_id).all()
    }
    settings_by_subject = {
        a.subject_id: a
        for a in db.query(Attendance).filter(Attendance.student_id == student_id).all()
    }
    day_records = db.query(AttendanceRecord).filter(
        AttendanceRecord.student_id == student_id,
        AttendanceRecord.class_date == class_date_str,
        AttendanceRecord.timetable_entry_id.isnot(None)
    ).all()
    records_by_key = {
        (r.timetable_entry_id, r.hour_index): r
        for r in day_records
    }

    daily_sessions = []

    for entry in timetable_entries:
        subject = subjects.get(entry.subject_id)
        setting = settings_by_subject.get(entry.subject_id)
        baseline_date = setting.baseline_date if setting else None
        is_locked_by_baseline = bool(baseline_date and class_date_str <= baseline_date)

        slots = expand_timetable_entry_hours(entry)
        total_slots = len(slots)

        for slot in slots:
            hour_index = slot["hour_index"]
            record = records_by_key.get((entry.id, hour_index))
            status = record.status if record else "not_marked"

            daily_sessions.append({
                "timetable_entry_id": entry.id,
                "hour_index": hour_index,
                "total_entry_hours": slot["total_entry_hours"],
                "is_lab_split": total_slots > 1,
                "subject_id": entry.subject_id,
                "subject_name": subject.name if subject else None,
                "subject_code": subject.subject_code if subject else None,
                "title": entry.title,
                "entry_type": entry.entry_type,
                "location": entry.location,
                "date": class_date_str,
                "start_time": slot["start_time"],
                "end_time": slot["end_time"],
                "scheduled_hours": slot["scheduled_hours"],
                "attendance_status": status,
                "record_id": record.id if record else None,
                "notes": record.notes if record else None,
                "baseline_date": baseline_date,
                "is_locked_by_baseline": is_locked_by_baseline,
                "is_future_date": is_future_date,
            })

    recorded_count = sum(1 for s in daily_sessions if s["record_id"] is not None)
    not_marked_count = sum(1 for s in daily_sessions if s["attendance_status"] == "not_marked")

    return {
        "student_id": student_id,
        "date": class_date_str,
        "day": day_name,
        "is_future_date": is_future_date,
        "total_sessions": len(daily_sessions),
        "recorded_sessions": recorded_count,
        "not_marked_sessions": not_marked_count,
        "pending_sessions": not_marked_count,
        "sessions": daily_sessions
    }


# Idempotent hourly mark / unmark endpoint (supports present, absent, not_marked)
@router.put("/daily/mark")
def mark_daily_hourly_attendance(
    student_id: int,
    payload: HourlyAttendanceMark,
    db: Session = Depends(get_db)
):
    _get_student_or_404(db, student_id)

    class_date = date.fromisoformat(payload.class_date)
    if class_date > date.today():
        raise HTTPException(
            status_code=400,
            detail="Cannot record attendance for a future session"
        )

    timetable_entry = db.query(TimetableEntry).filter(
        TimetableEntry.id == payload.timetable_entry_id,
        TimetableEntry.student_id == student_id
    ).first()

    if timetable_entry is None:
        raise HTTPException(status_code=404, detail="Timetable entry not found")

    if timetable_entry.subject_id is None:
        raise HTTPException(
            status_code=400,
            detail="Timetable entry is not linked to an academic subject"
        )

    if timetable_entry.day_of_week != class_date.strftime("%A"):
        raise HTTPException(
            status_code=400,
            detail="Timetable entry does not match the selected date"
        )

    setting = db.query(Attendance).filter(
        Attendance.student_id == student_id,
        Attendance.subject_id == timetable_entry.subject_id
    ).first()

    if setting and setting.baseline_date and payload.class_date <= setting.baseline_date:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot modify attendance on or before baseline date ({setting.baseline_date})"
        )

    slots = expand_timetable_entry_hours(timetable_entry)
    slot_by_index = {slot["hour_index"]: slot for slot in slots}
    if payload.hour_index not in slot_by_index:
        raise HTTPException(
            status_code=400,
            detail=f"hour_index must be between 1 and {len(slots)} for this timetable entry"
        )

    slot = slot_by_index[payload.hour_index]
    existing = db.query(AttendanceRecord).filter(
        AttendanceRecord.student_id == student_id,
        AttendanceRecord.timetable_entry_id == payload.timetable_entry_id,
        AttendanceRecord.class_date == payload.class_date,
        AttendanceRecord.hour_index == payload.hour_index,
    ).first()

    if payload.status == "not_marked":
        if existing is not None:
            db.delete(existing)
            db.commit()
        return {
            "status": "not_marked",
            "timetable_entry_id": payload.timetable_entry_id,
            "class_date": payload.class_date,
            "hour_index": payload.hour_index,
            "record": None,
        }

    if existing is not None:
        existing.status = payload.status
        existing.notes = payload.notes
        existing.scheduled_hours = slot["scheduled_hours"]
        db.commit()
        db.refresh(existing)
        record = existing
    else:
        record = AttendanceRecord(
            student_id=student_id,
            subject_id=timetable_entry.subject_id,
            timetable_entry_id=payload.timetable_entry_id,
            class_date=payload.class_date,
            hour_index=payload.hour_index,
            scheduled_hours=slot["scheduled_hours"],
            status=payload.status,
            notes=payload.notes,
        )
        db.add(record)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            record = db.query(AttendanceRecord).filter(
                AttendanceRecord.student_id == student_id,
                AttendanceRecord.timetable_entry_id == payload.timetable_entry_id,
                AttendanceRecord.class_date == payload.class_date,
                AttendanceRecord.hour_index == payload.hour_index,
            ).first()
            if record is None:
                raise
            record.status = payload.status
            record.notes = payload.notes
            db.commit()
        db.refresh(record)

    return {
        "status": record.status,
        "timetable_entry_id": record.timetable_entry_id,
        "class_date": record.class_date,
        "hour_index": record.hour_index,
        "record": AttendanceRecordResponse.model_validate(record),
    }


# Update an existing attendance record
@router.put("/records/{record_id}", response_model=AttendanceRecordResponse)
def update_attendance_record(
    student_id: int,
    record_id: int,
    record_data: AttendanceRecordCreate,
    db: Session = Depends(get_db)
):
    record = db.query(AttendanceRecord).filter(
        AttendanceRecord.id == record_id,
        AttendanceRecord.student_id == student_id
    ).first()

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Attendance record not found"
        )

    if record.subject_id != record_data.subject_id:
        raise HTTPException(
            status_code=400,
            detail="Cannot change the subject of an existing record"
        )

    if record.timetable_entry_id != record_data.timetable_entry_id:
        raise HTTPException(
            status_code=400,
            detail="Cannot change the timetable entry"
        )

    if record.class_date != record_data.class_date:
        raise HTTPException(
            status_code=400,
            detail="Cannot change the class date"
        )

    if record.hour_index != record_data.hour_index:
        raise HTTPException(
            status_code=400,
            detail="Cannot change the hour index"
        )

    if abs(record.scheduled_hours - record_data.scheduled_hours) > 0.001:
        raise HTTPException(
            status_code=400,
            detail="Cannot change the scheduled hours"
        )

    record.status = record_data.status
    record.notes = record_data.notes

    db.commit()
    db.refresh(record)

    return record


# Delete / undo an existing attendance record (reverts to not_marked)
@router.delete("/records/{record_id}")
def delete_attendance_record(
    student_id: int,
    record_id: int,
    db: Session = Depends(get_db)
):
    record = db.query(AttendanceRecord).filter(
        AttendanceRecord.id == record_id,
        AttendanceRecord.student_id == student_id
    ).first()

    if record is None:
        raise HTTPException(status_code=404, detail="Attendance record not found")

    db.delete(record)
    db.commit()

    return {"message": "Attendance record removed", "record_id": record_id}
