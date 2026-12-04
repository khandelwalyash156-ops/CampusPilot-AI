"""FastAPI dependencies for session authentication, CSRF protection, and student ownership."""

import hmac
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import Student
from backend.services.auth import SESSION_COOKIE_NAME, get_valid_session

_SAFE_HTTP_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_student_and_session(
    request: Request,
    db: Session = Depends(get_db),
):
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    session = get_valid_session(db, raw_token)
    if session is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please sign in.",
        )

    if request.method.upper() not in _SAFE_HTTP_METHODS:
        csrf_header = request.headers.get("X-CSRF-Token", "")
        if not csrf_header or not hmac.compare_digest(csrf_header, session.csrf_token):
            raise HTTPException(
                status_code=403,
                detail="Invalid or missing CSRF token.",
            )

    student = (
        db.query(Student)
        .filter(Student.id == session.student_id, Student.is_active == 1)
        .first()
    )
    if student is None:
        raise HTTPException(
            status_code=401,
            detail="Student account is inactive or unavailable.",
        )

    return student, session


def get_current_student(
    auth_pair=Depends(get_current_student_and_session),
) -> Student:
    student, _ = auth_pair
    return student


def verify_student_ownership(
    student_id: int,
    current_student: Student = Depends(get_current_student),
) -> Student:
    if current_student.id != student_id:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to access this student's records.",
        )
    return current_student
