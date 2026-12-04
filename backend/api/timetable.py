
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.dependencies.auth import verify_student_ownership
from backend.models import Student, Subject, TimetableEntry
from backend.schemas.timetable import (
    TimetableCreate,
    TimetableResponse
)

router = APIRouter(
    prefix="/students/{student_id}/timetable",
    tags=["Timetable"],
    dependencies=[Depends(verify_student_ownership)],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()



@router.post("/", response_model=TimetableResponse)
def create_timetable_entry(
    student_id: int,
    entry_data: TimetableCreate,
    db: Session = Depends(get_db)
):
    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    if entry_data.subject_id is not None:
        subject = db.query(Subject).filter(
            Subject.id == entry_data.subject_id,
            Subject.student_id == student_id
        ).first()

        if subject is None:
            raise HTTPException(
                status_code=404,
                detail="Subject not found for this student"
            )

    existing_entry = db.query(TimetableEntry).filter(
        TimetableEntry.student_id == student_id,
        TimetableEntry.day_of_week == entry_data.day_of_week,
        TimetableEntry.start_time == entry_data.start_time,
        TimetableEntry.end_time == entry_data.end_time
    ).first()

    
    if existing_entry:
        raise HTTPException(
            status_code=409,
            detail="A timetable entry already exists for this time slot"
        )

    existing_entries = db.query(TimetableEntry).filter(
        TimetableEntry.student_id == student_id,
        TimetableEntry.day_of_week == entry_data.day_of_week
    ).all()

    new_start = entry_data.start_time
    new_end = entry_data.end_time

    for existing in existing_entries:
        if (
            new_start < existing.end_time
            and new_end > existing.start_time
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Time conflict with existing entry: {existing.title}"
            )

    


    entry = TimetableEntry(
        title=entry_data.title,
        day_of_week=entry_data.day_of_week,
        start_time=entry_data.start_time,
        end_time=entry_data.end_time,
        location=entry_data.location,
        entry_type=entry_data.entry_type,
        priority=entry_data.priority,
        notes=entry_data.notes,
        student_id=student_id,
        subject_id=entry_data.subject_id
    )

    db.add(entry)
    db.commit()
    db.refresh(entry)

    return entry


@router.get("/", response_model=list[TimetableResponse])
def get_timetable(
    student_id: int,
    db: Session = Depends(get_db)
):
    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    return db.query(TimetableEntry).filter(
        TimetableEntry.student_id == student_id
    ).order_by(
        TimetableEntry.day_of_week,
        TimetableEntry.start_time
    ).all()


@router.get("/{entry_id}", response_model=TimetableResponse)
def get_timetable_entry(
    student_id: int,
    entry_id: int,
    db: Session = Depends(get_db)
):
    entry = db.query(TimetableEntry).filter(
        TimetableEntry.id == entry_id,
        TimetableEntry.student_id == student_id
    ).first()

    if entry is None:
        raise HTTPException(
            status_code=404,
            detail="Timetable entry not found"
        )

    return entry
