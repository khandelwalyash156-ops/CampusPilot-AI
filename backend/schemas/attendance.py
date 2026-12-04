from datetime import date
from pydantic import BaseModel, Field, field_validator


class AttendanceCreate(BaseModel):
    subject_id: int
    total_classes: int = Field(default=0, ge=0)
    attended_classes: int = Field(default=0, ge=0)
    baseline_total_hours: float = Field(default=0.0, ge=0)
    baseline_attended_hours: float = Field(default=0.0, ge=0)
    baseline_date: str | None = None
    required_percentage: float = Field(
        default=75.0,
        ge=0,
        le=100
    )

    @field_validator("baseline_date")
    @classmethod
    def validate_baseline_date(cls, value):
        if value is None:
            return value
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("Baseline date must use YYYY-MM-DD format")
        return value


class AttendanceBaselineUpdate(BaseModel):
    baseline_total_hours: float | None = Field(default=None, ge=0)
    baseline_attended_hours: float | None = Field(default=None, ge=0)
    baseline_date: str | None = None
    required_percentage: float | None = Field(default=None, ge=0, le=100)

    @field_validator("baseline_date")
    @classmethod
    def validate_baseline_date(cls, value):
        if value is None:
            return value
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("Baseline date must use YYYY-MM-DD format")
        return value


class AttendanceResponse(BaseModel):
    id: int
    student_id: int
    subject_id: int
    total_classes: int
    attended_classes: int
    baseline_total_hours: float
    baseline_attended_hours: float
    baseline_date: str | None
    required_percentage: float

    class Config:
        from_attributes = True


class AttendanceRecordCreate(BaseModel):
    subject_id: int
    class_date: str
    scheduled_hours: float = Field(gt=0)
    status: str
    notes: str | None = None
    timetable_entry_id: int | None = None
    hour_index: int = Field(default=1, ge=1)

    @field_validator("class_date")
    @classmethod
    def validate_class_date(cls, value):
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("Date must use YYYY-MM-DD format")
        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        valid_statuses = ["present", "absent"]
        value = value.lower()

        if value not in valid_statuses:
            raise ValueError("Status must be present or absent")

        return value


class HourlyAttendanceMark(BaseModel):
    timetable_entry_id: int
    class_date: str
    hour_index: int = Field(default=1, ge=1)
    status: str
    notes: str | None = None

    @field_validator("class_date")
    @classmethod
    def validate_class_date(cls, value):
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("Date must use YYYY-MM-DD format")
        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        normalized = value.lower().strip()
        if normalized in ("not_marked", "not marked", "pending", "unmarked"):
            return "not_marked"
        if normalized in ("present", "absent"):
            return normalized
        raise ValueError("Status must be present, absent, or not_marked")


class AttendanceRecordResponse(BaseModel):
    id: int
    student_id: int
    subject_id: int
    timetable_entry_id: int | None
    class_date: str
    hour_index: int
    scheduled_hours: float
    status: str
    notes: str | None

    class Config:
        from_attributes = True
