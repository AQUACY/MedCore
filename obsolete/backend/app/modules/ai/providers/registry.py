from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_user_permissions
from app.modules.ai.providers.base import AIContext, ContextProvider
from app.modules.ai.retrievers.ticket_retriever import TicketRetriever
from app.modules.support.models.ticket import Ticket, TicketComment
from app.modules.support.services.ticket_service import can_view_ticket, _load_ticket
from app.shared.models.user import User


class TicketContextProvider(ContextProvider):
    module = "ticketing"

    def can_access(self, db: Session, user: User | None, context_id: str | int | None) -> bool:
        if user is None or context_id is None:
            return False
        try:
            ticket = _load_ticket(db, int(context_id))
        except Exception:  # noqa: BLE001
            return False
        return can_view_ticket(user, ticket)

    def build(
        self,
        db: Session,
        user: User | None,
        context_id: str | int | None,
        *,
        include_similar: bool = False,
    ) -> AIContext:
        if user is None or context_id is None:
            raise PermissionError("Authentication and ticket id required")
        ticket = _load_ticket(db, int(context_id))
        if not can_view_ticket(user, ticket):
            raise PermissionError("Not allowed to access this ticket")

        perms = get_user_permissions(user)
        include_internal = "ticket.internal_note" in perms

        comments = []
        for c in ticket.comments or []:
            if c.is_internal and not include_internal:
                continue
            who = c.author_name or (c.author.full_name if c.author else "User")
            kind = "internal" if c.is_internal else "public"
            comments.append(f"- [{kind}] {who}: {c.body}")

        history = []
        for h in ticket.status_history or []:
            fr = h.from_status.code if h.from_status else "—"
            to = h.to_status.code if h.to_status else "—"
            history.append(f"- {fr} → {to}: {h.note or ''}")

        lines = [
            f"Ticket: {ticket.ticket_number}",
            f"Title: {ticket.title}",
            f"Description: {ticket.description}",
            f"Status: {ticket.status.name if ticket.status else ticket.status_id}",
            f"Priority: {ticket.priority.name if ticket.priority else ticket.priority_id}",
            f"Category: {ticket.category.name if ticket.category else ticket.category_id}",
            f"Department: {ticket.department.name if ticket.department else '—'}",
            f"Location: {ticket.location.name if ticket.location else '—'}",
            f"Requester: {ticket.requester_name or (ticket.requester.full_name if ticket.requester else '—')}",
            f"Assigned to: {ticket.assigned_to.full_name if ticket.assigned_to else 'Unassigned'}",
            f"Resolution note: {ticket.resolution_note or '—'}",
            "Comments:",
            *(comments or ["(none)"]),
            "Status history:",
            *(history or ["(none)"]),
        ]

        sources = [
            {"type": "ticket", "id": str(ticket.id), "label": ticket.ticket_number},
        ]

        similar_text = ""
        if include_similar:
            similar = TicketRetriever().search_similar(db, ticket, limit=5)
            if similar:
                similar_text = "\n".join(
                    f"- {s.ticket_number} [{s.status_code}] {s.title}: {(s.resolution_note or s.description)[:180]}"
                    for s in similar
                )
                for s in similar:
                    sources.append({"type": "ticket", "id": str(s.id), "label": s.ticket_number})
            lines.append("Similar tickets:")
            lines.append(similar_text or "(none)")

        return AIContext(
            module=self.module,
            context_id=str(ticket.id),
            title=ticket.ticket_number,
            text="\n".join(lines),
            metadata={
                "ticket_number": ticket.ticket_number,
                "status": ticket.status.code if ticket.status else None,
                "priority": ticket.priority.code if ticket.priority else None,
                "similar_text": similar_text,
            },
            sources=sources,
        )


class ClaimsContextProvider(ContextProvider):
    """Future — Claims Management."""

    module = "claims"

    def build(self, db: Session, user: User | None, context_id: str | int | None, *, include_similar: bool = False) -> AIContext:
        raise NotImplementedError("Claims AI context is not implemented yet")


class DocumentContextProvider(ContextProvider):
    """Future — Document Management."""

    module = "documents"

    def build(self, db: Session, user: User | None, context_id: str | int | None, *, include_similar: bool = False) -> AIContext:
        raise NotImplementedError("Document AI context is not implemented yet")


class KnowledgeContextProvider(ContextProvider):
    """Future — Hospital Knowledge base (RAG)."""

    module = "knowledge"

    def build(self, db: Session, user: User | None, context_id: str | int | None, *, include_similar: bool = False) -> AIContext:
        raise NotImplementedError("Knowledge AI context is not implemented yet — planned for hospital knowledge base")


class OperationsContextProvider(ContextProvider):
    """Future — Hospital Operations."""

    module = "operations"

    def build(self, db: Session, user: User | None, context_id: str | int | None, *, include_similar: bool = False) -> AIContext:
        raise NotImplementedError("Operations AI context is not implemented yet")


AI_MODULES: dict[str, type[ContextProvider]] = {
    "ticketing": TicketContextProvider,
    "claims": ClaimsContextProvider,
    "documents": DocumentContextProvider,
    "knowledge": KnowledgeContextProvider,
    "operations": OperationsContextProvider,
}


def get_provider(module: str) -> ContextProvider:
    cls = AI_MODULES.get(module)
    if not cls:
        raise KeyError(f"Unknown AI module: {module}")
    return cls()
