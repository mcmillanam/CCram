import re

DEFAULT_ASSIGNMENT_HOURS = {
    "discussion": 0.5,
    "quiz": 1.0,
    "reading": 1.5,
    "homework": 2.0,
    "lab": 3.0,
    "essay": 4.0,
    "exam": 5.0,
    "project": 8.0,
    "capstone": 15.0,
    "other": 2.0
}


ASSIGNMENT_TYPE_ALIASES = {
    "test": "exam",
    "midterm": "exam",
    "final exam": "exam",
    "exam preparation": "exam",
    "exam review": "exam",
    "assignment": "homework",
    "problem set": "homework",
    "research paper": "essay",
    "paper": "essay",
    "laboratory": "lab",
    "final project": "project"
}


def normalize_assignment_type(
    assignment_type: str
) -> str:
    """Convert assignment types into standard categories."""

    assignment_type = assignment_type.strip().lower()

    assignment_type = ASSIGNMENT_TYPE_ALIASES.get(
        assignment_type,
        assignment_type
    )

    if assignment_type not in DEFAULT_ASSIGNMENT_HOURS:
        return "other"

    return assignment_type


def estimate_assignment_hours(
    assignment_type: str
) -> float:
    """Return the default estimated hours for an assignment."""

    assignment_type = normalize_assignment_type(
        assignment_type
    )

    return DEFAULT_ASSIGNMENT_HOURS[assignment_type]

def classify_canvas_assignment(
    title: str,
    submission_types: list
) -> str:
    """Infer an assignment category from Canvas metadata."""

    title = title.lower().strip()

    classification_rules = [
        ("capstone", r"\bcapstone\b"),
        ("exam", r"\b(exam|midterm|test)\b"),
        ("project", r"\bproject\b"),
        ("quiz", r"\bquiz\b"),
        ("lab", r"\b(lab|laboratory)\b"),
        ("essay", r"\b(essay|paper|report|journal)\b"),
        ("homework", r"\b(homework|problem set)\b"),
        ("reading", r"\breading\b"),
        ("discussion", r"\bdiscussion\b")
    ]

    for assignment_type, pattern in classification_rules:

        if re.search(pattern, title):
            return assignment_type

    if "discussion_topic" in submission_types:
        return "discussion"

    if "online_quiz" in submission_types:
        return "quiz"

    return "other"