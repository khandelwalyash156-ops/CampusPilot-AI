
from datetime import date


def calculate_priority_score(
    due_date: str | None,
    priority: int,
    completed: int | bool = 0,
    today: date | None = None
) -> dict:

    # Completed tasks do not need active prioritisation.
    if completed:
        return {
            "score": 0,
            "urgency_score": 0,
            "priority_score": 0,
            "days_remaining": None,
            "status": "completed"
        }

    # Validate priority.
    if not isinstance(priority, int) or not 1 <= priority <= 5:
        raise ValueError("Priority must be an integer between 1 and 5")

    # Use today's date unless a test date is supplied.
    current_date = today or date.today()

    # Calculate urgency.
    urgency_score = 0
    days_remaining = None

    if due_date:
        deadline = date.fromisoformat(due_date)
        days_remaining = (deadline - current_date).days

        if days_remaining <= 0:
            urgency_score = 60
        elif days_remaining <= 2:
            urgency_score = 50
        elif days_remaining <= 5:
            urgency_score = 40
        elif days_remaining <= 10:
            urgency_score = 30
        elif days_remaining <= 20:
            urgency_score = 20
        else:
            urgency_score = 10

    # Convert academic priority into points.
    priority_score = (priority - 1) * 10

    # Calculate final score.
    total_score = urgency_score + priority_score

    return {
        "score": total_score,
        "urgency_score": urgency_score,
        "priority_score": priority_score,
        "days_remaining": days_remaining,
        "status": "overdue" if days_remaining is not None and days_remaining < 0
                  else "active"
    }
