from pydantic import BaseModel, Field, field_validator

from backend.services.auth import validate_email_format, validate_password_strength


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str
    password: str
    university: str = Field(..., min_length=1, max_length=150)
    course: str = Field(..., min_length=1, max_length=120)
    semester: int = Field(..., ge=1, le=12)
    academic_year: str | None = Field(default=None, max_length=32)
    study_preferences: str | None = Field(default=None, max_length=300)

    @field_validator("name", "university", "course")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return validate_email_format(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_strength(value)


class LoginRequest(BaseModel):
    email: str
    password: str = Field(..., min_length=1)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return validate_email_format(value)


class AuthenticatedStudentResponse(BaseModel):
    id: int
    name: str
    email: str | None = None
    university: str
    course: str
    semester: int
    academic_year: str | None = None
    study_preferences: str | None = None
    csrf_token: str | None = None

    class Config:
        from_attributes = True
