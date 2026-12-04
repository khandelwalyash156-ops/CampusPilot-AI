
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.dependencies.auth import verify_student_ownership
from backend.models import Student, AcademicGoal
from backend.schemas.goal import (
    AcademicGoalCreate,
    AcademicGoalUpdate,
    AcademicGoalCompletion,
    AcademicGoalResponse
)

router = APIRouter(
    prefix="/students/{student_id}/goals",
    tags=["Academic Goals"],
    dependencies=[Depends(verify_student_ownership)],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/", response_model=AcademicGoalResponse)
def create_goal(
    student_id: int,
    goal_data: AcademicGoalCreate,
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

    existing_goal = db.query(AcademicGoal).filter(
        AcademicGoal.student_id == student_id,
        AcademicGoal.title == goal_data.title
    ).first()

    if existing_goal:
        raise HTTPException(
            status_code=409,
            detail="This academic goal already exists"
        )

    goal = AcademicGoal(
        title=goal_data.title,
        description=goal_data.description,
        target_date=goal_data.target_date,
        priority=goal_data.priority,
        student_id=student_id
    )

    db.add(goal)
    db.commit()
    db.refresh(goal)

    return goal


@router.get("/", response_model=list[AcademicGoalResponse])
def get_goals(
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

    return db.query(AcademicGoal).filter(
        AcademicGoal.student_id == student_id
    ).order_by(
        AcademicGoal.priority.desc(),
        AcademicGoal.target_date
    ).all()


@router.get("/{goal_id}", response_model=AcademicGoalResponse)
def get_goal(
    student_id: int,
    goal_id: int,
    db: Session = Depends(get_db)
):
    goal = db.query(AcademicGoal).filter(
        AcademicGoal.id == goal_id,
        AcademicGoal.student_id == student_id
    ).first()

    if goal is None:
        raise HTTPException(
            status_code=404,
            detail="Academic goal not found"
        )

    return goal


@router.put("/{goal_id}", response_model=AcademicGoalResponse)
def update_goal(
    student_id: int,
    goal_id: int,
    goal_data: AcademicGoalUpdate,
    db: Session = Depends(get_db)
):
    goal = db.query(AcademicGoal).filter(
        AcademicGoal.id == goal_id,
        AcademicGoal.student_id == student_id
    ).first()

    if goal is None:
        raise HTTPException(
            status_code=404,
            detail="Academic goal not found"
        )

    duplicate_goal = db.query(AcademicGoal).filter(
        AcademicGoal.student_id == student_id,
        AcademicGoal.title == goal_data.title,
        AcademicGoal.id != goal_id
    ).first()

    if duplicate_goal:
        raise HTTPException(
            status_code=409,
            detail="Another goal with this title already exists"
        )

    for field, value in goal_data.model_dump().items():
        setattr(goal, field, value)

    db.commit()
    db.refresh(goal)

    return goal


@router.patch("/{goal_id}/completion", response_model=AcademicGoalResponse)
def update_goal_completion(
    student_id: int,
    goal_id: int,
    completion_data: AcademicGoalCompletion,
    db: Session = Depends(get_db)
):
    goal = db.query(AcademicGoal).filter(
        AcademicGoal.id == goal_id,
        AcademicGoal.student_id == student_id
    ).first()

    if goal is None:
        raise HTTPException(
            status_code=404,
            detail="Academic goal not found"
        )

    goal.completed = int(completion_data.completed)

    db.commit()
    db.refresh(goal)

    return goal


@router.delete("/{goal_id}")
def delete_goal(
    student_id: int,
    goal_id: int,
    db: Session = Depends(get_db)
):
    goal = db.query(AcademicGoal).filter(
        AcademicGoal.id == goal_id,
        AcademicGoal.student_id == student_id
    ).first()

    if goal is None:
        raise HTTPException(
            status_code=404,
            detail="Academic goal not found"
        )

    db.delete(goal)
    db.commit()

    return {
        "message": "Academic goal deleted successfully",
        "goal_id": goal_id
    }
