
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
    text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps


class Evidence(Timestamps, Base):
    __tablename__ = "evidence"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
    )

    worker_id: Mapped[UUID] = mapped_column(
        ForeignKey("workers.id"),
        index=True,
    )

    assignment_id: Mapped[UUID] = mapped_column(
        ForeignKey("task_assignments.id"),
        index=True,
    )

    task_instance_id: Mapped[UUID] = mapped_column(
        ForeignKey("task_instances.id"),
        index=True,
    )

    checklist_item_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("checklist_items.id"),
        nullable=True,
        index=True,
    )
    replaces_evidence_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("evidence.id"), nullable=True, index=True,
    )
    replacement_activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def lifecycle_status(self) -> str:
        if self.superseded_at is not None:
            return "superseded"
        if self.replaces_evidence_id is not None and self.replacement_activated_at is None:
            return "replacement_pending"
        return "current"

    evidence_type: Mapped[str] = mapped_column(
        String(20),
    )

    original_filename: Mapped[str] = mapped_column(
        String(255),
    )

    storage_path: Mapped[str] = mapped_column(
        String(500),
    )

    mime_type: Mapped[str] = mapped_column(
        String(100),
    )

    file_size: Mapped[int] = mapped_column(
        Integer,
    )

    processing_status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
    )
    processing_attempt_id: Mapped[UUID | None] = mapped_column(nullable=True)
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))

    extracted_information: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    confidence: Mapped[float | None] = mapped_column(
        nullable=True,
    )

    quality_flags: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint(
            "evidence_type IN ('audio', 'image', 'document')"
        ),
        CheckConstraint(
            "processing_status IN "
            "('pending', 'processing', 'processed', 'failed')"
        ),
        CheckConstraint("file_size >= 0"),
        CheckConstraint("processing_attempt_count >= 0", name="ck_evidence_processing_attempt_count"),
        UniqueConstraint("processing_attempt_id", name="uq_evidence_processing_attempt_id"),
    )
