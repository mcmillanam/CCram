ASSIGNMENT_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "add_assignment",
            "description": (
                "Create an assignment in the database. "
                "Requires human approval. "
                "Do not invent missing deadlines or hours."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string"
                    },
                    "course": {
                        "type": "string"
                    },
                    "description": {
                        "type": "string"
                    },
                    "assignment_type": {
                        "type": "string",
                        "description": (
                            "Examples: homework, quiz, exam, "
                            "project, reading, other."
                        )
                    },
                    "due_at": {
                        "type": "string",
                        "description": (
                            "ISO 8601 deadline including timezone. "
                            "Omit if unknown."
                        )
                    },
                    "estimated_hours": {
                        "type": "number",
                        "minimum": 0,
                        "description": (
                            "User-specified estimated hours. "
                            "Omit if the user has not provided an estimate. "
                            "The harness automatically estimates missing hours."
                        )
                    },
                    "priority": {
                        "type": "string",
                        "enum": [
                            "low",
                            "medium",
                            "high",
                            "critical"
                        ]
                    }
                },
                "required": ["title", "course"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_assignments",
            "description": (
                "Retrieve stored assignments. "
                "Supports filtering by completion status "
                "and paginated retrieval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": [
                            "all",
                            "pending",
                            "in_progress",
                            "completed"
                        ]
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 50
                    },
                    "offset": {
                        "type": "integer",
                        "minimum": 0
                    }
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_assignment_status",
            "description": (
                "Change an assignment's completion status. "
                "Requires human approval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "assignment_id": {
                        "type": "integer"
                    },
                    "status": {
                        "type": "string",
                        "enum": [
                            "pending",
                            "in_progress",
                            "completed"
                        ]
                    }
                },
                "required": [
                    "assignment_id",
                    "status"
                ]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "delete_assignment",
            "description": (
                "Permanently delete an assignment by ID. "
                "Requires human approval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "assignment_id": {
                        "type": "integer"
                    }
                },
                "required": ["assignment_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_assignment",
            "description": (
                "Update selected fields of an existing assignment. "
                "Requires human approval. "
                "Only provide fields the user wants to change."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "assignment_id": {
                        "type": "integer"
                    },
                    "title": {
                        "type": "string"
                    },
                    "course": {
                        "type": "string"
                    },
                    "description": {
                        "type": "string"
                    },
                    "assignment_type": {
                        "type": "string"
                    },
                    "due_at": {
                        "type": "string",
                        "description": (
                            "ISO 8601 deadline including timezone."
                        )
                    },
                    "estimated_hours": {
                        "type": "number",
                        "minimum": 0
                    },
                    "priority": {
                        "type": "string",
                        "enum": [
                            "low",
                            "medium",
                            "high",
                            "critical"
                        ]
                    }
                },
                "required": ["assignment_id"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_assignments_by_urgency",
            "description": (
                "Retrieve incomplete assignments ordered by "
                "deadline urgency. Calculates urgency using "
                "the actual current time. Supports overdue, "
                "upcoming, today, tomorrow, due soon, later, "
                "and unscheduled assignments."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "urgency": {
                        "type": "string",
                        "enum": [
                            "all",
                            "overdue",
                            "today",
                            "tomorrow",
                            "due_soon",
                            "later",
                            "unscheduled",
                            "upcoming"
                        ]
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 50
                    },
                    "offset": {
                        "type": "integer",
                        "minimum": 0
                    }
                },
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "validate_study_plan",
            "description": (
                "Validate a study plan created by the agent. "
                "The agent must independently decide which "
                "assignments to study, how much time to allocate, "
                "and why. This tool validates the proposed plan "
                "against actual assignment records and the "
                "available study time budget. "
                "It does not generate or save a study plan."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "available_hours": {
                        "type": "number",
                        "description": (
                            "Available study hours specified "
                            "by the user."
                        )
                    },
                    "allocations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "assignment_id": {
                                    "type": "integer"
                                },
                                "hours": {
                                    "type": "number"
                                },
                                "reason": {
                                    "type": "string",
                                    "description": (
                                        "Brief explanation of "
                                        "why this assignment "
                                        "receives this allocation."
                                    )
                                }
                            },
                            "required": [
                                "assignment_id",
                                "hours",
                                "reason"
                            ],
                            "additionalProperties": False
                        }
                    }
                },
                "required": [
                    "available_hours",
                    "allocations"
                ],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "validate_multi_day_study_plan",
            "description": (
                "Validate a multi-day study plan independently "
                "designed by the agent. The agent decides which "
                "assignments to study on each day, how much "
                "time to allocate, and why. This tool validates "
                "the proposal without generating a schedule "
                "or modifying the database."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "date": {
                                    "type": "string",
                                    "description": (
                                        "Local calendar date "
                                        "in YYYY-MM-DD format."
                                    )
                                },
                                "available_hours": {
                                    "type": "number",
                                    "description": (
                                        "Study hours available "
                                        "on this day."
                                    )
                                },
                                "allocations": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "assignment_id": {
                                                "type": "integer"
                                            },
                                            "hours": {
                                                "type": "number"
                                            },
                                            "reason": {
                                                "type": "string"
                                            }
                                        },
                                        "required": [
                                            "assignment_id",
                                            "hours",
                                            "reason"
                                        ],
                                        "additionalProperties": False
                                    }
                                }
                            },
                            "required": [
                                "date",
                                "available_hours",
                                "allocations"
                            ],
                            "additionalProperties": False
                        }
                    }
                },
                "required": ["days"],
                "additionalProperties": False
            }
        }
    },
]