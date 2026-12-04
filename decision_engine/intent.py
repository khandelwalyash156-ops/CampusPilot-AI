"""Intent classification and natural-language explanation helpers for Academic Decisions."""

import json
import re

from backend.services.llm import chat_completion

_DECISION_PATTERNS = [
    r"\bbunk\b",
    r"\bskip\b",
    r"\bmiss\b.*\b(class|classes|college|lab|labs|lecture|lectures|today|tomorrow|session)\b",
    r"\b(attend|go to)\b.*\b(class|classes|college|lab|labs|today|all)\b",
    r"\bshould i (attend|go|skip|bunk|miss)\b",
    r"\bcan i (bunk|skip|miss)\b",
    r"\bis today important\b",
    r"\b(which|what)\s+(classes|class|sessions|lectures|labs)\s+(are|is)\s+(?:most\s+|very\s+|really\s+)?important\b",
    r"\b(are|is)\s+(?:today'?s\s+)?(classes|college|today)\s+(?:most\s+|very\s+)?important\b",
    r"\bwhat classes do i have today\b",
    r"\btoday'?s (schedule|classes|timetable|attendance|plan)\b",
    r"\bmy attendance\b",
    r"\battendance (risk|status|percentage|safe|below)\b",
    r"\b75%\b",
]


def is_decision_query(question: str) -> bool:
    """Return True only when the query asks about attendance, schedule, or attending/skipping classes."""
    text = question.lower().strip()
    if not text:
        return False
    return any(re.search(pattern, text) for pattern in _DECISION_PATTERNS)


def format_deterministic_explanation(decision: dict) -> str:
    """Produce a clear, accurate deterministic explanation when Ollama is unavailable."""
    lines = [decision["day_headline"]]

    if decision["completed_hours_count"] > 0 and decision["remaining_hours_count"] > 0:
        lines.append(
            f"Note: {decision['completed_hours_count']} scheduled hour(s) have already finished today; "
            f"focusing on the {decision['remaining_hours_count']} remaining hour(s)."
        )

    if decision["today_events"]:
        ev_list = ", ".join(f"{e['title']} ({e['event_type']})" for e in decision["today_events"])
        lines.append(f"Today's academic events: {ev_list}.")

    actionable = [s for s in decision["sessions"] if s["time_status"] in ("ongoing", "upcoming")]
    if actionable:
        lines.append("")
        lines.append("Remaining sessions:")
        for s in actionable:
            pct_str = (
                f"{s['current_percentage']:.2f}% (attend: {s['projected_if_attend']:.2f}%, miss: {s['projected_if_absent']:.2f}%)"
                if s["attendance_data_available"]
                else "attendance not recorded"
            )
            reason_str = " ".join(s["reasons"])
            lines.append(
                f"- {s['title']} ({s['start_time']}–{s['end_time']}): {s['recommendation_label']} — {pct_str}. {reason_str}"
            )

    if decision["lab_combined_impacts"]:
        lines.append("")
        for lab in decision["lab_combined_impacts"]:
            lines.append(
                f"Two-hour lab impact ({lab['title']}): missing all {lab['remaining_hours']} remaining hours "
                f"moves attendance from {lab['current_percentage']:.2f}% to {lab['projected_if_miss_all']:.2f}% "
                f"(attending all: {lab['projected_if_attend_all']:.2f}%)."
            )

    if decision["missing_data_notes"]:
        lines.append("")
        lines.extend(decision["missing_data_notes"])

    return "\n".join(lines)


def explain_decision_with_llm(question: str, decision: dict) -> str:
    """Use Ollama to explain the deterministic decision in natural language without altering numbers."""
    facts_payload = {
        "date": decision["date"],
        "weekday": decision["weekday"],
        "current_time_ist": decision["current_time_ist"],
        "day_verdict": decision["day_verdict"],
        "day_headline": decision["day_headline"],
        "completed_hours_count": decision["completed_hours_count"],
        "remaining_hours_count": decision["remaining_hours_count"],
        "today_events": decision["today_events"],
        "upcoming_events": decision["upcoming_events"],
        "active_goals": decision["active_goals"],
        "lab_combined_impacts": decision["lab_combined_impacts"],
        "missing_data_notes": decision["missing_data_notes"],
        "sessions": [
            {
                "title": s["title"],
                "time": f"{s['start_time']}-{s['end_time']}",
                "time_status": s["time_status"],
                "subject": s["subject_name"],
                "current_pct": s["current_percentage"],
                "if_attend_pct": s["projected_if_attend"],
                "if_miss_pct": s["projected_if_absent"],
                "required_pct": s["required_percentage"],
                "recommendation": s["recommendation_label"],
                "reasons": s["reasons"],
            }
            for s in decision["sessions"]
        ],
    }

    prompt = f"""You are CampusPilot AI, an academic decision advisor.
Answer the student's question clearly and concisely using ONLY the verified JSON facts below.

STRICT RULES:
1. Never alter, round differently, or invent any percentages, hours, dates, class names, events, or goals.
2. Never recommend attending a session whose time_status is "completed". Mention completed sessions only as context.
3. Focus on remaining ("ongoing" or "upcoming") sessions and explain WHY each recommendation applies.
4. If attendance data is missing (null), explicitly state that it is not recorded rather than saying 0%.
5. Do not say you marked attendance.

VERIFIED ACADEMIC DATA (Asia/Kolkata):
{json.dumps(facts_payload, indent=2)}

STUDENT QUESTION:
{question}

Write a clear, helpful explanation now."""

    return chat_completion(prompt, timeout=60)
