
from pydantic import BaseModel, Field
from typing import Optional


class StudentProfile(BaseModel):
    name: str
    university: str
    course: str
    semester: int = Field(ge=1, le=12)
    academic_year: Optional[str] = None
    goals: list[str] = []
    study_preferences: Optional[str] = None
