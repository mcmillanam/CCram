from datetime import datetime
from zoneinfo import ZoneInfo


DEFAULT_TIMEZONE = "America/Chicago"


URGENCY_ORDER = {
    "overdue": 0,
    "today": 1,
    "tomorrow": 2,
    "due_soon": 3,
    "later": 4,
    "unscheduled": 5
}


PRIORITY_ORDER = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3
}


def calculate_urgency(
    due_at: str | None,
    now: datetime | None = None
) -> dict:
    """Calculate assignment urgency using its deadline."""

    local_timezone = ZoneInfo(DEFAULT_TIMEZONE)

    if now is None:
        now = datetime.now(local_timezone)
    else:
        if now.tzinfo is None:
            raise ValueError("Current time requires a timezone.")

        now = now.astimezone(local_timezone)

    # Assignment does not have a deadline
    if due_at is None:
        return {
            "urgency": "unscheduled",
            "days_until_due": None,
            "local_deadline": None
        }

    # Convert stored UTC deadline to local time
    deadline = datetime.fromisoformat(due_at)

    if deadline.tzinfo is None:
        raise ValueError("Deadline requires a timezone.")

    local_deadline = deadline.astimezone(
        local_timezone
    )

    # Calculate calendar days remaining
    days_until_due = (
        local_deadline.date() - now.date()
    ).days

    # Determine urgency
    if deadline.timestamp() <= now.timestamp():
        urgency = "overdue"

    elif days_until_due == 0:
        urgency = "today"

    elif days_until_due == 1:
        urgency = "tomorrow"

    elif days_until_due <= 7:
        urgency = "due_soon"

    else:
        urgency = "later"

    return {
        "urgency": urgency,
        "days_until_due": days_until_due,
        "local_deadline": local_deadline.isoformat()
    }