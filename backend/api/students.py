
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.dependencies.auth import get_current_student, verify_student_ownership
from backend.models import Student, AcademicGoal
from backend.student_profile import StudentProfile


router = APIRouter(prefix="/students", tags=["Students"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/")
def create_student(
    profile: StudentProfile,
    current_student: Student = Depends(get_current_student),
    db: Session = Depends(get_db)
):
    try:
        student = Student(
            name=profile.name,
            university=profile.university,
            course=profile.course,
            semester=profile.semester,
            academic_year=profile.academic_year,
            study_preferences=profile.study_preferences
        )

        for goal in profile.goals:
            student.academic_goals.append(
                AcademicGoal(
                    title=goal,
                    description=goal
                )
            )

        db.add(student)
        db.commit()
        db.refresh(student)

        return {
            "message": "Student profile created successfully",
            "student_id": student.id
        }

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Student profile creation failed"
        )


@router.get("/{student_id}")
def get_student(
    student_id: int,
    _owner: Student = Depends(verify_student_ownership),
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

    return {
        "id": student.id,
        "name": student.name,
        "university": student.university,
        "course": student.course,
        "semester": student.semester,
        "academic_year": student.academic_year,
        "study_preferences": student.study_preferences,
        "goals": [
            goal.description
            for goal in student.academic_goals
        ]
    }
