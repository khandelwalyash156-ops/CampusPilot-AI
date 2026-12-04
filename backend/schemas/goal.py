
from datetime import date

from pydantic import BaseModel, Field, field_validator


class AcademicGoalCreate(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    description: str | None = None
    target_date: str | None = None
    priority: int = Field(default=3, ge=1, le=5)

    @field_validator("target_date")
    @classmethod
    def validate_target_date(cls, value):
        if value is None:
            return value

        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("Target date must use YYYY-MM-DD format")

        return value


class AcademicGoalUpdate(AcademicGoalCreate):
    pass


class AcademicGoalCompletion(BaseModel):
    completed: bool


class AcademicGoalResponse(BaseModel):
    id: int
    title: str
    description: str | None
    target_date: str | None
    priority: int
    completed: int
    student_id: int

    class Config:
        from_attributes = True
