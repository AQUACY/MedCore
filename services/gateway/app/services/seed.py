from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.identity import ConnectedSystem, Department, Permission, Role, User
from app.services.runtime_config import SYSTEM_CATALOG

PERMISSIONS = [
    ("ai.use", "Use MedCore AI", "Chat with the orchestrator"),
    ("ticketing.tickets.view_own", "View own tickets", "View tickets created by or assigned to self"),
    ("ticketing.tickets.view_all", "View all tickets", "Organization-wide ticket visibility"),
    ("ticketing.tickets.create", "Create tickets", "Create support tickets"),
    ("ticketing.tickets.update", "Update tickets", "Assign, comment, resolve tickets"),
    ("ticketing.tickets.stats", "Ticket statistics", "View ticket statistics within scope"),
    ("admin.manage", "Administer MedCore AI", "Manage identity and registry"),
]

ROLES = {
    "admin": {
        "name": "Administrator",
        "perms": [p[0] for p in PERMISSIONS],
    },
    "technician": {
        "name": "Technician",
        "perms": [
            "ai.use",
            "ticketing.tickets.view_own",
            "ticketing.tickets.view_all",
            "ticketing.tickets.create",
            "ticketing.tickets.update",
            "ticketing.tickets.stats",
        ],
    },
    "staff": {
        "name": "Staff",
        "perms": [
            "ai.use",
            "ticketing.tickets.view_own",
            "ticketing.tickets.create",
            "ticketing.tickets.stats",
        ],
    },
}


def seed_gateway(db: Session) -> None:
    settings = get_settings()

    if db.query(Department).count() == 0:
        for code, name in [
            ("ICT", "ICT"),
            ("PHARM", "Pharmacy"),
            ("WARD_A", "Ward A"),
            ("ADMIN", "Administration"),
        ]:
            db.add(Department(code=code, name=name))
        db.flush()

    perm_map: dict[str, Permission] = {p.code: p for p in db.query(Permission).all()}
    for code, name, desc in PERMISSIONS:
        if code not in perm_map:
            p = Permission(code=code, name=name, description=desc)
            db.add(p)
            db.flush()
            perm_map[code] = p

    role_map: dict[str, Role] = {r.code: r for r in db.query(Role).all()}
    for code, meta in ROLES.items():
        role = role_map.get(code)
        if not role:
            role = Role(code=code, name=meta["name"])
            db.add(role)
            db.flush()
            role_map[code] = role
        role.permissions = [perm_map[c] for c in meta["perms"] if c in perm_map]

    dept = db.query(Department).filter(Department.code == "ICT").first()

    users = [
        ("admin", "admin@medcore.test", "MedCore Admin", "ADM-001", "Admin@12345", "admin"),
        ("tech1", "tech1@medcore.test", "Tech One", "TECH-001", "Tech@12345", "technician"),
        ("staff1", "staff1@medcore.test", "Staff One", "STF-001", "Staff@12345", "staff"),
    ]
    for username, email, full_name, staff_id, password, role_code in users:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            # Keep seed emails current (email-validator rejects reserved *.local domains)
            if existing.email != email:
                existing.email = email
            continue
        u = User(
            username=username,
            email=email,
            full_name=full_name,
            staff_id=staff_id,
            hashed_password=hash_password(password),
            department_id=dept.id if dept else None,
        )
        u.roles = [role_map[role_code]]
        db.add(u)

    systems = [
        (
            system_id,
            meta["name"],
            meta["short"],
            {
                "ticketing": settings.ticketing_base_url,
                "hms": settings.hms_base_url,
                "knowledge": settings.knowledge_base_url,
                "claimit": settings.claimit_base_url,
            }.get(system_id, ""),
            "online" if system_id == "ticketing" else "planned",
            meta["description"],
            meta["accent"],
        )
        for system_id, meta in SYSTEM_CATALOG.items()
    ]
    for system_id, name, short, base_url, status, desc, accent in systems:
        row = db.query(ConnectedSystem).filter(ConnectedSystem.system_id == system_id).first()
        if not row:
            db.add(
                ConnectedSystem(
                    system_id=system_id,
                    name=name,
                    short_name=short,
                    base_url=base_url or "",
                    status=status,
                    description=desc,
                    accent=accent,
                )
            )
        elif not (row.base_url or "").strip() and base_url:
            row.base_url = base_url

    db.commit()
