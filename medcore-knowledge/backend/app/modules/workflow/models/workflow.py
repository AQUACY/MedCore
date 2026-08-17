from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.models.base import TimestampMixin


class WorkflowDefinition(Base, TimestampMixin):
    __tablename__ = "workflow_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_type_id: Mapped[int | None] = mapped_column(ForeignKey("document_types.id"), nullable=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    classification_id: Mapped[int | None] = mapped_column(ForeignKey("classifications.id"), nullable=True)
    governance_level: Mapped[str | None] = mapped_column(String(40), nullable=True)
    on_reject: Mapped[str] = mapped_column(String(40), default="return_to_author")
    on_resubmit: Mapped[str] = mapped_column(String(40), default="restart")
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    stages = relationship("WorkflowStage", back_populates="definition", order_by="WorkflowStage.position")


class WorkflowStage(Base, TimestampMixin):
    __tablename__ = "workflow_stages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    definition_id: Mapped[int] = mapped_column(ForeignKey("workflow_definitions.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(150))
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    assignment_rule: Mapped[str] = mapped_column(String(40))
    assignment_value: Mapped[str | None] = mapped_column(String(80), nullable=True)
    mode: Mapped[str] = mapped_column(String(20), default="sequential")
    sla_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    can_delegate: Mapped[bool] = mapped_column(Boolean, default=False)
    parallel_policy: Mapped[str] = mapped_column(String(30), default="all_must_approve")
    condition_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    definition = relationship("WorkflowDefinition", back_populates="stages")


class WorkflowInstance(Base, TimestampMixin):
    __tablename__ = "workflow_instances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"), unique=True)
    definition_id: Mapped[int] = mapped_column(ForeignKey("workflow_definitions.id"))
    status: Mapped[str] = mapped_column(String(30), default="in_progress", index=True)

    stages = relationship("WorkflowStageInstance", back_populates="instance")
    definition = relationship("WorkflowDefinition")


class WorkflowStageInstance(Base, TimestampMixin):
    __tablename__ = "workflow_stage_instances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instance_id: Mapped[int] = mapped_column(ForeignKey("workflow_instances.id"), index=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("workflow_stages.id"))
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    assigned_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    delegated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    instance = relationship("WorkflowInstance", back_populates="stages")
    stage = relationship("WorkflowStage")
    assigned_user = relationship("User", foreign_keys=[assigned_user_id])


class ApprovalEvidence(Base):
    __tablename__ = "approval_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"), index=True)
    stage_instance_id: Mapped[int | None] = mapped_column(ForeignKey("workflow_stage_instances.id"), nullable=True)
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    actor_role_at_time: Mapped[str | None] = mapped_column(String(50), nullable=True)
    action: Mapped[str] = mapped_column(String(40))
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    version_label: Mapped[str] = mapped_column(String(20))
    document_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
