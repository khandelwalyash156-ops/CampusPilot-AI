"""Authentication, scrypt password hashing, and opaque server-side session helpers."""

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from backend.models import Student, StudentSession

SESSION_COOKIE_NAME = "campuspilot_session"
CSRF_COOKIE_NAME = "campuspilot_csrf"
SESSION_TTL_DAYS = int(os.getenv("CAMPUSPILOT_SESSION_TTL_DAYS", "7"))
COOKIE_SECURE = os.getenv("CAMPUSPILOT_COOKIE_SECURE", "false").lower() == "true"
_raw_samesite = os.getenv("CAMPUSPILOT_COOKIE_SAMESITE", "lax").strip().lower()
COOKIE_SAMESITE = _raw_samesite if _raw_samesite in ("lax", "strict", "none") else "lax"
if COOKIE_SAMESITE == "none":
    COOKIE_SECURE = True
COOKIE_DOMAIN = os.getenv("CAMPUSPILOT_COOKIE_DOMAIN", "").strip() or None

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_email_format(email: str) -> str:
    normalized = normalize_email(email)
    if not normalized or len(normalized) > 254 or not _EMAIL_RE.match(normalized):
        raise ValueError("Please enter a valid email address")
    return normalized


def validate_password_strength(password: str) -> str:
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if len(password) > 128:
        raise ValueError("Password must be 128 characters or fewer")
    return password


def hash_password(password: str) -> str:
    validate_password_strength(password)
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not password or not stored_hash:
        return False
    try:
        scheme, salt_hex, hash_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return hmac.compare_digest(derived, expected)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_student_session(db: Session, student_id: int) -> tuple[str, str, StudentSession]:
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=SESSION_TTL_DAYS)

    session = StudentSession(
        student_id=student_id,
        token_hash=hash_session_token(raw_token),
        csrf_token=csrf_token,
        created_at=now.isoformat(),
        expires_at=expires.isoformat(),
        revoked=0,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return raw_token, csrf_token, session


def get_valid_session(db: Session, raw_token: str | None) -> StudentSession | None:
    if not raw_token:
        return None
    token_hash = hash_session_token(raw_token)
    session = (
        db.query(StudentSession)
        .filter(
            StudentSession.token_hash == token_hash,
            StudentSession.revoked == 0,
        )
        .first()
    )
    if session is None:
        return None

    try:
        expires_at = datetime.fromisoformat(session.expires_at)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
    except ValueError:
        return None

    if expires_at <= datetime.now(timezone.utc):
        session.revoked = 1
        db.commit()
        return None

    return session


def revoke_session(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    token_hash = hash_session_token(raw_token)
    session = (
        db.query(StudentSession)
        .filter(StudentSession.token_hash == token_hash)
        .first()
    )
    if session is not None and session.revoked == 0:
        session.revoked = 1
        db.commit()


def authenticate_student(db: Session, email: str, password: str) -> Student | None:
    try:
        normalized = validate_email_format(email)
    except ValueError:
        return None

    student = (
        db.query(Student)
        .filter(Student.email == normalized, Student.is_active == 1)
        .first()
    )
    if student is None:
        return None
    if not verify_password(password, student.password_hash):
        return None
    return student
