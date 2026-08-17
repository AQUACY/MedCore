"""Initial schema placeholder — app uses create_all + seed on startup for Phase 1 pilot.

Generate a full revision later with:
  alembic revision --autogenerate -m "initial"
"""

from alembic import op  # noqa: F401

revision = "0001_placeholder"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
