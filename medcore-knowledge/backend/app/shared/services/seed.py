from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.modules.compliance.models.compliance import ReviewCycle
from app.modules.events.models.event import EventKind
from app.modules.governance.models.document import Document, DocumentRefCounter, DocumentRelationship, DocumentVersion
from app.modules.governance.models.taxonomy import (
    Classification,
    DocumentType,
    LifecycleState,
    LifecycleTransition,
    RelationshipType,
    Topic,
)
from app.modules.governance.services.documents import _hash_text
from app.modules.workflow.models.workflow import WorkflowDefinition, WorkflowStage
from app.shared.models.organization import Department, Facility, ServiceUnit
from app.shared.models.user import Permission, Role, User
from app.shared.services.sample_content import SAMPLE_DOCUMENTS

PERMISSIONS = [
    ("document.view", "View documents", "Read published content within scope"),
    ("document.view_draft", "View drafts", "See unpublished versions"),
    ("document.create", "Create documents", "Create a document or new version"),
    ("document.edit_metadata", "Edit metadata", "Change governance metadata"),
    ("document.submit", "Submit for review", "Submit a draft for review"),
    ("document.review", "Review", "Review-stage actions"),
    ("document.approve", "Approve", "Approve at an assigned stage"),
    ("document.publish", "Publish", "Publish and set effective"),
    ("document.archive", "Archive", "Archive or supersede"),
    ("document.own", "Own", "Owner actions on owned documents"),
    ("document.relate", "Relate", "Manage document relationships"),
    ("document.download", "Download", "Download original files"),
    ("document.restricted.view", "View restricted", "Access restricted classification"),
    ("document.confidential.view", "View confidential", "Access confidential classification"),
    ("acknowledgement.assign", "Assign acknowledgements", "Assign required reading"),
    ("acknowledgement.view_all", "View acknowledgement compliance", "See hospital-wide compliance"),
    ("review.manage", "Manage reviews", "Manage review cycles"),
    ("workflow.configure", "Configure workflows", "Define approval workflows"),
    ("taxonomy.configure", "Configure taxonomy", "Types, classifications, topics"),
    ("retention.manage", "Manage retention", "Retention and legal hold"),
    ("audit.view", "View audit", "Read the audit trail"),
    ("analytics.view", "View analytics", "Search analytics and knowledge gaps"),
    ("processing.manage", "Manage processing", "Retry, replace file, re-index"),
    ("ai.ask", "Ask", "Use grounded Q&A"),
    ("connector.access", "Connector", "Reach Knowledge through MedCore AI"),
    ("user.manage", "Manage users", "Create and update users and roles"),
    ("org.manage", "Manage organization", "Facilities, departments, prefix, heads"),
]

READER = [
    "document.view",
    "document.download",
    "ai.ask",
    "connector.access",
]
AUTHOR = READER + [
    "document.view_draft",
    "document.create",
    "document.edit_metadata",
    "document.submit",
    "document.relate",
    "document.own",
]
REVIEWER = AUTHOR + ["document.review", "review.manage"]
APPROVER = REVIEWER + ["document.approve", "document.publish", "document.archive"]
KNOWLEDGE_ADMIN = [p[0] for p in PERMISSIONS]
SYSTEM_ADMIN = KNOWLEDGE_ADMIN

ROLE_PERMS = {
    "reader": READER,
    "author": AUTHOR,
    "reviewer": REVIEWER,
    "approver": APPROVER,
    "knowledge_admin": KNOWLEDGE_ADMIN,
    "system_admin": SYSTEM_ADMIN,
}

DOCUMENT_TYPES = [
    ("POL", "Policy", 12),
    ("SOP", "SOP", 12),
    ("SGM", "SGM", 12),
    ("GL", "Guideline", 12),
    ("PROT", "Protocol", 12),
    ("PROC", "Procedure", 12),
    ("MAN", "Manual", 24),
    ("WI", "Work Instruction", 12),
    ("FRM", "Form", 12),
    ("CHK", "Checklist", 12),
    ("CIR", "Circular", 12),
    ("MEMO", "Memo", 12),
    ("CGL", "Clinical Guideline", 12),
    ("AGL", "Administrative Guideline", 12),
    ("REF", "Reference Material", 24),
    ("TRN", "Training Material", 12),
    ("FAQ", "FAQ / knowledge card", 12),
]

CLASSIFICATIONS = [
    ("public", "Public", 1),
    ("internal", "Internal", 2),
    ("restricted", "Restricted", 3),
    ("confidential", "Confidential", 4),
]

LIFECYCLE = [
    ("draft", "Draft", False, False, 10),
    ("in_review", "In review", False, False, 20),
    ("revision_required", "Revision required", False, False, 30),
    ("approved", "Approved", False, False, 40),
    ("published", "Published", False, False, 50),
    ("effective", "Effective", False, True, 60),
    ("under_review", "Under review", False, True, 70),
    ("superseded", "Superseded", False, False, 80),
    ("archived", "Archived", True, False, 90),
]

TRANSITIONS = [
    ("draft", "in_review", "document.submit"),
    ("in_review", "approved", "document.approve"),
    ("in_review", "revision_required", "document.review"),
    ("revision_required", "in_review", "document.submit"),
    ("revision_required", "draft", "document.submit"),
    ("approved", "published", "document.publish"),
    ("published", "effective", "document.publish"),
    ("effective", "under_review", "review.manage"),
    ("under_review", "effective", "review.manage"),
    ("effective", "superseded", "document.publish"),
    ("under_review", "superseded", "document.publish"),
    ("superseded", "archived", "document.archive"),
    ("draft", "archived", "document.archive"),
    ("effective", "archived", "document.archive"),
]

RELATIONSHIP_TYPES = [
    ("related_to", "Related to", "related_to"),
    ("supersedes", "Supersedes", "superseded_by"),
    ("superseded_by", "Superseded by", "supersedes"),
    ("implements", "Implements", "implemented_by"),
    ("implemented_by", "Implemented by", "implements"),
    ("referenced_by", "Referenced by", "references"),
    ("references", "References", "referenced_by"),
    ("supporting_document", "Supporting document", "supported_by"),
    ("parent_policy", "Parent policy", "child_sop"),
    ("child_sop", "Child SOP", "parent_policy"),
    ("associated_form", "Associated form", "form_of"),
    ("form_of", "Form of", "associated_form"),
    ("related_guideline", "Related guideline", "related_guideline"),
    ("supported_by", "Supported by", "supporting_document"),
]

DEPARTMENTS = [
    ("PHARM", "Pharmacy"),
    ("NURS", "Nursing"),
    ("MED", "Medical"),
    ("LAB", "Laboratory"),
    ("HR", "Human Resources"),
    ("ICT", "ICT"),
    ("QA", "Quality Assurance"),
    ("ADMIN", "Administration"),
]


def seed_database(db: Session) -> None:
    settings = get_settings()

    existing = {p.code: p for p in db.query(Permission).all()}
    for code, name, desc in PERMISSIONS:
        if code not in existing:
            db.add(Permission(code=code, name=name, description=desc))
    db.flush()
    perm_map = {p.code: p for p in db.query(Permission).all()}

    role_defs = [
        ("reader", "Reader", "Find, read, and acknowledge published content"),
        ("author", "Author", "Create drafts and new versions for their department"),
        ("reviewer", "Reviewer", "Review-stage actions"),
        ("approver", "Approver", "Approve, publish, set effective dates"),
        ("knowledge_admin", "Knowledge administrator", "Configure Knowledge and view audit"),
        ("system_admin", "System administrator", "Users, roles, facilities"),
    ]
    for code, name, desc in role_defs:
        role = db.query(Role).filter(Role.code == code).first()
        if not role:
            role = Role(code=code, name=name, description=desc)
            db.add(role)
            db.flush()
        role.permissions = [perm_map[c] for c in ROLE_PERMS[code] if c in perm_map]

    facility = db.query(Facility).filter(Facility.code == "AGH").first()
    if not facility:
        facility = Facility(code="AGH", name="Apex General Hospital", document_prefix="AGH")
        db.add(facility)
        db.flush()

    if db.query(Department).count() == 0:
        db.add_all(
            [
                Department(facility_id=facility.id, code=code, name=name)
                for code, name in DEPARTMENTS
            ]
        )
        db.flush()

    if db.query(DocumentType).count() == 0:
        db.add_all(
            [
                DocumentType(
                    code=code,
                    name=name,
                    default_review_period_months=months,
                    is_system=True,
                )
                for code, name, months in DOCUMENT_TYPES
            ]
        )
    if db.query(Classification).count() == 0:
        db.add_all(
            [
                Classification(code=code, name=name, level=level, is_system=True)
                for code, name, level in CLASSIFICATIONS
            ]
        )
    if db.query(LifecycleState).count() == 0:
        db.add_all(
            [
                LifecycleState(
                    code=code,
                    name=name,
                    is_terminal=terminal,
                    is_authoritative=auth,
                    sort_order=order,
                )
                for code, name, terminal, auth, order in LIFECYCLE
            ]
        )
    if db.query(LifecycleTransition).count() == 0:
        db.add_all(
            [
                LifecycleTransition(from_state=a, to_state=b, required_permission=perm)
                for a, b, perm in TRANSITIONS
            ]
        )
    existing_rel = {r.code for r in db.query(RelationshipType).all()}
    for code, name, inv in RELATIONSHIP_TYPES:
        if code not in existing_rel:
            db.add(RelationshipType(code=code, name=name, inverse_code=inv, is_system=True))
    if db.query(Topic).count() == 0:
        db.add_all(
            [
                Topic(code="med_safety", name="Medication Safety"),
                Topic(code="incident", name="Incident Reporting"),
                Topic(code="privacy", name="Privacy & Confidentiality"),
                Topic(code="hr", name="Human Resources"),
            ]
        )
    existing_kinds = {r.code for r in db.query(EventKind).all()}
    for i, (code, name) in enumerate(
        [
            ("morbidity", "Morbidity / mortality"),
            ("clinical_meeting", "Clinical meeting"),
            ("peer_review", "Peer review"),
            ("other", "Other"),
        ]
    ):
        if code not in existing_kinds:
            db.add(EventKind(code=code, name=name, sort_order=i))
    db.flush()

    def dept(code: str) -> Department:
        return db.query(Department).filter(Department.code == code).first()

    def role(code: str) -> Role:
        return db.query(Role).filter(Role.code == code).first()

    def ensure_user(email, username, full_name, password, role_code, dept_code) -> User:
        user = db.query(User).filter(User.username == username).first()
        if user:
            return user
        d = dept(dept_code)
        user = User(
            email=email,
            username=username,
            full_name=full_name,
            hashed_password=hash_password(password),
            facility_id=facility.id,
            department_id=d.id if d else None,
            is_active=True,
        )
        r = role(role_code)
        if r:
            user.roles = [r]
        db.add(user)
        db.flush()
        return user

    admin = ensure_user(
        settings.seed_admin_email,
        "admin",
        settings.seed_admin_name,
        settings.seed_admin_password,
        "system_admin",
        "ICT",
    )
    staff1 = ensure_user("staff1@medcore.local", "staff1", "Jane Staff", "Staff@12345", "reader", "PHARM")
    ensure_user("tech1@medcore.local", "tech1", "Tom Technician", "Tech@12345", "author", "ICT")
    pharmhead = ensure_user(
        "pharmhead@medcore.local", "pharmhead", "Head of Pharmacy", "PharmHead@12345", "author", "PHARM"
    )
    pharmappr = ensure_user(
        "pharmappr@medcore.local",
        "pharmappr",
        "Pharmacy Document Approver",
        "PharmAppr@12345",
        "approver",
        "PHARM",
    )
    ensure_user("qa1@medcore.local", "qa1", "Quinn Assurance", "Qa@12345", "reviewer", "QA")
    nurshead = ensure_user(
        "nurshead@medcore.local", "nurshead", "Head of Nursing", "NursHead@12345", "author", "NURS"
    )
    hrhead = ensure_user("hrhead@medcore.local", "hrhead", "Head of HR", "HrHead@12345", "approver", "HR")

    pharm = dept("PHARM")
    if pharm and not pharm.head_user_id:
        pharm.head_user_id = pharmhead.id
        pharm.approver_user_id = pharmappr.id
    nurs = dept("NURS")
    if nurs and not nurs.head_user_id:
        nurs.head_user_id = nurshead.id
    hr = dept("HR")
    if hr and not hr.head_user_id:
        hr.head_user_id = hrhead.id
    db.flush()

    if db.query(WorkflowDefinition).count() == 0:
        departmental = WorkflowDefinition(
            code="departmental",
            name="Departmental",
            description="Author submits; department approver (or head) approves.",
            is_system=True,
        )
        governed = WorkflowDefinition(
            code="governed",
            name="Governed",
            description="Department approver, then QA reviewer, then a hospital approver.",
            is_system=True,
        )
        db.add_all([departmental, governed])
        db.flush()
        db.add_all(
            [
                WorkflowStage(
                    definition_id=departmental.id,
                    position=1,
                    name="Department approver",
                    assignment_rule="department_approver",
                ),
                WorkflowStage(
                    definition_id=governed.id,
                    position=1,
                    name="Department approver",
                    assignment_rule="department_approver",
                ),
                WorkflowStage(
                    definition_id=governed.id,
                    position=2,
                    name="Quality Assurance",
                    assignment_rule="role",
                    assignment_value="reviewer",
                ),
                WorkflowStage(
                    definition_id=governed.id,
                    position=3,
                    name="Final approver",
                    assignment_rule="role",
                    assignment_value="approver",
                ),
            ]
        )

    _seed_sample_documents(db, facility)
    _seed_sample_event(db, facility)
    db.commit()
    _ = (admin, staff1)


def _seed_sample_documents(db: Session, facility: Facility) -> None:
    if db.query(Document).count() > 0:
        return
    today = date.today()
    review = today.replace(year=today.year + 1) if today.month != 2 or today.day < 29 else date(today.year + 1, 2, 28)

    type_map = {t.code: t for t in db.query(DocumentType).all()}
    class_map = {c.code: c for c in db.query(Classification).all()}
    dept_map = {d.code: d for d in db.query(Department).all()}
    users = {u.username: u for u in db.query(User).all()}
    rel_types = {r.code: r for r in db.query(RelationshipType).all()}

    created: dict[str, Document] = {}
    for sample in SAMPLE_DOCUMENTS:
        d = dept_map[sample["department"]]
        t = type_map[sample["type"]]
        c = class_map[sample["classification"]]
        owner = users[sample["owner"]]
        author = users[sample["author"]]
        counter = DocumentRefCounter(
            facility_id=facility.id,
            department_id=d.id,
            document_type_id=t.id,
            next_value=sample["seq"] + 1,
        )
        existing_counter = (
            db.query(DocumentRefCounter)
            .filter_by(facility_id=facility.id, department_id=d.id, document_type_id=t.id)
            .first()
        )
        if existing_counter:
            existing_counter.next_value = max(existing_counter.next_value, sample["seq"] + 1)
        else:
            db.add(counter)
        ref = f"{facility.document_prefix}-{d.code}-{t.code}-{sample['seq']:03d}"
        doc = Document(
            document_ref=ref,
            title=sample["title"],
            description=sample["description"],
            document_type_id=t.id,
            facility_id=facility.id,
            department_id=d.id,
            owner_user_id=owner.id,
            author_user_id=author.id,
            classification_id=c.id,
            sensitivity_level=c.level,
            lifecycle_state="effective",
            review_period_months=12,
            next_review_date=review if sample.get("overdue") is not True else today - timedelta(days=14),
            keywords=sample["keywords"],
            tags="sample",
        )
        db.add(doc)
        db.flush()
        version = DocumentVersion(
            document_id=doc.id,
            version_label="1.0",
            version_major=1,
            version_minor=0,
            lifecycle_state="effective",
            content_source="markdown",
            markdown_body=sample["body"],
            change_description="Initial effective version (sample data).",
            created_by=author.id,
            approved_at=None,
            effective_date=today - timedelta(days=30),
            next_review_date=doc.next_review_date,
            processing_status="completed",
            content_hash=_hash_text(sample["body"]),
        )
        db.add(version)
        db.flush()
        doc.current_version_id = version.id
        doc.latest_version_id = version.id
        db.add(
            ReviewCycle(
                document_id=doc.id,
                version_id=version.id,
                due_date=doc.next_review_date,
                state="overdue" if sample.get("overdue") else "scheduled",
                assigned_reviewer_id=owner.id,
            )
        )
        created[sample["key"]] = doc

    def relate(from_key: str, to_key: str, code: str) -> None:
        if from_key not in created or to_key not in created or code not in rel_types:
            return
        db.add(
            DocumentRelationship(
                from_document_id=created[from_key].id,
                to_document_id=created[to_key].id,
                relationship_type_id=rel_types[code].id,
            )
        )
        inv = rel_types[code].inverse_code
        if inv and inv in rel_types and inv != code:
            db.add(
                DocumentRelationship(
                    from_document_id=created[to_key].id,
                    to_document_id=created[from_key].id,
                    relationship_type_id=rel_types[inv].id,
                )
            )

    relate("med_safety_policy", "med_error_sop", "child_sop")
    relate("med_error_sop", "incident_sop", "related_to")
    relate("med_error_sop", "med_error_form", "associated_form")
    relate("med_error_sop", "high_risk_gl", "related_guideline")

    from app.modules.retrieval.services.pipeline import index_version

    for doc in created.values():
        if doc.latest_version_id:
            index_version(db, doc.latest_version_id, commit=False)


def _seed_sample_event(db: Session, facility: Facility) -> None:
    from app.modules.events.models.event import Event, EventInvitee

    if db.query(Event).count() > 0:
        return
    units = db.query(ServiceUnit).filter(ServiceUnit.facility_id == facility.id, ServiceUnit.is_active.is_(True)).all()
    event = Event(
        facility_id=facility.id,
        title="Q3 Morbidity & Mortality Meeting",
        kind="morbidity",
        scheduled_on=date.today(),
        venue="Clinical Conference Room",
        chair_name="Clinical Care",
        description="Quarterly morbidity and mortality presentations from all wards and units.",
        status="open",
    )
    db.add(event)
    db.flush()
    for unit in units:
        db.add(EventInvitee(event_id=event.id, unit_id=unit.id))
