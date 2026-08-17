from datetime import UTC, date, datetime
import calendar

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.deps import AccessContext
from app.modules.governance.models.document import Document, DocumentVersion
from app.modules.governance.services.documents import _load_visible
from app.shared.models.organization import Department
from app.shared.models.user import Role, User
from app.shared.services.audit import write_audit
from app.modules.workflow.models.workflow import (
    ApprovalEvidence,
    WorkflowDefinition,
    WorkflowInstance,
    WorkflowStage,
    WorkflowStageInstance,
)

GOVERNED_TYPES = {"POL", "CGL", "AGL"}


def _now() -> datetime:
    return datetime.now(UTC)


def _add_months(start: date, months: int) -> date:
    year = start.year + (start.month - 1 + months) // 12
    month = (start.month - 1 + months) % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def pick_definition(db: Session, document: Document) -> WorkflowDefinition:
    type_code = document.document_type.code if document.document_type else ""
    class_code = document.classification.code if document.classification else "internal"
    code = (
        "governed"
        if class_code in {"restricted", "confidential"} or type_code in GOVERNED_TYPES
        else "departmental"
    )
    defn = (
        db.query(WorkflowDefinition)
        .options(joinedload(WorkflowDefinition.stages))
        .filter(WorkflowDefinition.code == code, WorkflowDefinition.is_active.is_(True))
        .first()
    )
    if not defn:
        defn = (
            db.query(WorkflowDefinition)
            .options(joinedload(WorkflowDefinition.stages))
            .filter(WorkflowDefinition.code == "departmental")
            .first()
        )
    if not defn:
        raise HTTPException(status_code=500, detail="No approval workflow is configured")
    return defn


def resolve_assignee(db: Session, stage: WorkflowStage, document: Document, version: DocumentVersion) -> int | None:
    rule = stage.assignment_rule
    if rule == "department_approver":
        dept = document.department or db.query(Department).filter(Department.id == document.department_id).first()
        if not dept:
            return None
        return dept.approver_user_id or dept.head_user_id
    if rule == "document_owner":
        return document.owner_user_id
    if rule == "document_author":
        return version.created_by or document.author_user_id
    if rule == "named_user" and stage.assignment_value:
        return int(stage.assignment_value)
    if rule == "role" and stage.assignment_value:
        user = (
            db.query(User)
            .join(User.roles)
            .filter(
                Role.code == stage.assignment_value,
                User.is_active.is_(True),
                User.facility_id == document.facility_id,
            )
            .first()
        )
        return user.id if user else None
    if rule == "department_role" and stage.assignment_value:
        user = (
            db.query(User)
            .join(User.roles)
            .filter(
                Role.code == stage.assignment_value,
                User.is_active.is_(True),
                User.department_id == document.department_id,
            )
            .first()
        )
        return user.id if user else None
    return None


def user_can_act(ctx: AccessContext, stage: WorkflowStage, stage_instance: WorkflowStageInstance, document: Document) -> bool:
    if stage_instance.status != "pending":
        return False
    if ctx.is_admin:
        return True
    if stage_instance.assigned_user_id == ctx.user_id:
        return True
    if stage.assignment_rule == "department_approver":
        dept = document.department
        return bool(dept and ctx.user_id in {dept.approver_user_id, dept.head_user_id})
    if stage.assignment_rule == "role" and stage.assignment_value:
        return stage.assignment_value in ctx.role_codes
    return False


def _instance_for(db: Session, version_id: int) -> WorkflowInstance | None:
    return (
        db.query(WorkflowInstance)
        .options(
            joinedload(WorkflowInstance.stages).joinedload(WorkflowStageInstance.stage),
            joinedload(WorkflowInstance.stages).joinedload(WorkflowStageInstance.assigned_user),
            joinedload(WorkflowInstance.definition),
        )
        .filter(WorkflowInstance.version_id == version_id)
        .first()
    )


def workflow_payload(db: Session, ctx: AccessContext, document: Document, version: DocumentVersion | None) -> dict | None:
    if not version:
        return None
    inst = _instance_for(db, version.id)
    evidence_rows = (
        db.query(ApprovalEvidence)
        .options()
        .filter(ApprovalEvidence.version_id == version.id)
        .order_by(ApprovalEvidence.occurred_at.asc())
        .all()
    )
    actors = {u.id: u.full_name for u in db.query(User).all()} if evidence_rows else {}
    evidence = [
        {
            "actor_name": actors.get(row.actor_user_id),
            "actor_role": row.actor_role_at_time,
            "action": row.action,
            "comment": row.comment,
            "version_label": row.version_label,
            "occurred_at": row.occurred_at.isoformat() if row.occurred_at else None,
        }
        for row in evidence_rows
    ]
    if not inst:
        return {"definition": None, "status": version.lifecycle_state, "stages": [], "evidence": evidence}
    stages = []
    for s in sorted(inst.stages, key=lambda x: x.stage.position if x.stage else 0):
        stages.append(
            {
                "id": s.id,
                "name": s.stage.name if s.stage else "Stage",
                "position": s.stage.position if s.stage else 0,
                "status": s.status,
                "assigned_to": s.assigned_user.full_name if s.assigned_user else None,
                "can_act": user_can_act(ctx, s.stage, s, document) if s.stage else False,
            }
        )
    return {
        "definition": inst.definition.name if inst.definition else None,
        "status": inst.status,
        "stages": stages,
        "evidence": evidence,
    }


def submit(db: Session, ctx: AccessContext, ref: str, label: str, change_description: str | None) -> Document:
    doc = _load_visible(db, ref, ctx)
    if not ctx.has("document.submit") and doc.id not in ctx.owned_document_ids:
        raise HTTPException(status_code=403, detail="Cannot submit this document")
    version = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id, DocumentVersion.version_label == label).first()
    if not version:
        raise HTTPException(status_code=404, detail="Document not found")
    if version.lifecycle_state not in {"draft", "revision_required"}:
        raise HTTPException(status_code=400, detail="Only a draft or returned version can be submitted")
    if not (version.markdown_body or version.stored_file_id):
        raise HTTPException(status_code=400, detail="Add content before submitting")
    if version.processing_status == "failed":
        raise HTTPException(status_code=400, detail="Fix processing before submitting this version")
    if change_description:
        version.change_description = change_description
    if not version.change_description:
        raise HTTPException(status_code=400, detail="A change description is required")

    existing = db.query(WorkflowInstance).filter(WorkflowInstance.version_id == version.id).first()
    if existing and version.lifecycle_state == "revision_required":
        for s in (
            db.query(WorkflowStageInstance)
            .options(joinedload(WorkflowStageInstance.stage))
            .filter(WorkflowStageInstance.instance_id == existing.id)
            .all()
        ):
            s.status = "pending" if s.stage and s.stage.position == 1 else "blocked"
        existing.status = "in_progress"
        inst = existing
    else:
        defn = pick_definition(db, doc)
        stages = sorted(defn.stages, key=lambda s: s.position)
        inst = WorkflowInstance(version_id=version.id, definition_id=defn.id, status="in_progress")
        db.add(inst)
        db.flush()
        for i, stage in enumerate(stages):
            db.add(
                WorkflowStageInstance(
                    instance_id=inst.id,
                    stage_id=stage.id,
                    status="pending" if i == 0 else "blocked",
                    assigned_user_id=resolve_assignee(db, stage, doc, version),
                )
            )

    version.lifecycle_state = "in_review"
    version.submitted_at = _now()
    if doc.lifecycle_state == "draft":
        doc.lifecycle_state = "in_review"
    write_audit(
        db,
        actor_user_id=ctx.user_id,
        action="document.submit",
        entity_type="document_version",
        entity_id=label,
        document_id=doc.id,
        document_version_id=version.id,
    )
    db.commit()
    return _load_visible(db, ref, ctx)


def _record_evidence(db, ctx, version, stage_instance, action, comment) -> None:
    role = next(iter(ctx.role_codes), None)
    db.add(
        ApprovalEvidence(
            version_id=version.id,
            stage_instance_id=stage_instance.id if stage_instance else None,
            actor_user_id=ctx.user_id,
            actor_role_at_time=role,
            action=action,
            comment=comment,
            version_label=version.version_label,
            document_hash=version.content_hash,
            occurred_at=_now(),
        )
    )


def _advance_or_complete(db: Session, inst: WorkflowInstance, version: DocumentVersion, document: Document) -> None:
    remaining = [
        s
        for s in db.query(WorkflowStageInstance).options(joinedload(WorkflowStageInstance.stage)).filter(
            WorkflowStageInstance.instance_id == inst.id
        ).all()
        if s.stage and s.stage.required and s.status != "approved"
    ]
    if not remaining:
        inst.status = "completed"
        version.lifecycle_state = "approved"
        version.approved_at = _now()
        if document.lifecycle_state in {"draft", "in_review"}:
            document.lifecycle_state = "approved"
        return
    next_blocked = sorted(
        [s for s in remaining if s.status == "blocked"],
        key=lambda s: s.stage.position if s.stage else 0,
    )
    if next_blocked:
        next_blocked[0].status = "pending"


def act_on_stage(
    db: Session,
    ctx: AccessContext,
    stage_instance_id: int,
    action: str,
    comment: str | None,
) -> Document:
    stage_instance = (
        db.query(WorkflowStageInstance)
        .options(
            joinedload(WorkflowStageInstance.stage),
            joinedload(WorkflowStageInstance.instance),
        )
        .filter(WorkflowStageInstance.id == stage_instance_id)
        .first()
    )
    if not stage_instance:
        raise HTTPException(status_code=404, detail="Document not found")
    inst = stage_instance.instance
    version = db.query(DocumentVersion).filter(DocumentVersion.id == inst.version_id).first()
    if not version:
        raise HTTPException(status_code=404, detail="Document not found")
    parent = db.query(Document).filter(Document.id == version.document_id).first()
    if not parent:
        raise HTTPException(status_code=404, detail="Document not found")
    doc = _load_visible(db, parent.document_ref, ctx)
    if not user_can_act(ctx, stage_instance.stage, stage_instance, doc):
        raise HTTPException(status_code=404, detail="Document not found")
    if action == "approve":
        if not ctx.has("document.approve") and not ctx.is_admin:
            if stage_instance.stage.assignment_rule not in {"department_approver", "document_owner"}:
                raise HTTPException(status_code=403, detail="Missing permission")
        stage_instance.status = "approved"
        _record_evidence(db, ctx, version, stage_instance, "approve", comment)
        _advance_or_complete(db, inst, version, doc)
        write_audit(
            db,
            actor_user_id=ctx.user_id,
            action="document.approve",
            entity_type="document_version",
            entity_id=version.version_label,
            document_id=doc.id,
            document_version_id=version.id,
            context={"comment": comment} if comment else None,
        )
    elif action in {"reject", "request_revision"}:
        if not comment:
            raise HTTPException(status_code=400, detail="A comment is required")
        stage_instance.status = "rejected"
        inst.status = "returned"
        version.lifecycle_state = "revision_required"
        if doc.lifecycle_state == "in_review":
            doc.lifecycle_state = "revision_required"
        _record_evidence(db, ctx, version, stage_instance, action, comment)
        write_audit(
            db,
            actor_user_id=ctx.user_id,
            action=f"document.{action}",
            entity_type="document_version",
            entity_id=version.version_label,
            document_id=doc.id,
            document_version_id=version.id,
            context={"comment": comment},
        )
    else:
        raise HTTPException(status_code=400, detail="Unknown action")
    db.commit()
    return _load_visible(db, doc.document_ref, ctx)


def publish(db: Session, ctx: AccessContext, ref: str, label: str, effective_date: date | None) -> Document:
    if not ctx.has("document.publish"):
        raise HTTPException(status_code=403, detail="Missing permission")
    doc = _load_visible(db, ref, ctx)
    version = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id, DocumentVersion.version_label == label).first()
    if not version:
        raise HTTPException(status_code=404, detail="Document not found")
    if version.lifecycle_state not in {"approved", "published"}:
        raise HTTPException(status_code=400, detail="Only an approved version can be published")
    if not (version.markdown_body or version.content_hash):
        raise HTTPException(status_code=400, detail="An unsearchable version cannot become effective")
    today = date.today()
    eff = effective_date or today
    version.lifecycle_state = "published"
    if eff <= today:
        old = doc.current_version
        if old and old.id != version.id:
            old.lifecycle_state = "superseded"
            old.superseded_at = _now()
        version.lifecycle_state = "effective"
        version.effective_date = eff
        months = doc.review_period_months or 12
        doc.next_review_date = _add_months(eff, months)
        version.next_review_date = doc.next_review_date
        doc.current_version_id = version.id
        doc.lifecycle_state = "effective"
        from app.modules.retrieval.services.pipeline import sync_chunk_lifecycle

        sync_chunk_lifecycle(db, version)
        if old and old.id != version.id:
            sync_chunk_lifecycle(db, old)
    else:
        version.effective_date = eff
        if doc.lifecycle_state != "effective":
            doc.lifecycle_state = "published"
    write_audit(
        db,
        actor_user_id=ctx.user_id,
        action="document.publish",
        entity_type="document_version",
        entity_id=label,
        document_id=doc.id,
        document_version_id=version.id,
    )
    db.commit()
    return _load_visible(db, ref, ctx)


def inbox(db: Session, ctx: AccessContext) -> list[dict]:
    rows = (
        db.query(WorkflowStageInstance)
        .options(
            joinedload(WorkflowStageInstance.stage),
            joinedload(WorkflowStageInstance.instance),
        )
        .filter(WorkflowStageInstance.status == "pending")
        .all()
    )
    items = []
    for row in rows:
        version = db.query(DocumentVersion).filter(DocumentVersion.id == row.instance.version_id).first()
        if not version:
            continue
        doc = db.query(Document).options(joinedload(Document.department)).filter(Document.id == version.document_id).first()
        if not doc or not user_can_act(ctx, row.stage, row, doc):
            continue
        items.append(
            {
                "stage_id": row.id,
                "stage_name": row.stage.name if row.stage else "Review",
                "document_ref": doc.document_ref,
                "title": doc.title,
                "version_label": version.version_label,
                "department": doc.department.name if doc.department else "",
                "submitted": version.submitted_at,
            }
        )
    return items


def my_work(db: Session, ctx: AccessContext) -> dict:
    q = (
        db.query(Document)
        .options(
            joinedload(Document.latest_version),
            joinedload(Document.department),
            joinedload(Document.document_type),
        )
        .filter(Document.is_deleted.is_(False))
    )
    if not ctx.is_admin:
        q = q.filter((Document.owner_user_id == ctx.user_id) | (Document.author_user_id == ctx.user_id))
    drafts, in_review, ready = [], [], []
    for doc in q.all():
        latest = doc.latest_version
        if not latest:
            continue
        item = {
            "document_ref": doc.document_ref,
            "title": doc.title,
            "version_label": latest.version_label,
            "lifecycle_state": latest.lifecycle_state,
            "department": doc.department.name if doc.department else "",
            "document_type": doc.document_type.code if doc.document_type else "",
        }
        if latest.lifecycle_state in {"draft", "revision_required"}:
            drafts.append(item)
        elif latest.lifecycle_state == "in_review":
            in_review.append(item)
        elif latest.lifecycle_state in {"approved", "published"}:
            ready.append(item)
    return {
        "drafts": drafts,
        "in_review": in_review,
        "ready_to_publish": ready,
        "inbox": inbox(db, ctx),
    }
