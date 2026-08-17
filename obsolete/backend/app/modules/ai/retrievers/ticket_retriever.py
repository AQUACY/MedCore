from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.modules.support.models.ticket import Ticket


@dataclass
class SimilarTicketHit:
    id: int
    ticket_number: str
    title: str
    description: str
    status_code: str | None
    resolution_note: str | None


class BaseRetriever(ABC):
    """Interface for future RAG / semantic retrieval."""

    @abstractmethod
    def search(self, db: Session, query: str, *, limit: int = 5) -> list:
        raise NotImplementedError


class KnowledgeRetriever(BaseRetriever):
    """Future: retrieve approved hospital knowledge chunks via embeddings."""

    def search(self, db: Session, query: str, *, limit: int = 5) -> list:
        return []


class DocumentRetriever(BaseRetriever):
    """Future: retrieve document excerpts."""

    def search(self, db: Session, query: str, *, limit: int = 5) -> list:
        return []


class ClaimsRetriever(BaseRetriever):
    """Future: retrieve claims-related context."""

    def search(self, db: Session, query: str, *, limit: int = 5) -> list:
        return []


class TicketRetriever(BaseRetriever):
    """Current: keyword/DB similarity. Later: vector/semantic search."""

    def search(self, db: Session, query: str, *, limit: int = 5) -> list[SimilarTicketHit]:
        q = (query or "").strip()
        if len(q) < 3:
            return []
        tokens = [t for t in q.replace("/", " ").split() if len(t) > 3][:5]
        filters = []
        for tok in tokens:
            like = f"%{tok}%"
            filters.append(Ticket.title.ilike(like))
            filters.append(Ticket.description.ilike(like))
            filters.append(Ticket.resolution_note.ilike(like))
        if not filters:
            like = f"%{q[:40]}%"
            filters = [Ticket.title.ilike(like), Ticket.description.ilike(like)]
        rows = (
            db.query(Ticket)
            .options(joinedload(Ticket.status))
            .filter(or_(*filters))
            .order_by(Ticket.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            SimilarTicketHit(
                id=t.id,
                ticket_number=t.ticket_number,
                title=t.title,
                description=t.description,
                status_code=t.status.code if t.status else None,
                resolution_note=t.resolution_note,
            )
            for t in rows
        ]

    def search_similar(self, db: Session, ticket: Ticket, limit: int = 5) -> list[SimilarTicketHit]:
        query = f"{ticket.title} {ticket.description}"
        hits = self.search(db, query, limit=limit + 3)
        return [h for h in hits if h.id != ticket.id][:limit]
