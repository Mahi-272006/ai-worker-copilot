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
            .execution_options(populate_existing=True)
        )

        return self.db.scalars(statement).unique().first()

    def get_assignments_for_report(self, worker_id: UUID, assignment_ids: list[UUID]):
        statement = (
            select(TaskAssignment)
            .where(TaskAssignment.worker_id == worker_id, TaskAssignment.id.in_(assignment_ids))
            .options(
                joinedload(TaskAssignment.template).joinedload(TaskTemplate.items),
                joinedload(TaskAssignment.instances).joinedload(TaskInstance.progress),
            )
            .execution_options(populate_existing=True)
        )
        return self.db.scalars(statement).unique().all()

    def lock_report_instances(self, instance_ids: list[UUID]):
        if instance_ids:
            self.db.execute(
                select(TaskInstance.id).where(TaskInstance.id.in_(instance_ids))
                .order_by(TaskInstance.id).with_for_update(read=True)
            ).all()

    def lock_current_instance(self, worker_id: UUID, assignment_id: UUID, *, read: bool = False):
        """Serialize workflow writes against the worker's current task instance."""
        statement = (
            select(TaskInstance)
            .join(TaskAssignment, TaskInstance.assignment_id == TaskAssignment.id)
            .where(TaskAssignment.id == assignment_id, TaskAssignment.worker_id == worker_id)
            .order_by(TaskInstance.created_at.desc(), TaskInstance.id.desc())
            .limit(1)
            .with_for_update(of=TaskInstance, read=read)
            .execution_options(populate_existing=True)
        )
        return self.db.scalar(statement)
