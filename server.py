import json
from pathlib import Path
import asyncio
from uuid import uuid4
from pydantic import BaseModel, Field, StrictBool
import harness
from typing import Literal
from contextlib import (
    asynccontextmanager,
    AsyncExitStack,
    suppress
)

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from web_security import install_web_security
from database import (
    initialize_database,
    get_connection,
    list_assignments_by_urgency
)


# -------- FILE PATHS --------

ROOT = Path(__file__).resolve().parent

FRONTEND_DIR = ROOT / "frontend"

STUDY_PLAN_FILE = ROOT / "study_plan.txt"

# -------- AGENT APPLICATION STATE --------

active_job = None

job_task = None

approval_future = None

APPROVAL_TIMEOUT = 180


# -------- APPLICATION STARTUP --------

@asynccontextmanager
async def lifespan(app: FastAPI):

    initialize_database()

    async with harness.client, AsyncExitStack() as stack:

        connected = await harness.connect_mcp(stack)

        if not connected:
            raise RuntimeError(
                "Unable to initialize MCP servers."
            )

        harness.WEB_APPROVAL_HANDLER = browser_approval

        print("[server] Coach Cram backend initialized.")
        print("[server] Agent and MCP tools are ready.")

        try:

            yield

        finally:

            if job_task is not None and not job_task.done():

                job_task.cancel()

                with suppress(asyncio.CancelledError):
                    await job_task

            harness.WEB_APPROVAL_HANDLER = None

            print("[server] Coach Cram backend stopped.")


app = FastAPI(
    title="Coach Cram API",
    description="Backend API for the Coach Cram study agent.",
    version="1.0.0",
    lifespan=lifespan,

    # Disable automatically generated API documentation
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)
install_web_security(app)


# -------- HEALTH CHECK --------

@app.get("/api/health")
def health_check():

    return {
        "status": "healthy",
    }


# -------- ASSIGNMENTS --------

@app.get("/api/assignments")
def get_assignments():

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
            ORDER BY id DESC
        """).fetchall()

    assignments = [
        dict(row) for row in rows
    ]

    return {
        "success": True,
        "count": len(assignments),
        "assignments": assignments
    }


# -------- UPCOMING ASSIGNMENTS --------

@app.get("/api/assignments/upcoming")
def get_upcoming_assignments():

    result = list_assignments_by_urgency(
        urgency="upcoming"
    )

    if result.startswith("Error:"):

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve upcoming assignments."
        )

    return json.loads(result)


# -------- SAVED STUDY PLAN --------

@app.get("/api/study-plan")
def get_study_plan():

    try:

        content = STUDY_PLAN_FILE.read_text(
            encoding="utf-8"
        )

        return {
            "success": True,
            "saved": True,
            "content": content
        }

    except FileNotFoundError:

        return {
            "success": True,
            "saved": False,
            "content": "No approved study plan is currently saved."
        }

    except (OSError, UnicodeError):

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve the saved study plan."
        )


# -------- DASHBOARD STATISTICS --------

@app.get("/api/dashboard")
def get_dashboard():

    with get_connection() as connection:

        row = connection.execute("""
            SELECT
                COUNT(*) AS total_assignments,

                COUNT(
                    CASE WHEN status = 'pending'
                    THEN 1 END
                ) AS pending_assignments,

                COUNT(
                    CASE WHEN status = 'in_progress'
                    THEN 1 END
                ) AS in_progress_assignments,

                COUNT(
                    CASE WHEN status = 'completed'
                    THEN 1 END
                ) AS completed_assignments,

                COALESCE(
                    SUM(
                        CASE
                            WHEN status != 'completed'
                            THEN estimated_hours
                            ELSE 0
                        END
                    ),
                    0
                ) AS remaining_estimated_hours

            FROM assignments
        """).fetchone()

    return {
        "success": True,
        "statistics": dict(row),
        "saved_study_plan": STUDY_PLAN_FILE.is_file()
    }


# -------- AGENT REQUEST MODELS --------

class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=10000
    )


class ApprovalRequest(BaseModel):

    approval_id: str
    approved: StrictBool

class AssignmentRequest(BaseModel):

    title: str = Field(min_length=1, max_length=250)

    course: str = Field(min_length=1, max_length=250)

    assignment_type: Literal[
        "discussion",
        "quiz",
        "reading",
        "homework",
        "lab",
        "essay",
        "exam",
        "project",
        "capstone",
        "other"
    ] = "other"

    due_at: str | None = None

    estimated_hours: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False
    )

    priority: Literal[
        "low",
        "medium",
        "high",
        "critical"
    ] = "medium"


class AssignmentStatusRequest(BaseModel):

    status: Literal[
        "pending",
        "in_progress",
        "completed"
    ]


# -------- BROWSER APPROVAL --------

async def browser_approval(name: str, args: dict):

    global approval_future

    if active_job is None:
        raise RuntimeError("No active agent job.")

    approval_future = (
        asyncio.get_running_loop().create_future()
    )

    active_job["approval"] = {
        "id": uuid4().hex,
        "tool": name,
        "arguments": json.loads(
            json.dumps(args, ensure_ascii=False)
        )
    }

    active_job["status"] = "awaiting_approval"

    try:

        return await asyncio.wait_for(
            approval_future,
            timeout=APPROVAL_TIMEOUT
        )

    finally:

        active_job["approval"] = None
        active_job["status"] = "running"

        approval_future = None


# -------- AGENT JOB EXECUTION --------

async def execute_job(job: dict, operation):

    try:

        job["reply"] = await operation()

        job["status"] = "completed"

    except asyncio.CancelledError:

        job["status"] = "cancelled"

        raise

    except Exception as error:

        print(
            f"[server] Agent job failed: "
            f"{type(error).__name__}"
        )

        job["status"] = "failed"

        job["reply"] = (
            "An error occurred while running Coach Cram. "
            "Check the server logs."
        )

    finally:

        job["approval"] = None

        job["pending_plan"] = (
            harness.PENDING_STUDY_PLAN is not None
        )


def start_job(operation):

    global active_job
    global job_task

    if job_task is not None and not job_task.done():

        raise HTTPException(
            status_code=409,
            detail="An agent request is already running."
        )

    active_job = {
        "id": uuid4().hex,
        "status": "running",
        "reply": None,
        "approval": None,
        "pending_plan": False
    }

    job_task = asyncio.create_task(
        execute_job(active_job, operation)
    )

    return {
        "job_id": active_job["id"],
        "status": "running"
    }

# -------- CHAT ENDPOINTS --------

@app.post("/api/chat")
async def chat(request: ChatRequest):

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    return start_job(
        lambda: harness.run_agent(message)
    )


@app.get("/api/chat/current")
async def get_current_job():

    if active_job is None:
        return {"status": "idle"}

    return active_job


@app.get("/api/chat/{job_id}")
async def get_chat_job(job_id: str):

    if active_job is None or active_job["id"] != job_id:

        raise HTTPException(
            status_code=404,
            detail="Agent job not found."
        )

    return active_job


@app.post("/api/chat/{job_id}/approval")
async def submit_approval(
    job_id: str,
    request: ApprovalRequest
):

    if active_job is None or active_job["id"] != job_id:

        raise HTTPException(
            status_code=404,
            detail="Agent job not found."
        )

    approval = active_job.get("approval")

    if (
        approval is None
        or approval["id"] != request.approval_id
        or approval_future is None
        or approval_future.done()
    ):

        raise HTTPException(
            status_code=409,
            detail="No matching pending approval."
        )

    approval_future.set_result(
        request.approved
    )

    return {
        "success": True,
        "approved": request.approved
    }


# -------- STUDY PLAN APPROVAL --------

@app.post("/api/study-plan/save")
async def save_study_plan():

    if harness.PENDING_STUDY_PLAN is None:

        raise HTTPException(
            status_code=409,
            detail="No pending study plan is available."
        )

    return start_job(
        harness.approve_pending_study_plan
    )

# -------- ASSIGNMENT APPROVAL --------

async def execute_assignment_change(
    tool_name,
    arguments,
    operation
):

    trace = harness.Trace(harness.MODEL)

    harness.SESSION_RUN_IDS.add(trace.run_id)

    status = "failed"

    try:

        approved = await harness.request_approval(
            name=tool_name,
            args=arguments,
            trace=trace,
            step=1,
            tool_call_id=uuid4().hex
        )

        if not approved:

            status = "rejected"

            return (
                "Assignment change rejected. "
                "Your assignments have not changed."
            )

        result = operation()

        if result.lower().startswith("error:"):

            return result

        data = json.loads(result)

        if not data.get("success"):

            return data.get(
                "message",
                "Unable to modify the assignment."
            )

        # Prevent approval of an outdated study proposal
        harness.PENDING_STUDY_PLAN = None

        trace.log(
            "assignment_change_completed",
            tool=tool_name
        )

        status = "completed"

        return data.get(
            "message",
            "Assignment successfully updated."
        )

    except Exception as error:

        trace.log(
            "assignment_change_failed",
            error_type=type(error).__name__
        )

        print(f"[server] Assignment change failed: {error}")

        return "Unable to modify the assignment."

    finally:

        trace.finish(status)

def get_assignment_record(assignment_id: int):

    with get_connection() as connection:

        row = connection.execute("""
            SELECT *
            FROM assignments
            WHERE id = ?
        """, (assignment_id,)).fetchone()

    if row is None:

        raise HTTPException(
            status_code=404,
            detail="Assignment not found."
        )

    return dict(row)

# -------- CREATE ASSIGNMENT --------

@app.post("/api/assignments/create")
async def create_assignment(request: AssignmentRequest):

    arguments = request.model_dump()

    if arguments["estimated_hours"] is None:

        arguments["estimated_hours"] = (
            harness.estimate_assignment_hours(
                arguments["assignment_type"]
            )
        )

    return start_job(
        lambda: execute_assignment_change(
            "add_assignment",
            arguments,
            lambda: harness.add_assignment(**arguments)
        )
    )


# -------- EDIT ASSIGNMENT --------

@app.post("/api/assignments/{assignment_id}/edit")
async def edit_assignment(
    assignment_id: int,
    request: AssignmentRequest
):

    current = get_assignment_record(assignment_id)

    arguments = request.model_dump(
        exclude_none=True
    )

    return start_job(
        lambda: execute_assignment_change(
            "update_assignment",
            {
                "assignment_id": assignment_id,
                "current_title": current["title"],
                "changes": arguments
            },
            lambda: harness.update_assignment(
                assignment_id,
                **arguments
            )
        )
    )


# -------- UPDATE ASSIGNMENT STATUS --------

@app.post("/api/assignments/{assignment_id}/status")
async def change_assignment_status(
    assignment_id: int,
    request: AssignmentStatusRequest
):

    current = get_assignment_record(assignment_id)

    return start_job(
        lambda: execute_assignment_change(
            "update_assignment_status",
            {
                "assignment_id": assignment_id,
                "title": current["title"],
                "previous_status": current["status"],
                "new_status": request.status
            },
            lambda: harness.update_assignment_status(
                assignment_id,
                request.status
            )
        )
    )


# -------- DELETE ASSIGNMENT --------

@app.post("/api/assignments/{assignment_id}/delete")
async def remove_assignment(assignment_id: int):

    current = get_assignment_record(assignment_id)

    return start_job(
        lambda: execute_assignment_change(
            "delete_assignment",
            {
                "assignment_id": assignment_id,
                "title": current["title"],
                "course": current["course"]
            },
            lambda: harness.delete_assignment(
                assignment_id
            )
        )
    )

# -------- FRONTEND --------
# This must be placed after the API routes.

app.mount(
    "/",
    StaticFiles(
        directory=FRONTEND_DIR,
        html=True
    ),
    name="frontend"
)