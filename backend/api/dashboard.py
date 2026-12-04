
from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.dependencies.auth import verify_student_ownership
from backend.models import (
    Student,
    TimetableEntry,
    AcademicEvent,
    AcademicGoal,
)
from backend.services.attendance import calculate_student_attendance_summary
from decision_engine.daily_advisor import analyze_daily_decision
from decision_engine.recommendations import generate_recommendations
router = APIRouter(
    prefix="/students/{student_id}/dashboard",
    tags=["Daily Dashboard"],
    dependencies=[Depends(verify_student_ownership)],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def parse_date(value):
    """Safely convert a date string into a date object."""
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def parse_time(value):
    """Safely convert an HH:MM string into a datetime object."""
    try:
        return datetime.strptime(value, "%H:%M")
    except (ValueError, TypeError):
        return None


@router.get("/")
def get_daily_dashboard(
    student_id: int,
    db: Session = Depends(get_db),
):
    # --------------------------------------------------
    # 1. VERIFY STUDENT
    # --------------------------------------------------

    student = (
        db.query(Student)
        .filter(Student.id == student_id)
        .first()
    )

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found",
        )

    today = date.today()
    today_string = today.isoformat()
    weekday = today.strftime("%A")
    current_time = datetime.now().strftime("%H:%M")
    current_datetime = parse_time(current_time)

    # --------------------------------------------------
    # 2. FETCH TODAY'S TIMETABLE
    # --------------------------------------------------

    timetable_entries = (
        db.query(TimetableEntry)
        .filter(
            TimetableEntry.student_id == student_id,
            TimetableEntry.day_of_week.ilike(weekday),
        )
        .order_by(TimetableEntry.start_time.asc())
        .all()
    )

    today_schedule = []

    for entry in timetable_entries:
        today_schedule.append({
            "id": entry.id,
            "title": entry.title,
            "day_of_week": entry.day_of_week,
            "start_time": entry.start_time,
            "end_time": entry.end_time,
            "location": entry.location,
            "entry_type": entry.entry_type,
            "priority": entry.priority,
            "notes": entry.notes,
            "subject_id": entry.subject_id,
        })

    # --------------------------------------------------
    # 3. ANALYSE TODAY'S SCHEDULE
    # --------------------------------------------------

    past_sessions = []
    current_session = None
    next_session = None
    schedule_gaps = []

    valid_sessions = []

    for session in today_schedule:
        start = parse_time(session["start_time"])
        end = parse_time(session["end_time"])

        if start is None or end is None or end <= start:
            continue

        valid_sessions.append({
            **session,
            "_start": start,
            "_end": end,
        })

    valid_sessions.sort(key=lambda item: item["_start"])

    for session in valid_sessions:
        start = session["_start"]
        end = session["_end"]

        if end <= current_datetime:
            past_sessions.append(session)

        elif start <= current_datetime < end:
            current_session = session

        elif start > current_datetime and next_session is None:
            next_session = session

    # Identify gaps between consecutive sessions.

    for index in range(len(valid_sessions) - 1):
        current = valid_sessions[index]
        following = valid_sessions[index + 1]

        gap_start = current["_end"]
        gap_end = following["_start"]

        gap_minutes = int(
            (gap_end - gap_start).total_seconds() / 60
        )

        if gap_minutes > 0:
            schedule_gaps.append({
                "after": current["title"],
                "before": following["title"],
                "start_time": current["end_time"],
                "end_time": following["start_time"],
                "gap_minutes": gap_minutes,
            })

    schedule_finished = (
        len(valid_sessions) > 0
        and all(
            session["_end"] <= current_datetime
            for session in valid_sessions
        )
    )

    # Remove internal datetime fields before returning data.

    for session in valid_sessions:
        session.pop("_start", None)
        session.pop("_end", None)

    schedule_overview = {
        "current_time": current_time,
        "past_sessions": past_sessions,
        "current_session": current_session,
        "next_session": next_session,
        "schedule_gaps": schedule_gaps,
        "schedule_finished": schedule_finished,
    }

    # --------------------------------------------------
    # 4. FETCH ACADEMIC EVENTS
    # --------------------------------------------------

    events = (
        db.query(AcademicEvent)
        .filter(
            AcademicEvent.student_id == student_id,
            AcademicEvent.completed == 0,
        )
        .all()
    )

    events.sort(
        key=lambda event: (
            parse_date(event.event_date) or date.max,
            event.start_time or "23:59",
        )
    )

    upcoming_events = []

    for event in events:
        upcoming_events.append({
            "id": event.id,
            "title": event.title,
            "description": event.description,
            "event_type": event.event_type,
            "event_date": event.event_date,
            "start_time": event.start_time,
            "end_time": event.end_time,
            "location": event.location,
            "priority": event.priority,
            "completed": event.completed,
            "subject_id": event.subject_id,
        })

    # --------------------------------------------------
    # 5. FETCH PENDING ACADEMIC GOALS
    # --------------------------------------------------

    goals = (
        db.query(AcademicGoal)
        .filter(
            AcademicGoal.student_id == student_id,
            AcademicGoal.completed == 0,
        )
        .all()
    )

    goals.sort(
        key=lambda goal: (
            -(goal.priority or 3),
            parse_date(goal.target_date) or date.max,
        )
    )

    pending_goals = []

    for goal in goals:
        pending_goals.append({
            "id": goal.id,
            "title": goal.title,
            "description": goal.description,
            "target_date": goal.target_date,
            "priority": goal.priority,
            "completed": goal.completed,
        })

    # --------------------------------------------------
    # 6. CALCULATE ATTENDANCE SUMMARY
    # --------------------------------------------------

    attendance_summary = calculate_student_attendance_summary(db, student_id)

    # --------------------------------------------------
    # 7. GENERATE RECOMMENDATIONS
    # --------------------------------------------------

    recommendations = []

   
    # 7A. EVENT AND GOAL RECOMMENDATIONS

    valid_events = [
        event for event in events
        if parse_date(event.event_date) is not None
    ]

    valid_goals = [
        goal for goal in goals
        if goal.target_date is None
        or parse_date(goal.target_date) is not None
    ]

    task_recommendations = generate_recommendations(
        events=valid_events,
        goals=valid_goals,
        today=today,
        limit=max(1, len(valid_events) + len(valid_goals))
    )

    for task in task_recommendations:

        days_remaining = task["days_remaining"]
        task_type = task["task_type"]

        # Preserve the dashboard's existing priority scale.
        if days_remaining is not None and days_remaining <= 0:
            urgency_priority = 5
        elif days_remaining is not None and days_remaining <= 3:
            urgency_priority = 4
        else:
            urgency_priority = 1

        final_priority = max(
            task["priority"],
            urgency_priority
        )

        # Generate a suitable action.
        if task["status"] == "overdue":
            action = "Complete this pending task as soon as possible."

        elif days_remaining == 0:
            action = "Prioritise completing this task today."

        elif days_remaining is not None and days_remaining <= 3:
            action = "Allocate time to prepare for this upcoming deadline."

        elif task_type == "academic_goal":
            action = "Set aside dedicated time to work towards this goal."

        else:
            action = "Plan your preparation in advance."

        recommendation_type = (
            "event"
            if task_type == "academic_event"
            else "goal"
        )

        recommendations.append({
            "type": recommendation_type,
            "task_id": task["task_id"],
            "task_type": task_type,
            "title": task["title"],
            "message": task["reason"],
            "reason": task["reason"],
            "suggested_action": action,
            "priority": final_priority,
            "score": task["score"],
            "urgency_score": task["urgency_score"],
            "priority_score": task["priority_score"],
            "days_remaining": days_remaining,
            "status": task["status"]
        })


    # 7C. ATTENDANCE WARNINGS

    unrecorded_subjects = []

    for item in attendance_summary:
        if item["status"] == "below_required":
            recommendations.append({
                "type": "attendance",
                "title": f"Low attendance in {item['subject_name']}",
                "message": (
                    f"Your attendance is "
                    f"{item['attendance_percentage']}%, "
                    f"below the required "
                    f"{item['required_percentage']}%."
                ),
                "reason": (
                    "Your attendance is below the required percentage."
                ),
                "suggested_action": (
                    "Attend upcoming classes regularly and monitor "
                    "your attendance."
                ),
                "priority": 5,
            })

        elif item["status"] == "not_recorded":
            unrecorded_subjects.append(item["subject_name"])

    # 7D. MISSING ATTENDANCE REMINDER

    if unrecorded_subjects:
        recommendations.append({
            "type": "attendance",
            "title": "Attendance records missing",
            "message": (
                f"Attendance has not been recorded for "
                f"{len(unrecorded_subjects)} subject(s)."
            ),
            "reason": (
                "Some subjects do not have attendance records yet."
            ),
            "suggested_action": (
                "Record your attendance after attending each class."
            ),
            "priority": 2,
        })

    # 7E. STUDY GAP RECOMMENDATIONS

    for gap in schedule_gaps:
        gap_start = parse_time(gap["start_time"])
        gap_end = parse_time(gap["end_time"])

        if gap_start is None or gap_end is None:
            continue

        # Recommend only when the student is currently in the gap.

        if not (gap_start <= current_datetime < gap_end):
            continue

        remaining_minutes = int(
            (gap_end - current_datetime).total_seconds() / 60
        )

        if remaining_minutes < 10:
            continue

        if remaining_minutes < 30:
            gap_message = (
                f"You have {remaining_minutes} minutes remaining "
                f"between {gap['after']} and {gap['before']}."
            )
            gap_action = "Use this time for a short break."

        elif remaining_minutes < 60:
            gap_message = (
                f"You have {remaining_minutes} minutes remaining "
                f"before your next class, {gap['before']}."
            )
            gap_action = (
                "Consider revising notes or reviewing a short topic."
            )

        else:
            gap_message = (
                f"You have an extended {remaining_minutes}-minute "
                f"gap before {gap['before']}."
            )
            gap_action = (
                "Consider using this time for a focused study session."
            )

        recommendations.append({
            "type": "study_gap",
            "title": "Free time between classes",
            "message": gap_message,
            "reason": (
                f"You currently have {remaining_minutes} minutes "
                "before your next scheduled class."
            ),
            "suggested_action": gap_action,
            "priority": 2,
        })

    # 7F. COMPLETED SCHEDULE RECOMMENDATION

    if schedule_finished:
        recommendations.append({
            "type": "schedule",
            "title": "Today's schedule completed",
            "message": "You have completed all scheduled sessions today.",
            "reason": "There are no remaining scheduled classes today.",
            "suggested_action": (
                "Review your pending academic goals and prepare "
                "for the next day."
            ),
            "priority": 1,
        })

    # 7G. NEXT CLASS REMINDER

    if next_session is not None:
        next_start = parse_time(next_session["start_time"])

        if next_start is not None:
            minutes_remaining = int(
                (next_start - current_datetime).total_seconds() / 60
            )

            if 0 < minutes_remaining <= 30:
                recommendations.append({
                    "type": "schedule",
                    "title": f"Upcoming class: {next_session['title']}",
                    "message": (
                        f"Your next class starts in "
                        f"{minutes_remaining} minutes."
                    ),
                    "reason": (
                        f"{next_session['title']} is scheduled to start "
                        f"at {next_session['start_time']}."
                    ),
                    "suggested_action": (
                        f"Get ready for your class at "
                        f"{next_session['location'] or 'the scheduled location'}."
                    ),
                    "priority": (
                        4 if minutes_remaining <= 10 else 3
                    ),
                })

   
    # 7H. SORT RECOMMENDATIONS

    type_order = {
        "event": 1,
        "attendance": 2,
        "schedule": 3,
        "goal": 4,
        "study_gap": 5,
        "general": 6,
    }

    recommendations.sort(
        key=lambda item: (
            -item.get("score", item["priority"] * 20),
            type_order.get(item["type"], 99),
        )
    )
                                   

    # 7I. GENERAL FALLBACK

    if not recommendations:
        recommendations.append({
            "type": "general",
            "title": "Stay on track",
            "message": "There are no urgent academic tasks right now.",
            "reason": (
                "No urgent events, attendance warnings, or "
                "schedule reminders were identified."
            ),
            "suggested_action": (
                "Continue working toward your academic goals."
            ),
            "priority": 1,
        })

    # --------------------------------------------------
    # 8. RETURN DAILY DASHBOARD
    # --------------------------------------------------

    return {
        "student_id": student_id,
        "date": today_string,
        "weekday": weekday,
        "today_schedule": today_schedule,
        "schedule_overview": schedule_overview,
        "upcoming_events": upcoming_events,
        "pending_goals": pending_goals,
        "recommendations": recommendations,
        "attendance_summary": attendance_summary,
    }


@router.get("/daily-decision")
def get_daily_decision_endpoint(
    student_id: int,
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return analyze_daily_decision(db, student_id)


