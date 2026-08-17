"""Filtered GHIMS imported-claim working sets attached to MedCore conversations."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.conversation import Conversation, ConversationMessage
from app.services import hms_client
from app.services import session_memory as memory

PAGE_SIZE = 15
WORKSPACE_KIND = "hms_imported_claims"
HUB_KIND = "hub"

_LABELED_ID = re.compile(
    r"\b(?:claim(?:\s*id)?|member(?:\s*(?:no|number|#))?|ghana\s*card|hin)\b\s*(?:is|:)?\s*"
    r"([A-Za-z0-9][A-Za-z0-9\-]{3,})",
    re.I,
)
_HYPHEN_ID = re.compile(r"\b[A-Za-z0-9]{1,8}(?:-[A-Za-z0-9]{2,})+\b")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LOOKUP_KEYS = ("claim_id", "member_no", "hin", "ghana_card")
_MED_SECTION = re.compile(r"\bmedicines?\s+(?:section\s*)?(\d+)\b", re.I)
_DOS_SECTION = re.compile(r"\bdate of service(?:\s+(?:section\s*)?(\d+))?\b", re.I)
_REOPEN = re.compile(
    r"\b(open the list(?: again)?|open the filtered(?: working set)?|open those claims|"
    r"take me (back )?to (that|the) (filtered )?(list|working set)|"
    r"go back to the (filtered )?(list|working set|claims chat))\b",
    re.I,
)
_CHANGE = re.compile(r"\b(change|set|update|correct|fix)\b", re.I)

_SPECIALTY_ALIASES = {
    "obgy": "OBGY",
    "obgyn": "OBGY",
    "gynaecology": "OBGY",
    "gynecology": "OBGY",
    "opdc": "OPDC",
    "opd": "OPDC",
    "opht": "OPHT",
    "ophthalmology": "OPHT",
    "enth": "ENTH",
    "ent": "ENTH",
    "medi": "MEDI",
    "paed": "PAED",
    "paediatric": "PAED",
    "pediatric": "PAED",
    "asur": "ASUR",
    "surgery": "ASUR",
    "surgical": "ASUR",
}


def extract_specialty(text: str) -> str | None:
    low = (text or "").lower()
    for needle, code in _SPECIALTY_ALIASES.items():
        if re.search(rf"\b{re.escape(needle)}\b", low):
            return code
    m = re.search(r"\b([A-Z]{3,5})\s+specialty\b", text or "", re.I)
    if m:
        return m.group(1).upper()
    return None


def parse_date(text: str) -> str | None:
    raw = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", (text or "").strip(), flags=re.I)
    raw = raw.strip(" .,")
    for fmt in (
        "%d %B, %Y",
        "%d %B %Y",
        "%B %d, %Y",
        "%B %d %Y",
        "%d %b, %Y",
        "%d %b %Y",
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d.%m.%Y",
    ):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _norm_id(raw: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (raw or "").upper())


def identifiers_in_text(text: str) -> list[str]:
    """Claim ID, member number, Ghana card, or HIN as typed — no assumed prefix."""
    found: list[str] = []

    def add(val: str) -> None:
        token = (val or "").strip().strip(".,;:\"'")
        if not token or _ISO_DATE.match(token) or token in found:
            return
        found.append(token)

    for match in _LABELED_ID.finditer(text or ""):
        add(match.group(1))
    for match in _HYPHEN_ID.finditer(text or ""):
        add(match.group(0))
    for token in re.findall(r"\b[A-Za-z0-9][A-Za-z0-9\-]{7,}\b", text or ""):
        if not re.search(r"\d", token):
            continue
        add(token)
    return found


def claim_id_in_text(text: str) -> str | None:
    ids = identifiers_in_text(text)
    return ids[0] if ids else None


def workspace_of(conv: Conversation | None) -> dict[str, Any]:
    if not conv or not conv.workspace_json:
        return {}
    try:
        data = json.loads(conv.workspace_json)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def save_workspace(db: Session, conv: Conversation, data: dict[str, Any]) -> None:
    conv.workspace_json = json.dumps(data)
    conv.updated_at = datetime.now(UTC)
    db.commit()


def is_workspace(conv: Conversation | None) -> bool:
    return workspace_of(conv).get("kind") == WORKSPACE_KIND


def is_hub(conv: Conversation | None) -> bool:
    hub = workspace_of(conv)
    return hub.get("kind") == HUB_KIND or bool(hub.get("linked") or hub.get("last_filter"))


def format_page(workspace: dict[str, Any], page: int = 0) -> str:
    claims = list(workspace.get("claims") or [])
    total = len(claims)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    start = page * PAGE_SIZE
    chunk = claims[start : start + PAGE_SIZE]
    title = workspace.get("title") or "Filtered imported claims"
    lines = [
        f"Working set · {title}",
        f"{total} claims. Page {page + 1} of {pages}.",
        "Open a claim by its claim ID, member number, Ghana card, or HIN. Say “next page” for more.",
        "",
    ]
    for i, row in enumerate(chunk, start=start + 1):
        flags = []
        if row.get("pharmacy_vetted"):
            flags.append("Rx vetted")
        if row.get("doctor_vetted"):
            flags.append("Dr vetted")
        if row.get("flagged"):
            flags.append("flagged")
        extra = f" · {' · '.join(flags)}" if flags else ""
        lines.append(
            f"{i}. {row.get('claim_id') or '—'} · {row.get('specialty') or '—'} · "
            f"{row.get('status') or '—'} · visit {str(row.get('visit_start_date') or '—')[:10]}{extra}"
        )
    return "\n".join(lines)


def page_actions(workspace: dict[str, Any], page: int = 0) -> list[str]:
    claims = list(workspace.get("claims") or [])
    total = len(claims)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = claims[page * PAGE_SIZE : page * PAGE_SIZE + PAGE_SIZE]
    actions = [str(row.get("claim_id")) for row in chunk if row.get("claim_id")][:10]
    if page > 0:
        actions.append("Previous page")
    if page < pages - 1:
        actions.append("Next page")
    actions.append("Show working set")
    return actions


def find_in_workspace(workspace: dict[str, Any], query: str) -> dict[str, Any] | None:
    needle = _norm_id(query)
    if len(needle) < 5:
        return None
    rows = list(workspace.get("claims") or [])
    for row in rows:
        for key in _LOOKUP_KEYS:
            got = _norm_id(str(row.get(key) or ""))
            if got and needle == got:
                return row
    if len(needle) >= 8:
        for row in rows:
            for key in _LOOKUP_KEYS:
                got = _norm_id(str(row.get(key) or ""))
                if got and (needle in got or got in needle):
                    return row
    return None


def find_row_in_message(
    workspace: dict[str, Any], message: str
) -> tuple[dict[str, Any] | None, str | None]:
    for candidate in identifiers_in_text(message):
        row = find_in_workspace(workspace, candidate)
        if row:
            return row, candidate
    return None, None


def briefing(workspace: dict[str, Any]) -> str:
    """Compact working-set context for the model — not a command menu."""
    claims = list(workspace.get("claims") or [])
    total = len(claims)
    page = int(workspace.get("page") or 0)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = claims[page * PAGE_SIZE : page * PAGE_SIZE + PAGE_SIZE]
    ids = ", ".join(str(c.get("claim_id") or "—") for c in chunk[:10])
    rx = sum(1 for c in claims if c.get("pharmacy_vetted"))
    dr = sum(1 for c in claims if c.get("doctor_vetted"))
    flagged = sum(1 for c in claims if c.get("flagged"))
    open_id = workspace.get("open_claim_id") or "none"
    title = workspace.get("title") or "filtered imported claims"
    return (
        f"Active working set: {title}. {total} imported claims "
        f"({rx} pharmacy-vetted, {dr} doctor-vetted, {flagged} flagged). "
        f"Page {page + 1}/{pages}. Visible claim IDs: {ids or 'none'}. "
        f"Currently inspecting: {open_id}. "
        "The user may name a claim by claim ID, member number, Ghana card, or HIN. "
        "Talk naturally. Use tools to list, inspect, or change claims. "
        "Do not tell the user they must use a fixed command."
    )


def list_page_result(workspace: dict[str, Any], params: dict[str, Any] | None = None) -> dict[str, Any]:
    params = params or {}
    claims = list(workspace.get("claims") or [])
    total = len(claims)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    raw_page = params.get("page")
    if raw_page is None:
        page = int(workspace.get("page") or 0)
        if str(params.get("direction") or "").lower() in {"next", "more"}:
            page += 1
        elif str(params.get("direction") or "").lower() in {"prev", "previous", "back"}:
            page -= 1
    else:
        page = int(raw_page) - 1 if int(raw_page) > 0 else 0
    page = max(0, min(page, pages - 1))
    workspace["page"] = page
    chunk = claims[page * PAGE_SIZE : page * PAGE_SIZE + PAGE_SIZE]
    public = [
        {
            "claim_id": c.get("claim_id"),
            "specialty": c.get("specialty"),
            "status": c.get("status"),
            "visit_start_date": c.get("visit_start_date"),
            "pharmacy_vetted": c.get("pharmacy_vetted"),
            "doctor_vetted": c.get("doctor_vetted"),
            "flagged": c.get("flagged"),
        }
        for c in chunk
    ]
    return {
        "ok": True,
        "result": {
            "kind": "workspace_claims_page",
            "title": workspace.get("title"),
            "count": total,
            "page": page + 1,
            "pages": pages,
            "claims": public,
            "listing": format_page(workspace, page),
        },
    }


def bind_item_params(workspace: dict[str, Any], params: dict[str, Any], message: str) -> dict[str, Any]:
    out = dict(params or {})
    if out.get("item_id"):
        return out
    query = (
        out.get("query")
        or out.get("claim_id")
        or out.get("member_no")
        or out.get("hin")
        or out.get("ghana_card")
        or claim_id_in_text(message)
    )
    row = find_in_workspace(workspace, str(query)) if query else None
    if not row and workspace.get("open_item_id"):
        row = next(
            (c for c in workspace.get("claims") or [] if c.get("item_id") == workspace.get("open_item_id")),
            None,
        )
    if row:
        out["item_id"] = row.get("item_id")
        out.setdefault("claim_id", row.get("claim_id"))
    return out


async def prepare_edit(user_id: int, params: dict[str, Any]) -> dict[str, Any]:
    item_id = params.get("item_id")
    instruction = str(params.get("instruction") or params.get("change") or "").strip()
    if not item_id:
        return {
            "ok": False,
            "error": "Which claim should I change? Name a claim ID, member number, Ghana card, or HIN.",
        }
    if not instruction:
        return {"ok": False, "error": "Say what to change on that claim."}
    fetched = await hms_client.get_hms_imported_claim_item(user_id, {"item_id": item_id})
    if not fetched.get("ok"):
        return fetched
    raw = fetched.get("raw_payload")
    if not isinstance(raw, dict) or not raw:
        return {"ok": False, "error": "HMS returned an empty claim payload, so I cannot edit it."}
    updated, summary = apply_payload_edit(json.loads(json.dumps(raw)), instruction)
    if not updated:
        return {
            "ok": False,
            "error": summary
            or "I could not apply that change. Say the field and the new value, e.g. medicine section 2 date to 12 August 2026.",
        }
    claim_id = params.get("claim_id") or (fetched.get("result") or {}).get("claim_id")
    return {
        "ok": True,
        "propose_write": True,
        "write_tool": "update_hms_imported_claim_item",
        "write_params": {"item_id": item_id, "payload": updated},
        "summary": f"{summary} on {claim_id or item_id}",
        "result": {"summary": summary, "claim_id": claim_id, "item_id": item_id},
    }


def _wants_ghana_card(message: str, query: str) -> bool:
    if re.search(r"\bghana\s*card\b", message or "", re.I):
        return True
    return _norm_id(query).startswith("GHA")


def _apply_payload_ids(claim: dict[str, Any], raw: dict[str, Any]) -> None:
    claim["ghana_card"] = claim.get("ghana_card") or raw.get("ghanaCard") or raw.get("ghana_card")
    claim["member_no"] = claim.get("member_no") or raw.get("memberNo") or raw.get("member_no")
    claim["hin"] = claim.get("hin") or raw.get("hin")
    if not claim.get("claim_id"):
        claim["claim_id"] = raw.get("claimID")


async def resolve_in_workspace(
    user_id: int, workspace: dict[str, Any], message: str
) -> tuple[dict[str, Any] | None, str | None]:
    row, candidate = find_row_in_message(workspace, message)
    if row:
        return row, candidate
    claims = list(workspace.get("claims") or [])
    for candidate in identifiers_in_text(message):
        if not _wants_ghana_card(message, candidate):
            continue
        needle = _norm_id(candidate)
        if len(needle) < 5:
            continue
        for i in range(0, len(claims), 20):
            chunk = claims[i : i + 20]
            fetched = await asyncio.gather(
                *[
                    hms_client.get_hms_imported_claim_item(user_id, {"item_id": c.get("item_id")})
                    for c in chunk
                ]
            )
            for claim, result in zip(chunk, fetched):
                raw = result.get("raw_payload") if isinstance(result, dict) else {}
                if not isinstance(raw, dict):
                    raw = {}
                _apply_payload_ids(claim, raw)
                if _norm_id(str(claim.get("ghana_card") or "")) == needle:
                    workspace["claims"] = claims
                    return claim, candidate
        workspace["claims"] = claims
    return None, None


def linked_for(conv: Conversation | None) -> list[dict[str, str]]:
    hub = workspace_of(conv)
    out: list[dict[str, str]] = []
    for row in hub.get("linked") or []:
        if row.get("id") and row.get("title"):
            out.append({"id": str(row["id"]), "title": str(row["title"])})
    return out


def remember_filter_offer(
    db: Session,
    *,
    user_id: int,
    conversation_id: str,
    offer: dict[str, Any],
) -> None:
    from app.services import conversations

    conv = conversations.ensure_conversation(db, user_id=user_id, conversation_id=conversation_id)
    hub = workspace_of(conv)
    hub["kind"] = hub.get("kind") or HUB_KIND
    hub["last_filter"] = {
        "batch_id": offer.get("batch_id"),
        "file_name": offer.get("file_name"),
        "filters": offer.get("filters") or {},
        "title": offer.get("title"),
        "filter_summary": offer.get("filter_summary") or offer.get("title"),
        "count": offer.get("count"),
    }
    save_workspace(db, conv, hub)


def create_filtered_conversation(
    db: Session,
    *,
    user_id: int,
    parent_id: str,
    workspace: dict[str, Any],
) -> Conversation:
    title = (workspace.get("title") or "Filtered claims")[:120]
    child = Conversation(
        id=str(uuid.uuid4()),
        user_id=user_id,
        title=title,
        last_domain="hms",
        parent_conversation_id=parent_id,
        workspace_json=json.dumps({**workspace, "kind": WORKSPACE_KIND, "page": 0}),
    )
    db.add(child)
    parent = (
        db.query(Conversation)
        .filter(Conversation.id == parent_id, Conversation.user_id == user_id)
        .first()
    )
    if parent:
        hub = workspace_of(parent)
        linked = [x for x in (hub.get("linked") or []) if x.get("id") != child.id]
        linked.insert(
            0,
            {
                "id": child.id,
                "title": title,
                "filter_summary": workspace.get("filter_summary") or title,
            },
        )
        hub["kind"] = HUB_KIND
        hub["linked"] = linked[:20]
        hub["last_filter"] = {
            "batch_id": workspace.get("batch_id"),
            "file_name": workspace.get("file_name"),
            "filters": workspace.get("filters") or {},
            "title": title,
            "filter_summary": workspace.get("filter_summary") or title,
            "count": len(workspace.get("claims") or []),
        }
        parent.workspace_json = json.dumps(hub)
        parent.updated_at = datetime.now(UTC)
    listing = format_page(workspace, 0)
    db.add(
        ConversationMessage(
            conversation_id=child.id,
            role="assistant",
            content=listing,
            meta_json=json.dumps(
                {
                    "meta": "Source · Hospital Management · filtered imported claims",
                    "actions": page_actions(workspace, 0),
                }
            ),
        )
    )
    db.commit()
    db.refresh(child)
    return child


def match_linked(conv: Conversation, message: str) -> str | None:
    hub = workspace_of(conv)
    linked = list(hub.get("linked") or [])
    if not linked:
        return None
    low = (message or "").lower()
    spec = extract_specialty(message)
    if spec:
        for row in linked:
            if spec.lower() in str(row.get("title") or "").lower():
                return str(row["id"])
    for row in linked:
        title = str(row.get("title") or "").lower()
        if title and title.split("(")[0].strip() and title.split("(")[0].strip() in low:
            return str(row["id"])
    if _REOPEN.search(message or ""):
        return str(linked[0]["id"])
    return None


def _format_item(card: dict[str, Any]) -> str:
    payload = card.get("payload") or {}
    lines = [
        f"Claim {card.get('claim_id') or '—'}",
        f"Status {card.get('status') or '—'} · specialty {payload.get('specialtyAttended') or '—'}",
        f"Type of service: {payload.get('typeOfService') or '—'}",
        f"Pharmacy vetted: {'yes' if card.get('pharmacy_vetted') else 'no'} · "
        f"Doctor vetted: {'yes' if card.get('doctor_vetted') else 'no'}",
    ]
    if card.get("flag_comment"):
        lines.append(f"Flag: {card.get('flag_comment')}")
    errors = card.get("claimit_errors")
    if errors:
        lines.append(f"ClaimIT notes: {errors if isinstance(errors, str) else json.dumps(errors)[:400]}")
    dos = payload.get("dateOfService")
    if isinstance(dos, list):
        lines.append("Date of service: " + ", ".join(str(x) for x in dos))
    elif dos:
        lines.append(f"Date of service: {dos}")
    meds = payload.get("medicines") or []
    if meds:
        lines.append(f"Medicines ({len(meds)}):")
        for i, med in enumerate(meds, start=1):
            rx = med.get("prescription") or {}
            lines.append(
                f"  {i}. {med.get('medicineCode') or '—'} · date {med.get('serviceDate') or '—'} · "
                f"qty {med.get('dispensedQty') or '—'} · "
                f"{rx.get('dose') or ''} {rx.get('frequency') or ''} {rx.get('duration') or ''}".rstrip()
            )
    dx = payload.get("diagnoses") or []
    if dx:
        lines.append("Diagnoses:")
        for d in dx[:8]:
            lines.append(f"  {d.get('icd10') or '—'} · {d.get('diagnosis') or d.get('gdrgCode') or ''}")
    lines.append("")
    lines.append(
        "You can vet (pharmacy/doctor), flag, finalize, or change a field — "
        'e.g. change the date of medicine section 2 to 12 August 2026.'
    )
    return "\n".join(lines)


def apply_payload_edit(payload: dict[str, Any], message: str) -> tuple[dict[str, Any], str] | tuple[None, str]:
    date_m = re.search(r"\b(?:to|as)\s+(.+)$", message.strip(), re.I)
    new_date = parse_date(date_m.group(1).strip().strip("\"'.")) if date_m else None
    med_m = _MED_SECTION.search(message)
    if med_m:
        if not new_date:
            return None, "I need a date, e.g. 12 August 2026."
        idx = int(med_m.group(1)) - 1
        meds = payload.get("medicines")
        if not isinstance(meds, list) or idx < 0 or idx >= len(meds):
            return None, f"This claim does not have a medicine section {idx + 1}."
        if not isinstance(meds[idx], dict):
            return None, "That medicine row cannot be updated."
        old = meds[idx].get("serviceDate")
        meds[idx]["serviceDate"] = new_date
        return payload, f"Set medicine section {idx + 1} service date from {old or '—'} to {new_date}"
    dos_m = _DOS_SECTION.search(message)
    if dos_m and (_CHANGE.search(message) or new_date):
        if not new_date:
            return None, "I need a date, e.g. 12 August 2026."
        current = payload.get("dateOfService")
        section = int(dos_m.group(1)) if dos_m.group(1) else None
        if isinstance(current, list):
            idx = (section - 1) if section else 0
            if idx < 0 or idx >= len(current):
                return None, "That date-of-service section does not exist."
            old = current[idx]
            current[idx] = new_date
            payload["dateOfService"] = current
            return payload, f"Set date of service section {idx + 1} from {old or '—'} to {new_date}"
        old = current
        payload["dateOfService"] = new_date
        return payload, f"Set date of service from {old or '—'} to {new_date}"
    return None, ""


def _chat_result(
    *,
    content: str,
    conv_id: str,
    actions: list[str] | None = None,
    requires_confirmation: bool = False,
    pending: dict[str, Any] | None = None,
    open_conversation_id: str | None = None,
    linked: list[dict[str, str]] | None = None,
    parent_id: str | None = None,
    tool: str | None = None,
) -> dict[str, Any]:
    return {
        "ok": True,
        "content": content,
        "source_system": "Hospital Management",
        "tool_used": tool,
        "actions": actions or [],
        "conversation_id": conv_id,
        "requires_confirmation": requires_confirmation,
        "pending_action": pending,
        "open_conversation_id": open_conversation_id,
        "linked_conversations": linked or [],
        "parent_conversation_id": parent_id,
    }


async def open_from_spec(
    db: Session,
    *,
    user_id: int,
    parent_id: str,
    spec: dict[str, Any],
) -> Conversation:
    claims = list(spec.get("claims") or [])
    if not claims:
        filtered = await hms_client.filter_hms_imported_claims(user_id, spec)
        if not filtered.get("ok"):
            raise RuntimeError(filtered.get("error") or "Could not load that filtered batch.")
        data = filtered.get("result") or {}
        claims = list(filtered.get("workspace_claims") or [])
        spec = {
            **spec,
            "batch_id": data.get("batch_id"),
            "file_name": data.get("file_name"),
            "filters": data.get("filters") or spec.get("filters") or {},
            "title": data.get("title"),
            "filter_summary": data.get("filter_summary"),
            "claims": claims,
        }
    spec["kind"] = WORKSPACE_KIND
    spec["claims"] = claims
    parent = (
        db.query(Conversation)
        .filter(Conversation.id == parent_id, Conversation.user_id == user_id)
        .first()
    )
    title = spec.get("title") or spec.get("filter_summary")
    if parent:
        for row in linked_for(parent):
            if title and row.get("title") == title:
                existing = (
                    db.query(Conversation)
                    .filter(Conversation.id == row["id"], Conversation.user_id == user_id)
                    .first()
                )
                if existing:
                    return existing
    return create_filtered_conversation(db, user_id=user_id, parent_id=parent_id, workspace=spec)


async def try_reopen_hub(db: Session, conv: Conversation, message: str) -> dict[str, Any] | None:
    if not is_hub(conv):
        return None
    low = (message or "").strip().lower()
    explicit = low in {
        "open the filtered working set",
        "open the list",
        "open the list again",
        "show the list",
        "open those claims",
    }
    target_id = match_linked(conv, message) if (explicit or _REOPEN.search(message or "")) else None
    if not target_id and explicit:
        hub = workspace_of(conv)
        last = hub.get("last_filter") or {}
        if last:
            child = await open_from_spec(
                db,
                user_id=conv.user_id,
                parent_id=conv.id,
                spec=last,
            )
            return _chat_result(
                content=f"Opening {child.title}.",
                conv_id=conv.id,
                open_conversation_id=child.id,
                linked=linked_for(conv),
                tool="open_claims_workspace",
            )
        return None
    if not target_id:
        return None
    child = (
        db.query(Conversation)
        .filter(Conversation.id == target_id, Conversation.user_id == conv.user_id)
        .first()
    )
    if not child:
        hub = workspace_of(conv)
        last = hub.get("last_filter") or {}
        if not last:
            return _chat_result(
                content="That filtered chat is no longer available. Filter the batch again.",
                conv_id=conv.id,
                linked=linked_for(conv),
            )
        child = await open_from_spec(db, user_id=conv.user_id, parent_id=conv.id, spec=last)
    return _chat_result(
        content=f"Opening {child.title}.",
        conv_id=conv.id,
        open_conversation_id=child.id,
        linked=linked_for(conv),
        tool="open_claims_workspace",
    )

