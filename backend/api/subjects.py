
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.dependencies.auth import verify_student_ownership
from backend.models import (
    Student,
    Subject,
    TimetableEntry,
    Attendance,
    AttendanceRecord
)
from backend.schemas.subject import SubjectCreate, SubjectResponse

router = APIRouter(
    prefix="/students/{student_id}/subjects",
    tags=["Subjects"],
    dependencies=[Depends(verify_student_ownership)],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/", response_model=SubjectResponse)
def create_subject(
    student_id: int,
    subject_data: SubjectCreate,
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
    existing_subject = db.query(Subject).filter(
        Subject.student_id == student_id,
        Subject.subject_code == subject_data.subject_code
    ).first()

    if existing_subject:
        raise HTTPException(
            status_code=409,
            detail="This subject is already registered"
        )
    subject = Subject(
        name=subject_data.name,
        subject_code=subject_data.subject_code,
        credits=subject_data.credits,
        priority=subject_data.priority,
        student_id=student_id
    )

    db.add(subject)
    db.commit()
    db.refresh(subject)

    return subject


@router.get("/", response_model=list[SubjectResponse])
def get_subjects(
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

    return db.query(Subject).filter(
        Subject.student_id == student_id
    ).all()


@router.get("/{subject_id}", response_model=SubjectResponse)
def get_subject(
    student_id: int,
    subject_id: int,
    db: Session = Depends(get_db)
):
    subject = db.query(Subject).filter(
        Subject.id == subject_id,
        Subject.student_id == student_id
    ).first()

    if subject is None:
        raise HTTPException(
            status_code=404,
            detail="Subject not found"
        )

    return subject
@router.delete("/{subject_id}")
def delete_subject(
    student_id: int,
    subject_id: int,
    db: Session = Depends(get_db)
):
    subject = db.query(Subject).filter(
        Subject.id == subject_id,
        Subject.student_id == student_id
    ).first()

    if subject is None:
        raise HTTPException(
            status_code=404,
            detail="Subject not found"
        )

    linked_timetable = db.query(TimetableEntry).filter(
        TimetableEntry.subject_id == subject_id
    ).first()

    linked_attendance = db.query(Attendance).filter(
        Attendance.subject_id == subject_id
    ).first()

    linked_records = db.query(AttendanceRecord).filter(
        AttendanceRecord.subject_id == subject_id
    ).first()

    if linked_timetable or linked_attendance or linked_records:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete subject because academic records are linked to it"
        )

    db.delete(subject)
    db.commit()

    return {"message": "Subject deleted successfully"}