"""Time-aware Academic Decision Engine extending CampusPilot's decision_engine."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend.models import (
    AcademicEvent,
    AcademicGoal,
    Student,
    Subject,
    TimetableEntry,
)
from backend.services.attendance import (
    calculate_student_attendance_summary,
    expand_timetable_entry_hours,
)
from decision_engine.recommendations import generate_recommendations

IST = ZoneInfo("Asia/Kolkata")

# Configurable priority and threshold rules
DEFAULT_APPROACHING_BUFFER_PCT = 3.0
HIGH_SUBJECT_PRIORITY_THRESHOLD = 8
HIGH_TIMETABLE_PRIORITY_THRESHOLD = 8
HIGH_EVENT_PRIORITY_THRESHOLD = 4
URGENT_EVENT_DAYS = 2

RECOMMENDATION_LABELS = {
    "strongly_recommend_attending": "Strongly recommend attending",
    "recommend_attending": "Recommend attending",
    "consider_academic_importance": "No immediate attendance risk, but consider academic importance",
    "lower_urgency": "Lower attendance-related urgency",
    "completed": "Session already finished today",
}


def get_ist_now(now: datetime | None = None) -> datetime:
    """Return current datetime in Asia/Kolkata, or normalize an injected datetime."""
    if now is None:
        return datetime.now(IST)
    if now.tzinfo is None:
        return now.replace(tzinfo=IST)
    return now.astimezone(IST)


def _project_percentage(attended: float, total: float, add_attended: float, add_total: float) -> float | None:
    new_total = total + add_total
    if new_total <= 0:
        return None
    return round(((attended + add_attended) / new_total) * 100, 2)


def _classify_time_status(start_time: str, end_time: str, current_hhmm: str) -> str:
    if end_time <= current_hhmm:
        return "completed"
    if start_time <= current_hhmm < end_time:
        return "ongoing"
    return "upcoming"


def analyze_daily_decision(
    db: Session,
    student_id: int,
    now: datetime | None = None,
    approaching_buffer_pct: float = DEFAULT_APPROACHING_BUFFER_PCT,
) -> dict:
    """Analyze today's timetable, attendance projections, priorities, events, and goals."""
    student = db.query(Student).filter(Student.id == student_id).first()
    if student is None:
        raise ValueError(f"Student {student_id} not found")

    current_dt = get_ist_now(now)
    today_date: date = current_dt.date()
    today_str = today_date.isoformat()
    weekday = current_dt.strftime("%A")
    current_hhmm = current_dt.strftime("%H:%M")

    # 1. Live attendance summary (read-only; never modifies attendance_records)
    attendance_list = calculate_student_attendance_summary(db, student_id)
    attendance_by_subject = {item["subject_id"]: item for item in attendance_list}

    # 2. Subjects (including configured priorities)
    subjects_by_id = {
        s.id: s
        for s in db.query(Subject).filter(Subject.student_id == student_id).all()
    }

    # 3. Today's timetable entries
    timetable_entries = (
        db.query(TimetableEntry)
        .filter(
            TimetableEntry.student_id == student_id,
            TimetableEntry.day_of_week.ilike(weekday),
        )
        .order_by(TimetableEntry.start_time.asc())
        .all()
    )

    # 4. Pending academic events and goals
    events = (
        db.query(AcademicEvent)
        .filter(
            AcademicEvent.student_id == student_id,
            AcademicEvent.completed == 0,
        )
        .all()
    )
    goals = (
        db.query(AcademicGoal)
        .filter(
            AcademicGoal.student_id == student_id,
            AcademicGoal.completed == 0,
        )
        .all()
    )

    scored_tasks = generate_recommendations(
        events=events,
        goals=goals,
        today=today_date,
        limit=max(1, len(events) + len(goals)),
    ) if (events or goals) else []

    events_by_id = {e.id: e for e in events}
    today_events: list[dict] = []
    upcoming_events: list[dict] = []
    subject_events_map: dict[int, list[dict]] = {}

    for task in scored_tasks:
        if task["task_type"] == "academic_event":
            ev = events_by_id.get(task["task_id"])
            days_rem = task["days_remaining"]
            ev_info = {
                "event_id": task["task_id"],
                "title": task["title"],
                "event_type": task["event_type"],
                "event_date": task["due_date"],
                "priority": task["priority"],
                "days_remaining": days_rem,
                "score": task["score"],
                "subject_id": ev.subject_id if ev else None,
            }
            if days_rem == 0:
                today_events.append(ev_info)
            elif days_rem is not None and 0 < days_rem <= 7:
                upcoming_events.append(ev_info)
            if ev and ev.subject_id is not None:
                subject_events_map.setdefault(ev.subject_id, []).append(ev_info)

    active_goals = [
        {
            "goal_id": t["task_id"],
            "title": t["title"],
            "due_date": t["due_date"],
            "priority": t["priority"],
            "days_remaining": t["days_remaining"],
            "score": t["score"],
        }
        for t in scored_tasks
        if t["task_type"] == "academic_goal"
    ][:5]

    missing_data_notes: list[str] = []
    seen_missing_subjects: set[str] = set()

    session_recommendations: list[dict] = []
    lab_combined_impacts: list[dict] = []

    for entry in timetable_entries:
        slots = expand_timetable_entry_hours(entry)
        if not slots:
            continue

        subject = subjects_by_id.get(entry.subject_id) if entry.subject_id else None
        att = attendance_by_subject.get(entry.subject_id) if entry.subject_id else None

        total_hours = float(att["total_hours"]) if att else 0.0
        attended_hours = float(att["attended_hours"]) if att else 0.0
        required_pct = float(att["required_percentage"]) if att else 75.0
        current_pct = float(att["attendance_percentage"]) if att and total_hours > 0 else None
        has_attendance = att is not None and total_hours > 0

        if entry.subject_id is not None and not has_attendance and subject:
            if subject.name not in seen_missing_subjects:
                seen_missing_subjects.add(subject.name)
                missing_data_notes.append(
                    f"No attendance baseline or recorded hours yet for {subject.name}."
                )

        # Classify each slot's time status first so partial labs are handled accurately
        slot_statuses = [
            _classify_time_status(s["start_time"], s["end_time"], current_hhmm)
            for s in slots
        ]
        remaining_slots = [
            (s, st) for s, st in zip(slots, slot_statuses) if st in ("ongoing", "upcoming")
        ]
        is_multi_hour_lab = len(slots) > 1 and entry.entry_type == "lab"

        if is_multi_hour_lab and has_attendance and len(remaining_slots) >= 2:
            rem_hours = sum(s["scheduled_hours"] for s, _ in remaining_slots)
            comb_attend = _project_percentage(attended_hours, total_hours, rem_hours, rem_hours)
            comb_absent = _project_percentage(attended_hours, total_hours, 0.0, rem_hours)
            lab_combined_impacts.append(
                {
                    "timetable_entry_id": entry.id,
                    "title": entry.title,
                    "subject_id": entry.subject_id,
                    "subject_name": subject.name if subject else entry.title,
                    "remaining_hours": round(rem_hours, 2),
                    "total_lab_hours": len(slots),
                    "current_percentage": current_pct,
                    "projected_if_attend_all": comb_attend,
                    "projected_if_miss_all": comb_absent,
                    "required_percentage": required_pct,
                    "drops_below_required": (
                        comb_absent is not None and comb_absent < required_pct
                    ),
                }
            )

        subj_events = subject_events_map.get(entry.subject_id, []) if entry.subject_id else []
        subj_today_events = [e for e in subj_events if e["days_remaining"] == 0]
        subj_urgent_events = [
            e for e in subj_events if e["days_remaining"] is not None and 0 < e["days_remaining"] <= URGENT_EVENT_DAYS
        ]

        subj_priority = subject.priority if subject and subject.priority is not None else 3
        entry_priority = entry.priority if entry.priority is not None else 5
        is_high_priority = (
            subj_priority >= HIGH_SUBJECT_PRIORITY_THRESHOLD
            or entry_priority >= HIGH_TIMETABLE_PRIORITY_THRESHOLD
        )

        for slot, time_status in zip(slots, slot_statuses):
            slot_hours = float(slot["scheduled_hours"])
            proj_attend = (
                _project_percentage(attended_hours, total_hours, slot_hours, slot_hours)
                if has_attendance
                else None
            )
            proj_absent = (
                _project_percentage(attended_hours, total_hours, 0.0, slot_hours)
                if has_attendance
                else None
            )

            reasons: list[str] = []

            if time_status == "completed":
                level = "completed"
                attendance_risk = "completed"
                academic_importance = "completed"
                reasons.append(f"This session ({slot['start_time']}–{slot['end_time']}) has already finished today.")
            elif entry.subject_id is None:
                level = "lower_urgency"
                attendance_risk = "not_applicable"
                academic_importance = "low"
                reasons.append("Non-credit / activity session without subject attendance tracking.")
            else:
                # Attendance risk assessment
                below_now = has_attendance and current_pct < required_pct
                drops_below = has_attendance and proj_absent is not None and proj_absent < required_pct
                approaching = (
                    has_attendance
                    and not below_now
                    and not drops_below
                    and (current_pct - required_pct) <= approaching_buffer_pct
                )

                if not has_attendance:
                    attendance_risk = "missing_data"
                elif below_now:
                    attendance_risk = "below_required"
                elif drops_below:
                    attendance_risk = "drops_below_required"
                elif approaching:
                    attendance_risk = "approaching"
                else:
                    attendance_risk = "safe"

                # Academic importance assessment
                if subj_today_events:
                    academic_importance = "critical"
                elif subj_urgent_events or entry.entry_type == "lab" or is_high_priority:
                    academic_importance = "high"
                elif active_goals or subj_events:
                    academic_importance = "moderate"
                else:
                    academic_importance = "low"

                # Deterministic 4-tier recommendation level
                if subj_today_events or below_now or drops_below:
                    level = "strongly_recommend_attending"
                elif approaching or subj_urgent_events or (is_high_priority and entry.entry_type == "lab"):
                    level = "recommend_attending"
                elif entry.entry_type == "lab" or is_high_priority or subj_events or not has_attendance:
                    level = "consider_academic_importance"
                else:
                    level = "lower_urgency"

                # Build clear deterministic explanations
                if subj_today_events:
                    ev_titles = ", ".join(e["title"] for e in subj_today_events)
                    reasons.append(f"Scheduled event today: {ev_titles}.")
                if below_now:
                    reasons.append(
                        f"Attendance is currently {current_pct:.2f}%, below the {required_pct:.0f}% requirement."
                    )
                elif drops_below:
                    reasons.append(
                        f"Missing this hour drops attendance from {current_pct:.2f}% to {proj_absent:.2f}%, below {required_pct:.0f}%."
                    )
                elif approaching:
                    reasons.append(
                        f"Attendance ({current_pct:.2f}%) is close to the {required_pct:.0f}% threshold."
                    )
                elif has_attendance:
                    reasons.append(
                        f"Attendance is safely at {current_pct:.2f}% (above {required_pct:.0f}%)."
                    )
                else:
                    reasons.append("Attendance data is not yet recorded for this subject.")

                if is_multi_hour_lab:
                    rem_count = len(remaining_slots)
                    if rem_count < len(slots):
                        reasons.append(
                            f"Partial two-hour lab: {rem_count} of {len(slots)} hours remaining today."
                        )
                    else:
                        reasons.append("Part of a two-hour lab block (evaluated per hour).")

                if subj_urgent_events:
                    ev_titles = ", ".join(
                        f"{e['title']} (in {e['days_remaining']}d)" for e in subj_urgent_events
                    )
                    reasons.append(f"Upcoming deadline/event: {ev_titles}.")
                if is_high_priority:
                    reasons.append(
                        f"High academic priority (subject priority {subj_priority}, session priority {entry_priority})."
                    )

            session_recommendations.append(
                {
                    "timetable_entry_id": entry.id,
                    "hour_index": slot["hour_index"],
                    "is_lab_split": len(slots) > 1,
                    "title": entry.title,
                    "entry_type": entry.entry_type,
                    "subject_id": entry.subject_id,
                    "subject_name": subject.name if subject else None,
                    "subject_code": subject.subject_code if subject else None,
                    "start_time": slot["start_time"],
                    "end_time": slot["end_time"],
                    "scheduled_hours": slot_hours,
                    "time_status": time_status,
                    "attendance_data_available": has_attendance,
                    "current_percentage": current_pct,
                    "projected_if_attend": proj_attend,
                    "projected_if_absent": proj_absent,
                    "required_percentage": required_pct if entry.subject_id else None,
                    "attendance_risk": attendance_risk,
                    "academic_importance": academic_importance,
                    "recommendation_level": level,
                    "recommendation_label": RECOMMENDATION_LABELS[level],
                    "reasons": reasons,
                }
            )

    completed_sessions = [s for s in session_recommendations if s["time_status"] == "completed"]
    actionable_sessions = [s for s in session_recommendations if s["time_status"] in ("ongoing", "upcoming")]

    # Day-level verdict based ONLY on actionable (ongoing/upcoming) sessions and today's events
    if not session_recommendations and not today_events:
        day_verdict = "no_classes"
        day_headline = f"No classes or academic events scheduled for {weekday} ({today_str})."
    elif not session_recommendations and today_events:
        day_verdict = "attend_priority_sessions"
        day_headline = f"No regular classes on {weekday}, but you have {len(today_events)} academic event(s) today."
    elif not actionable_sessions:
        day_verdict = "day_completed"
        day_headline = f"All {len(completed_sessions)} scheduled hour(s) for {weekday} have already finished."
    else:
        strong_count = sum(
            1 for s in actionable_sessions if s["recommendation_level"] == "strongly_recommend_attending"
        )
        rec_count = sum(
            1 for s in actionable_sessions if s["recommendation_level"] == "recommend_attending"
        )
        if strong_count == len(actionable_sessions) or (strong_count + rec_count == len(actionable_sessions) and strong_count > 0):
            day_verdict = "attend_all"
            day_headline = (
                f"Attend your remaining {len(actionable_sessions)} session(s) today — "
                f"{strong_count} require strong attendance priority."
            )
        elif strong_count > 0 or rec_count > 0 or today_events:
            day_verdict = "attend_priority_sessions"
            day_headline = (
                f"Prioritise key remaining sessions today ({strong_count} strongly recommended, "
                f"{rec_count} recommended out of {len(actionable_sessions)} remaining)."
            )
        else:
            day_verdict = "flexible"
            day_headline = (
                f"Lower attendance risk for your remaining {len(actionable_sessions)} session(s) today; "
                "weigh academic importance before skipping."
            )

    return {
        "student_id": student_id,
        "date": today_str,
        "weekday": weekday,
        "current_time_ist": current_hhmm,
        "timezone": "Asia/Kolkata",
        "day_verdict": day_verdict,
        "day_headline": day_headline,
        "total_hours_scheduled": len(session_recommendations),
        "completed_hours_count": len(completed_sessions),
        "remaining_hours_count": len(actionable_sessions),
        "sessions": session_recommendations,
        "lab_combined_impacts": lab_combined_impacts,
        "today_events": today_events,
        "upcoming_events": upcoming_events,
        "active_goals": active_goals,
        "missing_data_notes": missing_data_notes,
    }
