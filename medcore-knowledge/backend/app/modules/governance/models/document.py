from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.models.base import TimestampMixin


class StoredFile(Base, TimestampMixin):
    __tablename__ = "stored_files"
    __table_args__ = (UniqueConstraint("facility_id", "sha256", name="uq_stored_files_facility_sha"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    byte_size: Mapped[int] = mapped_column(BigInteger)
    mime_type: Mapped[str] = mapped_column(String(120))
    declared_mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    original_filename: Mapped[str | None] = mapped_column(String(300), nullable=True)
    storage_key: Mapped[str] = mapped_column(String(400))
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scan_status: Mapped[str] = mapped_column(String(20), default="not_scanned")
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Document(Base, TimestampMixin):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_dept_state", "department_id", "lifecycle_state"),
        Index("ix_documents_next_review", "next_review_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_ref: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    subtitle: Mapped[str | None] = mapped_column(String(300), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_type_id: Mapped[int] = mapped_column(ForeignKey("document_types.id"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    subcategory_id: Mapped[int | None] = mapped_column(ForeignKey("subcategories.id"), nullable=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), index=True)
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"), nullable=True)
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"), nullable=True)
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    author_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    classification_id: Mapped[int] = mapped_column(ForeignKey("classifications.id"), index=True)
    visibility_scope: Mapped[str] = mapped_column(String(20), default="hospital", index=True)
    sensitivity_level: Mapped[int] = mapped_column(Integer, default=1)
    lifecycle_state: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    current_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_versions.id", use_alter=True, name="fk_documents_current_version"),
        nullable=True,
    )
    latest_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_versions.id", use_alter=True, name="fk_documents_latest_version"),
        nullable=True,
    )
    review_period_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    retention_policy_id: Mapped[int | None] = mapped_column(ForeignKey("retention_policies.id"), nullable=True)
    legal_hold: Mapped[bool] = mapped_column(Boolean, default=False)
    keywords: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    synonyms: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)

    document_type = relationship("DocumentType")
    classification = relationship("Classification")
    department = relationship("Department")
    facility = relationship("Facility")
    owner = relationship("User", foreign_keys=[owner_user_id])
    author = relationship("User", foreign_keys=[author_user_id])
    versions = relationship(
        "DocumentVersion",
        back_populates="document",
        foreign_keys="DocumentVersion.document_id",
    )
    current_version = relationship("DocumentVersion", foreign_keys=[current_version_id], post_update=True)
    latest_version = relationship("DocumentVersion", foreign_keys=[latest_version_id], post_update=True)


class DocumentVersion(Base, TimestampMixin):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version_label", name="uq_version_label"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    version_label: Mapped[str] = mapped_column(String(20))
    version_major: Mapped[int] = mapped_column(Integer)
    version_minor: Mapped[int] = mapped_column(Integer)
    lifecycle_state: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    content_source: Mapped[str] = mapped_column(String(20), default="markdown")
    markdown_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    stored_file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_files.id"), nullable=True)
    change_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    previous_version_id: Mapped[int | None] = mapped_column(ForeignKey("document_versions.id"), nullable=True)
    supersedes_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    processing_status: Mapped[str] = mapped_column(String(30), default="pending")
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    document = relationship("Document", back_populates="versions", foreign_keys=[document_id])
    stored_file = relationship("StoredFile")


class DocumentTopic(Base):
    __tablename__ = "document_topics"
    __table_args__ = (UniqueConstraint("document_id", "topic_id", name="uq_document_topic"),)

    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True)


class DocumentRelationship(Base, TimestampMixin):
    __tablename__ = "document_relationships"
    __table_args__ = (
        UniqueConstraint("from_document_id", "to_document_id", "relationship_type_id", name="uq_doc_rel"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    from_document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    to_document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    relationship_type_id: Mapped[int] = mapped_column(ForeignKey("relationship_types.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class DocumentRefCounter(Base):
    __tablename__ = "document_ref_counters"
    __table_args__ = (
        UniqueConstraint("facility_id", "department_id", "document_type_id", name="uq_ref_counter"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    document_type_id: Mapped[int] = mapped_column(ForeignKey("document_types.id"))
    next_value: Mapped[int] = mapped_column(Integer, default=1)


class DocumentAccessGrant(Base, TimestampMixin):
    __tablename__ = "document_access_grants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    role_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    effect: Mapped[str] = mapped_column(String(10), default="allow")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    granted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
