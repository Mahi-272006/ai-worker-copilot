from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Worker


class WorkerRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, worker_id: UUID):
        return self.db.scalar(
            select(Worker).where(Worker.id == worker_id)
        )

    def get_by_employee_id(self, employee_id: str):
        return self.db.scalar(
            select(Worker).where(
                Worker.employee_id == employee_id
            )
        )