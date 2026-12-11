CANVAS_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_canvas_courses",
            "description": (
                "Retrieve the user's courses from Canvas LMS. "
                "Use this tool to identify actual Canvas course "
                "IDs before retrieving course assignments. "
                "Results may include courses from previous semesters."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_canvas_assignments",
            "description": (
                "Retrieve assignments directly from Canvas LMS "
                "for a specific course. Includes deadlines, "
                "submission information, possible points, "
                "and calculated urgency. Does not import "
                "assignments into the local database."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "course_id": {
                        "type": "integer",
                        "minimum": 1,
                        "description": (
                            "Actual Canvas course ID obtained "
                            "from list_canvas_courses."
                        )
                    },
                    "scope": {
                        "type": "string",
                        "enum": [
                            "all",
                            "upcoming",
                            "overdue",
                            "unscheduled"
                        ],
                        "description": (
                            "Filter assignments by deadline. "
                            "Defaults to all. Upcoming and overdue "
                            "do not indicate submission status."
                        )
                    }
                },
                "required": ["course_id"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "import_canvas_assignments",
            "description": (
                "Prepare and import Canvas assignments into "
                "the local assignment database. Automatically "
                "classifies assignments, estimates hours, and "
                "checks for duplicates. Requires human approval "
                "before saving any assignments."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "course_id": {
                        "type": "integer",
                        "minimum": 1,
                        "description": (
                            "Actual Canvas course ID obtained "
                            "from list_canvas_courses."
                        )
                    },
                    "scope": {
                        "type": "string",
                        "enum": [
                            "all",
                            "upcoming",
                            "overdue",
                            "unscheduled"
                        ],
                        "description": (
                            "Assignment deadline filter. "
                            "Defaults to upcoming."
                        )
                    }
                },
                "required": ["course_id"],
                "additionalProperties": False
            }
        }
    },
]