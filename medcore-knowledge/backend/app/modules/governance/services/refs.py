from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.governance.models.document import DocumentRefCounter
from app.modules.governance.models.taxonomy import DocumentType
from app.shared.models.organization import Department, Facility


def allocate_document_ref(
    db: Session,
    *,
    facility: Facility,
    department: Department,
    document_type: DocumentType,
) -> str:
    """Lock the counter row and return the next {PREFIX}-{DEPT}-{TYPE}-{seq:03d}."""
    counter = (
        db.execute(
            select(DocumentRefCounter)
            .where(
                DocumentRefCounter.facility_id == facility.id,
                DocumentRefCounter.department_id == department.id,
                DocumentRefCounter.document_type_id == document_type.id,
            )
            .with_for_update()
        )
        .scalars()
        .first()
    )
    if counter is None:
        counter = DocumentRefCounter(
            facility_id=facility.id,
            department_id=department.id,
            document_type_id=document_type.id,
            next_value=1,
        )
        db.add(counter)
        db.flush()
    seq = counter.next_value
    counter.next_value = seq + 1
    prefix = (facility.document_prefix or facility.code).strip().upper()
    return f"{prefix}-{department.code}-{document_type.code}-{seq:03d}"
