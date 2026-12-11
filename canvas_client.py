import os
import json
import requests

from pathlib import Path
from dotenv import load_dotenv
from urllib.parse import urlsplit
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from urgency import (
    DEFAULT_TIMEZONE,
    calculate_urgency,
    URGENCY_ORDER
)


ROOT = Path(__file__).resolve().parent

load_dotenv(ROOT / ".env")


# -------- CANVAS CONFIGURATION --------

CANVAS_BASE_URL = os.getenv(
    "CANVAS_BASE_URL", ""
).strip().rstrip("/")

CANVAS_API_TOKEN = os.getenv(
    "CANVAS_API_TOKEN", ""
).strip()

CANVAS_TIMEOUT = 15

MAX_CANVAS_PAGES = 20


# -------- CONFIGURATION VALIDATION --------

def validate_canvas_configuration():
    """Verify that Canvas credentials are configured."""

    if not CANVAS_BASE_URL:
        raise RuntimeError(
            "CANVAS_BASE_URL is not configured."
        )

    if not CANVAS_API_TOKEN:
        raise RuntimeError(
            "CANVAS_API_TOKEN is not configured."
        )

    parsed = urlsplit(CANVAS_BASE_URL)

    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            "Canvas requires a valid HTTPS base URL."
        )


# -------- CANVAS API REQUESTS --------

def canvas_get(
    endpoint: str,
    params: dict | None = None
) -> list:
    """Retrieve paginated information from Canvas."""

    validate_canvas_configuration()

    if not endpoint.startswith("/api/v1/"):
        raise ValueError("Invalid Canvas API endpoint.")

    url = CANVAS_BASE_URL + endpoint

    base = urlsplit(CANVAS_BASE_URL)

    results = []

    visited_urls = set()

    with requests.Session() as session:

        session.headers.update({
            "Authorization": (
                f"Bearer {CANVAS_API_TOKEN}"
            ),
            "Accept": "application/json"
        })

        for page in range(MAX_CANVAS_PAGES):

            parsed = urlsplit(url)

            # Never send credentials to another host
            if (
                parsed.scheme != "https"
                or parsed.netloc != base.netloc
                or parsed.path != endpoint
                or parsed.fragment
            ):
                raise PermissionError(
                    "Unapproved Canvas request URL."
                )

            if url in visited_urls:
                raise RuntimeError(
                    "Canvas pagination loop detected."
                )

            visited_urls.add(url)

            try:

                response = session.get(
                    url,
                    params=params,
                    timeout=CANVAS_TIMEOUT,
                    allow_redirects=False
                )

            except requests.exceptions.Timeout:
                raise RuntimeError(
                    "Canvas API request timed out."
                ) from None

            except requests.exceptions.RequestException:
                raise RuntimeError(
                    "Could not connect to Canvas."
                ) from None

            # Prevent automatic redirects
            if 300 <= response.status_code < 400:
                raise RuntimeError(
                    "Canvas returned an unexpected redirect."
                )

            if response.status_code == 401:
                raise RuntimeError(
                    "Canvas authentication failed. "
                    "Check your API token."
                )

            if response.status_code == 403:
                raise RuntimeError(
                    "Canvas denied access."
                )

            if response.status_code == 429:
                raise RuntimeError(
                    "Canvas API rate limit reached."
                )

            if response.status_code != 200:
                raise RuntimeError(
                    f"Canvas returned HTTP "
                    f"{response.status_code}."
                )

            try:
                data = response.json()

            except ValueError:
                raise RuntimeError(
                    "Canvas returned invalid JSON."
                ) from None

            if not isinstance(data, list):
                raise RuntimeError(
                    "Unexpected Canvas response format."
                )

            results.extend(data)

            # Retrieve the next page if available
            next_page = response.links.get(
                "next", {}
            ).get("url")

            if not next_page:
                return results

            url = next_page

            # Pagination URLs already contain parameters
            params = None

    raise RuntimeError(
        "Canvas pagination limit reached. "
        "Results may be incomplete."
    )


# -------- COURSE RETRIEVAL --------

def list_canvas_courses() -> str:
    """Retrieve active Canvas student courses."""

    try:

        courses = canvas_get(
            "/api/v1/courses",
            params={
                "enrollment_type": "student",
                "enrollment_state": "active",
                "per_page": 50
            }
        )

        normalized_courses = [
            {
                "course_id": course["id"],
                "name": course.get("name"),
                "course_code": course.get("course_code")
            }
            for course in courses
        ]

        normalized_courses.sort(
            key=lambda course: (
                course["name"] or ""
            ).lower()
        )

        return json.dumps({
            "success": True,
            "course_count": len(normalized_courses),
            "courses": normalized_courses
        }, ensure_ascii=False)

    except Exception as error:

        return f"Error: {error}"

# -------- ASSIGNMENT RETRIEVAL --------

def list_canvas_assignments(
    course_id: int,
    scope: str = "all"
) -> str:
    """Retrieve assignments for a specific Canvas course."""

    valid_scopes = {
        "all",
        "upcoming",
        "overdue",
        "unscheduled"
    }

    if type(course_id) is not int or course_id <= 0:
        return "Error: Invalid Canvas course ID."

    if scope not in valid_scopes:
        return "Error: Invalid assignment scope."

    try:

        # Retrieve available courses
        course_result = list_canvas_courses()

        if course_result.startswith("Error:"):
            return course_result

        courses = json.loads(course_result)["courses"]

        course = next(
            (
                course for course in courses
                if course["course_id"] == course_id
            ),
            None
        )

        if course is None:
            return "Error: Canvas course not found."

        # Retrieve assignments from the selected course
        raw_assignments = canvas_get(
            f"/api/v1/courses/{course_id}/assignments",
            params={
                "include[]": ["submission"],
                "override_assignment_dates": "true",
                "per_page": 50
            }
        )

        now = datetime.now(
            ZoneInfo(DEFAULT_TIMEZONE)
        )

        assignments = []

        for raw in raw_assignments:

            # Skip explicitly unpublished assignments
            if raw.get("published") is False:
                continue

            submission = raw.get("submission") or {}

            due_at = raw.get("due_at")

            # Normalize deadline to UTC
            if due_at is not None:

                deadline = datetime.fromisoformat(due_at)

                if deadline.tzinfo is None:
                    raise ValueError(
                        "Canvas returned a deadline "
                        "without timezone information."
                    )

                due_at = deadline.astimezone(
                    timezone.utc
                ).isoformat()

            # Calculate urgency using existing logic
            urgency_information = calculate_urgency(
                due_at,
                now=now
            )

            assignment = {
                "canvas_assignment_id": raw["id"],
                "canvas_course_id": course_id,
                "title": raw["name"],
                "course": course["name"],
                "due_at": due_at,
                "points_possible": raw.get(
                    "points_possible"
                ),
                "submission_types": raw.get(
                    "submission_types", []
                ),
                "submission_status": submission.get(
                    "workflow_state", "unknown"
                ),
                "submitted_at": submission.get(
                    "submitted_at"
                ),
                "missing": submission.get("missing"),
                "excused": submission.get("excused"),
                "redo_requested": submission.get(
                    "redo_request"
                )
            }

            assignment.update(urgency_information)

            assignments.append(assignment)

        # -------- FILTER ASSIGNMENTS --------

        if scope == "upcoming":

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

        elif scope == "overdue":

            assignments = [
                assignment
                for assignment in assignments
                if assignment["urgency"] == "overdue"
            ]

        elif scope == "unscheduled":

            assignments = [
                assignment
                for assignment in assignments
                if assignment["urgency"] == "unscheduled"
            ]

        # -------- SORT ASSIGNMENTS --------

        assignments.sort(
            key=lambda assignment: (
                URGENCY_ORDER[assignment["urgency"]],
                assignment["due_at"] or "",
                assignment["canvas_assignment_id"]
            )
        )

        return json.dumps({
            "success": True,
            "course_id": course_id,
            "course_name": course["name"],
            "scope": scope,
            "current_time": now.isoformat(),
            "timezone": DEFAULT_TIMEZONE,
            "assignment_count": len(assignments),
            "assignments": assignments
        }, ensure_ascii=False)

    except RuntimeError as error:

        return f"Error: {error}"

    except Exception as error:

        return (
            "Error: Could not process Canvas assignments. "
            f"Error type: {type(error).__name__}"
        )