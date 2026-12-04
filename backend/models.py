
from sqlalchemy import Column, Integer, String, ForeignKey, Float, UniqueConstraint, Index, text
from sqlalchemy.orm import relationship

from backend.database import Base
class Student(Base):
    __tablename__ = "students"
    __table_args__ = (
        Index(
            "uq_students_email",
            text("lower(email)"),
            unique=True,
            sqlite_where=text("email IS NOT NULL"),
            postgresql_where=text("email IS NOT NULL"),
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    university = Column(String, nullable=False)
    course = Column(String, nullable=False)
    semester = Column(Integer, nullable=False)
    academic_year = Column(String, nullable=True)
    study_preferences = Column(String, nullable=True)
    email = Column(String, nullable=True)
    password_hash = Column(String, nullable=True)
    is_active = Column(Integer, default=1, nullable=False)
    created_at = Column(String, nullable=True)

    subjects = relationship(
        "Subject",
        back_populates="student",
        cascade="all, delete-orphan"
    )

    academic_goals = relationship(
        "AcademicGoal",
        back_populates="student",
        cascade="all, delete-orphan"
    )

    sessions = relationship(
        "StudentSession",
        back_populates="student",
        cascade="all, delete-orphan"
    )


class StudentSession(Base):
    __tablename__ = "student_sessions"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer,
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash = Column(String, nullable=False, unique=True, index=True)
    csrf_token = Column(String, nullable=False)
    created_at = Column(String, nullable=False)
    expires_at = Column(String, nullable=False)
    revoked = Column(Integer, default=0, nullable=False)

    student = relationship("Student", back_populates="sessions")


class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    subject_code = Column(String, nullable=True)
    credits = Column(Integer, nullable=True)
    priority = Column(Integer, default=3)

    student_id = Column(
        Integer,
        ForeignKey("students.id"),
        nullable=False
    )

    student = relationship(
        "Student",
        back_populates="subjects"
    )



class AcademicGoal(Base):
    __tablename__ = "academic_goals"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    target_date = Column(String, nullable=True)
    priority = Column(Integer, default=3)
    completed = Column(Integer, default=0)

    student_id = Column(
        Integer,
        ForeignKey("students.id"),
        nullable=False
    )

    student = relationship(
        "Student",
        back_populates="academic_goals"
    )


class TimetableEntry(Base):
    __tablename__ = "timetable_entries"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    day_of_week = Column(String, nullable=False)
    start_time = Column(String, nullable=False)
    end_time = Column(String, nullable=False)
    location = Column(String, nullable=True)
    entry_type = Column(String, default="class")
    priority = Column(Integer, default=5)
    notes = Column(String, nullable=True)

    student_id = Column(
        Integer,
        ForeignKey("students.id"),
        nullable=False
    )

    subject_id = Column(
        Integer,
        ForeignKey("subjects.id"),
        nullable=True
    )

class AcademicEvent(Base):
    __tablename__ = "academic_events"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    event_type = Column(String, nullable=False)
    event_date = Column(String, nullable=False)
    start_time = Column(String, nullable=True)
    end_time = Column(String, nullable=True)
    location = Column(String, nullable=True)
    priority = Column(Integer, default=3)
    completed = Column(Integer, default=0)

    student_id = Column(
        Integer,
        ForeignKey("students.id"),
        nullable=False
    )

    subject_id = Column(
        Integer,
        ForeignKey("subjects.id"),
        nullable=True
    )

class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (
        UniqueConstraint("student_id", "subject_id", name="uq_attendance_student_subject"),
    )

    id = Column(Integer, primary_key=True, index=True)

    student_id = Column(
        Integer,
        ForeignKey("students.id"),
        nullable=False
    )

    subject_id = Column(
        Integer,
        ForeignKey("subjects.id"),
        nullable=False
    )

    total_classes = Column(Integer, default=0)
    attended_classes = Column(Integer, default=0)
    baseline_total_hours = Column(Float, default=0.0, nullable=False)
    baseline_attended_hours = Column(Float, default=0.0, nullable=False)
    baseline_date = Column(String, nullable=True)

    required_percentage = Column(Float, default=75.0)


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        Index(
            "uq_attendance_record_timetable_hour",
            "student_id",
            "timetable_entry_id",
            "class_date",
            "hour_index",
            unique=True,
            sqlite_where=text("timetable_entry_id IS NOT NULL"),
            postgresql_where=text("timetable_entry_id IS NOT NULL"),
        ),
        Index(
            "uq_attendance_record_manual_hour",
            "student_id",
            "subject_id",
            "class_date",
            "hour_index",
            unique=True,
            sqlite_where=text("timetable_entry_id IS NULL"),
            postgresql_where=text("timetable_entry_id IS NULL"),
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    student_id = Column(
        Integer,
        ForeignKey("students.id"),
        nullable=False
    )

    subject_id = Column(
        Integer,
        ForeignKey("subjects.id"),
        nullable=False
    )

    timetable_entry_id = Column(
        Integer,
        ForeignKey("timetable_entries.id"),
        nullable=True
    )

    class_date = Column(String, nullable=False)
    hour_index = Column(Integer, default=1, nullable=False)
    scheduled_hours = Column(Float, nullable=False)
    status = Column(String, nullable=False)
    notes = Column(String, nullable=True)


class StudyMaterial(Base):
    __tablename__ = "study_materials"
    __table_args__ = (
        UniqueConstraint("student_id", "file_hash", name="uq_study_material_student_hash"),
    )

    id = Column(Integer, primary_key=True, index=True)

    student_id = Column(
        Integer,
        ForeignKey("students.id"),
        nullable=False
    )

    subject_id = Column(
        Integer,
        ForeignKey("subjects.id"),
        nullable=False
    )

    document_name = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    file_hash = Column(String, nullable=False)
    file_size = Column(Integer, nullable=False)
    page_count = Column(Integer, default=0, nullable=False)
    chunk_count = Column(Integer, default=0, nullable=False)
    status = Column(String, default="processing", nullable=False)
    error_message = Column(String, nullable=True)
    uploaded_at = Column(String, nullable=False)
