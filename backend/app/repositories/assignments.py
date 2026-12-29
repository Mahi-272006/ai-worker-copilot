from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    TaskAssignment,
    TaskInstance,
    TaskChecklistProgress,
    TaskTemplate,
)


class AssignmentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_worker_assignments(self, worker_id: UUID):
        statement = (
            select(TaskAssignment)
            .where(TaskAssignment.worker_id == worker_id)
            .options(
                joinedload(TaskAssignment.template),
                joinedload(TaskAssignment.instances),
            )
            .order_by(TaskAssignment.assigned_at.desc())
        )

        return self.db.scalars(statement).unique().all()

    def get_worker_assignment(
        self,
        worker_id: UUID,
        assignment_id: UUID,
    ):
        statement = (
            select(TaskAssignment)
            .where(
                TaskAssignment.id == assignment_id,
                TaskAssignment.worker_id == worker_id,
            )
            .options(
                joinedload(TaskAssignment.template)
                .joinedload(TaskTemplate.items),
                joinedload(TaskAssignment.instances)
                .joinedload(TaskInstance.progress)
                .joinedload(TaskChecklistProgress.item),
            )
        )

        return self.db.scalars(statement).unique().first()