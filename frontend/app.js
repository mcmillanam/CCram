// -------- API COMMUNICATION --------

async function fetchAPI(endpoint) {

    const response = await fetch(endpoint, {
        cache: "no-store"
    });

    if (!response.ok) {

        throw new Error(
            `Request failed: ${response.status}`
        );
    }

    return await response.json();
}


// -------- ERROR HANDLING --------

function showError(error) {

    document.getElementById(
        "error-message"
    ).textContent = error.message;
}

function clearError() {

    document.getElementById(
        "error-message"
    ).textContent = "";
}

async function runSafely(action) {

    clearError();

    try {
        await action();
    } catch (error) {
        showError(error);
    }
}


// -------- HEALTH CHECK --------

async function checkHealth() {

    const status = document.getElementById(
        "connection-status"
    );

    try {

        await fetchAPI("/api/health");

        status.textContent = "● Backend connected";
        status.style.color = "#4ade80";

    } catch (error) {

        status.textContent = "● Backend disconnected";
        status.style.color = "#f87171";

    }
}


// -------- DASHBOARD --------

async function loadDashboard() {

    const data = await fetchAPI(
        "/api/dashboard"
    );

    const stats = data.statistics;

    document.getElementById(
        "total-assignments"
    ).textContent = stats.total_assignments;

    document.getElementById(
        "pending-assignments"
    ).textContent = stats.pending_assignments;

    document.getElementById(
        "in-progress-assignments"
    ).textContent = stats.in_progress_assignments;

    document.getElementById(
        "completed-assignments"
    ).textContent = stats.completed_assignments;

    document.getElementById(
        "remaining-hours"
    ).textContent =
        `${stats.remaining_estimated_hours}h`;

    document.getElementById(
        "saved-plan-status"
    ).textContent =
        data.saved_study_plan ? "Available" : "None";
}


// -------- DEADLINE FORMATTING --------

function formatDeadline(value) {

    if (!value) {
        return "Unscheduled";
    }

    const deadline = new Date(value);

    if (Number.isNaN(deadline.getTime())) {
        return "Invalid deadline";
    }

    return deadline.toLocaleString("en-US", {
        timeZone: "America/Chicago",
        dateStyle: "medium",
        timeStyle: "short"
    }) + " CT";
}


// -------- ASSIGNMENTS --------

async function loadAssignments() {

    const data = await fetchAPI(
        "/api/assignments"
    );

    const table = document.getElementById(
        "assignment-table"
    );

    table.replaceChildren();

    if (data.assignments.length === 0) {

        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 7;
        cell.textContent = "No assignments found.";

        row.appendChild(cell);
        table.appendChild(row);

        return;
    }

    for (const assignment of data.assignments) {

        const row = document.createElement("tr");

        const values = [
            assignment.title,
            assignment.course,
            formatDeadline(assignment.due_at),
            assignment.estimated_hours ?? "Unknown",
            assignment.priority,
            assignment.status
        ];

        for (const value of values) {

            const cell = document.createElement("td");

            cell.textContent = value;

            row.appendChild(cell);
        }

        // Add assignment controls
        const actionCell = document.createElement("td");

        actionCell.appendChild(
            createAssignmentActions(assignment)
        );

        row.appendChild(actionCell);

        table.appendChild(row);
    }
}


// -------- STUDY PLAN --------

async function loadStudyPlan() {

    const data = await fetchAPI(
        "/api/study-plan"
    );

    document.getElementById(
        "study-plan-content"
    ).textContent = data.content;
}


// -------- PAGE NAVIGATION --------

async function showPage(pageId) {

    document.querySelectorAll(".page")
        .forEach(page => {
            page.classList.remove("active");
        });

    document.querySelectorAll(".nav-button")
        .forEach(button => {
            button.classList.remove("active");
        });

    document.getElementById(pageId)
        .classList.add("active");

    document.querySelector(
        `[data-page="${pageId}"]`
    ).classList.add("active");

    if (pageId === "dashboard") {
        await loadDashboard();
    }

    if (pageId === "assignments") {
        await loadAssignments();
    }

    if (pageId === "study-plan") {
        await loadStudyPlan();
    }
}


// -------- EVENT LISTENERS --------

document.querySelectorAll("[data-page]")
    .forEach(button => {

        button.addEventListener("click", () => {

            runSafely(
                () => showPage(button.dataset.page)
            );

        });

    });

document.getElementById("refresh-dashboard")
    .addEventListener("click", () => {
        runSafely(loadDashboard);
    });

document.getElementById("refresh-assignments")
    .addEventListener("click", () => {
        runSafely(loadAssignments);
    });

document.getElementById("refresh-study-plan")
    .addEventListener("click", () => {
        runSafely(loadStudyPlan);
    });


// -------- INITIALIZATION --------

async function initialize() {

    await checkHealth();

    await runSafely(loadDashboard);

}

initialize();

// -------- AGENT CHAT STATE --------

let activeJobId = null;
let activeApprovalId = null;
let chatBusy = false;
let pendingStudyPlan = false;


// -------- POST REQUESTS --------

async function postAPI(endpoint, body) {

    const response = await fetch(endpoint, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(body)
    });

    const data = await response.json();

    if (!response.ok) {

        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : `Request failed: ${response.status}`
        );
    }

    return data;
}


// -------- CHAT DISPLAY --------

function appendChatMessage(role, content) {

    const container = document.getElementById(
        "chat-messages"
    );

    const message = document.createElement("div");

    message.className = `chat-message ${role}`;

    message.textContent = content;

    container.appendChild(message);

    container.scrollTop = container.scrollHeight;
}


function setChatBusy(busy) {

    chatBusy = busy;

    document.getElementById(
        "chat-send"
    ).disabled = busy;

    document.getElementById(
        "chat-input"
    ).disabled = busy;

    document.getElementById(
        "chat-save-plan"
    ).disabled = busy || !pendingStudyPlan;
}


// -------- APPROVAL DISPLAY --------

function displayApproval(approval) {

    // Avoid repeatedly resetting the same approval panel
    if (activeApprovalId === approval.id) {
        return;
    }

    activeApprovalId = approval.id;

    document.getElementById(
        "approval-panel"
    ).hidden = false;

    document.getElementById(
        "approval-tool"
    ).textContent = `Requested action: ${approval.tool}`;

    const args = { ...approval.arguments };

    const preview = args.plan_preview;

    delete args.plan_preview;

    document.getElementById(
        "approval-details"
    ).textContent =
        JSON.stringify(args, null, 2)
        + (preview ? "\n\n" + preview : "");

    document.getElementById(
        "approve-action"
    ).disabled = false;

    document.getElementById(
        "reject-action"
    ).disabled = false;
}


function hideApproval() {

    activeApprovalId = null;

    document.getElementById(
        "approval-panel"
    ).hidden = true;
}


// -------- AGENT JOB POLLING --------

async function pollAgentJob(jobId) {

    const statusElement = document.getElementById(
        "chat-status"
    );

    while (true) {

        const job = await fetchAPI(
            `/api/chat/${jobId}`
        );

        if (job.status === "awaiting_approval") {

            statusElement.textContent =
                "Coach Cram is waiting for your approval.";

            displayApproval(job.approval);

        } else if (job.status === "running") {

            hideApproval();

            statusElement.textContent =
                "Coach Cram is working on your request...";

        } else {

            hideApproval();

            pendingStudyPlan = Boolean(
                job.pending_plan
            );

            if (job.reply) {

                appendChatMessage(
                    "assistant",
                    job.reply
                );
            }

            statusElement.textContent =
                job.status === "completed"
                    ? "Request finished."
                    : `Request ${job.status}.`;

            activeJobId = null;

            return;
        }

        await new Promise(resolve => {
            setTimeout(resolve, 750);
        });
    }
}


// -------- START AN AGENT REQUEST --------

async function startAgentRequest(endpoint, body) {

    if (chatBusy) {
        return;
    }

    setChatBusy(true);

    try {

        const result = await postAPI(
            endpoint,
            body
        );

        activeJobId = result.job_id;

        await pollAgentJob(activeJobId);

    } catch (error) {

        appendChatMessage(
            "assistant",
            `Connection error: ${error.message}. ` +
            "Refresh the page to reconnect."
        );

    } finally {

        setChatBusy(false);
    }
}


// -------- SEND CHAT MESSAGE --------

document.getElementById("chat-form")
    .addEventListener("submit", async event => {

        event.preventDefault();

        if (chatBusy) {
            return;
        }

        const input = document.getElementById(
            "chat-input"
        );

        const message = input.value.trim();

        if (!message) {
            return;
        }

        appendChatMessage("user", message);

        input.value = "";

        pendingStudyPlan = false;

        await startAgentRequest(
            "/api/chat",
            { message }
        );
    });


// -------- SEND APPROVAL DECISION --------

async function submitApproval(approved) {

    if (!activeJobId || !activeApprovalId) {
        return;
    }

    const approveButton = document.getElementById(
        "approve-action"
    );

    const rejectButton = document.getElementById(
        "reject-action"
    );

    approveButton.disabled = true;
    rejectButton.disabled = true;

    try {

        await postAPI(
            `/api/chat/${activeJobId}/approval`,
            {
                approval_id: activeApprovalId,
                approved
            }
        );

    } catch (error) {

        showError(error);

        approveButton.disabled = false;
        rejectButton.disabled = false;
    }
}


document.getElementById("approve-action")
    .addEventListener("click", () => {
        submitApproval(true);
    });


document.getElementById("reject-action")
    .addEventListener("click", () => {
        submitApproval(false);
    });


// -------- SAVE PROPOSED STUDY PLAN --------

document.getElementById("chat-save-plan")
    .addEventListener("click", async () => {

        await startAgentRequest(
            "/api/study-plan/save",
            {}
        );
    });


// -------- RECONNECT AFTER PAGE REFRESH --------

async function restoreAgentJob() {

    setChatBusy(true);

    try {

        const job = await fetchAPI(
            "/api/chat/current"
        );

        if (
            job.status === "running"
            || job.status === "awaiting_approval"
        ) {

            activeJobId = job.id;

            await pollAgentJob(job.id);

        } else {

            pendingStudyPlan = Boolean(
                job.pending_plan
            );

            if (job.reply) {

                appendChatMessage(
                    "assistant",
                    job.reply
                );
            }
        }

    } catch (error) {

        showError(error);

    } finally {

        setChatBusy(false);
    }
}

restoreAgentJob();


// -------- ASSIGNMENT ACTIONS --------

function createAssignmentActions(assignment) {

    const container = document.createElement("div");

    container.className = "assignment-actions";


    // Status dropdown

    const statusSelect = document.createElement("select");

    statusSelect.className = "assignment-status-select";

    const statuses = [
        ["pending", "Pending"],
        ["in_progress", "In Progress"],
        ["completed", "Completed"]
    ];

    for (const [value, label] of statuses) {

        const option = document.createElement("option");

        option.value = value;
        option.textContent = label;

        statusSelect.appendChild(option);
    }

    statusSelect.value = assignment.status;

    statusSelect.addEventListener("change", async () => {

        const newStatus = statusSelect.value;

        // Keep showing the previous status until approved
        statusSelect.value = assignment.status;

        await requestAssignmentChange(
            `/api/assignments/${assignment.id}/status`,
            { status: newStatus },
            `Change the status of ${assignment.title} to ${newStatus}.`
        );
    });


    // Edit button

    const editButton = document.createElement("button");

    editButton.textContent = "Edit";

    editButton.className = "edit-assignment-button";

    editButton.addEventListener("click", () => {

        openAssignmentForm(assignment);
    });


    // Delete button

    const deleteButton = document.createElement("button");

    deleteButton.textContent = "Delete";

    deleteButton.className = "delete-assignment-button";

    deleteButton.addEventListener("click", async () => {

        await requestAssignmentChange(
            `/api/assignments/${assignment.id}/delete`,
            {},
            `Delete ${assignment.title}.`
        );
    });


    container.appendChild(statusSelect);

    container.appendChild(editButton);

    container.appendChild(deleteButton);

    return container;
}


// -------- ASSIGNMENT FORM --------

function openAssignmentForm(assignment = null) {

    const form = document.getElementById(
        "assignment-form"
    );

    form.reset();

    form.hidden = false;

    document.getElementById(
        "assignment-form-title"
    ).textContent = assignment
        ? "Edit Assignment"
        : "Add Assignment";

    document.getElementById(
        "assignment-id"
    ).value = assignment?.id ?? "";

    document.getElementById(
        "assignment-title"
    ).value = assignment?.title ?? "";

    document.getElementById(
        "assignment-course"
    ).value = assignment?.course ?? "";

    document.getElementById(
        "assignment-type"
    ).value = assignment?.assignment_type ?? "homework";

    document.getElementById(
        "assignment-hours"
    ).value = assignment?.estimated_hours ?? "";

    document.getElementById(
        "assignment-priority"
    ).value = assignment?.priority ?? "medium";

    document.getElementById(
        "assignment-deadline"
    ).value = "";

    if (assignment?.due_at) {

        const date = new Date(assignment.due_at);

        if (!Number.isNaN(date.getTime())) {

            const localDate = new Date(
                date.getTime()
                - date.getTimezoneOffset() * 60000
            );

            document.getElementById(
                "assignment-deadline"
            ).value = localDate.toISOString().slice(0, 19);
        }
    }

    form.scrollIntoView({
        behavior: "smooth"
    });
}


function closeAssignmentForm() {

    document.getElementById(
        "assignment-form"
    ).hidden = true;
}


document.getElementById("add-assignment-button")
    .addEventListener("click", () => {

        openAssignmentForm();
    });


document.getElementById("cancel-assignment-button")
    .addEventListener("click", () => {

        closeAssignmentForm();
    });


document.getElementById("assignment-form")
    .addEventListener("submit", async event => {

        event.preventDefault();

        if (chatBusy) {
            showError(
                new Error("Another request is running.")
            );
            return;
        }

        const assignmentId = document.getElementById(
            "assignment-id"
        ).value;

        const hours = document.getElementById(
            "assignment-hours"
        ).value;

        const deadline = document.getElementById(
            "assignment-deadline"
        ).value;

        const body = {

            title: document.getElementById(
                "assignment-title"
            ).value.trim(),

            course: document.getElementById(
                "assignment-course"
            ).value.trim(),

            assignment_type: document.getElementById(
                "assignment-type"
            ).value,

            estimated_hours: hours === ""
                ? null
                : Number(hours),

            due_at: deadline
                ? new Date(deadline).toISOString()
                : null,

            priority: document.getElementById(
                "assignment-priority"
            ).value
        };

        const endpoint = assignmentId
            ? `/api/assignments/${assignmentId}/edit`
            : "/api/assignments/create";

        closeAssignmentForm();

        await requestAssignmentChange(
            endpoint,
            body,
            assignmentId
                ? `Edit assignment: ${body.title}`
                : `Add assignment: ${body.title}`
        );
    });


// -------- APPROVED ASSIGNMENT CHANGES --------

async function requestAssignmentChange(
    endpoint,
    body,
    description
) {

    if (chatBusy) {

        showError(
            new Error(
                "Please finish the active agent request first."
            )
        );

        return;
    }

    clearError();

    await showPage("agent-chat");

    appendChatMessage(
        "user",
        description
    );

    await startAgentRequest(
        endpoint,
        body
    );
}


// -------- CANVAS IMPORT SHORTCUT --------

document.getElementById("import-canvas-button")
    .addEventListener("click", async () => {

        if (chatBusy) {
            showError(
                new Error("Another request is running.")
            );
            return;
        }

        await showPage("agent-chat");

        const input = document.getElementById(
            "chat-input"
        );

        input.value =
            "List my active Canvas courses so I can choose "
            + "a course to import assignments from.";

        input.focus();
    });