import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.shared.models.audit import AuditEvent


def write_audit(
    db: Session,
    *,
    actor_user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    document_id: int | None = None,
    document_version_id: int | None = None,
    result: str = "success",
    context: dict | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    actor_role: str | None = None,
) -> AuditEvent:
    prev = db.query(AuditEvent).order_by(AuditEvent.id.desc()).first()
    prev_hash = prev.row_hash if prev else "0" * 64
    occurred = datetime.now(UTC).isoformat()
    canonical = json.dumps(
        {
            "actor": actor_user_id,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "document_id": document_id,
            "version_id": document_version_id,
            "result": result,
            "occurred": occurred,
            "context": context or {},
        },
        sort_keys=True,
        default=str,
    )
    row_hash = hashlib.sha256(f"{prev_hash}{canonical}".encode()).hexdigest()
    event = AuditEvent(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        document_id=document_id,
        document_version_id=document_version_id,
        result=result,
        context_json=json.dumps(context) if context else None,
        ip=ip,
        user_agent=user_agent,
        prev_hash=prev_hash,
        row_hash=row_hash,
    )
    db.add(event)
    return event
