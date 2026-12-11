import json

from canvas_client import list_canvas_assignments
from database import get_connection

from estimation import (
    classify_canvas_assignment,
    estimate_assignment_hours
)


MAX_IMPORT_BATCH = 10


# -------- DUPLICATE DETECTION --------

def get_imported_canvas_ids() -> set:
    """Retrieve Canvas identifiers already stored locally."""

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                canvas_course_id,
                canvas_assignment_id
            FROM assignments
            WHERE canvas_course_id IS NOT NULL
            AND canvas_assignment_id IS NOT NULL
        """).fetchall()

    return {
        (
            row["canvas_course_id"],
            row["canvas_assignment_id"]
        )
        for row in rows
    }


# -------- SUBMISSION STATUS CHECK --------

def get_skip_reason(assignment: dict) -> str | None:
    """Determine whether an assignment needs separate review."""

    if assignment.get("excused") is True:
        return "Assignment is excused."

    submission_types = set(
        assignment.get("submission_types") or []
    )

    actionable_types = {
        "online_upload",
        "online_text_entry",
        "online_url",
        "online_quiz",
        "online_media_recording",
        "discussion_topic",
        "external_tool",
        "student_annotation"
    }

    if not submission_types.intersection(
        actionable_types
    ):
        return "No recognized online submission requirement."

    # Reassigned work may require additional effort
    if assignment.get("redo_requested") is True:
        return None

    submission_status = assignment.get(
        "submission_status",
        "unknown"
    )

    if submission_status in {
        "submitted",
        "graded",
        "pending_review"
    }:
        return "Already submitted or graded; review separately."

    if submission_status != "unsubmitted":
        return "Submission status requires manual review."

    if assignment.get("submitted_at") is not None:
        return "Existing submission requires manual review."

    return None


# -------- IMPORT PREPARATION --------

def prepare_canvas_import(
    course_id: int,
    scope: str = "upcoming"
) -> str:
    """Prepare an import proposal without modifying SQLite."""

    canvas_result = list_canvas_assignments(
        course_id,
        scope
    )

    if canvas_result.startswith("Error:"):
        return canvas_result

    canvas_data = json.loads(canvas_result)

    existing_ids = get_imported_canvas_ids()

    candidates = []
    duplicates = []
    skipped = []

    for assignment in canvas_data["assignments"]:

        canvas_key = (
            assignment["canvas_course_id"],
            assignment["canvas_assignment_id"]
        )

        # Check whether the assignment is already stored
        if canvas_key in existing_ids:

            duplicates.append({
                "title": assignment["title"],
                "canvas_assignment_id": (
                    assignment["canvas_assignment_id"]
                )
            })

            continue

        # Check whether the assignment requires review
        skip_reason = get_skip_reason(assignment)

        if skip_reason is not None:

            skipped.append({
                "title": assignment["title"],
                "reason": skip_reason
            })

            continue

        # Classify the assignment
        assignment_type = classify_canvas_assignment(
            assignment["title"],
            assignment["submission_types"]
        )

        # Estimate the required study time
        estimated_hours = estimate_assignment_hours(
            assignment_type
        )

        # Prepare the proposed database record
        candidate = {
            "title": assignment["title"],
            "course": assignment["course"],
            "assignment_type": assignment_type,
            "due_at": assignment["due_at"],
            "estimated_hours": estimated_hours,
            "priority": "medium",
            "status": "pending",
            "source": "canvas",
            "canvas_course_id": (
                assignment["canvas_course_id"]
            ),
            "canvas_assignment_id": (
                assignment["canvas_assignment_id"]
            )
        }

        candidates.append(candidate)

        # Prevent duplicates within the proposal
        existing_ids.add(canvas_key)

    total_candidates = len(candidates)

    candidates = candidates[:MAX_IMPORT_BATCH]

    total_hours = sum(
        assignment["estimated_hours"]
        for assignment in candidates
    )

    return json.dumps({
        "success": True,
        "course_name": canvas_data["course_name"],
        "scope": scope,
        "retrieved_count": (
            canvas_data["assignment_count"]
        ),
        "total_candidates": total_candidates,
        "candidate_count": len(candidates),
        "duplicate_count": len(duplicates),
        "skipped_count": len(skipped),
        "has_more_candidates": (
            total_candidates > len(candidates)
        ),
        "estimated_total_hours": total_hours,
        "candidates": candidates,
        "duplicates": duplicates,
        "skipped": skipped,
        "database_modified": False
    }, ensure_ascii=False)

# -------- EXECUTE APPROVED IMPORT --------

def import_canvas_assignments(
    candidates: list
) -> str:
    """Store prepared and approved Canvas assignments."""

    if not isinstance(candidates, list):
        return "Error: Invalid import candidates."

    if not 1 <= len(candidates) <= MAX_IMPORT_BATCH:
        return "Error: Invalid import batch size."

    imported = []
    duplicates = []

    with get_connection() as connection:

        # Begin a single database transaction
        connection.execute("BEGIN IMMEDIATE")

        for assignment in candidates:

            # Validate assignment source
            if (
                assignment["source"] != "canvas"
                or assignment["status"] != "pending"
            ):
                raise ValueError(
                    "Invalid Canvas assignment record."
                )

            # Check for duplicates again before insertion
            existing = connection.execute("""
                SELECT id
                FROM assignments
                WHERE canvas_course_id = ?
                AND canvas_assignment_id = ?
            """, (
                assignment["canvas_course_id"],
                assignment["canvas_assignment_id"]
            )).fetchone()

            if existing is not None:

                duplicates.append({
                    "title": assignment["title"],
                    "assignment_id": existing["id"]
                })

                continue

            # Insert the approved assignment
            cursor = connection.execute("""
                INSERT INTO assignments (
                    title,
                    course,
                    assignment_type,
                    due_at,
                    estimated_hours,
                    priority,
                    status,
                    source,
                    canvas_course_id,
                    canvas_assignment_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                assignment["title"],
                assignment["course"],
                assignment["assignment_type"],
                assignment["due_at"],
                assignment["estimated_hours"],
                assignment["priority"],
                assignment["status"],
                assignment["source"],
                assignment["canvas_course_id"],
                assignment["canvas_assignment_id"]
            ))

            imported.append({
                "assignment_id": cursor.lastrowid,
                "title": assignment["title"],
                "estimated_hours": (
                    assignment["estimated_hours"]
                )
            })

    return json.dumps({
        "success": True,
        "imported_count": len(imported),
        "duplicate_count": len(duplicates),
        "estimated_total_hours": sum(
            assignment["estimated_hours"]
            for assignment in imported
        ),
        "imported": imported,
        "duplicates": duplicates,
        "database_modified": bool(imported)
    }, ensure_ascii=False)