
from datetime import date, time

from pydantic import BaseModel, Field, field_validator, model_validator


class AcademicEventCreate(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    description: str | None = None
    event_type: str
    event_date: str
    start_time: str | None = None
    end_time: str | None = None
    location: str | None = None
    priority: int = Field(default=3, ge=1, le=5)
    subject_id: int | None = None

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, value):
        valid_types = [
            "assignment",
            "exam",
            "project",
            "activity",
            "other"
        ]

        value = value.lower().strip()

        if value not in valid_types:
            raise ValueError(
                "Event type must be assignment, exam, project, activity, or other"
            )

        return value

    @field_validator("event_date")
    @classmethod
    def validate_event_date(cls, value):
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("Event date must use YYYY-MM-DD format")

        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_time(cls, value):
        if value is None:
            return value

        try:
            time.fromisoformat(value)
        except ValueError:
            raise ValueError("Time must use HH:MM format")

        if len(value) != 5:
            raise ValueError("Time must use HH:MM format")

        return value

    @model_validator(mode="after")
    def validate_event_times(self):
        if self.end_time is not None and self.start_time is None:
            raise ValueError("Start time is required when end time is provided")

        if (
            self.start_time is not None
            and self.end_time is not None
            and self.end_time <= self.start_time
        ):
            raise ValueError("End time must be later than start time")

        return self


class AcademicEventResponse(BaseModel):
    id: int
    title: str
    description: str | None
    event_type: str
    event_date: str
    start_time: str | None
    end_time: str | None
    location: str | None
    priority: int
    completed: int
    student_id: int
    subject_id: int | None

    class Config:
        from_attributes = True

class AcademicEventUpdate(AcademicEventCreate):
    pass


class AcademicEventCompletion(BaseModel):
    completed: bool

