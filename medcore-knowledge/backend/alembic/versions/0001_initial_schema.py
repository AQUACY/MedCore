"""Initial Knowledge schema.

Revision ID: 0001
Revises:
Create Date: 2026-08-15
"""

from typing import Sequence, Union

from alembic import op

from app.core.database import Base
import app.shared.models  # noqa: F401
import app.modules.governance.models  # noqa: F401
import app.modules.workflow.models.workflow  # noqa: F401
import app.modules.retrieval.models.chunk  # noqa: F401
import app.modules.compliance.models.compliance  # noqa: F401
import app.modules.analytics.models.analytics  # noqa: F401

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "mysql":
        op.execute("ALTER TABLE chunks ADD FULLTEXT INDEX ft_chunks_text (text)")
        op.execute(
            "ALTER TABLE documents ADD FULLTEXT INDEX ft_documents_identity (title, subtitle, description)"
        )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
