
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.dependencies.auth import verify_student_ownership
from backend.models import Student, Subject, AcademicEvent
from backend.schemas.event import (
    AcademicEventCreate,
    AcademicEventResponse,
    AcademicEventUpdate,
    AcademicEventCompletion
)
router = APIRouter(
    prefix="/students/{student_id}/events",
    tags=["Academic Events"],
    dependencies=[Depends(verify_student_ownership)],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/", response_model=AcademicEventResponse)
def create_event(
    student_id: int,
    event_data: AcademicEventCreate,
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

    if event_data.subject_id is not None:
        subject = db.query(Subject).filter(
            Subject.id == event_data.subject_id,
            Subject.student_id == student_id
        ).first()

        if subject is None:
            raise HTTPException(
                status_code=404,
                detail="Subject not found for this student"
            )
    existing_event = db.query(AcademicEvent).filter(
        AcademicEvent.student_id == student_id,
        AcademicEvent.title == event_data.title,
        AcademicEvent.event_date == event_data.event_date,
        AcademicEvent.start_time == event_data.start_time
    ).first()

    if existing_event:
        raise HTTPException(
            status_code=409,
            detail="This academic event already exists"
        )
    event = AcademicEvent(
        title=event_data.title,
        description=event_data.description,
        event_type=event_data.event_type,
        event_date=event_data.event_date,
        start_time=event_data.start_time,
        end_time=event_data.end_time,
        location=event_data.location,
        priority=event_data.priority,
        student_id=student_id,
        subject_id=event_data.subject_id
    )

    db.add(event)
    db.commit()
    db.refresh(event)

    return event


@router.get("/", response_model=list[AcademicEventResponse])
def get_events(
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

    return db.query(AcademicEvent).filter(
        AcademicEvent.student_id == student_id
    ).order_by(
        AcademicEvent.event_date,
        AcademicEvent.start_time
    ).all()


@router.get("/{event_id}", response_model=AcademicEventResponse)
def get_event(
    student_id: int,
    event_id: int,
    db: Session = Depends(get_db)
):
    event = db.query(AcademicEvent).filter(
        AcademicEvent.id == event_id,
        AcademicEvent.student_id == student_id
    ).first()

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Academic event not found"
        )

    return event

@router.delete("/{event_id}")
def delete_event(
    student_id: int,
    event_id: int,
    db: Session = Depends(get_db)
):
    event = db.query(AcademicEvent).filter(
        AcademicEvent.id == event_id,
        AcademicEvent.student_id == student_id
    ).first()

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Academic event not found"
        )

    db.delete(event)
    db.commit()

    return {
        "message": "Academic event deleted successfully",
        "event_id": event_id
    }

@router.put("/{event_id}", response_model=AcademicEventResponse)
def update_event(
    student_id: int,
    event_id: int,
    event_data: AcademicEventUpdate,
    db: Session = Depends(get_db)
):
    event = db.query(AcademicEvent).filter(
        AcademicEvent.id == event_id,
        AcademicEvent.student_id == student_id
    ).first()

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Academic event not found"
        )

    if event_data.subject_id is not None:
        subject = db.query(Subject).filter(
            Subject.id == event_data.subject_id,
            Subject.student_id == student_id
        ).first()

        if subject is None:
            raise HTTPException(
                status_code=404,
                detail="Subject not found for this student"
            )

    for field, value in event_data.model_dump().items():
        setattr(event, field, value)

    db.commit()
    db.refresh(event)

    return event

@router.patch("/{event_id}/completion", response_model=AcademicEventResponse)
def update_event_completion(
    student_id: int,
    event_id: int,
    completion_data: AcademicEventCompletion,
    db: Session = Depends(get_db)
):
    event = db.query(AcademicEvent).filter(
        AcademicEvent.id == event_id,
        AcademicEvent.student_id == student_id
    ).first()

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Academic event not found"
        )

    event.completed = int(completion_data.completed)

    db.commit()
    db.refresh(event)

    return event
