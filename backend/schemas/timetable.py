
from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator


class TimetableCreate(BaseModel):
    title: str = Field(min_length=2, max_length=100)
    day_of_week: str
    start_time: str
    end_time: str
    location: str | None = None
    entry_type: str = "class"
    priority: int = Field(default=5, ge=1, le=10)
    notes: str | None = None
    subject_id: int | None = None

    @field_validator("day_of_week")
    @classmethod
    def validate_day(cls, value):
        valid_days = [
            "Monday", "Tuesday", "Wednesday",
            "Thursday", "Friday", "Saturday"
        ]

        if value not in valid_days:
            raise ValueError("Invalid day of the week")

        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_time(cls, value):
        try:
            datetime.strptime(value, "%H:%M")
        except ValueError:
            raise ValueError("Time must use HH:MM format")

        return value

    @model_validator(mode="after")
    def validate_time_order(self):
        start = datetime.strptime(self.start_time, "%H:%M")
        end = datetime.strptime(self.end_time, "%H:%M")

        if end <= start:
            raise ValueError("End time must be later than start time")

        return self


class TimetableResponse(BaseModel):
    id: int
    title: str
    day_of_week: str
    start_time: str
    end_time: str
    location: str | None
    entry_type: str
    priority: int
    notes: str | None
    student_id: int
    subject_id: int | None

    class Config:
        from_attributes = True


