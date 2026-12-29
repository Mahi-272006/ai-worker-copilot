from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from app.models import TaskInstance, TaskAssignment, Notification


class WorkRepository:
    def __init__(self, db: Session):
        self.db = db

    def instances(self):
        return self.db.scalars(select(TaskInstance).options(
            joinedload(TaskInstance.assignment).joinedload(TaskAssignment.template)
        )).all()

    def instance(self, instance_id: UUID):
        return self.db.scalar(select(TaskInstance).where(TaskInstance.id == instance_id).options(
            joinedload(TaskInstance.assignment).joinedload(TaskAssignment.template)
        ))

    def notifications(self):
        return self.db.scalars(select(Notification).order_by(Notification.created_at.desc())).all()
