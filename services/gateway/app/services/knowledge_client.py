"""Connector for MedCore Knowledge.

Every call goes over HTTP with that user's Knowledge JWT. The gateway never
opens Knowledge's database.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.services import knowledge_session
from app.services import runtime_config

NOT_CONNECTED = {
    "ok": False,
    "error": (
        "Your Knowledge account is not connected in this session. "
        "Sign out and sign in again so MedCore AI can reach Knowledge on your behalf."
    ),
}


def _base() -> str:
    return runtime_config.system_url("knowledge")


def _api() -> str:
    return f"{_base().rstrip('/')}/api/v1"


def _headers(user_id: int) -> dict[str, str] | None:
    token = knowledge_session.token(user_id)
    return {"Authorization": f"Bearer {token}"} if token else None


def _error(resp: httpx.Response) -> dict[str, Any]:
    try:
        data = resp.json()
    except Exception:
        data = {}
    detail = data.get("detail") if isinstance(data, dict) else None
    if isinstance(detail, list):
        detail = "; ".join(str(d.get("msg", d)) for d in detail)
    if resp.status_code == 404:
        return {"ok": False, "error": "No visible Knowledge document matched that request."}
    return {"ok": False, "error": detail or f"Knowledge returned HTTP {resp.status_code}"}


async def health() -> str:
    if not _base():
        return "planned"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{_base().rstrip('/')}/health")
            return "online" if r.status_code == 200 else "degraded"
    except Exception:
        return "offline"


async def _get(user_id: int, path: str, params: dict | None = None, *, timeout: float = 20.0) -> dict[str, Any]:
    headers = _headers(user_id)
    if not headers:
        return NOT_CONNECTED
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(f"{_api()}{path}", params=params, headers=headers)
        if r.status_code >= 400:
            return _error(r)
        return {"ok": True, "result": r.json()}


async def _post(
    user_id: int,
    path: str,
    body: dict | None = None,
    *,
    data: dict | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    headers = _headers(user_id)
    if not headers:
        return NOT_CONNECTED
    async with httpx.AsyncClient(timeout=timeout) as client:
        if data is not None:
            r = await client.post(f"{_api()}{path}", data=data, headers=headers)
        else:
            r = await client.post(f"{_api()}{path}", json=body or {}, headers=headers)
        if r.status_code >= 400:
            return _error(r)
        return {"ok": True, "result": r.json()}


async def _patch(user_id: int, path: str, body: dict, *, timeout: float = 20.0) -> dict[str, Any]:
    headers = _headers(user_id)
    if not headers:
        return NOT_CONNECTED
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.patch(f"{_api()}{path}", json=body, headers=headers)
        if r.status_code >= 400:
            return _error(r)
        return {"ok": True, "result": r.json()}


def _slim_hit(item: dict[str, Any]) -> dict[str, Any]:
    source = item.get("source") if isinstance(item.get("source"), dict) else {}
    return {
        "document_id": item.get("document_id") or item.get("document_ref"),
        "title": item.get("title"),
        "type": item.get("document_type"),
        "department": item.get("department"),
        "status": item.get("status") or item.get("lifecycle_state"),
        "version": item.get("version"),
        "page": source.get("page"),
        "section": source.get("section"),
        "snippet": (item.get("snippet") or "")[:280] or None,
    }


def _slim_doc(doc: dict[str, Any]) -> dict[str, Any]:
    version = doc.get("current_version") if isinstance(doc.get("current_version"), dict) else {}
    return {
        "document_id": doc.get("document_ref"),
        "title": doc.get("title"),
        "type": doc.get("document_type"),
        "department": doc.get("department"),
        "classification": doc.get("classification"),
        "visibility": doc.get("visibility_scope"),
        "status": doc.get("lifecycle_state"),
        "version": (version or {}).get("version_label") or doc.get("version"),
        "effective_date": str(doc.get("effective_date") or (version or {}).get("effective_date") or "")[:10] or None,
        "next_review_date": str(doc.get("next_review_date") or "")[:10] or None,
        "owner": doc.get("owner_name"),
        "description": (doc.get("description") or "")[:400] or None,
    }


def _slim_event(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row.get("id"),
        "title": row.get("title"),
        "kind": row.get("kind"),
        "date": str(row.get("scheduled_on") or "")[:10] or None,
        "venue": row.get("venue"),
        "status": row.get("status"),
        "chair": row.get("chair_name"),
        "attendees": row.get("attendee_count"),
        "presentations": row.get("presentation_count"),
    }


async def search_knowledge(user_id: int, params: dict) -> dict[str, Any]:
    filters: dict[str, Any] = {"status": params.get("status") or "effective"}
    if params.get("department"):
        filters["department"] = params["department"]
    if params.get("type"):
        filters["type"] = str(params["type"]).upper()
    out = await _post(
        user_id,
        "/search",
        {
            "q": (params.get("query") or params.get("q") or "")[:400],
            "filters": filters,
            "page": 1,
            "page_size": min(int(params.get("limit") or 8), 20),
        },
    )
    if not out.get("ok"):
        return out
    data = out.get("result") or {}
    items = [_slim_hit(i) for i in (data.get("items") or []) if isinstance(i, dict)]
    return {"ok": True, "result": {"items": items, "count": data.get("total") or len(items)}}


async def search_sop(user_id: int, params: dict) -> dict[str, Any]:
    return await search_knowledge(user_id, {**params, "type": "SOP"})


async def search_policy(user_id: int, params: dict) -> dict[str, Any]:
    return await search_knowledge(user_id, {**params, "type": "POL"})


async def get_current_policy(user_id: int, params: dict) -> dict[str, Any]:
    return await search_policy(user_id, params)


async def get_document(user_id: int, params: dict) -> dict[str, Any]:
    ref = (params.get("document_id") or params.get("ref") or "").strip()
    if not ref:
        return {"ok": False, "error": "A document id is required, for example AGH-PHARM-SOP-001."}
    out = await _get(user_id, f"/documents/{ref}")
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim_doc(out.get("result") or {})}


async def get_document_metadata(user_id: int, params: dict) -> dict[str, Any]:
    return await get_document(user_id, params)


async def get_document_version(user_id: int, params: dict) -> dict[str, Any]:
    return await get_document(user_id, params)


async def get_document_section(user_id: int, params: dict) -> dict[str, Any]:
    ref = (params.get("document_id") or params.get("ref") or "").strip()
    section = (params.get("section") or "").strip()
    query = " ".join(part for part in (ref, section, params.get("query") or "") if part)
    return await search_knowledge(user_id, {"query": query, "limit": 6})


async def find_related_documents(user_id: int, params: dict) -> dict[str, Any]:
    ref = (params.get("document_id") or params.get("ref") or "").strip()
    if not ref:
        return {"ok": False, "error": "A document id is required."}
    out = await _get(user_id, f"/documents/{ref}/related")
    if not out.get("ok"):
        return out
    rows = out.get("result") or []
    if isinstance(rows, dict):
        rows = rows.get("items") or rows.get("related") or []
    related = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        related.append(
            {
                "document_id": row.get("document_ref") or row.get("document_id") or row.get("to_ref"),
                "title": row.get("title"),
                "type": row.get("type") or row.get("relationship"),
            }
        )
    return {"ok": True, "result": {"document_id": ref, "related": related[:12], "count": len(related)}}


async def ask_knowledge(user_id: int, params: dict) -> dict[str, Any]:
    question = (params.get("question") or params.get("q") or params.get("query") or "").strip()
    if not question:
        return {"ok": False, "error": "Ask a question about a policy, SOP, or meeting."}
    data: dict[str, Any] = {"q": question[:800]}
    if params.get("event_id"):
        data["event_id"] = str(params["event_id"])
    out = await _post(user_id, "/ask", data=data, timeout=180.0)
    if not out.get("ok"):
        return out
    payload = out.get("result") or {}
    cites = []
    for cite in payload.get("citations") or []:
        if not isinstance(cite, dict):
            continue
        cites.append(
            {
                "document_id": cite.get("document_id"),
                "title": cite.get("title"),
                "page": cite.get("page"),
                "section": cite.get("section"),
            }
        )
    return {
        "ok": True,
        "result": {
            "answer": payload.get("answer"),
            "grounding": payload.get("grounding"),
            "citations": cites[:8],
            "llm_used": payload.get("llm_used"),
        },
    }


async def get_documents_due_for_review(user_id: int, params: dict) -> dict[str, Any]:
    out = await _get(user_id, "/reviews/dashboard")
    if not out.get("ok"):
        return out
    data = out.get("result") or {}
    items = [
        {
            "document_id": i.get("document_ref"),
            "title": i.get("title"),
            "department": i.get("department"),
            "due_date": i.get("due_date"),
            "state": i.get("state"),
        }
        for i in (data.get("items") or [])
        if isinstance(i, dict)
    ]
    return {
        "ok": True,
        "result": {
            "due_in_90": data.get("due_in_90"),
            "due_in_30": data.get("due_in_30"),
            "due_now": data.get("due_now"),
            "overdue": data.get("overdue"),
            "items": items[:20],
        },
    }


async def get_my_knowledge_work(user_id: int, params: dict) -> dict[str, Any]:
    out = await _get(user_id, "/me/work")
    if not out.get("ok"):
        return out
    data = out.get("result") or {}

    def _items(key: str) -> list[dict[str, Any]]:
        rows = []
        for i in data.get(key) or []:
            if not isinstance(i, dict):
                continue
            rows.append(
                {
                    "document_id": i.get("document_ref"),
                    "title": i.get("title"),
                    "version": i.get("version_label"),
                    "status": i.get("lifecycle_state") or i.get("stage_name"),
                    "department": i.get("department"),
                    "stage_id": i.get("stage_id"),
                }
            )
        return rows[:12]

    return {
        "ok": True,
        "result": {
            "drafts": _items("drafts"),
            "in_review": _items("in_review"),
            "ready_to_publish": _items("ready_to_publish"),
            "inbox": _items("inbox"),
        },
    }


async def list_knowledge_events(user_id: int, params: dict) -> dict[str, Any]:
    out = await _get(user_id, "/events")
    if not out.get("ok"):
        return out
    rows = [_slim_event(e) for e in (out.get("result") or []) if isinstance(e, dict)]
    return {"ok": True, "result": {"events": rows[:20], "count": len(rows)}}


async def get_knowledge_event(user_id: int, params: dict) -> dict[str, Any]:
    event_id = params.get("event_id")
    if not event_id:
        title = (params.get("title") or params.get("query") or "").strip().lower()
        listed = await list_knowledge_events(user_id, {})
        if not listed.get("ok"):
            return listed
        matches = [e for e in (listed.get("result") or {}).get("events") or [] if title and title in str(e.get("title") or "").lower()]
        if len(matches) == 1:
            event_id = matches[0]["id"]
        elif matches:
            return {"ok": True, "result": {"events": matches, "note": "Several meetings match. Be more specific."}}
        else:
            return {"ok": False, "error": "Say which meeting — a title or event id."}
    out = await _get(user_id, f"/events/{event_id}")
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim_event(out.get("result") or {})}


async def _resolve_department_id(user_id: int, name: str | None) -> tuple[int | None, str | None]:
    session = knowledge_session.get(user_id) or {}
    if not name and session.get("department_id"):
        return session["department_id"], None
    out = await _get(user_id, "/departments")
    if not out.get("ok"):
        return None, out.get("error")
    rows = [d for d in (out.get("result") or []) if isinstance(d, dict)]
    if name:
        low = name.lower()
        match = next(
            (d for d in rows if str(d.get("name") or "").lower() == low or str(d.get("code") or "").lower() == low),
            None,
        )
        if not match:
            match = next((d for d in rows if low in str(d.get("name") or "").lower()), None)
        if not match:
            names = ", ".join(str(d.get("name")) for d in rows[:8])
            return None, f"No department matches “{name}”." + (f" Visible departments: {names}." if names else "")
        return match.get("id"), None
    if len(rows) == 1:
        return rows[0].get("id"), None
    if session.get("department_id"):
        return session["department_id"], None
    return None, "Say which department should own this document."


async def create_knowledge_document(user_id: int, params: dict) -> dict[str, Any]:
    title = (params.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "A document title is required."}
    dept_id, err = await _resolve_department_id(user_id, params.get("department"))
    if err:
        return {"ok": False, "error": err}
    body = {
        "title": title[:300],
        "document_type_code": (params.get("type") or "SOP").upper(),
        "department_id": dept_id,
        "classification_code": (params.get("classification") or "internal").lower(),
        "visibility_scope": (params.get("visibility") or "hospital").lower(),
        "description": (params.get("description") or "")[:2000] or None,
        "markdown_body": (params.get("body") or params.get("markdown_body") or "")[:20000] or None,
    }
    out = await _post(user_id, "/documents", body)
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim_doc(out.get("result") or {})}


async def submit_knowledge_document(user_id: int, params: dict) -> dict[str, Any]:
    ref = (params.get("document_id") or params.get("ref") or "").strip()
    if not ref:
        return {"ok": False, "error": "A document id is required."}
    doc = await _get(user_id, f"/documents/{ref}")
    if not doc.get("ok"):
        return doc
    detail = doc.get("result") or {}
    version = (detail.get("current_version") or {}) if isinstance(detail.get("current_version"), dict) else {}
    label = params.get("version") or version.get("version_label")
    if not label:
        work = await get_my_knowledge_work(user_id, {})
        drafts = ((work.get("result") or {}).get("drafts") or []) if work.get("ok") else []
        match = next((d for d in drafts if d.get("document_id") == ref), None)
        label = (match or {}).get("version")
    if not label:
        return {"ok": False, "error": f"{ref} has no draft version to submit."}
    out = await _post(
        user_id,
        f"/documents/{ref}/versions/{label}/submit",
        {"change_description": (params.get("comment") or params.get("change_description") or "Submitted via MedCore AI")[:500]},
    )
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim_doc(out.get("result") or {})}


async def _inbox_stage(user_id: int, ref: str) -> dict[str, Any]:
    work = await get_my_knowledge_work(user_id, {})
    if not work.get("ok"):
        return work
    inbox = (work.get("result") or {}).get("inbox") or []
    match = [i for i in inbox if str(i.get("document_id") or "").upper() == ref.upper()]
    if len(match) == 1 and match[0].get("stage_id"):
        return {"ok": True, "result": match[0]}
    if match:
        return {"ok": False, "error": f"Several inbox items match {ref}. Name the exact document id."}
    return {"ok": False, "error": f"Nothing in your approval inbox matches {ref}."}


async def approve_knowledge_item(user_id: int, params: dict) -> dict[str, Any]:
    ref = (params.get("document_id") or params.get("ref") or "").strip()
    stage_id = params.get("stage_id")
    if not stage_id:
        if not ref:
            return {"ok": False, "error": "Say which document to approve."}
        found = await _inbox_stage(user_id, ref)
        if not found.get("ok"):
            return found
        stage_id = (found.get("result") or {}).get("stage_id")
    out = await _post(
        user_id,
        f"/workflow/stages/{stage_id}/approve",
        {"comment": (params.get("comment") or "Approved via MedCore AI")[:500]},
    )
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim_doc(out.get("result") or {})}


async def reject_knowledge_item(user_id: int, params: dict) -> dict[str, Any]:
    ref = (params.get("document_id") or params.get("ref") or "").strip()
    comment = (params.get("comment") or "").strip()
    if not comment:
        return {"ok": False, "error": "A comment is required when rejecting."}
    stage_id = params.get("stage_id")
    if not stage_id:
        if not ref:
            return {"ok": False, "error": "Say which document to reject."}
        found = await _inbox_stage(user_id, ref)
        if not found.get("ok"):
            return found
        stage_id = (found.get("result") or {}).get("stage_id")
    out = await _post(user_id, f"/workflow/stages/{stage_id}/reject", {"comment": comment[:500]})
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim_doc(out.get("result") or {})}


async def create_knowledge_event(user_id: int, params: dict) -> dict[str, Any]:
    title = (params.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "A meeting title is required."}
    out = await _post(
        user_id,
        "/events",
        {
            "title": title[:300],
            "kind": params.get("kind") or "clinical_meeting",
            "scheduled_on": params.get("date") or params.get("scheduled_on"),
            "venue": params.get("venue"),
            "chair_name": params.get("chair"),
            "description": params.get("description"),
        },
    )
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim_event(out.get("result") or {})}


async def set_event_attendance(user_id: int, params: dict) -> dict[str, Any]:
    event_id = params.get("event_id")
    if not event_id:
        found = await get_knowledge_event(user_id, params)
        if not found.get("ok"):
            return found
        event_id = (found.get("result") or {}).get("id")
    count = params.get("attendee_count")
    if count is None:
        return {"ok": False, "error": "Say how many people attended."}
    out = await _patch(user_id, f"/events/{event_id}", {"attendee_count": int(count)})
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim_event(out.get("result") or {})}


_TOOLS = {
    "search_knowledge": search_knowledge,
    "search_documents": search_knowledge,
    "search_sop": search_sop,
    "search_policy": search_policy,
    "get_current_policy": get_current_policy,
    "get_document": get_document,
    "get_document_metadata": get_document_metadata,
    "get_document_version": get_document_version,
    "get_document_section": get_document_section,
    "find_related_documents": find_related_documents,
    "ask_knowledge": ask_knowledge,
    "get_documents_due_for_review": get_documents_due_for_review,
    "get_my_knowledge_work": get_my_knowledge_work,
    "list_knowledge_events": list_knowledge_events,
    "get_knowledge_event": get_knowledge_event,
    "create_knowledge_document": create_knowledge_document,
    "submit_knowledge_document": submit_knowledge_document,
    "approve_knowledge_item": approve_knowledge_item,
    "reject_knowledge_item": reject_knowledge_item,
    "create_knowledge_event": create_knowledge_event,
    "set_event_attendance": set_event_attendance,
}


async def call_tool(tool: str, params: dict, *, user_id: int) -> dict[str, Any]:
    handler = _TOOLS.get(tool)
    if not handler:
        return {"ok": False, "error": f"Unknown Knowledge tool: {tool}"}
    try:
        return await handler(user_id, params or {})
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"Knowledge is unreachable ({exc.__class__.__name__})."}
