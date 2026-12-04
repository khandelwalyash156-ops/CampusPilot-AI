

from datetime import date

from decision_engine.priorities import calculate_priority_score


def generate_recommendations(
    events,
    goals,
    today: date | None = None,
    limit: int = 5
) -> list[dict]:

    if limit < 1:
        raise ValueError("Limit must be at least 1")

    recommendations = []

    # Process academic events.
    for event in events:
        due_date = event.event_date
        priority = event.priority if event.priority is not None else 3

        score_data = calculate_priority_score(
            due_date=due_date,
            priority=priority,
            completed=event.completed,
            today=today
        )

        if score_data["status"] == "completed":
            continue

        recommendations.append({
            "task_id": event.id,
            "task_type": "academic_event",
            "title": event.title,
            "event_type": event.event_type,
            "due_date": due_date,
            "priority": priority,
            "reason": (
                f"Deadline is today."
                if score_data["days_remaining"] == 0
                else f"Overdue by {abs(score_data['days_remaining'])} days."
                if score_data["status"] == "overdue"
                else f"Due in {score_data['days_remaining']} days."
                if score_data["days_remaining"] is not None
                else "Important academic event without a deadline."
            ),
            **score_data
        })

    # Process academic goals.
    for goal in goals:
        due_date = goal.target_date
        priority = goal.priority if goal.priority is not None else 3

        score_data = calculate_priority_score(
            due_date=due_date,
            priority=priority,
            completed=goal.completed,
            today=today
        )

        if score_data["status"] == "completed":
            continue

        recommendations.append({
            "task_id": goal.id,
            "task_type": "academic_goal",
            "title": goal.title,
            "event_type": "goal",
            "due_date": due_date,
            "priority": priority,
            "reason": (
                f"Goal deadline is today."
                if score_data["days_remaining"] == 0
                else f"Goal is overdue by {abs(score_data['days_remaining'])} days."
                if score_data["status"] == "overdue"
                else f"Goal deadline is in {score_data['days_remaining']} days."
                if score_data["days_remaining"] is not None
                else "Continue working towards this academic goal."
            ),
            **score_data
        })

    # Sort by score, deadline, then assigned priority.
    recommendations.sort(
        key=lambda task: (
            -task["score"],
            task["days_remaining"]
            if task["days_remaining"] is not None
            else float("inf"),
            -task["priority"]
        )
    )

    return recommendations[:limit]
