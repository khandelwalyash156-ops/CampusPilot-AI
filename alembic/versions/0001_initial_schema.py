"""Initial production schema for CampusPilot AI.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "students",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("university", sa.String(), nullable=False),
        sa.Column("course", sa.String(), nullable=False),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("academic_year", sa.String(), nullable=True),
        sa.Column("study_preferences", sa.String(), nullable=True),
        sa.Column("email", sa.String(), nullable=True),
        sa.Column("password_hash", sa.String(), nullable=True),
        sa.Column("is_active", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.String(), nullable=True),
    )
    op.create_index(
        "uq_students_email",
        "students",
        [sa.text("lower(email)")],
        unique=True,
        sqlite_where=sa.text("email IS NOT NULL"),
        postgresql_where=sa.text("email IS NOT NULL"),
    )

    op.create_table(
        "student_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False, unique=True),
        sa.Column("csrf_token", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("expires_at", sa.String(), nullable=False),
        sa.Column("revoked", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_student_sessions_student_id", "student_sessions", ["student_id"])

    op.create_table(
        "subjects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("subject_code", sa.String(), nullable=True),
        sa.Column("credits", sa.Integer(), nullable=True),
        sa.Column("priority", sa.Integer(), server_default="3"),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
    )

    op.create_table(
        "academic_goals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("target_date", sa.String(), nullable=True),
        sa.Column("priority", sa.Integer(), server_default="3"),
        sa.Column("completed", sa.Integer(), server_default="0"),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
    )

    op.create_table(
        "timetable_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("day_of_week", sa.String(), nullable=False),
        sa.Column("start_time", sa.String(), nullable=False),
        sa.Column("end_time", sa.String(), nullable=False),
        sa.Column("location", sa.String(), nullable=True),
        sa.Column("entry_type", sa.String(), server_default="class"),
        sa.Column("priority", sa.Integer(), server_default="5"),
        sa.Column("notes", sa.String(), nullable=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=True),
    )

    op.create_table(
        "academic_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("event_date", sa.String(), nullable=False),
        sa.Column("start_time", sa.String(), nullable=True),
        sa.Column("end_time", sa.String(), nullable=True),
        sa.Column("location", sa.String(), nullable=True),
        sa.Column("priority", sa.Integer(), server_default="3"),
        sa.Column("completed", sa.Integer(), server_default="0"),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=True),
    )

    op.create_table(
        "attendance",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
        sa.Column("total_classes", sa.Integer(), server_default="0"),
        sa.Column("attended_classes", sa.Integer(), server_default="0"),
        sa.Column("baseline_total_hours", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("baseline_attended_hours", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("baseline_date", sa.String(), nullable=True),
        sa.Column("required_percentage", sa.Float(), server_default="75.0"),
        sa.UniqueConstraint("student_id", "subject_id", name="uq_attendance_student_subject"),
    )

    op.create_table(
        "attendance_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
        sa.Column("timetable_entry_id", sa.Integer(), sa.ForeignKey("timetable_entries.id"), nullable=True),
        sa.Column("class_date", sa.String(), nullable=False),
        sa.Column("hour_index", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("scheduled_hours", sa.Float(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("notes", sa.String(), nullable=True),
    )
    op.create_index(
        "uq_attendance_record_timetable_hour",
        "attendance_records",
        ["student_id", "timetable_entry_id", "class_date", "hour_index"],
        unique=True,
        sqlite_where=sa.text("timetable_entry_id IS NOT NULL"),
        postgresql_where=sa.text("timetable_entry_id IS NOT NULL"),
    )
    op.create_index(
        "uq_attendance_record_manual_hour",
        "attendance_records",
        ["student_id", "subject_id", "class_date", "hour_index"],
        unique=True,
        sqlite_where=sa.text("timetable_entry_id IS NULL"),
        postgresql_where=sa.text("timetable_entry_id IS NULL"),
    )

    op.create_table(
        "study_materials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
        sa.Column("document_name", sa.String(), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("file_hash", sa.String(), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(), nullable=False, server_default="processing"),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("uploaded_at", sa.String(), nullable=False),
        sa.UniqueConstraint("student_id", "file_hash", name="uq_study_material_student_hash"),
    )


def downgrade() -> None:
    op.drop_table("study_materials")
    op.drop_table("attendance_records")
    op.drop_table("attendance")
    op.drop_table("academic_events")
    op.drop_table("timetable_entries")
    op.drop_table("academic_goals")
    op.drop_table("subjects")
    op.drop_table("student_sessions")
    op.drop_table("students")
