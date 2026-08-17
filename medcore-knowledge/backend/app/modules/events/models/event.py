from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.models.base import TimestampMixin


class EventKind(Base, TimestampMixin):
    __tablename__ = "event_kinds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Event(Base, TimestampMixin):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(40), default="clinical_meeting", index=True)
    scheduled_on: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    venue: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="open", index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    chair_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    briefing_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    attendee_count: Mapped[int] = mapped_column(Integer, default=0)

    invitees = relationship("EventInvitee", back_populates="event", cascade="all, delete-orphan")
    assets = relationship("EventAsset", back_populates="event", cascade="all, delete-orphan")
    attendance = relationship("EventAttendee", back_populates="event", cascade="all, delete-orphan")


class EventInvitee(Base):
    __tablename__ = "event_invitees"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("services.id"), primary_key=True)

    event = relationship("Event", back_populates="invitees")
    unit = relationship("ServiceUnit")


class EventAsset(Base, TimestampMixin):
    __tablename__ = "event_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(30), default="presentation", index=True)
    title: Mapped[str] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    stored_file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_files.id"), nullable=True)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    event = relationship("Event", back_populates="assets")
    unit = relationship("ServiceUnit")
    stored_file = relationship("StoredFile")
    submitter = relationship("User", foreign_keys=[submitted_by])


class EventAttendee(Base):
    __tablename__ = "event_attendees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"), nullable=True)
    designation: Mapped[str | None] = mapped_column(String(150), nullable=True)
    present: Mapped[bool] = mapped_column(Boolean, default=True)

    event = relationship("Event", back_populates="attendance")
    unit = relationship("ServiceUnit")
