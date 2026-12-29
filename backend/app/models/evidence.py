
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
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
    )
