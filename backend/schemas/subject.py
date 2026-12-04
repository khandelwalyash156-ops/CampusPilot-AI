
from pydantic import BaseModel, Field


class SubjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    subject_code: str | None = None
    credits: int | None = Field(default=None, ge=1, le=10)
    priority: int = Field(default=5, ge=1, le=10)


class SubjectResponse(BaseModel):
    id: int
    name: str
    subject_code: str | None
    credits: int | None
    priority: int
    student_id: int

    class Config:
        from_attributes = True
