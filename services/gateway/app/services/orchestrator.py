from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_user_permissions
from app.models.identity import User
from app.services import ai_tools
from app.services import claims_workspace as workspaces
from app.services import connector_client as connectors
from app.services import ollama_client
from app.services import conversations
from app.services import runtime_config
from app.services import session_memory as memory
from app.services import ticketing_session
from app.services.ai_tools import WRITE_TOOLS, summarize_write
from app.services.ollama_client import OllamaError

_TICKET_NUMBER = re.compile(r"\b(?:MED-[A-Z]+|MC)-\d{4}-\d+\b", re.I)
_KNOWLEDGE_REF = re.compile(r"\b[A-Z]{2,6}-[A-Z0-9]{2,12}-[A-Z]{2,8}-\d{3}\b")

_CHAT_ONLY = re.compile(
    r"^(hi|hello|hey|yo|thanks|thank you|ok|okay|good morning|good afternoon|"
    r"good evening|how are you|what'?s up)[\s!.?]*$",
    re.I,
)

_CAPABILITY = re.compile(
    r"\b(what can you do|what do you do|who are you|how do you work|"
    r"what are you|help me understand|introduce yourself)\b",
    re.I,
)

_TICKET_WORK = (
    "ticket",
    "tickets",
    "helpdesk",
    "help desk",
    "incident",
    "work order",
    "open tickets",
    "my tickets",
    "create a ticket",
    "file a ticket",
    "raise a ticket",
    "log a ticket",
    "close ticket",
)

_TICKET_VERBS = ("assign", "resolve", "reopen")

_TICKETING_APP = (
    "ticketing",
    "ticket app",
    "ticketing app",
    "ticketing application",
    "ticketing platform",
    "ticketing system",
)

_HMS_APP = (
    "hms",
    "hospital management",
    "hospital management system",
    "hospital management app",
)

_HMS_WORK = (
    "patient",
    "patients",
    "claim",
    "claims",
    "ward",
    "wards",
    "encounter",
    "encounters",
    "nhis",
    "nhia",
    "doctor",
    "doctors",
    "physician",
    "facility",
    "ghims",
    "xml",
    "imported claims",
    "main claims",
    "batch",
    "batched",
    "specialty",
    "obgy",
    "vet",
    "vetted",
)

_ORG_PEOPLE = ("user", "users", "staff", "people", "person", "accounts", "roster")
_ORG_SETUP = (
    "department",
    "departments",
    "category",
    "categories",
    "priority",
    "priorities",
    "location",
    "locations",
    "team",
    "teams",
)

_SYSTEMS_HINTS = (
    "connected system",
    "connected systems",
    "which systems",
    "what systems",
    "systems online",
    "system health",
    "registry",
)

_KNOWLEDGE_APP = (
    "knowledge",
    "knowledge app",
    "medcore knowledge",
    "document library",
    "controlled document",
)

_KNOWLEDGE_WORK = (
    "sop",
    "sops",
    "policy",
    "policies",
    "guideline",
    "procedure",
    "document",
    "documents",
    "exit interview",
    "review date",
    "overdue review",
    "approval inbox",
    "my drafts",
    "meeting brief",
    "morbidity",
    "peer review",
)


def _has_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    """Match whole words so 'ticket' does not fire inside 'ticketing'."""
    for phrase in phrases:
        if " " in phrase:
            if phrase in text:
                return True
        elif re.search(rf"\b{re.escape(phrase)}\b", text):
            return True
    return False


def _system_prompt(user: User, perms: set[str], intent: str = "chat") -> str:
    """Kept short on purpose — prompt tokens dominate latency on modest GPUs."""
    if intent == "ticketing_org":
        return (
            f"You are MedCore AI, assistant for {user.full_name}.\n"
            "This question is about the Ticketing application itself (people or setup).\n"
            "Users/staff are people with accounts. Tickets are work items. They are not the same.\n"
            "Never answer a user/staff count from ticket statistics. Be brief and use the tool result."
        )
    if intent == "ticketing":
        return (
            f"You are MedCore AI, assistant for {user.full_name}.\n"
            "Use Ticketing tools for live ticket data or ticket changes.\n"
            "Tickets are work items, not people. Never invent numbers. Be brief."
        )
    if intent == "hms":
        return (
            f"You are MedCore AI, assistant for {user.full_name}.\n"
            "This question is about the Hospital Management System (HMS), not Ticketing.\n"
            "HMS users/staff are people with HMS accounts. Patients are not users.\n"
            "Claims: main claims are generated in HMS; imported claims are GHIMS XML batches "
            "named by file (e.g. JUNE 2026.xml), not a mapped calendar month.\n"
            "Never answer an HMS user count from Ticketing. Be brief and use the tool result."
        )
    if intent == "knowledge":
        return (
            f"You are MedCore AI, assistant for {user.full_name}.\n"
            "This question is about MedCore Knowledge — SOPs, policies, meetings, and reviews.\n"
            "Use Knowledge tools. Answers must come from documents the user is allowed to see.\n"
            "Never invent a policy. Cite document ids. Be brief."
        )
    if intent == "systems":
        return (
            "You are MedCore AI. Report connected hospital systems using systems_health. Be brief."
        )
    return (
        f"You are MedCore AI, a central assistant for {user.full_name} at a hospital.\n"
        "Ticketing, HMS, and Knowledge connect to you. ClaimIT is later.\n"
        "This turn is conversation: no tools, no ticket actions, and never state ticket counts.\n"
        "Answer in 1-3 short sentences."
    )


def classify_intent(
    message: str,
    *,
    last_domain: str | None,
    focus_system: str | None = None,
) -> str:
    """Return chat | ticketing | ticketing_org | hms | knowledge | systems."""
    text = (message or "").strip()
    low = text.lower()
    if _TICKET_NUMBER.search(text):
        return "ticketing"
    if _KNOWLEDGE_REF.search(text):
        return "knowledge"
    if any(h in low for h in _SYSTEMS_HINTS):
        return "systems"

    people = _has_phrase(low, _ORG_PEOPLE)
    setup = _has_phrase(low, _ORG_SETUP)
    ticket_work = _has_phrase(low, _TICKET_WORK)
    app_named = _has_phrase(low, _TICKETING_APP)
    hms_named = _has_phrase(low, _HMS_APP)
    hms_work = _has_phrase(low, _HMS_WORK)
    knowledge_named = _has_phrase(low, _KNOWLEDGE_APP)
    knowledge_work = _has_phrase(low, _KNOWLEDGE_WORK)
    focused_hms = focus_system == "hms" or last_domain == "hms"
    focused_knowledge = focus_system == "knowledge" or last_domain == "knowledge"
    about_app = last_domain in {"ticketing", "ticketing_org"} or app_named

    # Named Ticketing wins over HMS focus so mixed questions stay on the right app.
    if app_named and not hms_named:
        if ticket_work:
            return "ticketing"
        return "ticketing_org"

    if hms_named and not ticket_work:
        return "hms"
    if focused_hms and (people or setup or hms_work) and not ticket_work:
        return "hms"
    if focused_hms and not ticket_work and any(k in low for k in ("those", "them", "how many")):
        return "hms"
    if hms_work and not ticket_work:
        return "hms"

    if knowledge_named and not ticket_work and not hms_named:
        return "knowledge"
    if focused_knowledge and knowledge_work and not ticket_work and not hms_work:
        return "knowledge"
    if knowledge_work and not ticket_work and not hms_work and not people:
        return "knowledge"
    if focused_knowledge and not ticket_work and not hms_named:
        return "knowledge"

    # People/setup of the app — including "users on the ticketing application".
    if (people or setup) and not ticket_work:
        return "ticketing_org"
    if (people or setup) and about_app and not _has_phrase(low, ("ticket", "tickets")):
        return "ticketing_org"
    if ticket_work or _has_phrase(low, _TICKET_VERBS):
        return "ticketing"
    if _CHAT_ONLY.match(text) or _CAPABILITY.search(text):
        return "chat"
    if last_domain == "ticketing" and any(
        k in low for k in ("only open", "those", "the first one", "that one", "show them", "filter")
    ):
        return "ticketing"
    if last_domain == "ticketing_org" and any(k in low for k in ("those", "them", "who", "how many")):
        return "ticketing_org"
    if last_domain == "knowledge" and any(k in low for k in ("those", "them", "that one", "the first one", "related")):
        return "knowledge"
    return "chat"


def _normalize_tool_call(raw: dict[str, Any]) -> tuple[str | None, dict[str, Any], str | None]:
    fn = raw.get("function") or {}
    name = fn.get("name") or raw.get("name")
    args = fn.get("arguments") if "arguments" in fn else raw.get("arguments")
    if isinstance(args, str):
        try:
            args = json.loads(args) if args.strip() else {}
        except json.JSONDecodeError:
            args = {}
    if not isinstance(args, dict):
        args = {}
    return (str(name) if name else None), args, raw.get("id")


# Ticketing owns authorization. These are its permission codes, checked early only so the
# user gets a clear answer instead of a raw 403 after a slow round trip.
_TICKETING_REQUIREMENTS: dict[str, tuple[set[str], str]] = {
    "get_my_tickets": (
        {"ticket.view_own", "ticket.view_assigned", "ticket.view_team", "ticket.view_all"},
        "view tickets",
    ),
    "search_tickets": (
        {"ticket.view_own", "ticket.view_assigned", "ticket.view_team", "ticket.view_all"},
        "search tickets",
    ),
    "get_ticket": (
        {"ticket.view_own", "ticket.view_assigned", "ticket.view_team", "ticket.view_all"},
        "view tickets",
    ),
    "create_ticket": ({"ticket.create"}, "create tickets"),
    "assign_ticket": ({"ticket.assign"}, "assign tickets"),
    "resolve_ticket": ({"ticket.resolve"}, "resolve tickets"),
    "update_ticket_status": ({"ticket.update_status"}, "change ticket status"),
    "add_comment": ({"ticket.comment", "ticket.internal_note"}, "comment on tickets"),
    "list_app_users": (
        {"user.manage", "ticket.assign", "report.view"},
        "list Ticketing users",
    ),
    "list_departments": ({"ticket.create", "org.manage"}, "list departments"),
    "describe_ticketing_setup": ({"ticket.create"}, "view Ticketing setup"),
}


def _permission_error(tool: str, user_id: int, params: dict[str, Any]) -> str | None:
    if tool in ai_tools.HMS_TOOLS or tool in ai_tools.KNOWLEDGE_TOOLS:
        return None
    perms = ticketing_session.permissions(user_id)
    if not perms:
        # No cached profile — let Ticketing decide and report its own error.
        return None
    if tool == "get_ticket_statistics":
        if params.get("scope") == "hospital" and "ticket.view_all" not in perms:
            return "You don't have permission to view organization-wide ticket statistics."
        return None
    requirement = _TICKETING_REQUIREMENTS.get(tool)
    if requirement and not perms.intersection(requirement[0]):
        return f"Ticketing says you don't have permission to {requirement[1]}."
    return None


async def _systems_health_payload(db: Session) -> dict[str, Any]:
    ticketing = await connectors.probe_ticketing_health()
    hms = await connectors.probe_hms_health()
    knowledge = await connectors.probe_knowledge_health()
    connectors.sync_ticketing_status(db, ticketing)
    connectors.sync_system_status(db, "hms", hms)
    connectors.sync_system_status(db, "knowledge", knowledge)
    return {
        "ticketing": ticketing,
        "hospital_hms": hms,
        "knowledge": knowledge,
        "claimit": "planned",
    }


def _remember_from_tool(
    user_id: int,
    conversation_id: str,
    tool: str,
    result: dict[str, Any],
) -> None:
    data = result.get("result") if isinstance(result, dict) else None
    if tool in {"get_my_tickets", "search_tickets"} and isinstance(data, dict):
        memory.remember_tickets(user_id, conversation_id, data.get("tickets") or [])
    elif tool in {"get_ticket", "create_ticket", "assign_ticket", "resolve_ticket", "update_ticket_status"}:
        if isinstance(data, dict):
            memory.remember_ticket(user_id, conversation_id, data)
        elif isinstance(result, dict) and result.get("ticket_number"):
            memory.remember_ticket(user_id, conversation_id, result)
    elif tool in ai_tools.DIRECTORY_TOOLS:
        memory.set_context(user_id, conversation_id, last_domain="ticketing_org")
    elif tool in ai_tools.KNOWLEDGE_TOOLS:
        extra: dict[str, Any] = {"last_domain": "knowledge"}
        if isinstance(data, dict) and data.get("document_id"):
            extra["last_document_id"] = data.get("document_id")
        memory.set_context(user_id, conversation_id, **extra)
    elif tool in ai_tools.HMS_TOOLS:
        extra: dict[str, Any] = {"last_domain": "hms"}
        if tool == "list_hms_imported_claim_batches" and isinstance(data, dict):
            batches = data.get("batches") or []
            if len(batches) == 1:
                extra["last_import_batch"] = batches[0]
            elif batches:
                extra["last_import_batches"] = batches
        if tool == "filter_hms_imported_claims" and isinstance(data, dict):
            extra["last_import_batch"] = {
                "id": data.get("batch_id"),
                "file_name": data.get("file_name"),
            }
            extra["last_claim_filter"] = data.get("filters")
        memory.set_context(user_id, conversation_id, **extra)


def _suggestion_actions(intent: str, tool: str | None = None) -> list[str]:
    if intent == "hms" or tool in ai_tools.HMS_TOOLS:
        return ["How many imported claims are in June?", "Summarize main HMS claims"]
    if intent == "knowledge" or (tool and tool in ai_tools.KNOWLEDGE_TOOLS):
        return ["What is the purpose of the exit interview?", "What is in my Knowledge inbox?"]
    if intent == "ticketing_org" or tool in ai_tools.DIRECTORY_TOOLS:
        return ["Who is on the Ticketing roster?", "Show my open tickets"]
    if intent == "ticketing" or tool in ai_tools.WRITE_TOOLS | ai_tools.READ_TOOLS:
        return ["Show my open tickets", "How many tickets do I have?"]
    if intent == "systems":
        return ["What can you help with?", "Show my open tickets"]
    return ["What systems can you reach?", "Ask Knowledge about a policy"]


_CLAIM_ITEM_TOOLS = {
    "get_hms_imported_claim_item",
    "edit_hms_imported_claim",
    "vet_hms_imported_claim_item",
    "flag_hms_imported_claim_item",
    "finalize_hms_imported_claim_item",
    "reopen_hms_imported_claim_item",
    "update_hms_imported_claim_item",
}


async def _execute_tool(
    db: Session,
    *,
    user: User,
    conversation_id: str,
    tool: str,
    params: dict[str, Any],
    message: str,
) -> dict[str, Any]:
    if tool == "systems_health":
        payload = await _systems_health_payload(db)
        connectors.write_audit(
            db,
            user_id=user.id,
            request=message,
            tool=tool,
            system_id="registry",
            status="ok",
        )
        return {"ok": True, "result": payload}

    conv = conversations.get_for_user(db, user.id, conversation_id)
    ws = workspaces.workspace_of(conv)
    if tool in _CLAIM_ITEM_TOOLS:
        params = workspaces.bind_item_params(ws, params or {}, message)

    if tool == "list_workspace_claims":
        result = workspaces.list_page_result(ws, params or {})
        if conv:
            workspaces.save_workspace(db, conv, ws)
        connectors.write_audit(
            db,
            user_id=user.id,
            request=message,
            tool=tool,
            system_id="hms",
            status="ok",
        )
        return result

    if tool == "edit_hms_imported_claim":
        result = await workspaces.prepare_edit(user.id, params or {})
        connectors.write_audit(
            db,
            user_id=user.id,
            request=message,
            tool=tool,
            system_id="hms",
            status="ok" if result.get("ok") else "error",
            detail=str(result.get("error") or result.get("summary") or "")[:500],
        )
        return result

    if tool in ai_tools.HMS_TOOLS:
        system_id = "hms"
    elif tool in ai_tools.KNOWLEDGE_TOOLS:
        system_id = "knowledge"
    else:
        system_id = "ticketing"
    result = await connectors.call_app_tool(tool, params, user.id)
    if not result.get("ok", True) and result.get("error"):
        connectors.write_audit(
            db,
            user_id=user.id,
            request=message,
            tool=tool,
            system_id=system_id,
            status="error",
            detail=str(result.get("error"))[:500],
        )
        return result

    if tool == "get_hms_imported_claim_item" and conv and result.get("ok"):
        data = result.get("result") if isinstance(result.get("result"), dict) else {}
        ws["open_item_id"] = data.get("item_id") or params.get("item_id")
        ws["open_claim_id"] = data.get("claim_id")
        workspaces.save_workspace(db, conv, ws)
        memory.set_context(user.id, conversation_id, last_domain="hms", open_claim_id=data.get("claim_id"))

    _remember_from_tool(user.id, conversation_id, tool, result)
    connectors.write_audit(
        db,
        user_id=user.id,
        request=message,
        tool=tool,
        system_id=system_id,
        status="ok",
    )
    return result


async def _llm_finalize(messages: list[dict[str, Any]], *, fallback: str) -> str:
    try:
        msg = await ollama_client.chat(messages, tools=None)
        text = (msg.get("content") or "").strip()
        return text or fallback
    except OllamaError:
        return fallback


_WRITE_VERBS = re.compile(
    r"\b(create|open|file|raise|log|assign|take|resolve|close|reopen|comment|update|change status)\b",
    re.I,
)


_USER_Q = re.compile(r"\b(users?|staff|people|person|accounts?|roster)\b", re.I)
_DEPT_Q = re.compile(r"\bdepartments?\b", re.I)
_SETUP_Q = re.compile(
    r"\b(categor(?:y|ies)|priorit(?:y|ies)|status(?:es)?|setup|configured)\b",
    re.I,
)


def _forced_org_tool(intent: str, message: str) -> str | None:
    """Small models pick the wrong tool; force the directory call for app questions."""
    if intent != "ticketing_org":
        return None
    text = message or ""
    if _USER_Q.search(text):
        return "list_app_users"
    if _DEPT_Q.search(text):
        return "list_departments"
    if _SETUP_Q.search(text) or _has_phrase(text.lower(), _TICKETING_APP):
        return "describe_ticketing_setup"
    return "list_app_users"


_WARD_Q = re.compile(r"\bwards?\b", re.I)
_DOCTOR_Q = re.compile(r"\b(doctors?|physicians?)\b", re.I)
_CLAIM_Q = re.compile(r"\bclaims?\b", re.I)
_PATIENT_Q = re.compile(r"\bpatients?\b", re.I)
_FACILITY_Q = re.compile(r"\b(facility|hospital name)\b", re.I)
_IMPORTED_CLAIM_Q = re.compile(r"\b(imported|ghims|xml|vetting)\b", re.I)
_MAIN_CLAIM_Q = re.compile(r"\bmain claims?\b|\bgenerated (?:in|by) hms\b", re.I)
_DASHBOARD_Q = re.compile(r"\b(dashboard|volume|revenue|total cost)\b", re.I)
_FILTER_Q = re.compile(r"\b(filter|filtered|only the|just the)\b", re.I)
_BATCH_Q = re.compile(r"\bbatch(?:ed|es)?\b", re.I)
_MONTH_IN_TEXT = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b",
    re.I,
)


def _forced_hms_params(tool: str, message: str) -> dict[str, Any]:
    text = message or ""
    params: dict[str, Any] = {}
    month_m = _MONTH_IN_TEXT.search(text)
    year_m = re.search(r"\b(20\d{2})\b", text)
    if tool == "list_hms_imported_claim_batches" and month_m:
        params["month"] = month_m.group(1)
        if year_m:
            params["year"] = year_m.group(1)
    if tool == "filter_hms_imported_claims":
        if month_m:
            params["month"] = month_m.group(1)
        if year_m:
            params["year"] = year_m.group(1)
        spec = workspaces.extract_specialty(text)
        if spec:
            params["specialty"] = spec
        status_m = re.search(r"\b(draft|flagged|finalized|open)\b", text, re.I)
        if status_m:
            params["status"] = status_m.group(1).lower()
    if tool == "get_hms_claims_dashboard":
        if _IMPORTED_CLAIM_Q.search(text):
            params["source"] = "imported"
            if month_m:
                params["month"] = month_m.group(1)
        else:
            params["source"] = "main"
    return params


def _forced_hms_tool(intent: str, message: str) -> str | None:
    """Force the HMS lookup so a Ticketing user count cannot leak in."""
    if intent != "hms":
        return None
    text = message or ""
    if _PATIENT_Q.search(text) and not _USER_Q.search(text) and not _CLAIM_Q.search(text):
        return None
    if _USER_Q.search(text) and not _CLAIM_Q.search(text):
        return "list_hms_staff"
    if _WARD_Q.search(text) and not _CLAIM_Q.search(text):
        return "list_hms_wards"
    if _DOCTOR_Q.search(text) and not _CLAIM_Q.search(text):
        return "list_hms_doctors"
    if (
        _CLAIM_Q.search(text)
        or _IMPORTED_CLAIM_Q.search(text)
        or _BATCH_Q.search(text)
        or workspaces.extract_specialty(text)
    ):
        if _MAIN_CLAIM_Q.search(text):
            return "summarize_hms_main_claims"
        if _DASHBOARD_Q.search(text) and not _IMPORTED_CLAIM_Q.search(text) and not _BATCH_Q.search(text):
            return "get_hms_claims_dashboard"
        if workspaces.extract_specialty(text) or _FILTER_Q.search(text):
            return "filter_hms_imported_claims"
        if _IMPORTED_CLAIM_Q.search(text) or _MONTH_IN_TEXT.search(text) or _BATCH_Q.search(text):
            return "list_hms_imported_claim_batches"
        return "list_hms_imported_claim_batches"
    if _FACILITY_Q.search(text) or _has_phrase(text.lower(), _HMS_APP):
        return "list_hms_staff"
    return "list_hms_staff"


def _forced_knowledge_params(tool: str, message: str) -> dict[str, Any]:
    params: dict[str, Any] = {}
    ref = _KNOWLEDGE_REF.search(message or "")
    if ref:
        params["document_id"] = ref.group(0)
    if tool == "ask_knowledge":
        params["question"] = (message or "").strip()
    if tool in {"search_knowledge", "search_sop", "search_policy", "get_current_policy"}:
        params["query"] = (message or "").strip()
    return params


def _forced_knowledge_tool(intent: str, message: str) -> str | None:
    if intent != "knowledge":
        return None
    text = message or ""
    low = text.lower()
    if _KNOWLEDGE_REF.search(text) and not _has_phrase(low, ("related", "section")):
        return "get_document"
    if _has_phrase(low, ("related",)):
        return "find_related_documents"
    if _has_phrase(low, ("inbox", "my drafts", "awaiting me", "my work")):
        return "get_my_knowledge_work"
    if _has_phrase(low, ("overdue review", "due for review", "review dashboard")):
        return "get_documents_due_for_review"
    if _has_phrase(low, ("meetings", "events", "morbidity", "peer review")) and not _has_phrase(low, ("brief", "ask")):
        return "list_knowledge_events"
    if _has_phrase(low, ("what is", "purpose", "procedure", "how do we", "how should")):
        return "ask_knowledge"
    return None


def _org_fallback(tool: str, result: dict[str, Any]) -> str:
    data = result.get("result") if isinstance(result, dict) else None
    if not result.get("ok"):
        return str(result.get("error") or "Ticketing could not answer that.")
    if not isinstance(data, dict):
        return "I looked that up in Ticketing, but the reply was empty."
    if tool == "list_app_users":
        count = data.get("user_count")
        people = data.get("users") or []
        names = ", ".join(
            (p.get("full_name") or p.get("username") or "").strip()
            for p in people
            if (p.get("full_name") or p.get("username"))
        )
        if count is None:
            return "I could not read the Ticketing user list."
        if names:
            return f"There are {count} users on the Ticketing application: {names}."
        return f"There are {count} users on the Ticketing application."
    if tool == "list_departments":
        count = data.get("department_count")
        names = ", ".join(d.get("name") or d.get("code") or "" for d in (data.get("departments") or []) if d.get("name") or d.get("code"))
        return f"Ticketing has {count} departments" + (f": {names}." if names else ".")
    if tool == "describe_ticketing_setup":
        cats = ", ".join(data.get("categories") or [])
        return "Ticketing is set up with categories: " + (cats or "(none listed)") + "."
    return "Looked that up in the Ticketing application."


def _hms_fallback(tool: str, result: dict[str, Any]) -> str:
    data = result.get("result") if isinstance(result, dict) else None
    if not result.get("ok"):
        return str(result.get("error") or "HMS could not answer that.")
    if not isinstance(data, dict):
        return "I looked that up in HMS, but the reply was empty."
    if tool == "list_hms_staff":
        count = data.get("user_count")
        people = data.get("users") or []
        names = ", ".join(
            (p.get("full_name") or p.get("username") or "").strip()
            for p in people
            if (p.get("full_name") or p.get("username"))
        )
        if count is None:
            return "I could not read the HMS staff list."
        extra = f" (showing {len(people)} of them: {names})" if names else ""
        if names and len(people) >= int(count or 0):
            extra = f": {names}"
        return f"There are {count} users on the Hospital Management System{extra}."
    if tool == "list_hms_wards":
        count = data.get("ward_count")
        names = ", ".join(w.get("name") or "" for w in (data.get("wards") or []) if w.get("name"))
        return f"HMS has {count} wards" + (f": {names}." if names else ".")
    if tool == "list_hms_doctors":
        count = data.get("doctor_count")
        names = ", ".join(d.get("full_name") or d.get("username") or "" for d in (data.get("doctors") or []) if d.get("full_name") or d.get("username"))
        return f"HMS lists {count} doctors" + (f": {names}." if names else ".")
    if tool == "get_hms_claims_dashboard":
        kpis = data.get("kpis") or {}
        src = data.get("claim_source") or "main"
        return (
            f"HMS {src} claims"
            + (f" for {data.get('month')}" if data.get("month") else "")
            + f": {kpis.get('total_volume')} claims, cost {kpis.get('total_cost')}."
        )
    if tool == "list_hms_imported_claim_batches":
        batches = data.get("batches") or []
        if not batches:
            return "No matching GHIMS XML imported claim batches."
        lines = [
            f"{data.get('batch_count')} imported GHIMS XML batch(es), {data.get('claim_count')} claims.",
            "These are GHIMS/ClaimIT XML uploads for vetting, not claims generated in HMS.",
            "The month is the file name, not a mapped calendar field.",
            "",
        ]
        for b in batches:
            lines.append(
                f"• {b.get('file_name')} — {b.get('claim_count')} claims "
                f"({b.get('finalized_count')} finalized, "
                f"{b.get('pharmacy_vetted_count')} pharmacy-vetted, "
                f"{b.get('doctor_vetted_count')} doctor-vetted, "
                f"{b.get('assigned_count')} assigned)"
            )
        return "\n".join(lines)
    if tool == "filter_hms_imported_claims":
        count = data.get("count")
        file_name = data.get("file_name") or "that batch"
        filters = data.get("filters") or {}
        spec = filters.get("specialty") or "your filters"
        if not count:
            return f'No imported claims in "{file_name}" matched {spec}.'
        return (
            f'After filtering the imported claims for "{file_name}" by {spec}, '
            f"I found {count} claims."
        )
    if tool == "list_workspace_claims":
        return data.get("listing") or "There are no claims in this working set."
    if tool == "get_hms_imported_claim_item":
        return workspaces._format_item(data)
    if tool == "summarize_hms_main_claims":
        by_status = data.get("by_status") or {}
        bits = ", ".join(f"{k} {v}" for k, v in by_status.items())
        return (
            f"There are {data.get('claim_count')} main HMS-generated claims"
            + (f" ({bits})." if bits else ".")
            + " These are not GHIMS XML imports."
        )
    if tool == "get_hms_facility":
        return f"HMS facility: {data.get('display_name') or '(unnamed)'}."
    return "Looked that up in the Hospital Management System."


_DIRECT_ANSWER_TOOLS = {
    "list_app_users",
    "list_hms_staff",
    "list_hms_imported_claim_batches",
    "filter_hms_imported_claims",
    "summarize_hms_main_claims",
    "list_hms_wards",
    "list_hms_doctors",
    "get_hms_claims_dashboard",
    "list_departments",
    "describe_ticketing_setup",
    "list_workspace_claims",
    "ask_knowledge",
    "get_my_knowledge_work",
    "get_documents_due_for_review",
    "list_knowledge_events",
    "get_document",
}


def _knowledge_fallback(tool: str, result: dict[str, Any]) -> str:
    data = result.get("result") if isinstance(result, dict) else None
    if not result.get("ok"):
        return str(result.get("error") or "Knowledge could not answer that.")
    if not isinstance(data, dict):
        return "I looked that up in Knowledge, but the reply was empty."
    if tool == "ask_knowledge":
        answer = (data.get("answer") or "").strip()
        cites = data.get("citations") or []
        ids = ", ".join(
            f"{c.get('document_id')}" for c in cites if isinstance(c, dict) and c.get("document_id")
        )
        if answer and ids:
            return f"{answer}\n\nSources: {ids}"
        return answer or "Knowledge did not find an authoritative document."
    if tool == "get_document":
        return (
            f"{data.get('document_id')}: {data.get('title')} "
            f"({data.get('status')}, {data.get('department')}, v{data.get('version') or '—'})."
        )
    if tool == "get_my_knowledge_work":
        inbox = data.get("inbox") or []
        drafts = data.get("drafts") or []
        return (
            f"Inbox {len(inbox)}, drafts {len(drafts)}. "
            + (
                "Waiting: "
                + ", ".join(f"{i.get('document_id')} {i.get('title')}" for i in inbox[:5])
                if inbox
                else "Nothing waiting for you."
            )
        )
    if tool == "get_documents_due_for_review":
        return (
            f"Reviews: {data.get('overdue') or 0} overdue, "
            f"{data.get('due_now') or 0} due now, {data.get('due_in_30') or 0} in 30 days."
        )
    if tool == "list_knowledge_events":
        events = data.get("events") or []
        if not events:
            return "No meetings are recorded in Knowledge yet."
        return "Meetings: " + "; ".join(f"{e.get('title')} ({e.get('date') or 'date TBC'})" for e in events[:8])
    return "Looked that up in Knowledge."


def _forced_fallback(tool: str, result: dict[str, Any]) -> str:
    if tool in ai_tools.HMS_TOOLS:
        return _hms_fallback(tool, result)
    if tool in ai_tools.KNOWLEDGE_TOOLS:
        return _knowledge_fallback(tool, result)
    return _org_fallback(tool, result)


def _tools_for_intent(intent: str, message: str) -> list[dict] | None:
    """Send the smallest useful tool set — every schema costs prompt tokens."""
    if intent == "hms":
        if _CLAIM_Q.search(message or "") or _IMPORTED_CLAIM_Q.search(message or ""):
            return ai_tools.hms_claims_tools()
        if _USER_Q.search(message or ""):
            return ai_tools.hms_staff_tools()
        return ai_tools.hms_tools()
    if intent == "ticketing_org":
        if _USER_Q.search(message or ""):
            return ai_tools.ticketing_user_tools()
        return ai_tools.ticketing_org_tools()
    if intent == "ticketing":
        if _WRITE_VERBS.search(message or ""):
            return ai_tools.ticketing_write_tools()
        return ai_tools.ticketing_read_tools()
    if intent == "knowledge":
        if _WRITE_VERBS.search(message or "") or _has_phrase(
            (message or "").lower(),
            ("create", "submit", "approve", "reject", "attendance", "compose", "draft"),
        ):
            return ai_tools.knowledge_write_tools()
        return ai_tools.knowledge_read_tools()
    if intent == "systems":
        return ai_tools.systems_tool_definitions()
    return None


def _workspace_offer(
    *,
    user_id: int,
    conversation_id: str,
    result: dict[str, Any],
    content: str,
) -> dict[str, Any] | None:
    data = result.get("result") if isinstance(result.get("result"), dict) else {}
    if not result.get("ok") or not data.get("offer_workspace"):
        return None
    count = int(data.get("count") or 0)
    if count <= 0:
        return None
    spec = {
        "batch_id": data.get("batch_id"),
        "file_name": data.get("file_name"),
        "filters": data.get("filters") or {},
        "title": data.get("title"),
        "filter_summary": data.get("filter_summary") or data.get("title"),
        "count": count,
        "claims": result.get("workspace_claims") or [],
    }
    pending = memory.create_pending(
        user_id=user_id,
        conversation_id=conversation_id,
        tool="open_claims_workspace",
        params=spec,
        summary=f"Open {count} filtered claims in a new chat",
        kind="workspace",
    )
    label = f"Open {count} claims in a new chat"
    return {
        "ok": True,
        "content": content + "\n\nOpen a new chat to list these claims and work on them from there.",
        "source_system": "Hospital Management",
        "tool_used": "filter_hms_imported_claims",
        "requires_confirmation": True,
        "pending_action": {
            "action_id": pending["action_id"],
            "tool": "open_claims_workspace",
            "summary": pending["summary"],
            "kind": "workspace",
            "label": label,
        },
        "actions": [label],
        "conversation_id": conversation_id,
        "model": runtime_config.ollama_model(),
    }


async def handle_chat(
    db: Session,
    *,
    user: User,
    message: str,
    access_token: str,
    conversation_id: str | None = None,
    confirm_action_id: str | None = None,
    cancel_action_id: str | None = None,
    focus_system: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    perms = get_user_permissions(user)
    if "ai.use" not in perms:
        connectors.write_audit(
            db,
            user_id=user.id,
            request=message,
            tool=None,
            system_id=None,
            status="denied",
            detail="Missing ai.use",
        )
        return {"ok": False, "error": "You do not have permission to use MedCore AI."}

    conv_id = conversation_id or str(uuid.uuid4())
    conversations.hydrate_memory(db, user.id, conv_id)
    ctx = memory.get_context(user.id, conv_id)
    intent = classify_intent(
        message,
        last_domain=ctx.get("last_domain"),
        focus_system=focus_system,
    )

    if cancel_action_id:
        memory.cancel_pending(cancel_action_id, user.id)
        memory.append_messages(
            user.id,
            conv_id,
            {"role": "user", "content": message},
            {"role": "assistant", "content": "Cancelled. No changes were made."},
        )
        return {
            "ok": True,
            "content": "Cancelled. No changes were made.",
            "source_system": "MedCore AI",
            "actions": _suggestion_actions("chat"),
            "conversation_id": conv_id,
        }

    if confirm_action_id:
        pending = memory.pop_pending(confirm_action_id, user.id)
        if not pending:
            conv_row = conversations.get_for_user(db, user.id, conv_id)
            hub = workspaces.workspace_of(conv_row)
            last = (hub or {}).get("last_filter")
            if last:
                try:
                    child = await workspaces.open_from_spec(
                        db, user_id=user.id, parent_id=conv_id, spec=last
                    )
                except Exception as exc:
                    return {
                        "ok": True,
                        "content": str(exc) or "Could not open that filtered list.",
                        "source_system": "Hospital Management",
                        "conversation_id": conv_id,
                    }
                content = (
                    f"Opened a working-set chat: {child.title}. "
                    "Come back here anytime and ask to open the list again."
                )
                memory.append_messages(
                    user.id,
                    conv_id,
                    {"role": "user", "content": message},
                    {"role": "assistant", "content": content},
                )
                parent = conversations.get_for_user(db, user.id, conv_id)
                return {
                    "ok": True,
                    "content": content,
                    "source_system": "Hospital Management",
                    "tool_used": "open_claims_workspace",
                    "conversation_id": conv_id,
                    "open_conversation_id": child.id,
                    "linked_conversations": workspaces.linked_for(parent),
                    "model": runtime_config.ollama_model(),
                }
            return {
                "ok": True,
                "content": "That confirmation expired or was already handled.",
                "source_system": "MedCore AI",
                "conversation_id": conv_id,
                "actions": _suggestion_actions("chat"),
            }
        if pending["tool"] == "open_claims_workspace":
            try:
                child = await workspaces.open_from_spec(
                    db,
                    user_id=user.id,
                    parent_id=pending.get("conversation_id") or conv_id,
                    spec=pending.get("params") or {},
                )
            except Exception as exc:
                return {
                    "ok": True,
                    "content": str(exc) or "Could not open that filtered list.",
                    "source_system": "Hospital Management",
                    "conversation_id": conv_id,
                }
            content = (
                f"Opened a working-set chat: {child.title}. "
                "You can return to this conversation anytime and ask to open the list again."
            )
            memory.append_messages(
                user.id,
                conv_id,
                {"role": "user", "content": message},
                {"role": "assistant", "content": content},
            )
            parent = conversations.get_for_user(db, user.id, conv_id)
            return {
                "ok": True,
                "content": content,
                "source_system": "Hospital Management",
                "tool_used": "open_claims_workspace",
                "conversation_id": conv_id,
                "open_conversation_id": child.id,
                "linked_conversations": workspaces.linked_for(parent),
                "model": runtime_config.ollama_model(),
            }
        result = await _execute_tool(
            db,
            user=user,
            conversation_id=conv_id,
            tool=pending["tool"],
            params=pending["params"],
            message=f"[confirmed] {pending['summary']}",
        )
        if pending["tool"] in ai_tools.HMS_WRITE_TOOLS:
            if result.get("ok"):
                content = f"Done. {pending['summary']}."
            else:
                content = str(result.get("error") or "HMS could not apply that change.")
            memory.append_messages(
                user.id,
                conv_id,
                {"role": "user", "content": message},
                {"role": "assistant", "content": content},
            )
            return {
                "ok": True,
                "content": content,
                "source_system": "Hospital Management",
                "tool_used": pending["tool"],
                "actions": ["Show working set"],
                "conversation_id": conv_id,
                "parent_conversation_id": (
                    getattr(conversations.get_for_user(db, user.id, conv_id), "parent_conversation_id", None)
                ),
                "model": runtime_config.ollama_model(),
            }
        tool_blob = json.dumps(result, default=str)[:4000]
        history = memory.get_messages(user.id, conv_id)
        messages = [
            {"role": "system", "content": _system_prompt(user, perms, "ticketing")},
            *history,
            {
                "role": "user",
                "content": (
                    f"The write action was approved and executed.\n"
                    f"Action: {pending['summary']}\n"
                    f"Tool result JSON:\n{tool_blob}\n"
                    f"Summarize the outcome for the user clearly."
                ),
            },
        ]
        content = await _llm_finalize(
            messages,
            fallback=(
                f"Done. {pending['summary']}.\n\n"
                + (json.dumps(result.get("result") or result, indent=2)[:1500])
            ),
        )
        memory.append_messages(
            user.id,
            conv_id,
            {"role": "user", "content": message},
            {"role": "assistant", "content": content},
        )
        return {
            "ok": True,
            "content": content,
            "source_system": "Hospital Ticketing",
            "tool_used": pending["tool"],
            "actions": _suggestion_actions("ticketing", pending["tool"]),
            "conversation_id": conv_id,
            "model": runtime_config.ollama_model(),
        }

    low = message.strip().lower()
    pending_id = ctx.get("pending_action_id")
    if pending_id and low in {"approve", "confirm", "yes", "yes proceed", "proceed", "do it"}:
        return await handle_chat(
            db,
            user=user,
            message=message,
            access_token=access_token,
            conversation_id=conv_id,
            confirm_action_id=pending_id,
            focus_system=focus_system,
        )
    if pending_id and low in {"cancel", "no", "stop", "don't", "do not"}:
        return await handle_chat(
            db,
            user=user,
            message=message,
            access_token=access_token,
            conversation_id=conv_id,
            cancel_action_id=pending_id,
            focus_system=focus_system,
        )
    if pending_id and intent == "chat":
        memory.drop_pending_for_conversation(user.id, conv_id)

    if re.search(r"open \d+ claims in a new chat", low):
        if pending_id:
            return await handle_chat(
                db,
                user=user,
                message=message,
                access_token=access_token,
                conversation_id=conv_id,
                confirm_action_id=pending_id,
                focus_system=focus_system,
            )
        conv_row = conversations.get_for_user(db, user.id, conv_id)
        opened = await workspaces.try_reopen_hub(db, conv_row, "open the filtered working set") if conv_row else None
        if opened:
            memory.append_messages(
                user.id,
                conv_id,
                {"role": "user", "content": message},
                {"role": "assistant", "content": opened["content"]},
            )
            return opened

    conv_row = conversations.get_for_user(db, user.id, conv_id)
    in_workspace = bool(conv_row and workspaces.is_workspace(conv_row))
    ws = workspaces.workspace_of(conv_row) if conv_row else {}
    if in_workspace and intent not in {"ticketing", "ticketing_org", "knowledge"}:
        intent = "hms"
    if conv_row and not in_workspace:
        opened = await workspaces.try_reopen_hub(db, conv_row, message)
        if opened:
            memory.append_messages(
                user.id,
                conv_id,
                {"role": "user", "content": message},
                {"role": "assistant", "content": opened.get("content") or ""},
            )
            opened["model"] = runtime_config.ollama_model()
            return opened

    history = memory.get_messages(user.id, conv_id)
    sys_prompt = _system_prompt(user, perms, intent)
    if in_workspace:
        sys_prompt += "\n" + workspaces.briefing(ws)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        *history,
        {"role": "user", "content": message},
    ]
    tools = ai_tools.hms_workspace_tools() if in_workspace else _tools_for_intent(intent, message)
    last_tool: str | None = None
    forced = (
        _forced_org_tool(intent, message)
        or _forced_hms_tool(intent, message)
        or _forced_knowledge_tool(intent, message)
    )
    if in_workspace:
        if _FILTER_Q.search(message or "") and workspaces.extract_specialty(message or ""):
            forced = "filter_hms_imported_claims"
        elif (
            workspaces.find_in_workspace(ws, message.strip())
            and len(message.strip().split()) <= 4
        ):
            forced = "get_hms_imported_claim_item"
        else:
            forced = None

    try:
        if forced:
            denied = _permission_error(forced, user.id, {})
            if forced in ai_tools.HMS_TOOLS:
                source = "Hospital Management"
            elif forced in ai_tools.KNOWLEDGE_TOOLS:
                source = "Knowledge"
            else:
                source = "Hospital Ticketing"
            if denied:
                memory.append_messages(
                    user.id,
                    conv_id,
                    {"role": "user", "content": message},
                    {"role": "assistant", "content": denied},
                )
                return {
                    "ok": True,
                    "content": denied,
                    "source_system": source,
                    "tool_used": forced,
                    "actions": _suggestion_actions(intent, forced),
                    "conversation_id": conv_id,
                    "model": runtime_config.ollama_model(),
                }
            if forced in ai_tools.HMS_TOOLS:
                hms_params = _forced_hms_params(forced, message)
            elif forced in ai_tools.KNOWLEDGE_TOOLS:
                hms_params = _forced_knowledge_params(forced, message)
            else:
                hms_params = {}
            if forced == "filter_hms_imported_claims":
                last_batch = ctx.get("last_import_batch") or {}
                if last_batch and not hms_params.get("month") and not hms_params.get("file_name") and not hms_params.get("batch_id"):
                    hms_params["batch_id"] = last_batch.get("id")
                    hms_params["file_name"] = last_batch.get("file_name")
            result = await _execute_tool(
                db,
                user=user,
                conversation_id=conv_id,
                tool=forced,
                params=hms_params,
                message=message,
            )
            last_tool = forced
            if forced in _DIRECT_ANSWER_TOOLS:
                content = _forced_fallback(forced, result)
            else:
                tool_blob = json.dumps(
                    {k: v for k, v in result.items() if k not in {"workspace_claims", "raw_payload", "write_params"}}
                    if isinstance(result, dict)
                    else result,
                    default=str,
                )[:6000]
                which = "HMS" if forced in ai_tools.HMS_TOOLS else "Ticketing"
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Tool {forced} already ran. Result JSON:\n{tool_blob}\n"
                            f"Answer from this JSON only. Users are people with {which} accounts, "
                            "not tickets. Do not call more tools."
                        ),
                    }
                )
                content = await _llm_finalize(messages, fallback=_forced_fallback(forced, result))
                if forced in {"list_app_users", "list_hms_staff"} and result.get("ok"):
                    true_count = (result.get("result") or {}).get("user_count")
                    if true_count is not None and not re.search(rf"\b{true_count}\b", content or ""):
                        content = _forced_fallback(forced, result)
            if forced == "filter_hms_imported_claims" and result.get("ok"):
                data = result.get("result") if isinstance(result.get("result"), dict) else {}
                workspaces.remember_filter_offer(
                    db,
                    user_id=user.id,
                    conversation_id=conv_id,
                    offer=data,
                )
                offer = _workspace_offer(
                    user_id=user.id,
                    conversation_id=conv_id,
                    result=result,
                    content=content,
                )
                if offer:
                    memory.append_messages(
                        user.id,
                        conv_id,
                        {"role": "user", "content": message},
                        {"role": "assistant", "content": offer["content"]},
                    )
                    return offer
            memory.append_messages(
                user.id,
                conv_id,
                {"role": "user", "content": message},
                {"role": "assistant", "content": content},
            )
            return {
                "ok": True,
                "content": content,
                "source_system": f"{source} ({runtime_config.ollama_model()})",
                "tool_used": last_tool,
                "actions": _suggestion_actions(intent, last_tool),
                "conversation_id": conv_id,
                "model": runtime_config.ollama_model(),
            }

        for _round in range(settings.ollama_max_tool_rounds):
            reply = await ollama_client.chat(messages, tools=tools)
            tool_calls = reply.get("tool_calls") or []
            content = (reply.get("content") or "").strip()

            if not tool_calls:
                fallback = content or "I'm MedCore AI. I can talk with you here, and reach connected hospital apps when you need them."
                memory.append_messages(
                    user.id,
                    conv_id,
                    {"role": "user", "content": message},
                    {"role": "assistant", "content": fallback},
                )
                connectors.write_audit(
                    db,
                    user_id=user.id,
                    request=message,
                    tool=None,
                    system_id="ollama",
                    status="ok",
                    detail=runtime_config.ollama_model(),
                )
                return {
                    "ok": True,
                    "content": fallback,
                    "source_system": f"MedCore AI ({runtime_config.ollama_model()})",
                    "tool_used": last_tool,
                    "actions": _suggestion_actions(intent, last_tool),
                    "conversation_id": conv_id,
                    "model": runtime_config.ollama_model(),
                }

            if intent == "chat":
                messages.append(
                    {
                        "role": "user",
                        "content": "Do not call tools for this message. Answer in conversation only.",
                    }
                )
                tools = None
                continue

            messages.append(
                {
                    "role": "assistant",
                    "content": content or "",
                    "tool_calls": tool_calls,
                }
            )

            for call in tool_calls:
                name, params, call_id = _normalize_tool_call(call)
                if not name or name not in ai_tools.ALL_TOOLS:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name or "unknown",
                            "content": json.dumps({"ok": False, "error": f"Unknown tool: {name}"}),
                        }
                    )
                    continue

                ticket_data_tools = ai_tools.WRITE_TOOLS | (ai_tools.READ_TOOLS - {"systems_health"})
                if intent == "ticketing_org" and name in ticket_data_tools:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(
                                {
                                    "ok": False,
                                    "error": (
                                        "This question is about the Ticketing application "
                                        "(people or setup), not tickets. "
                                        "Use list_app_users for user/staff counts — "
                                        "never get_ticket_statistics."
                                    ),
                                }
                            ),
                        }
                    )
                    continue
                if intent == "hms" and name not in ai_tools.HMS_TOOLS:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(
                                {
                                    "ok": False,
                                    "error": (
                                        "This question is about HMS, not Ticketing. "
                                        "Use list_hms_staff for HMS user/staff counts."
                                    ),
                                }
                            ),
                        }
                    )
                    continue
                if intent == "knowledge" and name not in ai_tools.KNOWLEDGE_TOOLS:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(
                                {
                                    "ok": False,
                                    "error": "This question is about Knowledge. Use Knowledge tools only.",
                                }
                            ),
                        }
                    )
                    continue
                if intent != "knowledge" and name in ai_tools.KNOWLEDGE_TOOLS:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(
                                {
                                    "ok": False,
                                    "error": "Knowledge tools are only for SOPs, policies, meetings, and reviews.",
                                }
                            ),
                        }
                    )
                    continue
                if intent != "hms" and name in ai_tools.HMS_TOOLS:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(
                                {
                                    "ok": False,
                                    "error": "HMS tools are only for Hospital Management System requests.",
                                }
                            ),
                        }
                    )
                    continue
                if intent not in {"ticketing", "ticketing_org"} and name in ticket_data_tools | ai_tools.DIRECTORY_TOOLS:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(
                                {
                                    "ok": False,
                                    "error": "Ticketing tools are only for ticket-related requests.",
                                }
                            ),
                        }
                    )
                    continue

                denied = _permission_error(name, user.id, params)
                if denied:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps({"ok": False, "error": denied}),
                        }
                    )
                    continue

                if name in WRITE_TOOLS or name in ai_tools.HMS_WRITE_TOOLS or name in ai_tools.KNOWLEDGE_WRITE_TOOLS:
                    summary = summarize_write(name, params)
                    pending = memory.create_pending(
                        user_id=user.id,
                        conversation_id=conv_id,
                        tool=name,
                        params=params,
                        summary=summary,
                    )
                    if name in ai_tools.HMS_WRITE_TOOLS:
                        system_name = "Hospital Management System"
                    elif name in ai_tools.KNOWLEDGE_WRITE_TOOLS:
                        system_name = "Knowledge"
                    else:
                        system_name = "Ticketing System"
                    confirm_text = (
                        f"This will change data in the {system_name}.\n\n"
                        f"Proposed action:\n{summary}\n\n"
                        f"Approve to proceed, or Cancel."
                    )
                    memory.append_messages(
                        user.id,
                        conv_id,
                        {"role": "user", "content": message},
                        {"role": "assistant", "content": confirm_text},
                    )
                    return {
                        "ok": True,
                        "content": confirm_text,
                        "source_system": "MedCore AI",
                        "tool_used": name,
                        "requires_confirmation": True,
                        "pending_action": {
                            "action_id": pending["action_id"],
                            "tool": name,
                            "summary": summary,
                            "kind": "write",
                            "label": "Approve",
                        },
                        "actions": ["Approve", "Cancel"],
                        "conversation_id": conv_id,
                        "model": runtime_config.ollama_model(),
                    }

                result = await _execute_tool(
                    db,
                    user=user,
                    conversation_id=conv_id,
                    tool=name,
                    params=params,
                    message=message,
                )
                last_tool = name
                if result.get("propose_write"):
                    pending = memory.create_pending(
                        user_id=user.id,
                        conversation_id=conv_id,
                        tool=result["write_tool"],
                        params=result.get("write_params") or {},
                        summary=result.get("summary") or "Update imported claim",
                        kind="write",
                    )
                    confirm_text = (
                        "This will change data in the Hospital Management System.\n\n"
                        f"Proposed action:\n{pending['summary']}\n\n"
                        "Approve to proceed, or Cancel."
                    )
                    memory.append_messages(
                        user.id,
                        conv_id,
                        {"role": "user", "content": message},
                        {"role": "assistant", "content": confirm_text},
                    )
                    return {
                        "ok": True,
                        "content": confirm_text,
                        "source_system": "Hospital Management",
                        "tool_used": name,
                        "requires_confirmation": True,
                        "pending_action": {
                            "action_id": pending["action_id"],
                            "tool": pending["tool"],
                            "summary": pending["summary"],
                            "kind": "write",
                            "label": "Approve",
                        },
                        "actions": ["Approve", "Cancel"],
                        "conversation_id": conv_id,
                        "model": runtime_config.ollama_model(),
                    }
                if name == "list_workspace_claims" and result.get("ok"):
                    content = _hms_fallback(name, result)
                    memory.append_messages(
                        user.id,
                        conv_id,
                        {"role": "user", "content": message},
                        {"role": "assistant", "content": content},
                    )
                    return {
                        "ok": True,
                        "content": content,
                        "source_system": "Hospital Management",
                        "tool_used": name,
                        "actions": workspaces.page_actions(ws) if ws else [],
                        "conversation_id": conv_id,
                        "parent_conversation_id": getattr(conv_row, "parent_conversation_id", None),
                        "model": runtime_config.ollama_model(),
                    }
                if name == "filter_hms_imported_claims" and result.get("ok"):
                    data = result.get("result") if isinstance(result.get("result"), dict) else {}
                    workspaces.remember_filter_offer(
                        db,
                        user_id=user.id,
                        conversation_id=conv_id,
                        offer=data,
                    )
                    offer = _workspace_offer(
                        user_id=user.id,
                        conversation_id=conv_id,
                        result=result,
                        content=_hms_fallback(name, result),
                    )
                    if offer:
                        memory.append_messages(
                            user.id,
                            conv_id,
                            {"role": "user", "content": message},
                            {"role": "assistant", "content": offer["content"]},
                        )
                        return offer
                slim = (
                    {k: v for k, v in result.items() if k not in {"workspace_claims", "raw_payload", "write_params"}}
                    if isinstance(result, dict)
                    else result
                )
                tool_msg: dict[str, Any] = {
                    "role": "tool",
                    "tool_name": name,
                    "content": json.dumps(slim, default=str)[:6000],
                }
                if call_id:
                    tool_msg["tool_call_id"] = call_id
                messages.append(tool_msg)

        final = await _llm_finalize(
            [
                *messages,
                {
                    "role": "user",
                    "content": "Give the user a clear final answer. Do not call more tools.",
                },
            ],
            fallback="I need another moment to finish that. Try asking again.",
        )
        memory.append_messages(
            user.id,
            conv_id,
            {"role": "user", "content": message},
            {"role": "assistant", "content": final},
        )
        return {
            "ok": True,
            "content": final,
            "source_system": f"MedCore AI ({runtime_config.ollama_model()})",
            "tool_used": last_tool,
            "actions": _suggestion_actions(intent, last_tool),
            "conversation_id": conv_id,
            "model": runtime_config.ollama_model(),
        }

    except OllamaError as exc:
        connectors.write_audit(
            db,
            user_id=user.id,
            request=message,
            tool=None,
            system_id="ollama",
            status="error",
            detail=str(exc)[:500],
        )
        return {
            "ok": True,
            "content": (
                "I can't reach the local Ollama model right now.\n\n"
                f"{exc}\n\n"
                "Start Ollama, then try again. Default model: "
                f"{runtime_config.ollama_model()}."
            ),
            "source_system": "MedCore AI",
            "actions": _suggestion_actions("chat"),
            "conversation_id": conv_id,
        }
