"""Lightweight schema patches for local MySQL when create_all cannot alter columns."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def ensure_schema(engine: Engine) -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "tickets" not in tables:
        return

    ticket_cols = {c["name"] for c in inspector.get_columns("tickets")}
    with engine.begin() as conn:
        if "requester_name" not in ticket_cols:
            conn.execute(text("ALTER TABLE tickets ADD COLUMN requester_name VARCHAR(200) NULL"))
        if "access_pin_hash" not in ticket_cols:
            conn.execute(text("ALTER TABLE tickets ADD COLUMN access_pin_hash VARCHAR(255) NULL"))
        # Allow anonymous / public tickets
        conn.execute(text("ALTER TABLE tickets MODIFY COLUMN requester_id INT NULL"))

        if "ticket_comments" in tables:
            comment_cols = {c["name"] for c in inspector.get_columns("ticket_comments")}
            if "author_name" not in comment_cols:
                conn.execute(text("ALTER TABLE ticket_comments ADD COLUMN author_name VARCHAR(200) NULL"))
            conn.execute(text("ALTER TABLE ticket_comments MODIFY COLUMN author_id INT NULL"))

        if "ticket_status_history" in tables:
            conn.execute(text("ALTER TABLE ticket_status_history MODIFY COLUMN changed_by_id INT NULL"))

        if "ticket_attachments" in tables:
            conn.execute(text("ALTER TABLE ticket_attachments MODIFY COLUMN uploaded_by_id INT NULL"))
