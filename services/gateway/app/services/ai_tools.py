"""Tool schemas exposed to the Ollama model (Ticketing + HMS + Knowledge connectors)."""

from __future__ import annotations

WRITE_TOOLS = {
    "create_ticket",
    "assign_ticket",
    "resolve_ticket",
    "update_ticket_status",
    "add_comment",
}

READ_TOOLS = {
    "get_my_tickets",
    "get_ticket",
    "search_tickets",
    "get_ticket_statistics",
    "systems_health",
}

DIRECTORY_TOOLS = {
    "list_app_users",
    "list_departments",
    "describe_ticketing_setup",
}

HMS_TOOLS = {
    "list_hms_staff",
    "list_hms_wards",
    "list_hms_doctors",
    "search_hms_patients",
    "list_hms_imported_claim_batches",
    "filter_hms_imported_claims",
    "summarize_hms_main_claims",
    "get_hms_claims_dashboard",
    "get_hms_facility",
    "get_hms_imported_claim_item",
    "update_hms_imported_claim_item",
    "vet_hms_imported_claim_item",
    "flag_hms_imported_claim_item",
    "finalize_hms_imported_claim_item",
    "reopen_hms_imported_claim_item",
    "list_workspace_claims",
    "edit_hms_imported_claim",
}

HMS_WRITE_TOOLS = {
    "update_hms_imported_claim_item",
    "vet_hms_imported_claim_item",
    "flag_hms_imported_claim_item",
    "finalize_hms_imported_claim_item",
    "reopen_hms_imported_claim_item",
}

HMS_CLAIMS_TOOLS = {
    "list_hms_imported_claim_batches",
    "filter_hms_imported_claims",
    "summarize_hms_main_claims",
    "get_hms_claims_dashboard",
}

KNOWLEDGE_WRITE_TOOLS = {
    "create_knowledge_document",
    "submit_knowledge_document",
    "approve_knowledge_item",
    "reject_knowledge_item",
    "create_knowledge_event",
    "set_event_attendance",
}

KNOWLEDGE_TOOLS = {
    "search_knowledge",
    "search_documents",
    "search_sop",
    "search_policy",
    "get_current_policy",
    "get_document",
    "get_document_metadata",
    "get_document_version",
    "get_document_section",
    "find_related_documents",
    "ask_knowledge",
    "get_documents_due_for_review",
    "get_my_knowledge_work",
    "list_knowledge_events",
    "get_knowledge_event",
} | KNOWLEDGE_WRITE_TOOLS

HMS_WORKSPACE_TOOLS = {
    "list_workspace_claims",
    "get_hms_imported_claim_item",
    "edit_hms_imported_claim",
    "vet_hms_imported_claim_item",
    "flag_hms_imported_claim_item",
    "finalize_hms_imported_claim_item",
    "reopen_hms_imported_claim_item",
    "filter_hms_imported_claims",
}

ALL_TOOLS = WRITE_TOOLS | READ_TOOLS | DIRECTORY_TOOLS | HMS_TOOLS | KNOWLEDGE_TOOLS


def _by_name(names: set[str]) -> list[dict]:
    return [t for t in tool_definitions() if (t.get("function") or {}).get("name") in names]


def ticketing_tool_definitions() -> list[dict]:
    return _by_name(ALL_TOOLS - {"systems_health"} - HMS_TOOLS)


def ticketing_read_tools() -> list[dict]:
    return _by_name(READ_TOOLS - {"systems_health"})


def ticketing_write_tools() -> list[dict]:
    """Write tools plus lookup, so the model can resolve a ticket number first."""
    return _by_name(WRITE_TOOLS | {"get_my_tickets"})


def ticketing_org_tools() -> list[dict]:
    return _by_name(DIRECTORY_TOOLS)


def ticketing_user_tools() -> list[dict]:
    return _by_name({"list_app_users"})


def systems_tool_definitions() -> list[dict]:
    return _by_name({"systems_health"})


def hms_tools() -> list[dict]:
    return _by_name(HMS_TOOLS)


def hms_staff_tools() -> list[dict]:
    return _by_name({"list_hms_staff"})


def hms_claims_tools() -> list[dict]:
    return _by_name(HMS_CLAIMS_TOOLS)


def hms_workspace_tools() -> list[dict]:
    return _by_name(HMS_WORKSPACE_TOOLS)


def knowledge_tools() -> list[dict]:
    return _by_name(KNOWLEDGE_TOOLS)


def knowledge_read_tools() -> list[dict]:
    return _by_name(KNOWLEDGE_TOOLS - KNOWLEDGE_WRITE_TOOLS)


def knowledge_write_tools() -> list[dict]:
    return _by_name(KNOWLEDGE_WRITE_TOOLS | {"get_document", "get_my_knowledge_work", "ask_knowledge"})


def tool_definitions() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": "get_my_tickets",
                "description": "List tickets for the current user. Optionally filter by status.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer", "description": "Max tickets to return (default 20)"},
                        "status": {
                            "type": "string",
                            "description": "Filter: open, pending, resolved, closed, new, in_progress",
                        },
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_ticket",
                "description": "Get details for one ticket by ticket number (e.g. MC-2026-00001).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "ticket_number": {"type": "string"},
                    },
                    "required": ["ticket_number"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_tickets",
                "description": "Search tickets by free text and optional status filter.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "status": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_ticket_statistics",
                "description": "Count tickets (open/resolved/closed). Never use this to answer how many users or staff are on the Ticketing app.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "scope": {"type": "string", "enum": ["own", "hospital"]},
                    },
                    "required": ["scope"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "create_ticket",
                "description": "Create a support ticket. Requires user confirmation before it runs.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "description": {"type": "string"},
                    },
                    "required": ["title"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "assign_ticket",
                "description": "Assign a ticket to a named staff member, or to the current user if they say 'me'. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "ticket_number": {"type": "string"},
                        "assignee": {
                            "type": "string",
                            "description": "Full name or username of the person to assign to, e.g. Dana Deputy. Use 'me' only if the user is taking it themselves.",
                        },
                    },
                    "required": ["ticket_number"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "resolve_ticket",
                "description": "Mark a ticket resolved. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "ticket_number": {"type": "string"},
                        "resolution_note": {"type": "string"},
                    },
                    "required": ["ticket_number"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "update_ticket_status",
                "description": "Change ticket status. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "ticket_number": {"type": "string"},
                        "status": {"type": "string"},
                    },
                    "required": ["ticket_number", "status"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "add_comment",
                "description": "Add a comment on a ticket. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "ticket_number": {"type": "string"},
                        "body": {"type": "string"},
                    },
                    "required": ["ticket_number", "body"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_app_users",
                "description": "List people who have accounts on the Ticketing application. Use this for how many users/staff, who is on the roster, or looking someone up. Never use ticket statistics for this.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_departments",
                "description": "List departments configured in the Ticketing application.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "describe_ticketing_setup",
                "description": "Summarize Ticketing configuration: categories, priorities, and statuses. Not ticket counts.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "systems_health",
                "description": "Check which hospital systems are connected/online via MedCore AI registry.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_hms_staff",
                "description": "List people who have staff accounts on the Hospital Management System (HMS). Use this for how many HMS users/staff, who is on the HMS roster, or looking someone up. Never use Ticketing tools for HMS questions.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_hms_wards",
                "description": "List wards configured in the Hospital Management System.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_hms_doctors",
                "description": "List doctors available in the Hospital Management System.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_hms_patients",
                "description": "Search HMS patients by name. Patients are not staff/users. Requires a name.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Patient name or part of a name"},
                    },
                    "required": ["name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_hms_imported_claim_batches",
                "description": "List GHIMS XML imported claim batches. These claims were exported from another system and imported into HMS for vetting. The month is the XML file name (e.g. JUNE 2026.xml), not a mapped calendar month. Use for imported/GHIMS/XML claims.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "month": {
                            "type": "string",
                            "description": "Month name to match in the file name, e.g. June",
                        },
                        "file_name": {
                            "type": "string",
                            "description": "XML file name or part of it, e.g. JUNE 2026.xml",
                        },
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "filter_hms_imported_claims",
                "description": (
                    "Filter claims inside one GHIMS XML imported batch (e.g. JUNE 2026.xml) "
                    "by specialty such as OBGY, status, or vetting. Returns a count and offers "
                    "to open a working-set chat. Do not use this for main HMS-generated claims."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "month": {"type": "string", "description": "Month name in the XML file name, e.g. June"},
                        "year": {"type": "string", "description": "Year in the XML file name, e.g. 2026"},
                        "file_name": {"type": "string", "description": "XML file name or part of it"},
                        "batch_id": {"type": "integer"},
                        "specialty": {
                            "type": "string",
                            "description": "Specialty code or substring, e.g. OBGY",
                        },
                        "status": {"type": "string"},
                        "type_of_service": {"type": "string"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "summarize_hms_main_claims",
                "description": "Summarize main HMS claims: generated in HMS from encounters and prescriptions rendered in HMS, not imported from GHIMS XML.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_hms_claims_dashboard",
                "description": "HMS claims dashboard KPIs. Use source=main for HMS-generated claims by calendar month. For imported/GHIMS XML claims, use list_hms_imported_claim_batches instead — those batches are named by month file, not a mapped month.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "month": {
                            "type": "string",
                            "description": "Calendar month YYYY-MM for main claims only",
                        },
                        "source": {
                            "type": "string",
                            "enum": ["main", "imported"],
                            "description": "main = generated in HMS; imported = GHIMS XML batches",
                        },
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_hms_facility",
                "description": "Get the HMS facility display name and code.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_workspace_claims",
                "description": (
                    "Show the current filtered imported-claims working set, paged. "
                    "Use when the user wants to see the list, the next page, or more claims."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "page": {"type": "integer", "description": "1-based page number"},
                        "direction": {
                            "type": "string",
                            "enum": ["next", "previous"],
                            "description": "Turn the page relative to the last view",
                        },
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_hms_imported_claim_item",
                "description": (
                    "Open one imported claim from the working set or HMS. "
                    "Pass query as the claim ID, member number, Ghana card, or HIN the user said. "
                    "If they say this/that claim, omit query to use the claim already being inspected."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Claim ID, member number, Ghana card, or HIN",
                        }
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_hms_imported_claim",
                "description": (
                    "Prepare a field change on an imported claim (medicine dates, date of service, etc.). "
                    "Requires confirmation before HMS is updated."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Claim ID, member number, Ghana card, or HIN",
                        },
                        "instruction": {
                            "type": "string",
                            "description": "What to change, including the new value",
                        },
                    },
                    "required": ["instruction"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "vet_hms_imported_claim_item",
                "description": "Mark or clear pharmacy or doctor vetting on an imported claim. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "by": {"type": "string", "enum": ["pharmacy", "doctor"]},
                        "clear": {"type": "boolean"},
                    },
                    "required": ["by"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "flag_hms_imported_claim_item",
                "description": "Flag an imported claim. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "comment": {"type": "string"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "finalize_hms_imported_claim_item",
                "description": "Finalize an imported claim. Requires confirmation.",
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "reopen_hms_imported_claim_item",
                "description": "Reopen a finalized imported claim. Requires confirmation.",
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_knowledge",
                "description": "Search approved hospital SOPs, policies, and documents the user is allowed to see.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "type": {"type": "string", "description": "SOP, POL, GL, FRM, or PROC"},
                        "department": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_documents",
                "description": "Alias of search_knowledge.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}, "type": {"type": "string"}, "department": {"type": "string"}},
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_sop",
                "description": "Search current SOPs only.",
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_policy",
                "description": "Search current policies only.",
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_current_policy",
                "description": "Find the current effective policy for a topic.",
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_document",
                "description": "Get one Knowledge document by id, e.g. AGH-PHARM-SOP-001.",
                "parameters": {
                    "type": "object",
                    "properties": {"document_id": {"type": "string"}},
                    "required": ["document_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_document_metadata",
                "description": "Get metadata for one Knowledge document by id.",
                "parameters": {
                    "type": "object",
                    "properties": {"document_id": {"type": "string"}},
                    "required": ["document_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_document_version",
                "description": "Get the current version of a Knowledge document.",
                "parameters": {
                    "type": "object",
                    "properties": {"document_id": {"type": "string"}},
                    "required": ["document_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_document_section",
                "description": "Find a section or page inside a Knowledge document.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "document_id": {"type": "string"},
                        "section": {"type": "string"},
                        "query": {"type": "string"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "find_related_documents",
                "description": "List documents related to a Knowledge document id.",
                "parameters": {
                    "type": "object",
                    "properties": {"document_id": {"type": "string"}},
                    "required": ["document_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "ask_knowledge",
                "description": "Ask Knowledge a grounded question. It answers only from documents the user may see.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string"},
                        "event_id": {"type": "integer", "description": "Optional meeting to brief"},
                    },
                    "required": ["question"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_documents_due_for_review",
                "description": "Review dashboard: due soon and overdue controlled documents.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_my_knowledge_work",
                "description": "The current user's Knowledge drafts, in-review items, and approval inbox.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_knowledge_events",
                "description": "List Knowledge meetings and events.",
                "parameters": {"type": "object", "properties": {}},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_knowledge_event",
                "description": "Get one Knowledge meeting by id or title.",
                "parameters": {
                    "type": "object",
                    "properties": {"event_id": {"type": "integer"}, "title": {"type": "string"}},
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "create_knowledge_document",
                "description": "Create a Knowledge draft. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "type": {"type": "string", "description": "SOP, POL, GL, FRM, PROC"},
                        "department": {"type": "string"},
                        "classification": {"type": "string"},
                        "body": {"type": "string"},
                    },
                    "required": ["title"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "submit_knowledge_document",
                "description": "Submit a Knowledge draft for review. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {"document_id": {"type": "string"}, "comment": {"type": "string"}},
                    "required": ["document_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "approve_knowledge_item",
                "description": "Approve a document waiting in the user's Knowledge inbox. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {"document_id": {"type": "string"}, "comment": {"type": "string"}},
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "reject_knowledge_item",
                "description": "Reject a document in the user's Knowledge inbox. Requires a comment and confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {"document_id": {"type": "string"}, "comment": {"type": "string"}},
                    "required": ["comment"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "create_knowledge_event",
                "description": "Create a Knowledge meeting. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "kind": {"type": "string"},
                        "date": {"type": "string"},
                        "venue": {"type": "string"},
                        "chair": {"type": "string"},
                    },
                    "required": ["title"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "set_event_attendance",
                "description": "Set the headcount for a Knowledge meeting. Requires confirmation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "event_id": {"type": "integer"},
                        "title": {"type": "string"},
                        "attendee_count": {"type": "integer"},
                    },
                    "required": ["attendee_count"],
                },
            },
        },
    ]


def summarize_write(tool: str, params: dict) -> str:
    if tool == "create_ticket":
        return f'Create ticket "{params.get("title")}"'
    if tool == "assign_ticket":
        who = params.get("assignee") or params.get("assigned_to_name") or "you"
        return f"Assign {params.get('ticket_number')} to {who}"
    if tool == "resolve_ticket":
        return f"Resolve {params.get('ticket_number')}"
    if tool == "update_ticket_status":
        return f"Set {params.get('ticket_number')} status to {params.get('status')}"
    if tool == "add_comment":
        return f"Comment on {params.get('ticket_number')}"
    if tool == "vet_hms_imported_claim_item":
        return f"{'Clear' if params.get('clear') else 'Mark'} {params.get('by')} vetting on item {params.get('item_id')}"
    if tool == "flag_hms_imported_claim_item":
        return f"Flag imported claim item {params.get('item_id')}"
    if tool == "finalize_hms_imported_claim_item":
        return f"Finalize imported claim item {params.get('item_id')}"
    if tool == "reopen_hms_imported_claim_item":
        return f"Reopen imported claim item {params.get('item_id')}"
    if tool == "update_hms_imported_claim_item":
        return f"Update imported claim {params.get('claim_id') or params.get('item_id')}"
    if tool == "edit_hms_imported_claim":
        return params.get("instruction") or f"Edit imported claim {params.get('query') or params.get('item_id')}"
    if tool == "create_knowledge_document":
        return f'Create Knowledge draft "{params.get("title")}"'
    if tool == "submit_knowledge_document":
        return f"Submit {params.get('document_id')} for review"
    if tool == "approve_knowledge_item":
        return f"Approve {params.get('document_id') or 'the inbox item'}"
    if tool == "reject_knowledge_item":
        return f"Reject {params.get('document_id') or 'the inbox item'}"
    if tool == "create_knowledge_event":
        return f'Create meeting "{params.get("title")}"'
    if tool == "set_event_attendance":
        return f"Set attendance on meeting {params.get('event_id') or params.get('title')} to {params.get('attendee_count')}"
    return f"Run {tool}"
