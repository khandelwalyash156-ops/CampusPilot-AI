from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from backend.dependencies.auth import get_current_student_and_session, get_db
from backend.models import Student
from backend.schemas.auth import (
    AuthenticatedStudentResponse,
    LoginRequest,
    RegisterRequest,
)
from backend.services.auth import (
    COOKIE_DOMAIN,
    COOKIE_SAMESITE,
    COOKIE_SECURE,
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    SESSION_TTL_DAYS,
    authenticate_student,
    create_student_session,
    hash_password,
    revoke_session,
)
from backend.services.rate_limit import make_rate_limit_dependency

router = APIRouter(prefix="/auth", tags=["Authentication"])
_login_rate_limit = make_rate_limit_dependency("auth_login", max_requests=10, window_seconds=60)
_register_rate_limit = make_rate_limit_dependency("auth_register", max_requests=5, window_seconds=60)


def _set_auth_cookies(response: Response, raw_token: str, csrf_token: str) -> None:
    max_age = SESSION_TTL_DAYS * 24 * 60 * 60
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite=COOKIE_SAMESITE,
        secure=COOKIE_SECURE,
        domain=COOKIE_DOMAIN,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite=COOKIE_SAMESITE,
        secure=COOKIE_SECURE,
        domain=COOKIE_DOMAIN,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", domain=COOKIE_DOMAIN)
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/", domain=COOKIE_DOMAIN)


def _build_student_response(student: Student, csrf_token: str | None) -> AuthenticatedStudentResponse:
    return AuthenticatedStudentResponse(
        id=student.id,
        name=student.name,
        email=student.email,
        university=student.university,
        course=student.course,
        semester=student.semester,
        academic_year=student.academic_year,
        study_preferences=student.study_preferences,
        csrf_token=csrf_token,
    )


@router.post(
    "/register",
    response_model=AuthenticatedStudentResponse,
    dependencies=[Depends(_register_rate_limit)],
)
def register_student(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    existing = (
        db.query(Student)
        .filter(Student.email == payload.email)
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists.",
        )

    student = Student(
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        university=payload.university,
        course=payload.course,
        semester=payload.semester,
        academic_year=payload.academic_year,
        study_preferences=payload.study_preferences,
        is_active=1,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(student)
    db.commit()
    db.refresh(student)

    raw_token, csrf_token, _ = create_student_session(db, student.id)
    _set_auth_cookies(response, raw_token, csrf_token)
    return _build_student_response(student, csrf_token)


@router.post(
    "/login",
    response_model=AuthenticatedStudentResponse,
    dependencies=[Depends(_login_rate_limit)],
)
def login_student(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    student = authenticate_student(db, payload.email, payload.password)
    if student is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    raw_token, csrf_token, _ = create_student_session(db, student.id)
    _set_auth_cookies(response, raw_token, csrf_token)
    return _build_student_response(student, csrf_token)


@router.post("/logout")
def logout_student(
    response: Response,
    auth_pair=Depends(get_current_student_and_session),
    db: Session = Depends(get_db),
):
    _, session = auth_pair
    session.revoked = 1
    db.commit()
    _clear_auth_cookies(response)
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=AuthenticatedStudentResponse)
def get_current_account(
    auth_pair=Depends(get_current_student_and_session),
):
    student, session = auth_pair
    return _build_student_response(student, session.csrf_token)
