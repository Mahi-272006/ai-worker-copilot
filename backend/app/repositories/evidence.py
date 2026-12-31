
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.evidence import Evidence


def create_evidence(
    db: Session,
    evidence_data: dict,
) -> Evidence:
    """
    Create and persist an Evidence database record.
    """

    evidence = Evidence(**{"created_at": datetime.now(timezone.utc), **evidence_data})

    db.add(evidence)
    db.flush()

    return evidence


def get_evidence_by_id(
    db: Session,
    evidence_id: UUID,
    worker_id: UUID,
) -> Evidence | None:
    """
    Retrieve evidence only if it belongs to the specified worker.
    """

    return (
        db.query(Evidence)
        .filter(
            Evidence.id == evidence_id,
            Evidence.worker_id == worker_id,
        )
        .first()
    )


def get_task_evidence(
    db: Session,
    worker_id: UUID,
    assignment_id: UUID,
) -> list[Evidence]:
    """
    Retrieve all evidence submitted by a worker for a task.
    """

    return (
        db.query(Evidence)
        .filter(
            Evidence.worker_id == worker_id,
            Evidence.assignment_id == assignment_id,
        )
        .order_by(Evidence.created_at.desc())
        .all()
    )


def update_evidence(
    db: Session,
    evidence: Evidence,
    updates: dict,
) -> Evidence:
    """
    Update processing results and metadata.
    """

    for key, value in updates.items():
        setattr(evidence, key, value)

    db.flush()

    return evidence
