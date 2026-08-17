from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.shared.models import (
    Department,
    Location,
    Permission,
    Role,
    SupportTeam,
    User,
)
from app.modules.support.models.ticket import (
    Category,
    EscalationRule,
    Priority,
    SlaRule,
    Subcategory,
    TicketStatus,
)

PERMISSIONS = [
    ("ticket.create", "Create tickets", "Submit new support tickets"),
    ("ticket.view_own", "View own tickets", "View tickets you created"),
    ("ticket.view_assigned", "View assigned tickets", "View tickets assigned to you"),
    ("ticket.view_team", "View team tickets", "View tickets for your support team"),
    ("ticket.view_all", "View all tickets", "View all tickets across the hospital"),
    ("ticket.update_status", "Update ticket status", "Change ticket workflow status"),
    ("ticket.assign", "Assign tickets", "Assign or reassign tickets"),
    ("ticket.accept", "Accept tickets", "Accept assigned tickets"),
    ("ticket.resolve", "Resolve tickets", "Mark tickets as resolved"),
    ("ticket.close", "Close tickets", "Close resolved tickets"),
    ("ticket.reopen", "Reopen tickets", "Reopen resolved tickets"),
    ("ticket.comment", "Comment on tickets", "Add public comments"),
    ("ticket.internal_note", "Internal notes", "Add internal support notes"),
    ("ticket.attach", "Upload attachments", "Upload ticket attachments"),
    ("ticket.escalate", "Escalate tickets", "Escalate tickets to supervisors"),
    ("config.manage", "Manage configuration", "Manage categories, priorities, SLA"),
    ("user.manage", "Manage users", "Create and update users and roles"),
    ("org.manage", "Manage organization", "Manage departments, locations, teams"),
    ("report.view", "View reports", "Access management reports"),
    ("audit.view", "View audit logs", "Access audit trail"),
    ("dashboard.staff", "Staff dashboard", "Access staff dashboard"),
    ("dashboard.technician", "Technician dashboard", "Access technician dashboard"),
    ("dashboard.management", "Management dashboard", "Access management dashboard"),
    ("ai.use", "Use MedCore AI", "Use MedCore AI assistance on authorized modules"),
]

ROLE_PERMS = {
    "staff": [
        "ticket.create",
        "ticket.view_own",
        "ticket.comment",
        "ticket.attach",
        "ticket.close",
        "ticket.reopen",
        "dashboard.staff",
    ],
    "technician": [
        "ticket.create",
        "ticket.view_own",
        "ticket.view_assigned",
        "ticket.update_status",
        "ticket.accept",
        "ticket.resolve",
        "ticket.comment",
        "ticket.internal_note",
        "ticket.attach",
        "dashboard.technician",
        "dashboard.staff",
        "ai.use",
    ],
    "support_lead": [
        "ticket.create",
        "ticket.view_own",
        "ticket.view_assigned",
        "ticket.view_team",
        "ticket.update_status",
        "ticket.assign",
        "ticket.accept",
        "ticket.resolve",
        "ticket.comment",
        "ticket.internal_note",
        "ticket.attach",
        "ticket.escalate",
        "report.view",
        "dashboard.technician",
        "dashboard.management",
        "dashboard.staff",
        "ai.use",
    ],
    "admin": [p[0] for p in PERMISSIONS],
}

CATEGORIES = [
    ("computer", "Computer"),
    ("printer", "Printer"),
    ("network", "Network"),
    ("internet", "Internet"),
    ("his", "Hospital Information System"),
    ("user_account", "User Account"),
    ("software", "Software"),
    ("hardware", "Hardware"),
    ("email", "Email"),
    ("telephone", "Telephone"),
    ("cctv", "CCTV"),
    ("access_control", "Access Control"),
    ("other", "Other"),
]

PRIORITIES = [
    ("critical", "Critical", "Major operational disruption requiring immediate attention.", 40, "#dc2626", 15, 120),
    ("high", "High", "Important issue affecting work but with an available workaround.", 30, "#ea580c", 30, 240),
    ("normal", "Normal", "Standard support request.", 20, "#0284c7", 60, 480),
    ("low", "Low", "Minor issue or non-urgent request.", 10, "#64748b", 120, 1440),
]

STATUSES = [
    ("new", "New", 10, False),
    ("acknowledged", "Acknowledged", 20, False),
    ("assigned", "Assigned", 30, False),
    ("in_progress", "In Progress", 40, False),
    ("pending", "Pending", 50, False),
    ("resolved", "Resolved", 60, False),
    ("closed", "Closed", 70, True),
    ("reopened", "Reopened", 35, False),
]


def seed_database(db: Session) -> None:
    settings = get_settings()

    existing_perms = {p.code: p for p in db.query(Permission).all()}
    for code, name, desc in PERMISSIONS:
        if code not in existing_perms:
            db.add(Permission(code=code, name=name, description=desc))
    db.flush()

    perm_map = {p.code: p for p in db.query(Permission).all()}

    role_defs = [
        ("staff", "Staff", "Hospital staff who submit and track tickets"),
        ("technician", "Support Technician", "Support staff who handle tickets"),
        ("support_lead", "Support Lead / Deputy", "Lead who assigns and monitors workload"),
        ("admin", "Administrator", "Full system administrator"),
    ]
    for code, name, desc in role_defs:
        role = db.query(Role).filter(Role.code == code).first()
        if not role:
            role = Role(code=code, name=name, description=desc)
            db.add(role)
            db.flush()
        role.permissions = [perm_map[c] for c in ROLE_PERMS[code] if c in perm_map]

    if db.query(Department).count() == 0:
        depts = [
            Department(code="ICT", name="ICT / Information Technology"),
            Department(code="PHARM", name="Pharmacy"),
            Department(code="WARD", name="Nursing Wards"),
            Department(code="LAB", name="Laboratory"),
            Department(code="ADMIN", name="Administration"),
            Department(code="RAD", name="Radiology"),
        ]
        db.add_all(depts)
        db.flush()
        ict = next(d for d in depts if d.code == "ICT")
        db.add_all(
            [
                Location(code="ICT-OFF", name="ICT Office", department_id=ict.id),
                Location(code="PHARM-MAIN", name="Main Pharmacy", department_id=depts[1].id),
                Location(code="WARD-A", name="Ward A", department_id=depts[2].id),
                Location(code="LAB-MAIN", name="Main Laboratory", department_id=depts[3].id),
            ]
        )

    if db.query(Category).count() == 0:
        for i, (code, name) in enumerate(CATEGORIES):
            cat = Category(code=code, name=name, sort_order=i * 10)
            db.add(cat)
            db.flush()
            db.add(Subcategory(category_id=cat.id, code="general", name="General", sort_order=0))

    if db.query(Priority).count() == 0:
        for code, name, desc, level, color, ack, resolve in PRIORITIES:
            pr = Priority(code=code, name=name, description=desc, level=level, color=color)
            db.add(pr)
            db.flush()
            db.add(SlaRule(priority_id=pr.id, acknowledge_minutes=ack, resolve_minutes=resolve))

    if db.query(TicketStatus).count() == 0:
        for code, name, order, terminal in STATUSES:
            db.add(TicketStatus(code=code, name=name, sort_order=order, is_terminal=terminal))

    if db.query(EscalationRule).count() == 0:
        critical = db.query(Priority).filter(Priority.code == "critical").first()
        db.add_all(
            [
                EscalationRule(
                    name="Critical no acknowledgement",
                    priority_id=critical.id if critical else None,
                    trigger_type="no_ack",
                    threshold_minutes=15,
                    escalate_to_role="support_lead",
                ),
                EscalationRule(
                    name="Critical no progress",
                    priority_id=critical.id if critical else None,
                    trigger_type="no_progress",
                    threshold_minutes=60,
                    escalate_to_role="support_lead",
                ),
                EscalationRule(
                    name="SLA exceeded",
                    priority_id=None,
                    trigger_type="sla_breach",
                    threshold_minutes=0,
                    escalate_to_role="admin",
                ),
            ]
        )

    admin = db.query(User).filter(User.email == settings.seed_admin_email).first()
    if not admin:
        admin_role = db.query(Role).filter(Role.code == "admin").first()
        ict = db.query(Department).filter(Department.code == "ICT").first()
        admin = User(
            email=settings.seed_admin_email,
            username="admin",
            full_name=settings.seed_admin_name,
            hashed_password=hash_password(settings.seed_admin_password),
            department_id=ict.id if ict else None,
            is_active=True,
        )
        if admin_role:
            admin.roles = [admin_role]
        db.add(admin)

    demo_users = [
        ("staff1@medcore.local", "staff1", "Jane Staff", "Staff@12345", "staff", "PHARM"),
        ("tech1@medcore.local", "tech1", "Tom Technician", "Tech@12345", "technician", "ICT"),
        ("lead1@medcore.local", "lead1", "Dana Deputy", "Lead@12345", "support_lead", "ICT"),
    ]
    for email, username, full_name, password, role_code, dept_code in demo_users:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            continue
        role = db.query(Role).filter(Role.code == role_code).first()
        dept = db.query(Department).filter(Department.code == dept_code).first()
        user = User(
            email=email,
            username=username,
            full_name=full_name,
            hashed_password=hash_password(password),
            department_id=dept.id if dept else None,
            is_active=True,
        )
        if role:
            user.roles = [role]
        db.add(user)

    if db.query(SupportTeam).count() == 0:
        ict = db.query(Department).filter(Department.code == "ICT").first()
        tech = db.query(User).filter(User.username == "tech1").first()
        lead = db.query(User).filter(User.username == "lead1").first()
        team = SupportTeam(
            code="ICT-SUPPORT",
            name="ICT Support Team",
            description="Primary ICT helpdesk team",
            department_id=ict.id if ict else None,
        )
        members = [u for u in [tech, lead] if u]
        if members:
            team.members = members
        db.add(team)

    db.commit()
