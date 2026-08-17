from sqlalchemy.orm import Session

from app.models.ticket import Category, Department, Priority, TicketStatus


def seed_ticketing(db: Session) -> None:
    if db.query(Department).count() == 0:
        for code, name in [
            ("ICT", "ICT"),
            ("PHARM", "Pharmacy"),
            ("WARD_A", "Ward A"),
            ("ADMIN", "Administration"),
        ]:
            db.add(Department(code=code, name=name))

    if db.query(Category).count() == 0:
        for code, name in [
            ("NETWORK", "Network"),
            ("HARDWARE", "Hardware"),
            ("SOFTWARE", "Software"),
            ("ACCESS", "Access / Accounts"),
            ("OTHER", "Other"),
        ]:
            db.add(Category(code=code, name=name))

    if db.query(Priority).count() == 0:
        for code, name, level in [
            ("low", "Low", 1),
            ("medium", "Medium", 2),
            ("high", "High", 3),
            ("critical", "Critical", 4),
        ]:
            db.add(Priority(code=code, name=name, level=level))

    if db.query(TicketStatus).count() == 0:
        for i, (code, name, terminal) in enumerate(
            [
                ("new", "New", False),
                ("assigned", "Assigned", False),
                ("in_progress", "In Progress", False),
                ("pending", "Pending", False),
                ("resolved", "Resolved", False),
                ("closed", "Closed", True),
                ("reopened", "Reopened", False),
            ]
        ):
            db.add(TicketStatus(code=code, name=name, sort_order=i, is_terminal=terminal))

    db.commit()
