from sqlalchemy import text

from app.core.database import engine


def ensure_schema() -> None:
    with engine.begin() as conn:
        cols = {row[0] for row in conn.execute(text("SHOW COLUMNS FROM documents")).fetchall()}
        if "visibility_scope" not in cols:
            conn.execute(text("ALTER TABLE documents ADD COLUMN visibility_scope VARCHAR(20) NOT NULL DEFAULT 'hospital'"))
        conn.execute(
            text(
                """
                UPDATE documents d
                JOIN classifications c ON c.id = d.classification_id
                SET d.visibility_scope = 'department'
                WHERE c.code = 'confidential' AND d.visibility_scope = 'hospital'
                """
            )
        )
    from app.modules.events.models.event import EventKind
    from app.shared.models.setting import KnowledgeSetting

    KnowledgeSetting.__table__.create(engine, checkfirst=True)
    EventKind.__table__.create(engine, checkfirst=True)
