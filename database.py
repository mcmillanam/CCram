import sqlite3

from pathlib import Path
from contextlib import contextmanager
import json
import math
from datetime import datetime, timezone
from estimation import (
    normalize_assignment_type,
    estimate_assignment_hours
)
from zoneinfo import ZoneInfo
from urgency import (
    DEFAULT_TIMEZONE,
    URGENCY_ORDER,
    PRIORITY_ORDER,
    calculate_urgency
)


ROOT = Path(__file__).resolve().parent

DATABASE_PATH = ROOT / "coach_cram.db"


# -------- DATABASE CONNECTION --------

@contextmanager
def get_connection():
    """Open and safely close a database connection."""

    connection = sqlite3.connect(DATABASE_PATH)

    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        yield connection

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

def migrate_assignment_schema(connection):
    """Add Canvas integration fields to existing databases."""

    columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(assignments)"
        ).fetchall()
    }

    if "source" not in columns:

        connection.execute("""
            ALTER TABLE assignments
            ADD COLUMN source TEXT NOT NULL
            DEFAULT 'manual'
        """)

    if "canvas_course_id" not in columns:

        connection.execute("""
            ALTER TABLE assignments
            ADD COLUMN canvas_course_id INTEGER
        """)

    if "canvas_assignment_id" not in columns:

        connection.execute("""
            ALTER TABLE assignments
            ADD COLUMN canvas_assignment_id INTEGER
        """)

    # Prevent duplicate Canvas imports
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
            idx_unique_canvas_assignment
        ON assignments (
            canvas_course_id,
            canvas_assignment_id
        )
        WHERE canvas_course_id IS NOT NULL
        AND canvas_assignment_id IS NOT NULL
    """)

# -------- DATABASE INITIALIZATION --------

def initialize_database():
    """Create the database tables if they do not exist."""

    with get_connection() as connection:

        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS assignments (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                title TEXT NOT NULL,

                course TEXT NOT NULL,

                description TEXT DEFAULT '',

                assignment_type TEXT NOT NULL
                    DEFAULT 'other',

                due_at TEXT,

                estimated_hours REAL
                    CHECK (estimated_hours >= 0),

                priority TEXT NOT NULL
                    DEFAULT 'medium'
                    CHECK (priority IN (
                        'low',
                        'medium',
                        'high',
                        'critical'
                    )),

                status TEXT NOT NULL
                    DEFAULT 'pending'
                    CHECK (status IN (
                        'pending',
                        'in_progress',
                        'completed'
                    )),

                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,

                updated_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            )
        """)
        migrate_assignment_schema(connection)    
    print("[database] Database initialized successfully.")

# -------- ASSIGNMENT CONFIGURATION --------

VALID_STATUSES = {
    "pending",
    "in_progress",
    "completed"
}

VALID_PRIORITIES = {
    "low",
    "medium",
    "high",
    "critical"
}


# -------- CREATE ASSIGNMENT --------

def add_assignment(
    title: str,
    course: str,
    description: str = "",
    assignment_type: str = "other",
    due_at: str | None = None,
    estimated_hours: float | None = None,
    priority: str = "medium"
) -> str:
    """Create a new assignment in the database."""

    if not title.strip() or not course.strip():
        return "Error: Title and course are required."

    if priority not in VALID_PRIORITIES:
        return "Error: Invalid assignment priority."

    # Normalize the assignment category
    assignment_type = normalize_assignment_type(
        assignment_type
    )

    # Estimate hours when none were provided
    if estimated_hours is None:
        estimated_hours = estimate_assignment_hours(
            assignment_type
        )

    if estimated_hours is not None:
        if (
            not math.isfinite(estimated_hours)
            or estimated_hours < 0
        ):
            return "Error: Invalid estimated hours."

    # Normalize deadlines to UTC
    if due_at is not None:

        try:
            deadline = datetime.fromisoformat(due_at)

            if deadline.tzinfo is None:
                return "Error: Deadline requires a timezone."

            due_at = deadline.astimezone(
                timezone.utc
            ).isoformat()

        except ValueError:
            return "Error: Invalid deadline format."

    with get_connection() as connection:

        cursor = connection.execute("""
            INSERT INTO assignments (
                title,
                course,
                description,
                assignment_type,
                due_at,
                estimated_hours,
                priority
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            title.strip(),
            course.strip(),
            description,
            assignment_type,
            due_at,
            estimated_hours,
            priority
        ))

        assignment_id = cursor.lastrowid

    return json.dumps({
        "success": True,
        "assignment_id": assignment_id,
        "title": title.strip(),
        "course": course.strip(),
        "assignment_type": assignment_type,
        "due_at": due_at,
        "estimated_hours": estimated_hours,
        "priority": priority,
        "status": "pending",
        "message": "Assignment successfully created."
    })


# -------- READ ASSIGNMENTS --------

def list_assignments(
    status: str = "all",
    limit: int = 20,
    offset: int = 0
) -> str:
    """Retrieve assignments from the database."""

    if status != "all" and status not in VALID_STATUSES:
        return "Error: Invalid assignment status."

    if not 1 <= limit <= 50:
        return "Error: Limit must be between 1 and 50."

    if offset < 0:
        return "Error: Offset cannot be negative."

    query = """
        SELECT
            id,
            title,
            course,
            assignment_type,
            due_at,
            estimated_hours,
            priority,
            status
        FROM assignments
    """

    parameters = []

    if status != "all":

        query += " WHERE status = ?"
        parameters.append(status)

    query += " ORDER BY id DESC LIMIT ? OFFSET ?"

    parameters.extend([limit, offset])

    with get_connection() as connection:

        rows = connection.execute(
            query,
            parameters
        ).fetchall()

    assignments = [dict(row) for row in rows]

    return json.dumps({
        "count": len(assignments),
        "offset": offset,
        "limit": limit,
        "assignments": assignments
    }, ensure_ascii=False)


# -------- UPDATE ASSIGNMENT --------

def update_assignment_status(
    assignment_id: int,
    status: str
) -> str:
    """Change an assignment's completion status."""

    if status not in VALID_STATUSES:
        return "Error: Invalid assignment status."

    with get_connection() as connection:

        cursor = connection.execute("""
            UPDATE assignments
            SET status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (
            status,
            assignment_id
        ))

        if cursor.rowcount == 0:
            return "Error: Assignment not found."

    return json.dumps({
        "success": True,
        "assignment_id": assignment_id,
        "status": status,
        "message": "Assignment status updated."
    })

# -------- GENERAL ASSIGNMENT EDITING --------

def update_assignment(
    assignment_id: int,
    title: str | None = None,
    course: str | None = None,
    description: str | None = None,
    assignment_type: str | None = None,
    due_at: str | None = None,
    estimated_hours: float | None = None,
    priority: str | None = None
) -> str:
    """Update selected fields of an existing assignment."""

    changes = {}

    # Validate and prepare title
    if title is not None:
        if not title.strip():
            return "Error: Title cannot be empty."

        changes["title"] = title.strip()

    # Validate and prepare course
    if course is not None:
        if not course.strip():
            return "Error: Course cannot be empty."

        changes["course"] = course.strip()

    # Update description
    if description is not None:
        changes["description"] = description

    # Normalize assignment type
    if assignment_type is not None:
        changes["assignment_type"] = (
            normalize_assignment_type(assignment_type)
        )

    # Validate and normalize deadline
    if due_at is not None:

        try:
            deadline = datetime.fromisoformat(due_at)

            if deadline.tzinfo is None:
                return "Error: Deadline requires a timezone."

            changes["due_at"] = deadline.astimezone(
                timezone.utc
            ).isoformat()

        except ValueError:
            return "Error: Invalid deadline format."

    # Validate estimated hours
    if estimated_hours is not None:

        if (
            isinstance(estimated_hours, bool)
            or not isinstance(estimated_hours, (int, float))
            or not math.isfinite(estimated_hours)
            or estimated_hours < 0
        ):
            return "Error: Invalid estimated hours."

        changes["estimated_hours"] = estimated_hours

    # Validate priority
    if priority is not None:

        if priority not in VALID_PRIORITIES:
            return "Error: Invalid assignment priority."

        changes["priority"] = priority

    # Prevent empty updates
    if not changes:
        return "Error: No assignment changes were provided."

    # Construct the SQL update statement
    set_clause = ", ".join(
        f"{column} = ?"
        for column in changes
    )

    parameters = list(changes.values())

    parameters.append(assignment_id)

    with get_connection() as connection:

        cursor = connection.execute(
            f"""
            UPDATE assignments
            SET {set_clause},
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            parameters
        )

        if cursor.rowcount == 0:
            return "Error: Assignment not found."

    return json.dumps({
        "success": True,
        "assignment_id": assignment_id,
        "updated_fields": changes,
        "message": "Assignment successfully updated."
    })

# -------- DELETE ASSIGNMENT --------

def delete_assignment(
    assignment_id: int
) -> str:
    """Delete an assignment from the database."""

    with get_connection() as connection:

        cursor = connection.execute("""
            DELETE FROM assignments
            WHERE id = ?
        """, (assignment_id,))

        if cursor.rowcount == 0:
            return "Error: Assignment not found."

    return json.dumps({
        "success": True,
        "assignment_id": assignment_id,
        "message": "Assignment successfully deleted."
    })

# -------- DEADLINE-BASED RETRIEVAL --------

def list_assignments_by_urgency(
    urgency: str = "all",
    limit: int = 20,
    offset: int = 0
) -> str:
    """Retrieve incomplete assignments ordered by urgency."""

    valid_urgencies = {
        "all",
        "overdue",
        "today",
        "tomorrow",
        "due_soon",
        "later",
        "unscheduled",
        "upcoming"
    }

    if urgency not in valid_urgencies:
        return "Error: Invalid urgency filter."

    if type(limit) is not int or not 1 <= limit <= 50:
        return "Error: Limit must be between 1 and 50."

    if type(offset) is not int or offset < 0:
        return "Error: Invalid offset."

    # Use the same current time for every assignment
    now = datetime.now(
        ZoneInfo(DEFAULT_TIMEZONE)
    )

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                id,
                title,
                course,
                assignment_type,
                due_at,
                estimated_hours,
                priority,
                status
            FROM assignments
            WHERE status IN ('pending', 'in_progress')
        """).fetchall()

    assignments = []

    for row in rows:

        assignment = dict(row)

        # Calculate urgency dynamically
        urgency_information = calculate_urgency(
            assignment["due_at"],
            now=now
        )

        assignment.update(urgency_information)

        assignments.append(assignment)

    # Filter by requested urgency
    if urgency == "upcoming":

        assignments = [
            assignment
            for assignment in assignments
            if assignment["urgency"] in {
                "today",
                "tomorrow",
                "due_soon",
                "later"
            }
        ]

    elif urgency != "all":

        assignments = [
            assignment
            for assignment in assignments
            if assignment["urgency"] == urgency
        ]

    # Sort by urgency, deadline, priority, then ID
    assignments.sort(
        key=lambda assignment: (
            URGENCY_ORDER[assignment["urgency"]],
            assignment["due_at"] or "",
            PRIORITY_ORDER[assignment["priority"]],
            assignment["id"]
        )
    )

    total_matches = len(assignments)

    # Paginate results
    assignments = assignments[
        offset:offset + limit
    ]

    return json.dumps({
        "current_time": now.isoformat(),
        "timezone": DEFAULT_TIMEZONE,
        "urgency_filter": urgency,
        "total_matches": total_matches,
        "returned_count": len(assignments),
        "offset": offset,
        "limit": limit,
        "has_more": (
            offset + len(assignments) < total_matches
        ),
        "assignments": assignments
    }, ensure_ascii=False)

if __name__ == "__main__":
    initialize_database()