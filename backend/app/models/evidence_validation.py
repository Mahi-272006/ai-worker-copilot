
from uuid import UUID, uuid4

from sqlalchemy import (
    ForeignKey,
    String,
    JSON,
    CheckConstraint,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps


class EvidenceValidation(Timestamps, Base):

    __tablename__ = "evidence_validations"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
    )

    evidence_id: Mapped[UUID] = mapped_column(
        ForeignKey("evidence.id"),
        index=True,
    )

    # Identifies the exact extraction and quality metadata assessed.
    extraction_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)

    validation_status: Mapped[str] = mapped_column(
        String(40),
        default="pending",
    )

    checks_passed: Mapped[list] = mapped_column(
        JSON,
        default=list,
    )

    issues: Mapped[list] = mapped_column(
        JSON,
        default=list,
    )

    completeness_result: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    requires_worker_confirmation: Mapped[bool] = mapped_column(
        default=False,
    )

    requires_supervisor_review: Mapped[bool] = mapped_column(
        default=False,
    )

    __table_args__ = (
        CheckConstraint(
            "validation_status IN "
            "('pending', 'accepted', 'needs_clarification', "
            "'needs_more_evidence', 'rejected', "
            "'requires_supervisor_review')"
        ),
    )


class EvidenceClarification(Timestamps, Base):
    __tablename__ = "evidence_clarifications"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    evidence_id: Mapped[UUID] = mapped_column(ForeignKey("evidence.id"), index=True)
    worker_id: Mapped[UUID] = mapped_column(ForeignKey("workers.id"), index=True)
    message: Mapped[str] = mapped_column(Text)
    requested_validation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("evidence_validations.id"), nullable=True, index=True
    )
    confirmed_validation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("evidence_validations.id"), nullable=True
    )
