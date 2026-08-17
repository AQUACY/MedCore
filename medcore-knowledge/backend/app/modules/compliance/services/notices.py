from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy.orm import Session, joinedload

from app.core.database import engine
from app.core.deps import AccessContext
from app.modules.compliance.models.compliance import InAppNotice, ReviewCycle
from app.modules.governance.models.document import Document

_table_ready = False


def _ensure_table() -> None:
    global _table_ready
    if _table_ready:
        return
    InAppNotice.__table__.create(engine, checkfirst=True)
    _table_ready = True


def refresh_review_notices(db: Session) -> int:
    _ensure_table()
    today = date.today()
    created = 0
    docs = (
        db.query(Document)
        .options(joinedload(Document.owner))
        .filter(Document.is_deleted.is_(False), Document.next_review_date.isnot(None))
        .all()
    )
    for doc in docs:
        due = doc.next_review_date
        if not due:
            continue
        delta = (due - today).days
        if due < today:
            state, kind, title = "overdue", "review_overdue", f"Review overdue: {doc.title}"
            body = f"{doc.document_ref} was due for review on {due.isoformat()}. The effective version is unchanged."
        elif delta == 0:
            state, kind, title = "due", "review_due", f"Review due today: {doc.title}"
            body = f"{doc.document_ref} is due for review today."
        elif delta <= 30:
            state, kind, title = "due_soon", "review_due_soon", f"Review in {delta} days: {doc.title}"
            body = f"{doc.document_ref} is due for review on {due.isoformat()}."
        else:
            state = "scheduled"
            kind = title = body = None
        cycle = db.query(ReviewCycle).filter(ReviewCycle.document_id == doc.id).order_by(ReviewCycle.id.desc()).first()
        if cycle:
            cycle.state = state
            cycle.due_date = due
        else:
            db.add(ReviewCycle(document_id=doc.id, version_id=doc.current_version_id, due_date=due, state=state, assigned_reviewer_id=doc.owner_user_id))
        if not kind:
            continue
        recipients = {doc.owner_user_id}
        if cycle and cycle.assigned_reviewer_id:
            recipients.add(cycle.assigned_reviewer_id)
        for user_id in recipients:
            if not user_id:
                continue
            key = f"{doc.id}:{state}"
            exists = db.query(InAppNotice.id).filter(InAppNotice.user_id == user_id, InAppNotice.dedupe_key == key).first()
            if exists:
                continue
            db.add(
                InAppNotice(
                    user_id=user_id,
                    document_id=doc.id,
                    kind=kind,
                    dedupe_key=key,
                    title=title,
                    body=body,
                    created_at=datetime.now(UTC),
                )
            )
            created += 1
    db.commit()
    return created


def list_notices(db: Session, ctx: AccessContext, *, unread_only: bool = False) -> list[dict]:
    _ensure_table()
    q = db.query(InAppNotice).filter(InAppNotice.user_id == ctx.user_id)
    if unread_only:
        q = q.filter(InAppNotice.read_at.is_(None))
    rows = q.order_by(InAppNotice.created_at.desc()).limit(40).all()
    refs = {}
    if rows:
        docs = db.query(Document).filter(Document.id.in_({r.document_id for r in rows if r.document_id})).all()
        refs = {d.id: d.document_ref for d in docs}
    return [
        {
            "id": row.id,
            "kind": row.kind,
            "title": row.title,
            "body": row.body,
            "document_ref": refs.get(row.document_id),
            "read": row.read_at is not None,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


def mark_read(db: Session, ctx: AccessContext, notice_id: int) -> dict:
    row = db.query(InAppNotice).filter(InAppNotice.id == notice_id, InAppNotice.user_id == ctx.user_id).first()
    if row and not row.read_at:
        row.read_at = datetime.now(UTC)
        db.commit()
    return {"ok": True}
