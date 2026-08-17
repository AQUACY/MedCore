"""Clinical meeting events, unit submissions, minutes, and attendance.

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-15
"""

from typing import Sequence, Union

from alembic import op

from app.modules.events.models.event import Event, EventAsset, EventAttendee, EventInvitee

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Event.__table__.create(bind=bind, checkfirst=True)
    EventInvitee.__table__.create(bind=bind, checkfirst=True)
    EventAsset.__table__.create(bind=bind, checkfirst=True)
    EventAttendee.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    EventAttendee.__table__.drop(bind=bind, checkfirst=True)
    EventAsset.__table__.drop(bind=bind, checkfirst=True)
    EventInvitee.__table__.drop(bind=bind, checkfirst=True)
    Event.__table__.drop(bind=bind, checkfirst=True)
